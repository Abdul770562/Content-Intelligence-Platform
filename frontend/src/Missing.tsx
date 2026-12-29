import { useTitle } from "./route";

export function Missing() {
  useTitle("Page not found");
  return (
    <main className="page">
      <header className="page-head">
        <div>
          <h1>There's no page here</h1>
          <p className="lede">The address may be mistyped, or from another version of Contigence.</p>
        </div>
      </header>
      <a className="button" href="#/">
        Go to the overview
      </a>
    </main>
  );
}
