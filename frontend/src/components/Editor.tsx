import { useEffect, useRef } from 'react'
import { dirOf } from '../join/words'
import { GoLink } from '../fx/go'
import type { Lesson } from '../types'
import { ago, resumesAt } from '../util'
import { Markdown, sourceIndex } from './Markdown'
import { Pill } from './Pill'
import { Writing } from './Writing'

interface Props {
  lesson: Lesson
  value: string
  dirty: boolean
  saving: boolean
  restored: boolean
  onChange: (text: string) => void
  onSave: () => void
  onDiscard: () => void
  onRegenerate: () => void
  busy: boolean
  editing: boolean
  onEditing: (on: boolean) => void
  paper: React.RefObject<HTMLElement>
  aside: React.ReactNode
  ruler: React.ReactNode
  onPaperClick: (e: React.MouseEvent) => void
}

export function Editor({ lesson, value, dirty, saving, restored, onChange, onSave, onDiscard, onRegenerate, busy, editing, onEditing, paper, aside, ruler, onPaperClick }: Props) {
  const saveRef = useRef(onSave)
  saveRef.current = onSave

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        saveRef.current()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const draftStep = lesson.steps.draft.status
  if (!lesson.content && !dirty) {
    if (resumesAt(lesson)) return <p className="muted">Nothing is lost. The lesson goes on from here by itself, so you can close this page.</p>
    if (draftStep === 'failed' || lesson.steps.research.status === 'failed') {
      return (
        <p className="muted">
          No lesson text yet. A step failed. Use <b>Retry this step</b> above.
        </p>
      )
    }
    return <Writing lesson={lesson} />
  }

  const sources = sourceIndex(lesson.research)
  const notes = lesson.timing?.warnings ?? []
  return (
    <>
      {restored && (
        <div className="notice"><p>Your unsaved edits from last time are back. Save them, or discard them to return to the saved version.</p></div>
      )}
      <div className="bench">
        <div className="bench-row">
          <Pill aria-label="View">
            <button aria-pressed={!editing} onClick={() => onEditing(false)}>Read</button>
            <button aria-pressed={editing} onClick={() => onEditing(true)}>Edit</button>
          </Pill>
          <span className={`save-state ${dirty ? 'dirty' : ''}`} role="status">
            {saving ? 'Saving…' : dirty ? 'Unsaved changes' : `Saved ${ago(lesson.updated_at)}`}
          </span>
          {dirty ? (
            <>
              <button className="btn plain" onClick={onDiscard}>Discard changes</button>
              <button className="btn primary" disabled={saving} onClick={onSave} title="Ctrl+S or ⌘S">Save changes</button>
            </>
          ) : (
            <>
              <button className="btn plain" disabled={busy} onClick={onRegenerate} title="Write a new draft from the same research">Write a new draft</button>
              <GoLink kind="tab" to={`/lessons/${lesson.id}/pdf`} className="btn primary">Get the PDF</GoLink>
            </>
          )}
        </div>
        {ruler}
      </div>
      {editing ? (
        <div className="split">
          <textarea dir="auto" value={value} onChange={(e) => onChange(e.target.value)} spellCheck aria-label="Lesson text in Markdown" />
          <div className="live prose" lang={lesson.language || 'en'} dir={dirOf(lesson.language)}><Markdown text={value} sources={sources} /></div>
        </div>
      ) : (
        <div className="reading">
          <div>
            <article className={`prose ${value.startsWith(`# ${lesson.title}\n`) ? 'titled' : ''}`} lang={lesson.language || 'en'} dir={dirOf(lesson.language)} ref={paper} onClick={onPaperClick}>
              <Markdown text={value} sources={sources} />
            </article>
            {notes.length > 0 && (
              <details className="timing-notes">
                <summary>{notes.length === 1 ? '1 note on timing' : `${notes.length} notes on timing`}</summary>
                <ul>{notes.map((w) => <li key={w}>{w}</li>)}</ul>
              </details>
            )}
          </div>
          <aside className="recs" aria-label="Recommendations">{aside}</aside>
        </div>
      )}
    </>
  )
}
