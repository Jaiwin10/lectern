/** Buttons fill from the point where the pointer came in. CSS reads --x and --y. */
export function installInk() {
  const mark = (e: PointerEvent) => {
    const b = e.target instanceof Element ? e.target.closest<HTMLElement>('.btn,.key,.bubble') : null
    if (!b || (e.relatedTarget instanceof Node && b.contains(e.relatedTarget))) return
    const r = b.getBoundingClientRect()
    b.style.setProperty('--x', `${e.clientX - r.left}px`)
    b.style.setProperty('--y', `${e.clientY - r.top}px`)
  }
  document.addEventListener('pointerover', mark, { passive: true })
  document.addEventListener('pointerout', mark, { passive: true })
}
