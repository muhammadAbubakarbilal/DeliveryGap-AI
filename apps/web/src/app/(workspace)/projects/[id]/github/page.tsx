import { GitHubEvidence } from "@/components/github-evidence";

export default async function GitHubPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <GitHubEvidence projectId={id} />;
}
