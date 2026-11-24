import { ProjectIntegrations } from "@/components/project-integrations";

export default async function IntegrationsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProjectIntegrations projectId={id} />;
}
