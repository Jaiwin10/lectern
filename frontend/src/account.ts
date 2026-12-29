/** Who is signed in (backend/app/accounts.py). Accounts are optional: `enabled` is false until Google sign-in is set up. */
export interface Account { email: string; name: string; picture: string }
export interface Me { enabled: boolean; user: Account | null }

export async function whoAmI(): Promise<Me> {
  const res = await fetch('/api/auth/me')
  if (!res.ok) throw new Error(String(res.status))
  return res.json()
}
/** Drafts and choices kept in this browser belong to the person leaving, not to whoever sits down next. */
function forget() {
  try { localStorage.clear() } catch { /* nothing was kept */ }
}
export const signInUrl = () => `/api/auth/google?next=${encodeURIComponent(location.pathname)}`
export async function signOut() {
  const res = await fetch('/api/auth/signout', { method: 'POST' }).catch(() => null)
  if (!res?.ok) return window.alert('You are still signed in. Check your connection and try again.')
  forget()
  location.assign('/')
}
export async function deleteAccount(email: string): Promise<string | null> {
  const res = await fetch('/api/auth/account', { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email }) }).catch(() => null)
  if (res?.ok) { forget(); location.assign('/'); return null }
  const body = await res?.json().catch(() => null)
  return typeof body?.detail === 'string' ? body.detail : 'Your account wasn’t deleted. Try again.'
}
