// One small store: the demo's status, the current event, and a version number that tells every open view to read again after a step.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError, get, post, type EventData, type EventView, type Meta, type ScenarioKey } from "./api";

export type Busy = "create" | "notify" | "dispatch" | "settle" | "cancel" | "reset" | "estop" | "other" | null;
type Store = {
  meta: Meta | null; event: EventData | null; estop: boolean; version: number; busy: Busy; failed: string | null; offline: string | null;
  /** Runs one step. Resolves to true when the server accepted it. A second click while a step runs does nothing. */
  act: (kind: Busy, path: string, body?: unknown) => Promise<boolean>;
  dismiss: () => void; retry: () => void; reset: (scenario?: ScenarioKey, seed?: number) => Promise<boolean>;
};
const Ctx = createContext<Store | null>(null);

export function VppProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [view, setView] = useState<EventView | null>(null);
  const [version, setVersion] = useState(0);
  const [tries, setTries] = useState(0);
  const [busy, setBusy] = useState<Busy>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const lock = useRef(false);

  const load = useCallback(async () => {
    try {
      const m = await get<Meta>("/meta"); // first, so that the session exists once
      const e = await get<EventView>("/event");
      setMeta(m); setView(e); setOffline(null);
    } catch (e) { setOffline((e as Error).message); }
  }, []);
  useEffect(() => { void load(); }, [load, tries]);

  const act = useCallback(async (kind: Busy, path: string, body: unknown = {}) => {
    if (lock.current) return false;
    lock.current = true; setBusy(kind); setFailed(null);
    try {
      await post(path, body);
      await load();
      setVersion((v) => v + 1);
      return true;
    } catch (e) {
      setFailed(e instanceof ApiError ? e.message : "Something went wrong in this page. Reload it and try again.");
      if (e instanceof ApiError && e.status !== 0) { await load(); setVersion((v) => v + 1); } // the event may have changed in another window
      return false;
    } finally { lock.current = false; setBusy(null); }
  }, [load]);

  const value = useMemo<Store>(() => ({
    meta, event: view?.event ?? null, estop: view?.estop ?? false, version, busy, failed, offline, act,
    dismiss: () => setFailed(null), retry: () => { setTries((v) => v + 1); setVersion((v) => v + 1); },
    reset: (scenario, seed) => act("reset", "/reset", { scenario: scenario ?? meta?.scenario ?? "n40", seed: seed ?? meta?.demo_seed }),
  }), [meta, view, version, busy, failed, offline, act]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useVpp(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useVpp outside VppProvider");
  return s;
}

export type Loaded<T> = { data: T | null; error: string | null; code: string | null };
/** Reads one view, and reads it again after every step. Pass null to skip. Old data stays on screen while new data loads. */
export function useView<T>(path: string | null): Loaded<T> {
  const { version } = useVpp();
  const [s, set] = useState<Loaded<T> & { path: string | null }>({ data: null, error: null, code: null, path: null });
  useEffect(() => {
    if (!path) return;
    let live = true;
    get<T>(path).then((data) => live && set({ data, error: null, code: null, path }))
      .catch((e: ApiError) => live && set((old) => ({ data: old.path === path && e.status === 0 ? old.data : null, error: e.message, code: e.code ?? null, path })));
    return () => { live = false; };
  }, [path, version]);
  return s.path === path ? s : { data: null, error: null, code: null };
}
