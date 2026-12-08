import { DeliveryPlanning } from "@/features/delivery/delivery-planning";
export default async function Tasks({params}: {params: Promise<{id: string}>}) { return <DeliveryPlanning projectId={(await params).id} />; }
