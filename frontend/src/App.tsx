import { useEffect, useState } from "react";
import { api, message } from "./api";
import { Compose } from "./Compose";
import { RunPage } from "./RunPage";

/** The page is in the address, so a reload or a bookmark returns to the same run. */
function useRunId(): number | null {
  const read = () => Number(/^#\/runs\/(\d+)$/.exec(location.hash)?.[1]) || null;
  const [id, setId] = useState(read);
  useEffect(() => {
    const update = () => {
      setId(read());
      scrollTo(0, 0);
    };
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return id;
}

/** Null while the model is ready or not yet asked. */
function useModelProblem(): string | null {
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    const ask = () =>
      api.health().then(
        (health) => setProblem(health.ok ? null : health.model),
        (error) => setProblem(message(error)),
      );
    ask();
    const timer = setInterval(ask, 5_000);
    return () => clearInterval(timer);
  }, []);
  return problem;
}

export function App() {
  const runId = useRunId();
  const problem = useModelProblem();
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          Groundwork
        </a>
        <p className={problem ? "model down" : "model"} role="status">
          {problem ? "Not ready" : "Runs on this computer"}
        </p>
        {runId !== null && (
          <a className="button" href="#/">
            New post
          </a>
        )}
      </header>
      {problem && (
        <p className="notice warn" role="alert">
          {problem} Your sources and drafts are safe, but nothing can be written or checked until
          then.
        </p>
      )}
      {runId === null ? <Compose ready={!problem} /> : <RunPage key={runId} id={runId} />}
    </>
  );
}
