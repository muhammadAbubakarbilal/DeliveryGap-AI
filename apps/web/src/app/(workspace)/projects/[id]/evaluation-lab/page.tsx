import { EvaluationReview } from "@/features/evaluation/evaluation-review";
import { EvaluationLabWorkspace } from "@/features/evaluation/evaluation-lab-workspace";

export default async function EvaluationLab({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <EvaluationLabWorkspace projectId={id} />
      <EvaluationReview projectId={id} />
    </>
  );
}
