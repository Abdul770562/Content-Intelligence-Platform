// The parts of the API's answers that the interface uses. The backend's models are the reference.

export type Ownership = "mine" | "someone_else";

export interface Source {
  id: string;
  title: string;
  kind: string;
  ownership: Ownership;
  file_name: string | null;
}

export interface Passage {
  id: string;
  source_id: string;
  position: number;
  text: string;
  kind: "text" | "visible_text" | "ai_description" | "speech";
  page: number | null;
  paragraph: number | null;
  start_seconds: number | null;
  end_seconds: number | null;
}

export interface SourceDetail extends Source {
  evidence: Passage[];
}

export type StopReason =
  | "completed"
  | "completed_with_flags"
  | "incomplete"
  | "insufficient_evidence"
  | "limit_reached"
  | "cancelled"
  | "failed";

export type Verification = "not_run" | "pending" | "complete" | "incomplete";

export interface Run {
  id: number;
  status: "queued" | "running" | "finished";
  objective: string;
  source_ids: string[];
  stop_reason: StopReason | null;
  limit_hit: string | null;
  error: string | null;
  verification: Verification;
  seconds: number;
  agent_summary: string;
  agent_open_issues: string[];
}

export interface Step {
  number: number;
  tool: string | null;
  arguments: Record<string, unknown> | null;
  status: "ok" | "invalid" | "refused" | "limit" | "duplicate" | "error";
  result: Record<string, unknown>;
  evidence_ids: string[];
  stated_reason: string;
  prompt_tokens: number;
  output_tokens: number;
  model_seconds: number;
  tool_seconds: number;
}

export type CheckStatus =
  | "supported"
  | "needs_confirmation"
  | "unsupported"
  | "contradicted"
  | "conflicting"
  | "not_checked";

export interface Sentence {
  id: number;
  text: string;
  kind: string;
  starts_paragraph: boolean;
  check: { status: CheckStatus; reasons: string[]; checked: boolean } | null;
  decision: { decision: "confirmed" | "rejected"; decided_at: string } | null;
  confirmable: boolean;
  unresolved: boolean;
}

export type Problem =
  | "no_draft"
  | "checks_pending"
  | "checks_incomplete"
  | "unresolved_sentences"
  | "length";

export interface WordLimits {
  min_words: number | null;
  max_words: number | null;
}

export interface Draft {
  run_id: number;
  verification: Verification;
  sentences: Sentence[];
  length: WordLimits & { words: number; status: "within_limits" | "too_short" | "too_long" };
  ready: boolean;
  problems: Problem[];
}

export interface Evidence {
  role: "supports" | "contradicts" | "cited";
  quote: string | null;
  passage: Passage;
  source: Source;
}

export interface SentenceEdit {
  id: number | null;
  text: string;
}
