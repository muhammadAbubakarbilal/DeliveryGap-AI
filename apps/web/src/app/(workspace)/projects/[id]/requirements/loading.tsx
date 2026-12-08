export default function RequirementsLoading() {
  return (
    <div aria-busy="true" aria-label="Loading agreed scope">
      <div className="page-heading">
        <div>
          <div className="eyebrow">AGREED SCOPE</div>
          <h1>Requirements &amp; scope</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading requirements…</div>
    </div>
  );
}
