"use client";

import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import { useSession } from "@/components/layout/shell";
import { ExperimentComparison } from "./experiment-comparison";

export function EvaluationLabWorkspace({ projectId }: { projectId: string }) {
  const session = useSession();
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Project>(`/projects/${projectId}`)
      .then(setProject)
      .catch((reason) => setError(message(reason)));
  }, [projectId]);

  if (!project) {
    return (
      <>
        {error ? <p className="alert" role="alert">{error}</p> : (
          <p role="status">Loading evaluation configuration...</p>
        )}
      </>
    );
  }

  const canRun =
    project.status === "active" &&
    (session.user.is_admin || project.role === "lead");

  return (
    <ExperimentComparison
      projectId={projectId}
      canRun={canRun}
      externalAiConsent={project.external_ai_consent}
    />
  );
}
