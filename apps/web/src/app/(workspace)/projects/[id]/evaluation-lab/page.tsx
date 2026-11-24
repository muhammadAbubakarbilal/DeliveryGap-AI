import { EvaluationReview } from "@/components/evaluation-review";

export default async function EvaluationLab({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <EvaluationReview projectId={id} />;
}
