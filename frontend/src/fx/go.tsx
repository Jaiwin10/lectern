import { forwardRef } from 'react'
import { flushSync } from 'react-dom'
import { Link, useNavigate, type LinkProps } from 'react-router-dom'
import { isCalm } from './motion'

type Kind = 'page' | 'tab'
type VTDocument = Document & { startViewTransition?: (cb: () => void) => { finished: Promise<void> } }

/** Where the last press was; the next page opens from there. */
const from = { x: innerWidth / 2, y: innerHeight / 2 }
addEventListener('pointerdown', (e) => { from.x = e.clientX; from.y = e.clientY }, { capture: true, passive: true })

/** Navigate with the next page growing out of a bubble under the pointer. */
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
    root.style.setProperty('--ox', `${from.x}px`)
    root.style.setProperty('--oy', `${from.y}px`)
    root.style.setProperty('--or', `${Math.hypot(Math.max(from.x, innerWidth - from.x), Math.max(from.y, innerHeight - from.y)) + 40}px`)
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
