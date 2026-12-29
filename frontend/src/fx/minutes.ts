/** Read and change the "(10 min)" labels in a lesson's section headings. */
export interface Section { heading: string; minutes: number | null; line: number }

const MIN = /[(（]\s*(\d+(?:\.\d+)?)\s*(?:[-–]\s*(\d+(?:\.\d+)?)\s*)?(?:min(?:ute)?s?|分钟|分|मिनट|دقيقة|دقائق)\s*[)）]/i
const EXTRA = /optional|not counted|after (the )?lesson|^watch|video|further reading|references/i

/** Every "## " heading outside code blocks, in order. `minutes` is null when it does not count. */
export function sectionsOf(md: string): Section[] {
  let code = false
  const out: Section[] = []
  md.split('\n').forEach((text, line) => {
    if (/^\s*```/.test(text)) code = !code
    const h = !code && text.match(/^##\s+(?!#)(.+?)\s*$/)
    if (!h) return
    const m = h[1].match(MIN)
    const minutes = m && !EXTRA.test(h[1]) ? (m[2] ? (Number(m[1]) + Number(m[2])) / 2 : Number(m[1])) : null
    out.push({ heading: h[1].replace(MIN, '').trim(), minutes, line })
  })
  return out
}

export function withMinutes(md: string, changes: { line: number; minutes: number }[]): string {
  const lines = md.split('\n')
  for (const c of changes) lines[c.line] = lines[c.line].replace(MIN, `(${c.minutes} min)`)
  return lines.join('\n')
}
