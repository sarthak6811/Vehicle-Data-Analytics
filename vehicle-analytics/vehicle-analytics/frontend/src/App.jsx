import usePolling from "./usePolling.js";
import MetricCards from "./components/MetricCards.jsx";
import ColorBreakdown from "./components/ColorBreakdown.jsx";
import EventsTable from "./components/EventsTable.jsx";
import Trend from "./components/Trend.jsx";
import LivePlayer from "./components/LivePlayer.jsx";

export default function App() {
  // Live = short polling of the REST API (1s). Simple, robust, and easy to explain.
  const stats = usePolling("/api/stats", 1000);
  const events = usePolling("/api/events?limit=25", 1000);
  const series = usePolling("/api/timeseries?minutes=30", 5000);
  const offline = stats.error || events.error;

  return (
    <div className="app">
      <header>
        <h1>🚗 Real-Time Vehicle Analytics</h1>
        <span className={`status ${offline ? "bad" : "ok"}`}>{offline ? "API offline" : "connected"}</span>
      </header>

      <MetricCards stats={stats.data} />

      <div className="grid">
        <LivePlayer />
        <div className="stack">
          <ColorBreakdown rows={stats.data?.byColor} />
          <Trend rows={series.data || []} />
        </div>
      </div>

      <EventsTable rows={events.data || []} />
    </div>
  );
}
