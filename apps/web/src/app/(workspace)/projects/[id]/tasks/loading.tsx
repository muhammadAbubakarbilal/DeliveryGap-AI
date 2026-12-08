export default function TasksLoading() {
  return (
    <div aria-busy="true" aria-label="Loading delivery plan">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PLAN TO DELIVERY</div>
          <h1>Tasks &amp; delivery</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading delivery plan…</div>
    </div>
  );
}
