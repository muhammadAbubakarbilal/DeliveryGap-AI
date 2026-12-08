import { RecoveryCopilot } from "@/features/delivery/recovery-copilot";

export default async function Recovery({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RecoveryCopilot projectId={id} />;
}
