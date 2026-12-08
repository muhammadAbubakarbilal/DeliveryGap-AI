export const findingLabels: Record<string, string> = {
  IN_SCOPE: "Already in agreed scope",
  POTENTIAL_SCOPE_ADDITION: "Possible addition to scope",
  CONFLICT: "Conflicts with agreed scope",
  AMBIGUOUS: "Request needs clarification",
  INSUFFICIENT_EVIDENCE: "Not enough evidence to assess",
};

export const findingExplanations: Record<string, string> = {
  IN_SCOPE: "The cited agreement appears to cover this request. Verify the quoted obligation before confirming.",
  POTENTIAL_SCOPE_ADDITION: "This may extend the agreement. Check other provisions and discuss approval before treating it as additional scope.",
  CONFLICT: "The request appears incompatible with an explicit part of the agreement. Review both statements with the project lead.",
  AMBIGUOUS: "The wording supports more than one interpretation. Ask the requester to clarify the intended behavior.",
  INSUFFICIENT_EVIDENCE: "The available evidence cannot settle this question. Locate more source material; this is not proof that scope or implementation is missing.",
};

export function processingLabel(status: string) {
  return ({ queued: "Waiting to start", running: "In progress", processing: "Reading document", succeeded: "Completed", ready: "Ready to use", failed: "Needs attention", cancelled: "Cancelled", preview: "Preview ready", needs_manual_input: "Text version needed", partial: "Partly completed — review remaining items" } as Record<string, string>)[status] ?? status.replaceAll("_", " ");
}
