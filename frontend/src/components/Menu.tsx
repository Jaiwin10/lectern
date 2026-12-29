import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'

/** A button that opens a short list of links. Closes on Escape, outside click or choice. */
export function Menu({ label, children, active, up, wide }: { label: React.ReactNode; children: React.ReactNode; active?: boolean; up?: boolean; wide?: boolean }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const out = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setOpen(false)
      btn.current?.focus()
    }
    addEventListener('pointerdown', out)
    addEventListener('keydown', key)
    return () => {
      removeEventListener('pointerdown', out)
      removeEventListener('keydown', key)
    }
  }, [open])
  return (
    <div className="menu" ref={box} onBlur={(e) => e.relatedTarget && !box.current?.contains(e.relatedTarget as Node) && setOpen(false)}>
      <button ref={btn} type="button" aria-current={active ? 'page' : undefined} aria-expanded={open} onClick={() => setOpen(!open)}>
        {label} {typeof label === 'string' && <Icon name="down" size={14} />}
      </button>
      {open && (
        <div className={`menu-list ${up ? 'up' : ''} ${wide ? 'wide' : ''}`} onClick={(e) => (e.target as Element).closest('a,button') && setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  )
}
