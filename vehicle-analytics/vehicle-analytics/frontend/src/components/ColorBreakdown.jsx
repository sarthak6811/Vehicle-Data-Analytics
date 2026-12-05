import { hex } from "../colors.js";

export default function ColorBreakdown({ rows = [] }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <div className="card">
      <h2>Breakdown by colour</h2>
      {rows.length === 0 && <p className="muted">No data yet…</p>}
      {rows.map((r) => (
        <div className="bar-row" key={r.color}>
          <span className="swatch" style={{ background: hex(r.color) }} />
          <span className="bar-label">{r.color}</span>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${(r.count / max) * 100}%`, background: hex(r.color) }} />
          </div>
          <span className="bar-count">{r.count}</span>
        </div>
      ))}
    </div>
  );
}
