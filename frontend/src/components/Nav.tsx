import { useLocation } from 'react-router-dom'
import { GoLink } from '../fx/go'
import { setCalm, useCalm } from '../fx/motion'
import type { ServerStatus } from '../types'
import { Mark } from './Logo'

export function Nav() {
  const { pathname } = useLocation()
  const on = (yes: boolean) => (yes ? ({ 'aria-current': 'page' } as const) : {})
  return (
    <header className={`nav ${pathname === '/' || pathname === '/new' ? 'over' : ''}`}>
      <GoLink to="/" className="brand" aria-label="Lectern home">
        <Mark size={26} />
        <span>Lectern</span>
      </GoLink>
      <nav aria-label="Main">
        <GoLink to="/new" {...on(pathname === '/' || pathname === '/new')}>Write</GoLink>
        <GoLink to="/lessons" {...on(pathname.startsWith('/lessons'))}>Lessons</GoLink>
        <GoLink to="/sample" {...on(pathname === '/sample')}>Sample<span className="wide">&nbsp;results</span></GoLink>
      </nav>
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
        )}
      </p>
      <label className="switch">
        <input type="checkbox" checked={!calm} onChange={(e) => setCalm(!e.target.checked)} />
        <span aria-hidden="true" />
        Motion and dot cursor
      </label>
    </footer>
  )
}
