import type { EmojiPreference } from "./types";

/** Choices kept in this browser: the theme and the starting values of a new draft. They change
 * nothing on the server and nothing about how sentences are checked. */
export interface Prefs {
  theme: "system" | "light" | "dark";
  platform: string;
  format: string;
  emoji: EmojiPreference;
  hashtags: boolean;
  useVoice: boolean; // start new drafts with "Write in my voice" ticked, if there is a voice
  useNiche: boolean;
}

const KEY = "contigence.prefs";
export const DEFAULTS: Prefs = {
  theme: "system",
  platform: "linkedin",
  format: "post",
  emoji: "match_voice",
  hashtags: false,
  useVoice: false,
  useNiche: false,
};

export function readPrefs(): Prefs {
  try {
    return { ...DEFAULTS, ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Prefs>) };
  } catch {
    return DEFAULTS;
  }
}

export function savePrefs(change: Partial<Prefs>): Prefs {
  const next = { ...readPrefs(), ...change };
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // Only a convenience: without storage the defaults stay as they are.
  }
  applyTheme(next.theme);
  return next;
}

export function applyTheme(theme: Prefs["theme"]) {
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
}
