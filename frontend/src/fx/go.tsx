import { forwardRef } from 'react'
import { flushSync } from 'react-dom'
import { Link, useNavigate, type LinkProps } from 'react-router-dom'
import { isCalm } from './motion'

type Kind = 'page' | 'tab'
type VTDocument = Document & { startViewTransition?: (cb: () => void) => { finished: Promise<void> } }

/** Navigate with a page turn (a slanted clip-path wipe; the slant is the logo's). */
export function useGo() {
  const navigate = useNavigate()
  return (to: string, kind: Kind = 'page') => {
    const doc = document as VTDocument
    const move = () => {
      flushSync(() => navigate(to))
      if (kind === 'page') window.scrollTo(0, 0)
    }
    if (isCalm() || !doc.startViewTransition) return move()
    const root = document.documentElement
    root.dataset.turn = kind
    doc
      .startViewTransition(move)
      .finished.catch(() => undefined)
      .finally(() => delete root.dataset.turn)
  }
}

export const GoLink = forwardRef<HTMLAnchorElement, LinkProps & { to: string; kind?: Kind }>(function GoLink(
  { to, kind = 'page', onClick, ...rest },
  ref,
) {
  const go = useGo()
  return (
    <Link
      ref={ref}
      to={to}
      onClick={(e) => {
        onClick?.(e)
        if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
        e.preventDefault()
        go(to, kind)
      }}
      {...rest}
    />
  )
})
