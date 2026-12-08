import { ManagementAssistant } from "@/features/management/management-assistant";
import { requireSession } from "@/lib/server-api";

export default async function ManagementAssistantPage() {
  const session = await requireSession();
  if (!session.portfolio_assistant_access) {
    return (
      <>
        <div className="page-heading">
          <div>
            <div className="eyebrow">PORTFOLIO MANAGEMENT</div>
            <h1>Portfolio AI access required</h1>
            <p>Organization-wide investigations are restricted to explicitly configured portfolio administrators.</p>
          </div>
        </div>
        <section className="panel" role="status">
          <p>Your workspace-admin or project role does not by itself grant portfolio assistant access.</p>
        </section>
      </>
    );
  }
  return <ManagementAssistant />;
}
