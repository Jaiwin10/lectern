import { useEffect, useRef, useState } from 'react'
import { errorText } from '../api'
import { isCalm } from '../fx/motion'
import { pdf, type PdfInfo, type PdfOptions } from '../pdf'
import type { Lesson } from '../types'
import { readStorage, writeStorage } from '../util'
import { Icon } from './Icon'
import { Pill } from './Pill'

const PAPER_KEY = 'lectern:paper'
/** Letter is standard in only a few places; everyone else prints on A4. */
const usual = (): PdfOptions['paper'] => {
  const kept = readStorage(PAPER_KEY)
  if (kept === 'a4' || kept === 'letter') return kept
  return /-(US|CA|MX|PH)$/i.test(navigator.language) ? 'letter' : 'a4'
}

/** The finished PDF, page by page, as it will print. */
export function PdfStudio({ lesson, dirty }: { lesson: Lesson; dirty: boolean }) {
  const [o, setO] = useState<PdfOptions>(() => ({ edition: 'teacher', paper: usual(), ink: 'full' }))
  const [shown, setShown] = useState<{ o: PdfOptions; info: PdfInfo } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [again, setAgain] = useState(0)
  const [at, setAt] = useState(0)
  const reel = useRef<HTMLOListElement>(null)

  useEffect(() => {
    const stop = new AbortController()
    setError(null)
    pdf.info(lesson.id, o, stop.signal).then(
      (info) => { setShown({ o, info }); setAt((n) => Math.min(n, info.pages - 1)) },
      (e) => { if (!stop.signal.aborted) setError(errorText(e)) },
    )
    return () => stop.abort()
  }, [lesson.id, lesson.content, lesson.qc_facts, lesson.qc_teaching, o, again])

  const set = (part: Partial<PdfOptions>) => {
    if (part.paper) writeStorage(PAPER_KEY, part.paper)
    setO({ ...o, ...part })
  }
  const go = (n: number) => {
    const el = reel.current
    const page = el?.children[n] as HTMLElement | undefined
    if (!el || !page) return
    el.scrollTo({ left: page.offsetLeft - (el.clientWidth - page.offsetWidth) / 2, behavior: isCalm() ? 'auto' : 'smooth' })
  }
  const watch = () => {
    const el = reel.current
    if (!el) return
    const middle = el.scrollLeft + el.clientWidth / 2
    let best = 0, near = Infinity
    ;[...el.children].forEach((c, i) => {
      const p = c as HTMLElement
      const d = Math.abs(p.offsetLeft + p.offsetWidth / 2 - middle)
      if (d < near) { near = d; best = i }
    })
    setAt(best)
  }
  // Drag the pages sideways with a mouse; touch scrolls by itself.
  const drag = useRef<{ x: number; left: number } | null>(null)

  const waiting = !error && (!shown || shown.o !== o)
  const pages = shown?.info.pages ?? 0
  return (
    <div className="studio">
      <div className={`reel-box ${waiting ? 'waiting-pdf' : ''}`} data-ground="red">
        {error ? (
          <div className="reel-error"><p role="alert">{error}</p><button className="btn" onClick={() => setAgain(again + 1)}>Try again</button></div>
        ) : !shown ? (
          <p className="reel-error" role="status">Setting your pages…</p>
        ) : (
          <ol
            className="reel" ref={reel} tabIndex={0} aria-label="PDF pages" data-cursor="Drag"
            onScroll={watch}
            onKeyDown={(e) => {
              const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
              if (by) { e.preventDefault(); go(Math.max(0, Math.min(pages - 1, at + by))) }
            }}
            onPointerDown={(e) => { if (e.pointerType === 'mouse') { drag.current = { x: e.clientX, left: e.currentTarget.scrollLeft }; e.currentTarget.setPointerCapture(e.pointerId); e.currentTarget.classList.add('held') } }}
            onPointerMove={(e) => { if (drag.current) e.currentTarget.scrollLeft = drag.current.left - (e.clientX - drag.current.x) }}
            onPointerUp={(e) => { if (!drag.current) return; drag.current = null; e.currentTarget.classList.remove('held'); go(at) }}
          >
            {Array.from({ length: pages }, (_, i) => (
              <li key={i} className={i === at ? 'on' : ''} style={{ aspectRatio: String(shown.info.ratio) }}>
                <img src={pdf.page(lesson.id, shown.o, i + 1, shown.info.key)} alt={`Page ${i + 1} of ${pages}`} loading={i < 3 ? 'eager' : 'lazy'} draggable={false} />
              </li>
            ))}
          </ol>
        )}
        {shown && !error && (
          <Pill aria-label="Pages" className="on-glass pager">
            {Array.from({ length: pages }, (_, i) => <button key={i} type="button" aria-pressed={i === at} aria-label={`Page ${i + 1}`} onClick={() => go(i)}>{i + 1}</button>)}
          </Pill>
        )}
      </div>

      <div className="studio-side">
        <h2 className="big">{o.edition === 'teacher' ? 'Everything you need to teach it' : 'Everything but the answers'}</h2>
        <p>
          {o.edition === 'teacher'
            ? 'The full lesson with instructor notes, the answer key, what has been checked, and every source.'
            : 'The lesson with space to write. Instructor notes and the answer key are left out.'}
        </p>
        <Choice label="Edition"><button type="button" aria-pressed={o.edition === 'teacher'} onClick={() => set({ edition: 'teacher' })}>Teacher</button><button type="button" aria-pressed={o.edition === 'student'} onClick={() => set({ edition: 'student' })}>Student handout</button></Choice>
        <Choice label="Paper"><button type="button" aria-pressed={o.paper === 'a4'} onClick={() => set({ paper: 'a4' })}>A4</button><button type="button" aria-pressed={o.paper === 'letter'} onClick={() => set({ paper: 'letter' })}>US Letter</button></Choice>
        <Choice label="Cover"><button type="button" aria-pressed={o.ink === 'full'} onClick={() => set({ ink: 'full' })}>Full colour</button><button type="button" aria-pressed={o.ink === 'light'} onClick={() => set({ ink: 'light' })}>Save ink</button></Choice>
        {dirty && <p className="recs-note">You have unsaved edits. The PDF uses the last saved version.</p>}
        {shown?.info.warnings.map((w) => <p className="doubt-note" key={w}><Icon name="alert" /> {w}</p>)}
        <div className="actions">
          <a className="btn primary large" href={pdf.url(lesson.id, o)} download>Download the PDF</a>
          <a className="btn large" href={pdf.url(lesson.id, o, true)} target="_blank" rel="noreferrer">Open to print</a>
        </div>
        {shown && <p className="muted small">{pages} pages, {Math.max(1, Math.round(shown.info.bytes / 1024))} KB</p>}
      </div>
    </div>
  )
}

function Choice({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="choice"><span>{label}</span><Pill aria-label={label}>{children}</Pill></div>
}
