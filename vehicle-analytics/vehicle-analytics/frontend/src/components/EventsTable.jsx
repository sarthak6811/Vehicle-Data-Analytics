import { hex } from "../colors.js";

export default function EventsTable({ rows = [] }) {
  return (
    <div className="card">
      <h2>Latest events <span className="live-dot" /></h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>#</th><th>Time</th><th>Vehicle ID</th><th>Type</th><th>Colour</th><th>Dir</th><th>Conf.</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.id}</td>
                <td>{new Date(r.ts).toLocaleTimeString()}</td>
                <td>{r.vehicle_id}</td>
                <td>{r.vehicle_type}</td>
                <td><span className="swatch" style={{ background: hex(r.color) }} /> {r.color}</td>
                <td><span className={`pill ${r.direction}`}>{r.direction}</span></td>
                <td>{r.confidence != null ? Number(r.confidence).toFixed(2) : "–"}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan="7" className="muted">Waiting for events…</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
