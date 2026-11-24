import { WorkspaceOverview } from "@/components/workspace-overview";
export default async function Approvals({ params }: { params: Promise<{id: string}> }) { return <WorkspaceOverview mode="approvals" projectId={(await params).id} />; }
