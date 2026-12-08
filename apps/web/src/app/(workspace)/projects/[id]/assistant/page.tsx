import { ProjectAssistant } from "@/features/projects/project-assistant";
export default async function Assistant({params}: {params: Promise<{id:string}>}) {return <ProjectAssistant projectId={(await params).id} />;}
