export default function DeliveryIntelligenceLoading() {
  return (
    <div aria-busy="true" aria-label="Loading delivery review">
      <div className="page-heading">
        <div>
          <div className="eyebrow">DELIVERY REVIEW</div>
          <h1>Delivery review</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading delivery review…</div>
    </div>
  );
}
