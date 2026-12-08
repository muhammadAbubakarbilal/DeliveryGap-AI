import { WorkspaceOverview } from "@/features/projects/workspace-overview";
export default async function Activity({ params }: { params: Promise<{id: string}> }) { return <WorkspaceOverview mode="activity" projectId={(await params).id} />; }
