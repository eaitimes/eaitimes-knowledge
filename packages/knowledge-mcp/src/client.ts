export interface KnowledgeOptions {
  baseUrl: string;
  apiKey: string;
  fetch?: typeof globalThis.fetch;
  timeoutMs?: number;
}
const MAX_RESPONSE_BYTES = 1024 * 1024;

export function parseBaseUrl(value: string): URL {
  let base: URL;
  try { base = new URL(value); } catch { throw new Error('Invalid KNOWLEDGE_API_URL.'); }
  if (base.username || base.password || base.search || base.hash || /[?#]/.test(value) ||
      !(base.protocol === 'https:' || (base.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(base.hostname)))) {
    throw new Error('KNOWLEDGE_API_URL must use HTTPS (HTTP allowed only for loopback), without credentials, query or fragment.');
  }
  if (base.pathname.replace(/\/+$/, '').endsWith('/api/v1/knowledge')) {
    throw new Error('Use the service base URL without /api/v1/knowledge.');
  }
  base.pathname = base.pathname.replace(/\/+$/, '') + '/';
  return base;
}

export class ApiError extends Error {
  constructor(readonly payload: { error: string; status?: number; retryAfter?: string }) {
    super(payload.error);
  }
}

export function createKnowledgeClient(options: KnowledgeOptions) {
  const base = parseBaseUrl(options.baseUrl);
  if (options.apiKey && !/^[\x21-\x7e]{1,256}$/.test(options.apiKey)) {
    throw new Error('Invalid knowledge credential.');
  }
  const timeoutMs = options.timeoutMs ?? 15000;
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) throw new Error('Invalid timeout.');
  const requestFetch = options.fetch ?? globalThis.fetch;
  async function request(
    path: string,
    params?: Record<string, string | number>,
    method = 'GET',
    body?: object,
  ): Promise<unknown> {
    const url = new URL('api/v1/knowledge' + path, base);
    for (const [key,value] of Object.entries(params ?? {})) url.searchParams.set(key, String(value));
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const headers: Record<string, string> = { Accept: 'application/json' };
      if (options.apiKey) headers.Authorization = `Bearer ${options.apiKey}`;
      if (body) headers['Content-Type'] = 'application/json';
      const response = await requestFetch(url, {
        method, headers, redirect: 'error', signal: controller.signal,
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!response.ok) {
        await response.body?.cancel();
        if (response.status === 401) throw new ApiError({ error: 'Unauthorized. Run auth login or check KNOWLEDGE_API_KEY and KNOWLEDGE_API_URL.', status: 401 });
        if (response.status === 429) {
          const raw = response.headers.get('Retry-After') ?? '';
          const retryAfter = /^(\d{1,10}|[A-Za-z]{3}, \d{2} [A-Za-z]{3} \d{4} \d{2}:\d{2}:\d{2} GMT)$/.test(raw) ? raw : undefined;
          throw new ApiError({ error: 'Rate limit exceeded. Wait before trying again.', status: 429, ...(retryAfter ? { retryAfter } : {}) });
        }
        throw new ApiError({ error: 'Knowledge API request failed.', status: response.status });
      }
      if (response.status === 204) return undefined;
      if (Number(response.headers.get('Content-Length')) > MAX_RESPONSE_BYTES) {
        await response.body?.cancel();
        throw new ApiError({ error: 'Knowledge API response exceeds size limit.' });
      }
      const reader = response.body?.getReader();
      const chunks: Uint8Array[] = [];
      let size = 0;
      if (reader) {
        try {
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            size += value.byteLength;
            if (size > MAX_RESPONSE_BYTES) {
              await reader.cancel();
              throw new ApiError({ error: 'Knowledge API response exceeds size limit.' });
            }
            chunks.push(value);
          }
        } finally { reader.releaseLock(); }
      }
      return JSON.parse(Buffer.concat(chunks).toString('utf8'));
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError({ error: 'Knowledge API unavailable, timed out, or returned an invalid response.' });
    } finally { clearTimeout(timer); }
  }
  return {
    get: (path: string, params?: Record<string, string | number>) => request(path, params),
    post: (path: string, body?: object) => request(path, undefined, 'POST', body),
  };
}
