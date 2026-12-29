/** Draw an element's text onto a canvas exactly where the browser laid it out. */
export function drawText(ctx: CanvasRenderingContext2D, el: Element, ox: number, oy: number, color: string) {
  const cs = getComputedStyle(el)
  ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`
  ctx.fillStyle = color
  ctx.textBaseline = 'alphabetic'
  const ascent = ctx.measureText('H').fontBoundingBoxAscent
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  const range = document.createRange()
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.textContent ?? ''
    for (const m of text.matchAll(/\S+/g)) {
      range.setStart(node, m.index)
      range.setEnd(node, m.index + m[0].length)
      const r = range.getBoundingClientRect()
      if (r.width) ctx.fillText(m[0], r.left - ox, r.top - oy + ascent)
    }
  }
}
