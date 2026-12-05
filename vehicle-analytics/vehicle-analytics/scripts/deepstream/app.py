#!/usr/bin/env python3
"""Real-time vehicle analytics pipeline (DeepStream + Python bindings 'pyds').

RTSP (MediaMTX) -> uridecodebin -> nvstreammux -> PGIE nvinfer (vehicle detector)
 -> nvtracker (NvDCF) -> SGIE nvinfer (colour classifier) -> nvvideoconvert -> nvdsosd
 -> [fakesink | H.264 encode -> rtspclientsink back to MediaMTX "annotated" path]

A buffer probe on the nvdsosd sink pad (i.e. after tracker + classifier) walks the batch metadata,
extracts bounding boxes / track IDs / colour labels, runs the virtual line-crossing logic and
hands each crossing event to an async PostgreSQL writer.
"""
import argparse
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

import pyds  # noqa: E402  (DeepStream python bindings)

from db_writer import DBWriter  # noqa: E402
from line_counter import LineCounter  # noqa: E402

log = logging.getLogger("pipeline")

HERE = os.path.dirname(os.path.abspath(__file__))
DS_ROOT = os.environ.get("DS_ROOT", "/opt/nvidia/deepstream/deepstream")
SGIE_ID = 2                       # gie-unique-id of the colour classifier
UNTRACKED_ID = 0xFFFFFFFFFFFFFFFF  # nvtracker marks not-yet-tracked objects with this id


class State:
    """Everything the probe needs; kept in one object instead of globals."""
    session_id = uuid.uuid4().hex[:12]
    stream_id = "traffic"
    counter = None      # LineCounter, created once the frame size is known
    line_norm = (0.0, 0.6, 1.0, 0.6)
    db = None
    colors = {}         # tracker id -> last known colour (classifier is async, may arrive late)
    legacy_mux = True
    mux_w, mux_h = 1280, 720


S = State()


# ----------------------------------------------------------------------------- helpers
def make(factory, name):
    el = Gst.ElementFactory.make(factory, name)
    if not el:
        sys.exit(f"Unable to create element '{factory}' - is DeepStream installed and the environment sourced?")
    return el


def get_color(obj_meta):
    """Return the colour label produced by the secondary classifier, or None."""
    l_cls = obj_meta.classifier_meta_list
    while l_cls is not None:
        try:
            cls_meta = pyds.NvDsClassifierMeta.cast(l_cls.data)
        except StopIteration:
            break
        if cls_meta.unique_component_id == SGIE_ID:
            l_lbl = cls_meta.label_info_list
            while l_lbl is not None:
                try:
                    info = pyds.NvDsLabelInfo.cast(l_lbl.data)
                except StopIteration:
                    break
                return info.result_label
        try:
            l_cls = l_cls.next
        except StopIteration:
            break
    return None


def frame_size(frame_meta):
    """Coordinate space of obj_meta.rect_params: mux resolution (legacy mux) or source size (new mux)."""
    if S.legacy_mux:
        return S.mux_w, S.mux_h
    return frame_meta.source_frame_width, frame_meta.source_frame_height


def add_overlay(batch_meta, frame_meta, w, h):
    """Draw the counting line and the running totals using NvDsDisplayMeta (rendered by nvdsosd)."""
    dm = pyds.nvds_acquire_display_meta_from_pool(batch_meta)
    x1, y1, x2, y2 = S.counter.p1[0], S.counter.p1[1], S.counter.p2[0], S.counter.p2[1]
    dm.num_lines = 1
    ln = dm.line_params[0]
    ln.x1, ln.y1, ln.x2, ln.y2 = int(x1), int(y1), int(x2), int(y2)
    ln.line_width = 3
    ln.line_color.set(1.0, 0.1, 0.1, 1.0)

    dm.num_labels = 1
    t = dm.text_params[0]
    t.display_text = f"IN: {S.counter.totals['in']}   OUT: {S.counter.totals['out']}"
    t.x_offset, t.y_offset = 15, 15
    t.font_params.font_name = "Serif"
    t.font_params.font_size = 16
    t.font_params.font_color.set(1.0, 1.0, 1.0, 1.0)
    t.set_bg_clr = 1
    t.text_bg_clr.set(0.0, 0.0, 0.0, 0.6)
    pyds.nvds_add_display_meta_to_frame(frame_meta, dm)


