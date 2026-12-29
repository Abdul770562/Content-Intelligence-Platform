import { useEffect, useState } from "react";

/** The pages, by address. Hash routing keeps every page a bookmark without a server route. */
export type Route =
  | { page: "overview" }
  | { page: "new" }
  | { page: "run"; id: number }
  | { page: "sources" }
  | { page: "source"; id: string }
  | { page: "voice" }
  | { page: "how" }
  | { page: "settings" }
  | { page: "missing" };

export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "") || "/";
  if (path === "/") return { page: "overview" };
  const run = /^\/runs\/(\d+)$/.exec(path);
  if (run) return { page: "run", id: Number(run[1]) };
  const source = /^\/sources\/(S\d+)$/.exec(path);
  if (source) return { page: "source", id: source[1]! };
  const pages: Record<string, Route> = {
    "/new": { page: "new" },
    "/sources": { page: "sources" },
    "/voice": { page: "voice" },
    "/how": { page: "how" },
    "/settings": { page: "settings" },
  };
  return pages[path] ?? { page: "missing" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(location.hash));
  useEffect(() => {
    const update = () => {
      setRoute(parse(location.hash));
      scrollTo(0, 0);
    };
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return route;
}

/** The browser tab names the page and the product. */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = title ? `${title} · Contigence` : "Contigence";
  }, [title]);
}
