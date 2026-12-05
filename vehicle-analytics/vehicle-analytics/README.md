# Real-Time Vehicle Analytics Pipeline

Live RTSP video → **NVIDIA DeepStream** (vehicle detection, tracking, colour classification, line-crossing count) → **PostgreSQL** → **React** dashboard with live metrics, event table and annotated live video.

```
 MP4 / camera
     │  ffmpeg (RTSP publish)
     ▼
┌──────────────┐  rtsp://…:8554/traffic   ┌────────────────────────────────────────────────┐
│   MediaMTX   │ ───────────────────────► │ DeepStream (Python, deepstream/app.py)         │
│ RTSP/HLS/WebRTC                         │ uridecodebin → nvstreammux → nvinfer (PGIE)    │
└──────┬───────┘ ◄─────────────────────── │ → nvtracker (NvDCF) → nvinfer (SGIE colour)    │
       │   rtsp://…:8554/annotated        │ → nvdsosd → H.264 → rtspclientsink             │
       │ (HLS :8888)                      │      └─ probe: bbox, track id, colour, line    │
       ▼                                  └───────────────┬────────────────────────────────┘
┌──────────────┐                                          │ queue + writer thread (async)
│ React (Vite) │ ◄── /api ── Express API ◄── PostgreSQL ◄─┘  INSERT on each line crossing
└──────────────┘
```

## Repository layout

| Path | Purpose |
|---|---|
| `mediamtx/mediamtx.yml` | MediaMTX config (RTSP 8554, HLS 8888, WebRTC 8889) |
| `docker-compose.yml` | MediaMTX + PostgreSQL + API (+ optional ffmpeg publisher) |
| `scripts/publish_video.sh` | Loop an MP4 into `rtsp://localhost:8554/traffic` |
| `db/init.sql` | Table `vehicle_events` (auto-applied on first start) |
| `db/seed_demo.sql` | Optional fake data to test the dashboard without a GPU |
| `deepstream/app.py` | The pipeline + probe (bbox extraction, tracking IDs, colour, counting, DB insert) |
| `deepstream/line_counter.py` | Pure-Python line-crossing logic (unit tested) |
| `deepstream/db_writer.py` | Async batched PostgreSQL writer |
| `deepstream/config/` | nvinfer configs (PGIE, SGIE) |
| `backend/` | Express REST API (`/api/stats`, `/api/events`, `/api/timeseries`) |
| `frontend/` | React + Vite dashboard |
| `docs/VIDEO_GUIDE.md` | Talking points for the intro / walkthrough videos |

## Prerequisites

| Component | Version / notes |
|---|---|
| NVIDIA GPU + driver | Required for DeepStream |
| **DeepStream SDK** | **6.3 / 6.4 recommended** (bundled Caffe sample models used by default). Follow NVIDIA's install guide or use the container `nvcr.io/nvidia/deepstream:6.4-gc-triton-devel` |
| DeepStream Python bindings (`pyds`) | Matching release wheel from https://github.com/NVIDIA-AI-IOT/deepstream_python_apps (see its `bindings/README.md`) |
| GStreamer RTSP plugin | `sudo apt install gstreamer1.0-rtsp` (provides `rtspclientsink`) |
| Docker + Docker Compose | For MediaMTX, PostgreSQL, API |
| FFmpeg | `sudo apt install ffmpeg` |
| Node.js 18+ | For the React frontend (`node -v`) |
| Python 3.8+ | `pip install -r deepstream/requirements.txt` |
| A traffic MP4 | Put it at `videos/traffic.mp4` (any fixed-camera road video; not included) |

> **DeepStream 7.x note:** 7.x ships TensorRT 10 which dropped the Caffe parser, so the bundled
> `resnet10` / `Secondary_CarColor` Caffe models no longer load. On 7.x, use ONNX-based models
> (e.g. TrafficCamNet ONNX from NGC and a colour classifier exported to ONNX) and edit
> `deepstream/config/*.txt` (`onnx-file=` instead of `model-file=`/`proto-file=`).

## Run it (5 terminals)

```bash
# 0. clone + enter
git clone <your-repo-url> vehicle-analytics && cd vehicle-analytics
cp /path/to/some_traffic_video.mp4 videos/traffic.mp4
```

**Phase 1 - Ingestion + DB + API**
```bash
docker compose up -d --build          # MediaMTX, PostgreSQL (schema auto-created), API on :4000
./scripts/publish_video.sh            # terminal A: loops videos/traffic.mp4 -> rtsp://localhost:8554/traffic
vlc rtsp://localhost:8554/traffic     # verify the stream plays
# (alternative to the script: docker compose --profile publisher up -d)
```

