export default function ProjectLoading() {
  return (
    <div aria-busy="true" aria-label="Loading project">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PROJECT WORKSPACE</div>
          <h1>Loading project…</h1>
        </div>
      </div>
      <div className="loading" role="status">Loading project overview…</div>
    </div>
  );
}
