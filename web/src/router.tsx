// Minimal history router: "/" is the landing page, "/app/<view>?run=<id>" the simulator.
// Two routes do not justify a routing dependency.
import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from "react";

const listeners = new Set<() => void>();
const emit = () => listeners.forEach((f) => f());
if (typeof window !== "undefined") window.addEventListener("popstate", emit);

function subscribe(f: () => void) {
  listeners.add(f);
  return () => { listeners.delete(f); };
}
const snapshot = () => window.location.pathname + window.location.search;

export function useLocation(): { path: string; search: URLSearchParams } {
  const s = useSyncExternalStore(subscribe, snapshot, snapshot);
  const i = s.indexOf("?");
  return { path: i < 0 ? s : s.slice(0, i), search: new URLSearchParams(i < 0 ? "" : s.slice(i)) };
}

export function navigate(to: string, { replace = false, scroll = true }: { replace?: boolean; scroll?: boolean } = {}) {
  if (to === snapshot()) return;
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  emit();
  if (scroll && !to.includes("#")) window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
}

/** Same-origin link that navigates without a reload; modifier-clicks still open new tabs. */
export function Link({ to, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) {
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    navigate(to);
  };
  return <a href={to} onClick={handle} {...rest} />;
}
