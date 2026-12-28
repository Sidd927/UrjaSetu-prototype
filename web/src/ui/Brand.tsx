import { Link } from "../router";

/** UrjaSetu mark: a bridge ("setu") spanning a distribution bus, with two homes tied in. */
export function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false" className="mark">
      <path d="M3 22 H29" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M6 22 C 9 9, 23 9, 26 22" fill="none" stroke="var(--mark-accent, #6c95ff)" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M16 13 V22" stroke="var(--mark-accent, #6c95ff)" strokeWidth="2" strokeLinecap="round" />
      <circle cx="6" cy="22" r="2.6" fill="currentColor" />
      <circle cx="26" cy="22" r="2.6" fill="currentColor" />
    </svg>
  );
}

export function Brand({ to = "/", sub }: { to?: string; sub?: string }) {
  return (
    <Link to={to} className="brand">
      <Mark />
      <span className="brand-name">UrjaSetu</span>
      {sub && <span className="brand-sub">{sub}</span>}
      <span className="sr-only">, home page</span>
    </Link>
  );
}
