import { ProjectIntegrations } from "@/features/integrations/project-integrations";

export default async function IntegrationsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProjectIntegrations projectId={id} />;
}
