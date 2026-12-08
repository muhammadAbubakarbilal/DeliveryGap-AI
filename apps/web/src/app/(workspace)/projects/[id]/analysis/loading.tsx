export default function AnalysisLoading() {
  return (
    <div aria-busy="true" aria-label="Loading change reviews">
      <div className="page-heading">
        <div>
          <div className="eyebrow">CHANGE REVIEWS</div>
          <h1>Client changes</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading change analysis…</div>
    </div>
  );
}