# ----------------------------------------------------------------------------- probe
def osd_sink_pad_probe(pad, info, _u_data):
    buf = info.get_buffer()
    if not buf:
        return Gst.PadProbeReturn.OK
    batch_meta = pyds.gst_buffer_get_nvds_batch_meta(hash(buf))

    l_frame = batch_meta.frame_meta_list
    while l_frame is not None:
        try:
            frame_meta = pyds.NvDsFrameMeta.cast(l_frame.data)
        except StopIteration:
            break

        w, h = frame_size(frame_meta)
        if S.counter is None:  # first frame: turn normalised line coords into pixels
            nx1, ny1, nx2, ny2 = S.line_norm
            S.counter = LineCounter((nx1 * w, ny1 * h), (nx2 * w, ny2 * h))
            log.info("Counting line (px): %s -> %s on %dx%d", S.counter.p1, S.counter.p2, w, h)

        l_obj = frame_meta.obj_meta_list
        while l_obj is not None:
            try:
                obj = pyds.NvDsObjectMeta.cast(l_obj.data)
            except StopIteration:
                break

            tid = obj.object_id
            if tid != UNTRACKED_ID:
                # --- bounding box extraction -> reference point = bottom-centre of the box
                r = obj.rect_params
                cx, cy = r.left + r.width / 2.0, r.top + r.height

                # --- colour: classifier is async, so cache the latest value per track
                color = get_color(obj)
                if color:
                    S.colors[tid] = color

                # --- line crossing (once per tracker id)
                direction = S.counter.update(tid, cx, cy)
                if direction:
                    ev = {
                        "session_id": S.session_id,
                        "vehicle_id": int(tid),
                        "vehicle_type": obj.obj_label or "vehicle",
                        "color": S.colors.get(tid, "unknown"),
                        "direction": direction,
                        "confidence": float(obj.confidence),
                        "frame_number": int(frame_meta.frame_num),
                        "stream_id": S.stream_id,
                        "ts": datetime.now(timezone.utc),
                    }
                    log.info("COUNT id=%s %s %s (%s)", tid, ev["color"], direction, ev["vehicle_type"])
                    S.db.submit(ev)  # non-blocking queue push

                if len(S.colors) > 5000:  # bound memory on long runs
                    S.colors.pop(next(iter(S.colors)))

            try:
                l_obj = l_obj.next
            except StopIteration:
                break

        add_overlay(batch_meta, frame_meta, w, h)

        try:
            l_frame = l_frame.next
        except StopIteration:
            break
    return Gst.PadProbeReturn.OK


# ----------------------------------------------------------------------------- pipeline
def on_pad_added(decodebin, pad, mux):
    caps = pad.get_current_caps() or pad.query_caps(None)
    s = caps.get_structure(0)
    if not s.get_name().startswith("video"):
        return
    feats = caps.get_features(0)
    if not feats.contains("memory:NVMM"):
        log.error("Decoder is not NVIDIA hardware decoder (no NVMM memory) - check DeepStream install")
        return
    sinkpad = mux.request_pad_simple("sink_0") if hasattr(mux, "request_pad_simple") else mux.get_request_pad("sink_0")
    if pad.link(sinkpad) != Gst.PadLinkReturn.OK:
        log.error("Failed to link decoder to nvstreammux")


