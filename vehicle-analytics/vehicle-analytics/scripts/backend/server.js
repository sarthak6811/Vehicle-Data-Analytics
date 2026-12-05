// Read-only REST API between PostgreSQL and the React dashboard.
import express from "express";
import cors from "cors";
import pg from "pg";

const pool = new pg.Pool({
  connectionString:
    process.env.DATABASE_URL || "postgresql://vision:vision@localhost:5432/vehicle_analytics",
});
const app = express();
app.use(cors());

const clamp = (v, lo, hi, d) => Math.min(hi, Math.max(lo, Number.isFinite(+v) ? +v : d));
const wrap = (fn) => (req, res) =>
  fn(req, res).catch((e) => {
    console.error(e);
    res.status(500).json({ error: "database error" });
  });

app.get("/api/health", wrap(async (_req, res) => {
  await pool.query("SELECT 1");
  res.json({ ok: true });
}));

// Totals + breakdowns. Optional ?session=<id> restricts to a single pipeline run.
app.get("/api/stats", wrap(async (req, res) => {
  const session = req.query.session || null;
  const where = session ? "WHERE session_id = $1" : "";
  const params = session ? [session] : [];
  const [total, colors, dirs, types, rate] = await Promise.all([
    pool.query(`SELECT COUNT(*)::int AS n FROM vehicle_events ${where}`, params),
    pool.query(`SELECT color, COUNT(*)::int AS count FROM vehicle_events ${where}
                GROUP BY color ORDER BY count DESC`, params),
    pool.query(`SELECT direction, COUNT(*)::int AS count FROM vehicle_events ${where}
                GROUP BY direction`, params),
    pool.query(`SELECT vehicle_type, COUNT(*)::int AS count FROM vehicle_events ${where}
                GROUP BY vehicle_type ORDER BY count DESC`, params),
    pool.query(`SELECT COUNT(*)::int AS n FROM vehicle_events
                WHERE ts > now() - interval '1 minute' ${session ? "AND session_id = $1" : ""}`, params),
  ]);
  const d = Object.fromEntries(dirs.rows.map((r) => [r.direction, r.count]));
  res.json({
    total: total.rows[0].n,
    in: d.in || 0,
    out: d.out || 0,
    lastMinute: rate.rows[0].n,
    byColor: colors.rows,
    byType: types.rows,
  });
}));

// Most recent events for the live table.
app.get("/api/events", wrap(async (req, res) => {
  const limit = clamp(req.query.limit, 1, 200, 25);
  const { rows } = await pool.query(
    `SELECT id, vehicle_id, vehicle_type, color, direction, confidence, ts
       FROM vehicle_events ORDER BY ts DESC, id DESC LIMIT $1`, [limit]);
  res.json(rows);
}));

// Counts per minute for the trend chart.
app.get("/api/timeseries", wrap(async (req, res) => {
  const minutes = clamp(req.query.minutes, 1, 1440, 30);
  const { rows } = await pool.query(
    `SELECT date_trunc('minute', ts) AS t, COUNT(*)::int AS count
       FROM vehicle_events WHERE ts > now() - make_interval(mins => $1)
      GROUP BY 1 ORDER BY 1`, [minutes]);
  res.json(rows);
}));

const port = process.env.PORT || 4000;
app.listen(port, () => console.log(`API listening on :${port}`));
