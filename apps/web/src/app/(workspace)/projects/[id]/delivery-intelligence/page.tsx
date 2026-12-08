import { DeliveryIntelligence } from "@/features/delivery/delivery-intelligence";

export default async function DeliveryIntelligencePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DeliveryIntelligence projectId={id} />;
}
