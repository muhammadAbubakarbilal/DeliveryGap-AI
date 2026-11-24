import { ProjectRisks } from "@/components/project-risks";

export default async function Risks({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProjectRisks projectId={id} />;
}
