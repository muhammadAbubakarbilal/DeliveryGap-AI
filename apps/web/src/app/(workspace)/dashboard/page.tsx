import { PlatformDashboard } from "@/features/management/platform-dashboard";
import { WorkspaceOverview } from "@/features/projects/workspace-overview";
import { requireSession } from "@/lib/server-api";

export default async function Dashboard() {
  const session = await requireSession();
  if (session.user.is_admin) return <PlatformDashboard />;
  return <WorkspaceOverview />;
}
