export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

async function failure(response: Response): Promise<ApiError> {
  try {
    const { error } = await response.json();
    return new ApiError(response.status, error.code, error.message, error.details);
  } catch {
    return new ApiError(response.status, "UNKNOWN", "Something went wrong. Try again.");
  }
}

async function send(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      headers: body === undefined ? {} : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "OFFLINE", "You seem to be offline. Check your connection.");
  }
  if (response.ok) return response;
  const problem = await failure(response);
  const signingIn = path.startsWith("/auth/") || path.startsWith("/kitchen/");
  // A full page load, so that nothing of the last user stays in memory.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  if (problem.status === 401 && !signingIn) window.location.assign("/welcome");
  throw problem;
}

async function json<T>(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  const response = await send(method, path, body, signal);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => json<T>("GET", path, undefined, signal),
  post: <T>(path: string, body: unknown = {}) => json<T>("POST", path, body),
  patch: <T>(path: string, body: unknown) => json<T>("PATCH", path, body),
  put: <T>(path: string, body: unknown) => json<T>("PUT", path, body),
  delete: <T>(path: string) => json<T>("DELETE", path),
};

/** Read Server-Sent Events from a request of any method, which EventSource cannot do. */
export async function* events(
  method: "GET" | "POST",
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): AsyncGenerator<{ kind: string; data: unknown }> {
  const response = await send(method, path, body, signal);
  if (!response.body) return;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    waiting += value;
    const blocks = waiting.split("\n\n");
    waiting = blocks.pop() ?? "";
    for (const block of blocks) {
      const kind = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (kind && data) yield { kind, data: JSON.parse(data) };
    }
  }
}

export function message(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}
