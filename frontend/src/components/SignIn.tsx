import { useEffect } from 'react'
import { signInUrl } from '../account'
import { Glass } from './Glass'
import { Mark } from './Logo'

const SAID: Record<string, string> = {
  cancelled: 'Sign-in was cancelled. You can try again.',
  again: 'That sign-in took too long or started in another window. Try again.',
  failed: 'Google couldn’t confirm who you are. Try again in a moment.',
  notallowed: 'This account isn’t on the list for this Lectern. Ask the person who runs it to add your email.',
}

/** The door. It says what Lectern learns from Google before anyone presses the button. */
export function SignIn() {
  const said = SAID[new URLSearchParams(location.search).get('signin') ?? '']
  useEffect(() => { document.title = 'Sign in | Lectern' }, [])
  return (
    <section className="press door" data-ground="red">
      <Glass seed={2.2} />
      <div className="door-balls" aria-hidden="true"><i /><i /><i /></div>
      <div className="door-in">
        <Mark size={54} />
        <h1>Your lessons, your classes, your account</h1>
        <p>Lectern writes lessons from real sources, checks them, and shows you what your class misunderstood. Sign in to keep your work apart from everyone else’s.</p>
        {said && <p className="door-said" role="alert">{said}</p>}
        <a className="google" href={signInUrl()}>
          <svg width="22" height="22" viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" /><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" /><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" /><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" /></svg>
          Sign in with Google
        </a>
        <p className="door-small">Lectern keeps your name, email and picture. It can’t see your Gmail, Drive or anything else. Students never need an account. <a href="/privacy">Privacy policy</a></p>
      </div>
    </section>
  )
}
