export default function DocumentsLoading() {
  return (
    <div aria-busy="true" aria-label="Loading documents">
      <div className="page-heading">
        <div>
          <div className="eyebrow">DOCUMENTS &amp; SOURCES</div>
          <h1>Documents &amp; sources</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading sources…</div>
    </div>
  );
}
