export default function MetricCards({ stats }) {
  const items = [
    ["Total vehicles", stats?.total ?? "–"],
    ["IN", stats?.in ?? "–"],
    ["OUT", stats?.out ?? "–"],
    ["Last minute", stats?.lastMinute ?? "–"],
  ];
  return (
    <section className="cards">
      {items.map(([label, value]) => (
        <div className="card metric" key={label}>
          <div className="metric-value">{value}</div>
          <div className="metric-label">{label}</div>
        </div>
      ))}
    </section>
  );
}
