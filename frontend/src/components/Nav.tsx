import { useLocation } from 'react-router-dom'
import { GoLink } from '../fx/go'
import { setCalm, useCalm } from '../fx/motion'
import { Mark } from './Logo'

export function Nav() {
  const { pathname } = useLocation()
  const on = (p: string) => (pathname.startsWith(p) ? ({ 'aria-current': 'page' } as const) : {})
  return (
    <header className={`nav ${pathname === '/' ? 'over' : ''}`} {...(pathname === '/' ? { 'data-ground': 'red' } : {})}>
      <GoLink to="/" className="brand" aria-label="Lectern home">
        <Mark size={30} />
        <span>Lectern</span>
      </GoLink>
      <nav aria-label="Main">
        <GoLink to="/lessons" {...on('/lessons')}>
          Lessons
        </GoLink>
        <GoLink to="/sample" {...on('/sample')}>
          <span className="wide">Sample results</span>
          <span className="slim">Sample</span>
        </GoLink>
      </nav>
      <GoLink to="/new" className="btn primary nav-new" {...on('/new')}>
        <span className="wide">Write a lesson</span>
        <span className="slim">Write</span>
      </GoLink>
    </header>
  )
}

export function MotionSwitch() {
  const calm = useCalm()
  return (
    <label className="switch">
      <input type="checkbox" checked={!calm} onChange={(e) => setCalm(!e.target.checked)} />
      <span className="track" aria-hidden="true" />
      Motion and pen cursor
    </label>
  )
}
