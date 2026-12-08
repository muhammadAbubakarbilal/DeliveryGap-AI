import { AiInspector } from "@/features/analysis/ai-inspector";

export default async function Inspector({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AiInspector projectId={id} />;
}
