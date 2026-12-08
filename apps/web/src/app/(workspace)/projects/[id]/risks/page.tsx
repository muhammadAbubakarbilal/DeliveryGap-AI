import { ProjectRisks } from "@/features/delivery/project-risks";

export default async function Risks({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProjectRisks projectId={id} />;
}
