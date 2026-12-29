/** A sentence's state as a small drawn mark. Each level differs by shape as well as colour, so the
 * marks stay apart without colour: a filled disc (a source says otherwise), a half-filled disc
 * (no support found), a ring (quick check) and a ring with a dot (needs your confirmation). The
 * words always come with them; the marks themselves are hidden from screen readers. */
export type MarkKind =
  | "critical"
  | "warning"
  | "review"
  | "confirm"
  | "supported"
  | "confirmed"
  | "not_checked"
  | "checking";

const SHAPES: Record<MarkKind, React.ReactNode> = {
  critical: <circle cx="6" cy="6" r="5" fill="currentColor" />,
  warning: (
    <>
      <circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M6 1.6a4.4 4.4 0 0 0 0 8.8z" fill="currentColor" />
    </>
  ),
  review: <circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" strokeWidth="1.4" />,
  confirm: (
    <>
      <circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="6" cy="6" r="1.7" fill="currentColor" />
    </>
  ),
  supported: (
    <path
      d="M2.4 6.3l2.4 2.4 4.8-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  ),
  confirmed: (
    <>
      <circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" strokeWidth="1.2" />
      <path
        d="M3.8 6.2l1.6 1.6 2.9-3.1"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  ),
  not_checked: (
    <circle
      cx="6"
      cy="6"
      r="4.4"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.2"
      strokeDasharray="1.6 1.8"
    />
  ),
  checking: (
    <>
      <circle cx="2.5" cy="6" r="1" fill="currentColor" />
      <circle cx="6" cy="6" r="1" fill="currentColor" />
      <circle cx="9.5" cy="6" r="1" fill="currentColor" />
    </>
  ),
};

export function Mark({ kind }: { kind: MarkKind }) {
  return (
    <svg className={`mark m-${kind}`} viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">
      {SHAPES[kind]}
    </svg>
  );
}

/** The mark for a view key from `viewOf` (is-critical, supported, checking, ...). */
export const markOf = (key: string): MarkKind => key.replace(/^is-/, "") as MarkKind;
