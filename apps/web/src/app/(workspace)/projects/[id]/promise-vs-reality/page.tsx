import { PromiseVsReality } from "@/features/delivery/promise-vs-reality";

export default async function PromiseVsRealityPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <PromiseVsReality projectId={id} />;
}
