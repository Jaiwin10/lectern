import { useEffect, useMemo, useState } from 'react'
import type { Lesson, Misconception } from '../../types'

const ORIGIN = { teacher: 'Added by you', source: 'Found in a source', ai: 'Suggested by AI' }
export interface Draft { id?: string; text: string; excerpt?: string; was?: Misconception }

/** Lines of the lesson that can be linked: real sentences, not headings, code or tables. */
function passages(md: string): string[] {
  let code = false
  return md.split('\n').filter((l) => {
    if (/^\s*```/.test(l)) { code = !code; return false }
    return !code && l.trim().length > 20 && !/^\s*(#|\||[-*_]{3,}\s*$)/.test(l)
  }).map((l) => l.trim())
}

/** Up to three wrong ideas the quiz will look for, each tied to the passage meant to prevent it. */
export function Ideas({ lesson, saved, locked, onSuggest, onSave, onMake }: {
  lesson: Lesson
  saved: Misconception[]
  locked: boolean
  onSuggest: () => void
  onSave: (items: { id?: string; text: string; excerpt?: string }[]) => Promise<boolean>
  onMake: () => void
}) {
  const [items, setItems] = useState<Draft[]>([])
  const [picking, setPicking] = useState<number | null>(null)
  useEffect(() => { setItems(saved.map((m) => ({ id: m.id, text: m.text, was: m }))); setPicking(null) }, [saved])
  const lines = useMemo(() => passages(lesson.content), [lesson.content])
  const filled = items.filter((i) => i.text.trim())
  const dirty = filled.length !== saved.length || filled.some((i, n) => i.text.trim() !== saved[n]?.text || i.excerpt !== undefined)
  const set = (n: number, d: Partial<Draft>) => setItems(items.map((x, i) => (i === n ? { ...x, ...d } : x)))
  const save = () => onSave(filled.map(({ id, text, excerpt }) => ({ id, text: text.trim(), ...(excerpt !== undefined ? { excerpt } : {}) })))

  return (
    <div className="grid stage">
      <div className="stage-side">
        <h2 className="big">Which wrong ideas should the quiz look for?</h2>
        <p>Up to three. Yours come first; Lectern can suggest the rest from the lesson and its sources.</p>
        <div className="actions">
          {items.length < 3 && <button className="btn" disabled={locked} onClick={() => setItems([...items, { text: '' }])}>Add your own</button>}
          {items.length < 3 && <button className={`btn ${items.length ? '' : 'primary'}`} disabled={locked || dirty} onClick={onSuggest}>{items.length ? 'Suggest the rest' : 'Suggest three'}</button>}
        </div>
        {dirty && items.length > 0 && <p className="small muted">Save your ideas before asking for more.</p>}
      </div>
      <div className="stage-main">
        {items.length === 0 && <p className="lead muted">Nothing here yet. Start with a mistake you have seen before.</p>}
        <ol className="ideas">
          {items.map((m, n) => {
            const linked = m.excerpt !== undefined ? m.excerpt !== '' : m.was?.linked
            const passage = m.excerpt ?? m.was?.excerpt
            return (
              <li key={m.id ?? `new-${n}`}>
                <label htmlFor={`idea-${n}`}>Students think</label>
                <textarea id={`idea-${n}`} rows={1} value={m.text} disabled={locked} placeholder="oxygen comes from carbon dioxide" onChange={(e) => set(n, { text: e.target.value })} />
                <div className={`idea-link ${linked ? '' : 'loose'}`}>
                  {linked && passage ? (
                    <p><b>Linked passage{m.was?.heading && m.excerpt === undefined ? `, ${m.was.heading}` : ''}</b><q>{passage}</q></p>
                  ) : (
                    <p><b>No linked passage</b>{m.was?.excerpt ? 'The passage has changed since it was linked.' : 'Pick the part of the lesson that should prevent this.'}</p>
                  )}
                </div>
                <div className="idea-foot">
                  <span className="muted">{m.was ? `${ORIGIN[m.was.origin]}${m.was.source_id ? `, ${m.was.source_id}` : ''}` : 'Not saved yet'}</span>
                  <button className="btn plain" disabled={locked} aria-expanded={picking === n} onClick={() => setPicking(picking === n ? null : n)}>{picking === n ? 'Close list' : linked ? 'Change passage' : 'Pick passage'}</button>
                  <button className="btn plain" disabled={locked} onClick={() => setItems(items.filter((_, i) => i !== n))}>Remove idea</button>
                </div>
                {picking === n && (
                  <ul className="picker">
                    {lines.map((l, i) => <li key={i}><button onClick={() => { set(n, { excerpt: l }); setPicking(null) }}>{l}</button></li>)}
                  </ul>
                )}
              </li>
            )
          })}
        </ol>
        {(items.length > 0 || saved.length > 0) && (
          <div className="stage-go">
            {dirty ? (
              <button className="btn primary large" disabled={locked} onClick={save}>Save ideas</button>
            ) : (
              <button className="btn primary large" disabled={locked} onClick={onMake}>Make the quiz</button>
            )}
            {!dirty && <p className="muted">Five questions, and a second check of the answer key.</p>}
          </div>
        )}
      </div>
    </div>
  )
}
