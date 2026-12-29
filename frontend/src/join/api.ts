/** The two calls a student's phone makes (backend/app/phones.py). */
export type Key = 'A' | 'B' | 'C' | 'D'
export type Chosen = Record<string, Key | null>
export interface View {
  title: string
  language: string
  open: boolean
  sent: boolean
  questions: { id: string; text: string; options: { key: Key; text: string }[] }[]
  answers: Chosen | null
  key: Record<string, { right: Key; why: string }> | null
}
export class Refused extends Error {
  constructor(public status: number) { super(String(status)) }
}

const keep: Record<string, string> = {}
export const store = {
  get(k: string) { try { return localStorage.getItem(k) ?? keep[k] ?? null } catch { return keep[k] ?? null } },
  set(k: string, v: string | null) {
    if (v === null) delete keep[k]
    else keep[k] = v
    try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v) } catch { /* private mode: this tab still remembers */ }
  },
}

/** Made up by this phone, so it can answer once. randomUUID needs https, which a classroom network doesn't have. */
function token(): string {
  const had = store.get('lectern:phone')
  if (had && /^[0-9a-f]{32}$/.test(had)) return had
  const made = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')
  store.set('lectern:phone', made)
  return made
}

async function call(code: string, answers?: Chosen): Promise<View> {
  const stop = new AbortController()
  const timer = setTimeout(() => stop.abort(), 12_000)
  try {
    const res = await fetch(`/api/join/${encodeURIComponent(code)}`, {
      method: answers ? 'POST' : 'GET', signal: stop.signal, cache: 'no-store',
      headers: { 'X-Lectern-Phone': token(), ...(answers ? { 'Content-Type': 'application/json' } : {}) },
      body: answers ? JSON.stringify({ answers }) : undefined,
    })
    if (!res.ok) throw new Refused(res.status)
    return await res.json()
  } finally {
    clearTimeout(timer)
  }
}
export const look = (code: string) => call(code)
export const send = (code: string, answers: Chosen) => call(code, answers)
