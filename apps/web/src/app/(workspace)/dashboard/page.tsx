import { ManagementDashboard } from "@/components/management-dashboard";
import { WorkspaceOverview } from "@/components/workspace-overview";
import { requireSession } from "@/lib/server-api";

export default async function Dashboard() {
  const session = await requireSession();
  return session.portfolio_assistant_access
    ? <ManagementDashboard />
    : <WorkspaceOverview />;
}
