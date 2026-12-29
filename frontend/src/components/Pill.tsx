import { useLayoutEffect, useRef } from 'react'

const ACTIVE = '[aria-current],[aria-pressed="true"]'

/** A row of choices with one liquid bubble behind the active one. Its leading edge moves
 *  first and its trailing edge catches up, so it stretches towards where it is going. */
export function Pill({ className = '', children, ...rest }: React.HTMLAttributes<HTMLElement> & { children: React.ReactNode }) {
  const box = useRef<HTMLElement>(null)
  const was = useRef<number | null>(null)
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const place = (move: boolean) => {
      const on = el.querySelector<HTMLElement>(ACTIVE)
      el.classList.toggle('none', !on)
      if (!on) return
      // On a narrow screen the row scrolls; keep the active choice in view.
      if (move && el.scrollWidth > el.clientWidth + 2) el.scrollLeft = on.offsetLeft - (el.clientWidth - on.offsetWidth) / 2
      // offsetLeft is relative to the nearest positioned box, which may be a menu inside us.
      const a = el.getBoundingClientRect(), b = on.getBoundingClientRect()
      const left = b.left - a.left - el.clientLeft + el.scrollLeft
      if (was.current !== null) el.classList.toggle('back', left < was.current)
      el.classList.toggle('ready', move && was.current !== null)
      was.current = left
      el.style.setProperty('--l', `${left}px`)
      el.style.setProperty('--r', `${el.clientWidth - left - b.width}px`)
      el.style.setProperty('--t', `${b.top - a.top - el.clientTop}px`)
      el.style.setProperty('--h', `${b.height}px`)
    }
    place(true)
    const ro = new ResizeObserver(() => place(false))
    ro.observe(el)
    document.fonts.ready.then(() => place(false))
    return () => ro.disconnect()
  })
  return (
    <nav ref={box} className={`pill ${className}`} {...rest}>
      <i className="pill-on" aria-hidden="true" />
      {children}
    </nav>
  )
}
