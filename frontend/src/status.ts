import type { Level, Sentence } from "./types";

/** How a sentence is presented. A flag asks for a review; it never says the sentence is false.
 *
 * The level, label and meaning of every flag come from the API (`check.warning`, D-039). Only how
 * a level looks is decided here, and the states that aren't flags. */
export interface View {
  key: string; // also the CSS class and the mark: is-critical, is-warning, is-review, is-confirm
  label: string;
  review: boolean;
  meaning: string;
}

/** The name of each level, in the order the API ranks them. How each looks is in `Mark`. */
export const LEVELS: Record<Level, { name: string }> = {
  critical: { name: "Critical" },
  warning: { name: "Warning" },
  review: { name: "Review" },
  confirm: { name: "Needs your confirmation" },
};

const views = {
  checking: {
    label: "Checking",
    review: false,
    meaning: "This wording is waiting for its check.",
  },
  supported: {
    label: "Supported",
    review: false,
    meaning: "The checker found this in your sources. It doesn't know whether the sources are right.",
  },
  not_checked: {
    label: "Opinion, not checked",
    review: false,
    meaning: "An opinion, question or call to action. There is no fact to look up.",
  },
  hashtags: {
    label: "Hashtags · from your sources",
    review: false,
    meaning: "Key phrases that code took from this run's sources. They state nothing to look up.",
  },
  confirmed: {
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
      label: warning.label,
      review: true,
      meaning: warning.meaning,
    };
  }
  const key = check.status === "not_checked" ? "not_checked" : "supported";
  if (key === "not_checked" && isHashtags(sentence.text)) return { key, ...views.hashtags };
  return { key, ...views[key] };
}

/** A line of nothing but hashtags, as the API's `is_hashtag_line` reads it. */
export const isHashtags = (text: string) => /^(#\w[\w-]*[.,]?\s*)+$/.test(text.trim());

/** The flags still to settle, most urgent first (the API's rank), then in draft order. */
export function openFlags(sentences: Sentence[]): Sentence[] {
  return sentences
    .filter((s) => s.check?.warning && s.unresolved)
    .map((s, i) => ({ s, i, rank: s.check!.warning!.rank }))
    .sort((a, b) => a.rank - b.rank || a.i - b.i)
    .map(({ s }) => s);
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
