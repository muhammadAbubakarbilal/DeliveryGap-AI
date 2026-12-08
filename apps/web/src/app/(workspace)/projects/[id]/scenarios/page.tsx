import { ScenarioAnalysis } from "@/features/delivery/scenario-analysis";

export default async function Scenarios({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ScenarioAnalysis projectId={id} />;
}
