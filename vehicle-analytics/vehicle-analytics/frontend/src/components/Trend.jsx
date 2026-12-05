// Tiny dependency-free SVG bar chart: vehicles counted per minute.
export default function Trend({ rows = [] }) {
  const W = 400, H = 110, pad = 18;
  const max = Math.max(1, ...rows.map((r) => r.count));
  const bw = rows.length ? (W - pad * 2) / rows.length : 0;
  return (
    <div className="card">
      <h2>Vehicles per minute (last 30 min)</h2>
      {rows.length === 0 ? <p className="muted">No data yet…</p> : (
        <svg viewBox={`0 0 ${W} ${H}`} className="trend">
          {rows.map((r, i) => {
            const h = (r.count / max) * (H - pad * 2);
            return <rect key={r.t} x={pad + i * bw + 1} y={H - pad - h} width={Math.max(1, bw - 2)} height={h} rx="2" fill="#4fc3f7">
              <title>{new Date(r.t).toLocaleTimeString()}: {r.count}</title>
            </rect>;
          })}
          <line x1={pad} x2={W - pad} y1={H - pad} y2={H - pad} stroke="#37474f" />
        </svg>
      )}
    </div>
  );
}
