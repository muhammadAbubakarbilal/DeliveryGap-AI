import { ProjectAssistant } from "@/components/project-assistant";
export default async function Assistant({params}: {params: Promise<{id:string}>}) {return <ProjectAssistant projectId={(await params).id} />;}