**Phase 2/3 - DeepStream pipeline** (terminal B; inside the DeepStream environment/container)
```bash
cd deepstream
pip install -r requirements.txt
export DATABASE_URL=postgresql://vision:vision@localhost:5432/vehicle_analytics

python3 app.py \
  --uri rtsp://localhost:8554/traffic \
  --annotated-out rtsp://localhost:8554/annotated \
  --line 0.0,0.6,1.0,0.6
```
First start builds TensorRT engines (a few minutes). Log lines like `COUNT id=17 white in (car)` mean events are being counted and queued for PostgreSQL.

If DeepStream runs in a container, use `--network host` (so `localhost:8554`/`5432` work), mount this repo, and pass `--gpus all`.

**Phase 4 - Dashboard** (terminal C)
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

**Check the database live**
```bash
docker exec -it va-postgres psql -U vision -d vehicle_analytics \
  -c "SELECT id, vehicle_id, color, direction, ts FROM vehicle_events ORDER BY id DESC LIMIT 10;"
```

**Test the dashboard without a GPU:** `docker exec -i va-postgres psql -U vision -d vehicle_analytics < db/seed_demo.sql`

## Pipeline configuration

| Setting | Where | Notes |
|---|---|---|
| Input stream | `--uri` | any RTSP/file URI understood by `uridecodebin` |
| Counting line | `--line x1,y1,x2,y2` | **normalised 0-1** so it works for any resolution. Default horizontal at 60 % height. Place it where cars are large & clearly visible. |
| Direction | - | For a left→right line: moving **down** the frame = `in`, **up** = `out`. Swap endpoints to flip. |
| Primary detector | `--pgie`, `config/pgie_resnet10.txt` | resnet10 (Car/Bicycle/Person/Roadsign). `config/pgie_trafficcamnet.txt` = TrafficCamNet alternative (download model from NGC into `deepstream/models/trafficcamnet/`). |
| Colour classifier | `config/sgie_vehiclecolor.txt` | `process-mode=2` (secondary), `operate-on-gie-id=1`, `operate-on-class-ids=0` → only runs on **car** crops from the primary detector; `input-object-min-width/height=64` skips tiny crops. |
| Tracker | `--tracker-config` | NvDCF (`config_tracker_NvDCF_perf.yml`, shipped with DeepStream) via `libnvds_nvmultiobjecttracker.so`. |
| Resolution | `--mux-width/--mux-height` | `nvstreammux` output size (legacy mux). |
| Annotated output | `--annotated-out` | re-publishes video with boxes, track IDs and the counting line → HLS `http://localhost:8888/annotated/` → React player. |
| DB | `DATABASE_URL` / `--dsn` | |

### How counting works (and why a vehicle is counted once)
1. `nvtracker` gives each vehicle a persistent `object_id`.
2. In the probe, each frame we take the bbox bottom-centre and compute which side of the line it is on (cross product sign).
3. A side flip + point inside the line segment = crossing → event. The ID is then remembered, so jitter around the line or a second pass can't produce a duplicate. The DB also enforces `UNIQUE (session_id, vehicle_id)`.
4. Colour comes from the async secondary classifier; it is cached per track ID. If the classifier hasn't produced a label by the crossing, the row is stored as `unknown`.

### Why events are inserted asynchronously
The probe runs on a GStreamer streaming thread; blocking on a DB round-trip would stall the video. The probe only does `queue.put_nowait()`; a background thread batches inserts, reconnects with retry on failure, and flushes on shutdown.

## Tests
```bash
cd deepstream && pip install pytest && python3 -m pytest tests
```
Unit tests cover the line-crossing logic (no GPU needed).

## Known limitations
- Single stream (batch size 1); multi-stream needs extra mux pads and per-source counters.
- Dashboard uses 1 s polling rather than WebSockets/SSE (simple and robust).
- Colour accuracy depends on crop size and lighting; the shipped classifier covers ~12 colours.
- No auth on the API / MediaMTX - local development only.
- Pipeline exits on RTSP error/EOS; run it under a supervisor (`docker --restart`, systemd) for auto-restart.

## Troubleshooting
- `Unable to create element 'nvinfer'` → DeepStream plugins not on `GST_PLUGIN_PATH`; run inside the DS container or `source` the DS environment.
- `rtspclientsink` missing → `sudo apt install gstreamer1.0-rtsp`.
- Engine fails to build / model file not found → check paths in `config/*.txt` (absolute `/opt/nvidia/deepstream/deepstream/...`) and your DS version (see note above).
- Video player empty in React → make sure `--annotated-out` is set and `http://localhost:8888/annotated/index.m3u8` opens.
- Everything counted as `unknown` colour → vehicles too small (<64 px) or classifier not loaded; check the DS log.
