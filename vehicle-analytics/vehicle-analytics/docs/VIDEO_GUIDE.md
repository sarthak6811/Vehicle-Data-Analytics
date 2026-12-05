# Video recording guide (talking points)

Camera ON for the whole recording. Speak in your own words - these are prompts, not a script.

## Video 1 - Introduction (~2 min)
- Who you are: name, education, what you've built that relates to CV / video / backend.
- The goal in one sentence: *live camera -> MediaMTX -> DeepStream (detect, track, classify colour, count line crossings) -> PostgreSQL -> React dashboard.*
- Why each piece exists: broker decouples camera from consumers; tracker prevents double counting; secondary classifier only runs on vehicle crops (cheaper than a big multi-class model); DB gives history; dashboard gives live + historical view.
- What you'll show in the second video.

## Video 2 - Walkthrough (~8-10 min)
1. **Architecture (2 min)** - draw / show the diagram in README. Follow one frame end-to-end:
   FFmpeg publishes RTSP -> MediaMTX -> `uridecodebin` (NVDEC) -> `nvstreammux` -> `nvinfer` (PGIE) -> `nvtracker` -> `nvinfer` (SGIE) -> `nvdsosd` -> RTSP out to MediaMTX `annotated` -> HLS -> React. Events go probe -> queue -> thread -> PostgreSQL -> Express API -> React polling.
2. **Code (4 min)** in `deepstream/app.py`:
   - `build_pipeline()` - element order and why (probe is after SGIE).
   - `osd_sink_pad_probe()` - batch_meta -> frame_meta -> obj_meta; `rect_params` bbox; bottom-centre reference point; `object_id` from tracker; colour from `classifier_meta_list`, cached because SGIE is async.
   - `line_counter.py` - cross-product side test, flip = crossing, `_counted` makes it once-per-ID, segment check.
   - `db_writer.py` - why a queue + thread (never block the GStreamer streaming thread), batching, retry.
   - `db/init.sql` - schema + unique(session_id, vehicle_id).
3. **Live demo (3-4 min)** - side by side: ffmpeg publishing + VLC on the RTSP URL; DeepStream log lines `COUNT id=...`; `psql` `SELECT * FROM vehicle_events ORDER BY id DESC LIMIT 5;` refreshing; React page counters/table/live video updating.
4. **Limitations / next steps (1 min)** - colour accuracy on small/far cars, counting line placement matters, single stream today (batch-size / multiple sources next), SSE/WebSocket instead of polling, auth.
