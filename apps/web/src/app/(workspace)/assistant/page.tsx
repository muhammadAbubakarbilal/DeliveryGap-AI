import { ProjectDestination } from "@/components/project-destination";
import { requireSession } from "@/lib/server-api";

export default async function Assistant() {
  await requireSession();
  return <ProjectDestination kind="assistant" />;
}
