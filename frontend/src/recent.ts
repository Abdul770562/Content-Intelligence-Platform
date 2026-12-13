/** Runs started in this browser. The runs themselves are stored by the backend. */
export interface Recent {
  id: number;
  objective: string;
}

const KEY = "groundwork.recent";

export function recentRuns(): Recent[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "[]") as Recent[];
  } catch {
    return [];
  }
}

function store(runs: Recent[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(runs.slice(0, 8)));
  } catch {
    // Only a convenience: without storage the list stays empty.
  }
}

export const remember = (run: Recent) =>
  store([run, ...recentRuns().filter((r) => r.id !== run.id)]);

export const forget = (id: number) => store(recentRuns().filter((r) => r.id !== id));
