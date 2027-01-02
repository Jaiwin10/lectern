import { useLocation } from 'react-router-dom'
import type { Account } from '../account'
import { GoLink } from '../fx/go'
import { setCalm, useCalm } from '../fx/motion'
import type { ServerStatus } from '../types'
import { AccountMenu } from './AccountMenu'
import { Mark } from './Logo'
import { Pill } from './Pill'

export function Nav({ user }: { user?: Account | null }) {
  const { pathname } = useLocation()
  const on = (yes: boolean) => (yes ? ({ 'aria-current': 'page' } as const) : {})
  return (
    <header className={`nav ${pathname === '/' || pathname === '/new' ? 'over' : ''}`}>
      <GoLink to="/" className="brand" aria-label="Lectern home">
        <Mark size={26} />
        <span>Lectern</span>
      </GoLink>
      <Pill aria-label="Main" className={pathname === '/' || pathname === '/new' ? 'on-glass' : ''}>
        <GoLink to="/new" {...on(pathname === '/' || pathname === '/new')}>Write</GoLink>
        <GoLink to="/lessons" {...on(pathname.startsWith('/lessons'))}>Lessons</GoLink>
        <GoLink to="/classes" {...on(pathname.startsWith('/classes'))}>Classes</GoLink>
        <GoLink to="/courses" {...on(pathname.startsWith('/courses'))}>Courses</GoLink>
        <GoLink to="/sample" {...on(pathname === '/sample')}>Sample<span className="wide"> results</span></GoLink>
      </Pill>
      {user && <AccountMenu user={user} />}
    </header>
  )
}

export function Footer({ status }: { status: ServerStatus | null }) {
  const calm = useCalm()
  return (
    <footer className="foot">
      <p>
        {status && (
          <>
            Writer: {status.llm.model}
            {status.llm.qc_model !== status.llm.model && <>. Reviewers: {status.llm.qc_model}</>}. Web: {status.research.web.split(' (')[0]}.
          </>
        )}{' '}<a href="/privacy">Privacy</a>
      </p>
      <label className="switch">
        <input type="checkbox" checked={!calm} onChange={(e) => setCalm(!e.target.checked)} />
        <span aria-hidden="true" />
        Motion and bubble cursor
      </label>
    </footer>
  )
}
