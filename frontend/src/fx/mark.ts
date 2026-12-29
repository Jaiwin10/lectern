/** Highlight the passages that recommendations talk about, without touching the DOM.
 *  Uses the CSS Custom Highlight API; browsers without it simply show no marks. */
const plain = (s: string) =>
  s.replace(/\[[SBV]\d+\]/g, '').replace(/^\s*(?:[-*>#]|\d+\.)\s+/gm, '').replace(/[*_`|]/g, '').replace(/\s+/g, ' ').trim()

export function findPassage(root: Element, excerpt: string): Range | null {
  const want = plain(excerpt)
  if (want.length < 4) return null
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, (n) =>
    n.parentElement?.closest('sup.cite') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  )
  let text = ''
  const at: [Node, number][] = []
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const s = n.textContent ?? ''
    for (let i = 0; i < s.length; i++) {
      const ch = /\s/.test(s[i]) ? ' ' : s[i]
      if (ch === ' ' && text.endsWith(' ')) continue
      text += ch
      at.push([n, i])
    }
  }
  const i = text.indexOf(want)
  if (i < 0) return null
  const r = document.createRange()
  r.setStart(...at[i])
  const [node, off] = at[i + want.length - 1]
  r.setEnd(node, off + 1)
  return r
}

type Registry = Map<string, unknown>
export function paintMarks(name: 'passage' | 'passage-on', ranges: Range[]) {
  const reg = (CSS as unknown as { highlights?: Registry }).highlights
  const H = (window as unknown as { Highlight?: new (...r: Range[]) => unknown }).Highlight
  if (!reg || !H) return
  if (ranges.length) reg.set(name, new H(...ranges))
  else reg.delete(name)
}
