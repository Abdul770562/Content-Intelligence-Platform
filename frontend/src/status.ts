import type { Sentence } from "./types";

/** How a sentence is presented. A flag asks for a review; it never says the sentence is false. */
export interface View {
  key: string; // also the CSS class
  mark: string;
  label: string;
  review: boolean;
  meaning: string;
}

const views = {
  checking: {
    mark: "…",
    label: "Checking",
    review: false,
    meaning: "This wording is waiting for its check.",
  },
  unchecked: {
    mark: "–",
    label: "Couldn't be checked",
    review: true,
    meaning:
      "The local model gave no usable answer, so nothing is known about this sentence. Check it again, or compare it with your sources yourself.",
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
  unsupported: {
    mark: "?",
    label: "No support found",
    review: true,
    meaning:
      "The checker found no passage that fully says this. It may still be true: the wording may go a little further than the source, or the source may be missing.",
  },
  contradicted: {
    mark: "≠",
    label: "A source may say otherwise",
    review: true,
    meaning:
      "At least one passage seems to say something different. Compare the two before you decide which is right.",
  },
  conflicting: {
    mark: "⇄",
    label: "Sources seem to disagree",
    review: true,
    meaning:
      "One passage backs this up and another seems to say something different. You can pick one, or mention both.",
  },
  needs_confirmation: {
    mark: "@",
    label: "Needs your confirmation",
    review: true,
    meaning:
      "This is about you, and none of the sources marked as yours fully says it. Only you can tell whether it's true.",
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
  let key: keyof typeof views;
  if (!check) key = "checking";
  else if (!check.checked) key = "unchecked";
  else if (decision?.decision === "confirmed" && !unresolved) key = "confirmed";
  else key = check.status;
  return { key, ...views[key] };
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
