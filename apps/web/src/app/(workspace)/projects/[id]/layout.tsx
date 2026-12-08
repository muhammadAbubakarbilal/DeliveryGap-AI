import { ProjectNavigation } from "@/features/projects/project-navigation";

export default async function ProjectLayout({ children, params }: {
  children: React.ReactNode;
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <><ProjectNavigation projectId={id} />{children}<ProjectNavigation projectId={id} bottom /></>;
}
