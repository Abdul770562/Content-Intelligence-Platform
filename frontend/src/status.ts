import type { Level, Sentence } from "./types";

/** How a sentence is presented. A flag asks for a review; it never says the sentence is false.
 *
 * The level, label and meaning of every flag come from the API (`check.warning`, D-039). Only how
 * a level looks is decided here, and the states that aren't flags. */
export interface View {
  key: string; // also the CSS class: is-critical, is-warning, is-review, is-confirm for flags
  mark: string;
  label: string;
  review: boolean;
  meaning: string;
}

/** The look of each level, in the order the API ranks them. */
export const LEVELS: Record<Level, { mark: string; name: string }> = {
  critical: { mark: "🔴", name: "Critical" },
  warning: { mark: "🟠", name: "Warning" },
  review: { mark: "⚪", name: "Review" },
  confirm: { mark: "@", name: "Needs your confirmation" },
};

const views = {
  checking: {
    mark: "…",
    label: "Checking",
    review: false,
    meaning: "This wording is waiting for its check.",
  },
  supported: {
    mark: "✓",
    label: "Supported",
    review: false,
    meaning: "The checker found this in your sources. It doesn't know whether the sources are right.",
  },
  not_checked: {
    mark: "○",
    label: "Opinion, not checked",
    review: false,
    meaning: "An opinion, question or call to action. There is no fact to look up.",
  },
  confirmed: {
    mark: "✓",
    label: "Confirmed by you",
    review: false,
    meaning: "You vouched for this. No source of yours fully supports it.",
  },
} satisfies Record<string, Omit<View, "key">>;

export function viewOf(sentence: Sentence): View {
  const { check, decision, unresolved } = sentence;
  if (!check) return { key: "checking", ...views.checking };
  if (check.checked && decision?.decision === "confirmed" && !unresolved) {
    return { key: "confirmed", ...views.confirmed };
  }
  const warning = check.warning;
  if (warning) {
    return {
      key: `is-${warning.level}`,
      mark: LEVELS[warning.level].mark,
      label: warning.label,
      review: true,
      meaning: warning.meaning,
    };
  }
  const key = check.status === "not_checked" ? "not_checked" : "supported";
  return { key, ...views[key] };
}

/** The flags still to settle, most urgent first (the API's rank), then in draft order. */
export function openFlags(sentences: Sentence[]): Sentence[] {
  return sentences
    .filter((s) => s.check?.warning && s.unresolved)
    .map((s, i) => ({ s, i, rank: s.check!.warning!.rank }))
    .sort((a, b) => a.rank - b.rank || a.i - b.i)
    .map(({ s }) => s);
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
