import createClient from "openapi-fetch";
import { useCallback, useEffect, useRef, useState } from "react";
import type { components, paths } from "./api/schema";

export type S = components["schemas"];
export const api = createClient<paths>({ baseUrl: "" });

const KEY = "gigbid-token";
export const token = () => localStorage.getItem(KEY);
export const setToken = (t: string | null) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY));

api.use({
  onRequest({ request }) {
    if (token()) request.headers.set("Authorization", `Bearer ${token()}`);
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401 && token()) {
      setToken(null);
      location.assign("/");
    }
  },
});

export async function must<T>(p: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await p;
  if (error !== undefined || data === undefined) {
    const d = (error as { detail?: unknown } | undefined)?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : "The server did not answer. Try again.");
  }
  return data;
}

/** Load now and every `ms`. Keeps the last good data on screen when a refresh fails. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = [], ms = 0) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const f = useRef(fn);
  f.current = fn;
  const reload = useCallback(async () => {
    try {
      setData(await f.current());
      setError(undefined);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    setData(undefined);
    reload();
    if (!ms) return;
    const t = setInterval(reload, ms);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, reload };
}

/** Server-Sent Events over fetch, because EventSource cannot send the Authorization header. */
export async function streamRun(id: string, after: number, on: (event: string, data: any) => void, signal: AbortSignal) {
  const r = await fetch(`/api/runs/${encodeURIComponent(id)}/stream?after=${after}`, { headers: { Authorization: `Bearer ${token()}` }, signal });
  if (!r.ok || !r.body) throw new Error("The live stream is not available");
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buf += value;
    const parts = buf.split("\n\n");
    buf = parts.pop() ?? "";
    for (const p of parts) {
      const ev = /^event: (.*)$/m.exec(p)?.[1];
      const d = /^data: (.*)$/m.exec(p)?.[1];
      if (ev && d) on(ev, JSON.parse(d));
    }
  }
}
