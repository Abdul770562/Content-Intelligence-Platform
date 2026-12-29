import type {
  Draft,
  Evidence,
  Niche,
  Ownership,
  Platform,
  Run,
  RunOptions,
  RunSummary,
  Sentence,
  SentenceEdit,
  Setup,
  Source,
  SourceDetail,
  Step,
  Trait,
  Voice,
} from "./types";

/** `status` is 0 if the server couldn't be reached. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const file = body instanceof Blob;
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: body && !file ? { "Content-Type": "application/json" } : {},
      body: file ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Contigence's server can't be reached. Check that it's still running.");
  }
  if (!response.ok) throw new ApiError(response.status, await problem(response));
  return (await response.json()) as T;
}

async function problem(response: Response): Promise<string> {
  try {
    const { detail } = await response.json();
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join(" ");
  } catch {
    // Not from the API: a proxy without a server behind it, or an unexpected fault.
  }
  return `The server answered with an error (${response.status}).`;
}

const query = (values: Record<string, string>) => new URLSearchParams(values).toString();

export const api = {
  health: () => request<{ ok: boolean; model: string }>("GET", "/health"),
  setup: () => request<Setup>("GET", "/setup"),
  runs: () => request<RunSummary[]>("GET", "/runs"),
  sources: () => request<Source[]>("GET", "/sources"),
  source: (id: string) => request<SourceDetail>("GET", `/sources/${id}`),
  addText: (title: string, text: string, ownership: Ownership) =>
    request<Source>("POST", "/sources/text", { title, text, ownership }),
  addFile: (file: File, ownership: Ownership) =>
    request<Source>("POST", `/sources/file?${query({ name: file.name, ownership })}`, file),
  startRun: (options: RunOptions) => request<{ id: number }>("POST", "/runs", options),
  platforms: () => request<Platform[]>("GET", "/platforms"),
  voice: () => request<Voice>("GET", "/voice"),
  addSample: (title: string, text: string) =>
    request<Voice>("POST", "/voice/samples", { title, text }),
  removeSample: (id: number) => request<Voice>("DELETE", `/voice/samples/${id}`),
  learnVoice: () => request<Voice>("POST", "/voice/profile"),
  saveVoice: (traits: Trait[]) => request<Voice>("PUT", "/voice/profile", { traits }),
  niche: () => request<Niche>("GET", "/niche"),
  learnNiche: () => request<Niche>("POST", "/niche/profile"),
  saveNiche: (label: string, terms: string[]) =>
    request<Niche>("PUT", "/niche/profile", { label, terms }),
  run: (id: number) => request<Run>("GET", `/runs/${id}`),
  steps: (id: number, after: number) => request<Step[]>("GET", `/runs/${id}/steps?after=${after}`),
  cancel: (id: number) => request<Run>("POST", `/runs/${id}/cancel`),
  draft: (id: number) => request<Draft>("GET", `/runs/${id}/draft`),
  saveDraft: (id: number, sentences: SentenceEdit[]) =>
    request<Draft>("PUT", `/runs/${id}/draft`, { sentences }),
  decide: (sentence: Sentence, decision: "confirmed" | "rejected") =>
    request<Sentence>("POST", `/sentences/${sentence.id}/decision`, {
      decision,
      text: sentence.text,
    }),
  evidence: (id: number) =>
    request<{ evidence: Evidence[] }>("GET", `/sentences/${id}/evidence`),
};

export const message = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong.";
