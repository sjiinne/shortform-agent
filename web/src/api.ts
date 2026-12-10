export class AuthError extends Error {}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin" };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "content-type": "application/json" };
  }
  const r = await fetch(path, init);
  if (r.status === 401) throw new AuthError("로그인이 필요해요.");
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(data?.detail ?? `요청 실패 (${r.status})`);
  return data as T;
}

export const api = {
  get: <T,>(p: string) => call<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => call<T>("POST", p, b),
  patch: <T,>(p: string, b?: unknown) => call<T>("PATCH", p, b),
  del: <T,>(p: string) => call<T>("DELETE", p),
};

export function fileUrl(jobId: string, rel: string, version?: string | null): string {
  const path = `/api/jobs/${jobId}/file/${rel}`;
  return version ? `${path}?v=${encodeURIComponent(version)}` : path;
}
