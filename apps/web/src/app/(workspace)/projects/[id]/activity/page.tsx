import { WorkspaceOverview } from "@/components/workspace-overview";
export default async function Activity({ params }: { params: Promise<{id: string}> }) { return <WorkspaceOverview mode="activity" projectId={(await params).id} />; }