def build_pipeline(args):
    pipeline = Gst.Pipeline()

    src = make("uridecodebin", "source")
    src.set_property("uri", args.uri)

    mux = make("nvstreammux", "mux")
    mux.set_property("batch-size", 1)
    mux.set_property("batched-push-timeout", 40000)
    mux.set_property("live-source", 1)  # RTSP is a live source
    # Legacy mux has width/height; the "new" mux (DS 7+/USE_NEW_NVSTREAMMUX=yes) does not.
    S.legacy_mux = mux.find_property("width") is not None
    if S.legacy_mux:
        mux.set_property("width", S.mux_w)
        mux.set_property("height", S.mux_h)

    pgie = make("nvinfer", "primary-detector")
    pgie.set_property("config-file-path", args.pgie)

    tracker = make("nvtracker", "tracker")
    tracker.set_property("ll-lib-file", f"{DS_ROOT}/lib/libnvds_nvmultiobjecttracker.so")
    tracker.set_property("ll-config-file", args.tracker_config)
    tracker.set_property("tracker-width", 640)
    tracker.set_property("tracker-height", 384)

    sgie = make("nvinfer", "secondary-color")
    sgie.set_property("config-file-path", args.sgie)

    conv = make("nvvideoconvert", "conv")
    caps_rgba = make("capsfilter", "caps-rgba")
    caps_rgba.set_property("caps", Gst.Caps.from_string("video/x-raw(memory:NVMM), format=RGBA"))
    osd = make("nvdsosd", "osd")

    chain = [mux, pgie, tracker, sgie, conv, caps_rgba, osd]

    if args.annotated_out:
        conv2 = make("nvvideoconvert", "conv2")
        caps_i420 = make("capsfilter", "caps-i420")
        caps_i420.set_property("caps", Gst.Caps.from_string("video/x-raw(memory:NVMM), format=I420"))
        enc = make("nvv4l2h264enc", "encoder")
        enc.set_property("bitrate", 2_000_000)
        enc.set_property("iframeinterval", 30)
        parse = make("h264parse", "parse")
        parse.set_property("config-interval", -1)
        sink = make("rtspclientsink", "rtsp-out")  # from gst-plugins-rtsp (gstreamer1.0-rtsp)
        sink.set_property("location", args.annotated_out)
        sink.set_property("protocols", "tcp")
        chain += [conv2, caps_i420, enc, parse, sink]
    else:
        sink = make("fakesink", "sink")
        sink.set_property("sync", 0)
        chain.append(sink)

    for el in [src] + chain:
        pipeline.add(el)
    for a, b in zip(chain, chain[1:]):
        if not a.link(b):
            sys.exit(f"Failed to link {a.get_name()} -> {b.get_name()}")
    src.connect("pad-added", on_pad_added, mux)

    # probe AFTER tracker and classifier so object ids + colours are available
    osd.get_static_pad("sink").add_probe(Gst.PadProbeType.BUFFER, osd_sink_pad_probe, None)
    return pipeline


def on_bus(bus, msg, loop):
    t = msg.type
    if t == Gst.MessageType.EOS:
        log.warning("End of stream")
        loop.quit()
    elif t == Gst.MessageType.ERROR:
        err, dbg = msg.parse_error()
        log.error("GStreamer error: %s (%s)", err, dbg)
        loop.quit()
    elif t == Gst.MessageType.WARNING:
        warn, _ = msg.parse_warning()
        log.warning("GStreamer warning: %s", warn)
    return True


def parse_args():
    p = argparse.ArgumentParser(description="DeepStream vehicle analytics pipeline")
    p.add_argument("--uri", default="rtsp://localhost:8554/traffic", help="input RTSP URI")
    p.add_argument("--pgie", default=os.path.join(HERE, "config/pgie_resnet10.txt"))
    p.add_argument("--sgie", default=os.path.join(HERE, "config/sgie_vehiclecolor.txt"))
    p.add_argument("--tracker-config",
                   default=f"{DS_ROOT}/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml")
    p.add_argument("--line", default="0.0,0.6,1.0,0.6",
                   help="counting line as normalised x1,y1,x2,y2 (0-1). Default: horizontal at 60%% height")
    p.add_argument("--annotated-out", default=None,
                   help="e.g. rtsp://localhost:8554/annotated - publishes video with boxes/line for the dashboard")
    p.add_argument("--stream-id", default="traffic")
    p.add_argument("--dsn", default=None, help="PostgreSQL DSN (default: $DATABASE_URL)")
    p.add_argument("--mux-width", type=int, default=1280)
    p.add_argument("--mux-height", type=int, default=720)
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    S.stream_id = args.stream_id
    S.line_norm = tuple(float(v) for v in args.line.split(","))
    S.mux_w, S.mux_h = args.mux_width, args.mux_height
    if len(S.line_norm) != 4:
        sys.exit("--line needs 4 comma-separated numbers")

    S.db = DBWriter(args.dsn)
    S.db.start()

    Gst.init(None)
    pipeline = build_pipeline(args)

    loop = GLib.MainLoop()
    bus = pipeline.get_bus()
    bus.add_signal_watch()
    bus.connect("message", on_bus, loop)

    log.info("Session %s | input %s", S.session_id, args.uri)
    pipeline.set_state(Gst.State.PLAYING)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        pipeline.set_state(Gst.State.NULL)
        S.db.stop()  # flush queued events
        if S.counter:
            log.info("Final totals: %s", S.counter.totals)


if __name__ == "__main__":
    main()
