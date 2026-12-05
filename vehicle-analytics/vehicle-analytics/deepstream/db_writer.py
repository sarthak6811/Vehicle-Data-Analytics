"""Asynchronous PostgreSQL writer.

The GStreamer probe must never block on the network, so events are pushed onto an in-memory
queue (O(1)) and a background thread batches them into PostgreSQL. If the DB is down the
thread retries with back-off; if the queue overflows, new events are dropped with a warning
(the video pipeline keeps running).
"""
import logging
import os
import queue
import threading
import time

import psycopg2

log = logging.getLogger("db_writer")

INSERT_SQL = """
INSERT INTO vehicle_events
    (session_id, vehicle_id, vehicle_type, color, direction, confidence, frame_number, stream_id, ts)
VALUES (%(session_id)s, %(vehicle_id)s, %(vehicle_type)s, %(color)s, %(direction)s,
        %(confidence)s, %(frame_number)s, %(stream_id)s, %(ts)s)
ON CONFLICT (session_id, vehicle_id) DO NOTHING
"""


class DBWriter:
    def __init__(self, dsn=None, max_queue=10000, batch_size=50):
        self.dsn = dsn or os.environ.get(
            "DATABASE_URL", "postgresql://vision:vision@localhost:5432/vehicle_analytics")
        self.q = queue.Queue(maxsize=max_queue)
        self.batch_size = batch_size
        self._stop = threading.Event()
        self._conn = None
        self._thread = threading.Thread(target=self._run, name="db-writer", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self, timeout=5.0):
        self._stop.set()
        self._thread.join(timeout)

    def submit(self, event: dict):
        """Non-blocking; called from the DeepStream probe."""
        try:
            self.q.put_nowait(event)
        except queue.Full:
            log.warning("DB queue full - dropping event %s", event.get("vehicle_id"))

    # ---- worker thread ----
    def _connect(self):
        while not self._stop.is_set():
            try:
                self._conn = psycopg2.connect(self.dsn)
                self._conn.autocommit = False
                log.info("Connected to PostgreSQL")
                return
            except psycopg2.Error as exc:
                log.error("DB connect failed (%s); retrying in 3s", str(exc).strip())
                time.sleep(3)

    def _run(self):
        self._connect()
        while not self._stop.is_set() or not self.q.empty():
            try:
                batch = [self.q.get(timeout=0.5)]
            except queue.Empty:
                continue
            while len(batch) < self.batch_size:
                try:
                    batch.append(self.q.get_nowait())
                except queue.Empty:
                    break
            self._flush(batch)

    def _flush(self, batch):
        for attempt in range(3):
            try:
                if self._conn is None or self._conn.closed:
                    self._connect()
                with self._conn.cursor() as cur:
                    cur.executemany(INSERT_SQL, batch)
                self._conn.commit()
                log.debug("Inserted %d events", len(batch))
                return
            except psycopg2.Error as exc:
                log.error("Insert failed (%s); attempt %d/3", str(exc).strip(), attempt + 1)
                try:
                    self._conn.rollback()
                except Exception:
                    pass
                self._conn = None
                time.sleep(1)
        log.error("Giving up on %d events", len(batch))
