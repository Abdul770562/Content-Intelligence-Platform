import { plural } from "./status";
import type { Step } from "./types";

/** Every action of the agent, in order, with what it got back. */
export function Timeline({ steps }: { steps: Step[] }) {
  return (
    <ol className="timeline" aria-label="Steps">
      {steps.map((step) => (
        <li key={step.number} className={step.status === "ok" ? "" : "odd"}>
          <details>
            <summary>
              <span className="what">{describe(step)}</span>
              <span className="quiet time">
                {(step.model_seconds + step.tool_seconds).toFixed(1)} s
              </span>
            </summary>
            {step.stated_reason && (
              <>
                <h4>What the model wrote before acting</h4>
                <p className="reason">{step.stated_reason}</p>
              </>
            )}
            <h4>Sent</h4>
            <pre>{JSON.stringify(step.arguments, null, 2)}</pre>
            <h4>Received</h4>
            <pre>{JSON.stringify(step.result, null, 2)}</pre>
            <p className="quiet">
              {step.prompt_tokens + step.output_tokens} tokens ·{" "}
              {plural(step.evidence_ids.length, "passage")} shown
            </p>
          </details>
        </li>
      ))}
    </ol>
  );
}

function describe({ tool, status, arguments: sent, result, evidence_ids }: Step): string {
  const args = sent ?? {};
  if (status !== "ok") {
    const what = tool ? tool.replaceAll("_", " ") : "an action";
    const why = typeof result.error === "string" ? result.error : "It wasn't possible.";
    return `Tried ${what}. ${why}`;
  }
  switch (tool) {
    case "list_sources":
      return "Looked at the list of sources";
    case "search_evidence":
      return `Searched for “${args.query}” and found ${plural(evidence_ids.length, "passage")}`;
    case "read_source":
      return `Read ${plural(evidence_ids.length, "passage")} of a source`;
    case "save_draft":
    case "write_draft":
    case "repair_draft": {
      const draft = Array.isArray(result.draft) ? (result.draft as { status: string }[]) : [];
      const verb = { save_draft: "Saved", write_draft: "Wrote", repair_draft: "Repaired" }[tool];
      return `${verb} a draft of ${plural(draft.length, "sentence")}${flags(draft)}`;
    }
    case "revise_sentence": {
      const verb = args.action === "replace" ? "Reworded" : "Removed";
      return `${verb} sentence ${args.number}`;
    }
    case "finish":
      return args.outcome === "insufficient_evidence"
        ? "Stopped, because the sources don't say enough"
        : "Finished";
    default:
      return String(tool);
  }
}

function flags(draft: { status: string }[]): string {
  const n = draft.filter((s) => !["supported", "not_checked"].includes(s.status)).length;
  return n ? `; ${n} flagged by the checker` : "; nothing flagged";
}
