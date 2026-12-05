import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";

// Plays the ANNOTATED stream that DeepStream publishes to MediaMTX (boxes + counting line drawn by nvdsosd).
// Dev: /hls is proxied to MediaMTX :8888 (see vite.config.js).
export default function LivePlayer({ src = "/hls/annotated/index.m3u8" }) {
  const ref = useRef(null);
  const [status, setStatus] = useState("connecting…");

  useEffect(() => {
    const video = ref.current;
    let hls;
    if (Hls.isSupported()) {
      hls = new Hls({ lowLatencyMode: true, liveSyncDurationCount: 2 });
      hls.loadSource(src);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => { setStatus("live"); video.play().catch(() => {}); });
      hls.on(Hls.Events.ERROR, (_e, d) => {
        if (d.fatal) {
          setStatus("stream offline – retrying");
          setTimeout(() => { hls.loadSource(src); }, 3000);
        }
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = src; // Safari native HLS
      setStatus("live");
    }
    return () => hls && hls.destroy();
  }, [src]);

  return (
    <div className="card">
      <h2>Live feed <span className="muted small">({status})</span></h2>
      <video ref={ref} muted autoPlay playsInline controls className="video" />
    </div>
  );
}
