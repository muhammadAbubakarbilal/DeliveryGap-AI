import { SourceWorkspace } from "@/features/sources/source-workspace";

export default async function Document({ params, searchParams }: {
  params: Promise<{ id: string; documentId: string }>;
  searchParams: Promise<{ version_id?: string; span_id?: string }>;
}) {
  const { id, documentId } = await params;
  const { version_id, span_id } = await searchParams;
  return <SourceWorkspace projectId={id} documentId={documentId} initialVersionId={version_id} citationSpanId={span_id} />;
}
