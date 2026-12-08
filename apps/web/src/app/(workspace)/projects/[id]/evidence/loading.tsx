export default function EvidenceLoading() {
  return (
    <div aria-busy="true" aria-label="Loading delivery evidence">
      <div className="page-heading">
        <div>
          <div className="eyebrow">DELIVERY</div>
          <h1>Delivery &amp; evidence</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading delivery evidence…</div>
    </div>
  );
}
