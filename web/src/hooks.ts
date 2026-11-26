import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, AuthError } from "./api";

/** 서버가 무언가 바뀌었다고 알릴 때마다 1씩 오르는 숫자. 화면은 이 값이 바뀌면 필요한 것을 다시 불러온다. */
export const LiveContext = createContext(0);
export const useTick = () => useContext(LiveContext);

export function useLiveTick(enabled: boolean): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let es: EventSource | null = null;
    let retry: number | undefined;
    const open = () => {
      es = new EventSource("/api/stream");
      es.onmessage = () => setTick((t) => t + 1);
      es.onerror = () => {
        es?.close();
        retry = window.setTimeout(open, 2000);
      };
    };
    open();
    return () => {
      es?.close();
      window.clearTimeout(retry);
    };
  }, [enabled]);
  return tick;
}

export const AuthContext = createContext<() => void>(() => {});

/** path를 불러오고, 실시간 신호(tick)가 올 때마다 다시 불러온다. */
export function useData<T>(path: string | null): { data: T | null; error: string | null; reload: () => void } {
  const tick = useTick();
  const onAuth = useContext(AuthContext);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const current = useRef(path);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (current.current !== path) {
      current.current = path;
      setData(null);
    }
    if (!path) return;
    let alive = true;
    api.get<T>(path).then(
      (d) => {
        if (alive && current.current === path) {
          setData(d);
          setError(null);
        }
      },
      (e) => {
        if (e instanceof AuthError) onAuth();
        else if (alive) setError(String(e.message ?? e));
      },
    );
    return () => {
      alive = false;
    };
  }, [path, tick, nonce, onAuth]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { data, error, reload };
}

export function useHashRoute(): [string[], (to: string) => void] {
  const parse = () => window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((to: string) => {
    window.location.hash = to;
  }, []);
  return [route, go];
}
