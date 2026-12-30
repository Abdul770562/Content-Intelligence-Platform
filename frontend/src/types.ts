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
  steps?: number;
  seconds: number;
  agent_summary: string;
  agent_open_issues: string[];
  brief: BriefView;
  /** How close the draft's measurable style is to your samples, 0 to 100 (D-047). */
  voice_match?: { score: number; parts: Record<string, number> } | null;
}

export interface BriefView {
  platform: string;
  format: string;
  label: string;
  goal: Goal;
  audience: string;
  tone: string;
  hashtags: boolean;
  voice: boolean;
  niche?: boolean;
  emoji?: EmojiPreference;
  emoji_level?: string;
  tone_notes?: string[];
}

export type EmojiPreference = "none" | "few" | "expressive" | "match_voice";

export type Goal = "" | "story" | "explain" | "announce" | "discuss";

export interface Shape {
  max_chars: number | null;
  min_parts: number | null;
  max_parts: number | null;
  part_max_chars: number | null;
  part_max_words: number | null;
  part_label: string;
}

export interface Platform {
  key: string;
  name: string;
  formats: { key: string; label: string; words: WordLimits; shape: Shape; max_hashtags: number }[];
}

export interface RunOptions {
  objective: string;
  source_ids: string[];
  word_limits: WordLimits;
  platform: string;
  format: string;
  goal: Goal;
  audience: string;
  tone: string;
  hashtags: boolean;
  use_voice: boolean;
  use_niche: boolean;
  emoji: EmojiPreference;
  min_parts?: number | null;
  max_parts?: number | null;
}

export type Basis = "measured" | "observed" | "tentative" | "author";

export interface Trait {
  aspect: string;
  instruction: string;
  basis: Basis;
  examples: string[];
  samples: number;
}

export interface Voice {
  samples: { id: number; title: string; words: number }[];
  profile: { traits: Trait[]; samples: number; words: number; limited: boolean } | null;
  stale: boolean;
}

export interface NicheItem {
  text: string;
  basis: "observed" | "tentative" | "author";
  examples: string[];
  samples: number;
}

export interface Niche {
  profile: { label: NicheItem | null; terms: NicheItem[]; samples: number } | null;
  stale: boolean;
  complete: boolean;
  to_confirm: string[];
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

/** The warning levels, and the confirmation that is a type of its own (D-039). */
export type Level = "critical" | "warning" | "review" | "confirm";

/** What the API says the author should be shown about a flagged sentence. */
export interface Flag {
  level: Level;
  label: string;
  meaning: string;
  rank: number; // most urgent first
}

/** A passage the checker found for or against a sentence, by its ID (S1-2). */
export interface Quote {
  evidence_id: string;
  quote: string;
}

export interface Sentence {
  id: number;
  text: string;
  kind: string;
  evidence_ids: string[]; // named by the agent; support comes only from check.supporting
  starts_paragraph: boolean;
  check: {
    status: CheckStatus;
    reasons: string[];
    checked: boolean;
    warning: Flag | null;
    supporting: Quote[];
    conflicting: Quote[];
  } | null;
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
  length: WordLimits & {
    words: number;
    status: "within_limits" | "too_short" | "too_long" | "wrong_parts";
    chars: number;
    parts: number;
    long_parts: number[];
    shape: Shape | null;
  };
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
  starts_paragraph?: boolean;
}

/** A run in the list of recent drafts (GET /runs). */
export interface RunSummary {
  id: number;
  objective: string;
  started_at: string;
  status: Run["status"];
  stop_reason: StopReason | null;
  verification: Verification;
  label: string;
  flagged_sentences: number;
  ready: boolean;
}

/** What this installation is configured to use (GET /setup). Read only. */
export interface Setup {
  ready: boolean;
  problem: string | null;
  model: string;
  context_tokens: number;
  verifier_mode: string;
  verifier_model: string;
  speech_model: string;
  injection_classifier: boolean;
  limits: Record<string, number>;
}
