export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const clock = () => Math.floor(Date.now() / 1000);

export function json(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return Response.json(body, { status, headers: { "Cache-Control": "no-store", ...headers } });
}

export async function authorized(request: Request, expected?: string) {
  if (!expected || expected.length < 32) return false;
  const incoming = request.headers.get("Authorization") || "";
  if (incoming.length > 1024) return false;
  const encoder = new TextEncoder();
  const [left, right] = await Promise.all([incoming, expected].map(async value =>
    new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value)))));
  let different = 0;
  for (let i = 0; i < left.length; i++) different |= left[i] ^ right[i];
  return different === 0;
}

// Reads at most `limit` bytes within `timeout` ms; larger or slower bodies are rejected.
export async function limitedBody(request: Request, limit: number, timeout: number): Promise<string> {
  if (Number(request.headers.get("Content-Length")) > limit) throw { status: 413 };
  const reader = request.body?.getReader();
  if (!reader) throw { status: 400 };
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      (async () => {
        const chunks = [];
        let size = 0;
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > limit) throw { status: 413 };
          chunks.push(value);
        }
        const bytes = new Uint8Array(size);
        let offset = 0;
        for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
        return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
      })(),
      new Promise<never>((_, reject) => { timer = setTimeout(() => reject({ status: 408 }), timeout); }),
    ]);
  } finally {
    clearTimeout(timer);
    await reader.cancel().catch(() => {});
  }
}

export function errorStatus(error: unknown) {
  return error && typeof error === 'object' && 'status' in error && typeof error.status === 'number'
    ? error.status : 400;
}
