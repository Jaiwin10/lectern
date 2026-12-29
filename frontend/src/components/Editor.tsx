import { useEffect, useRef } from 'react'
import type { Lesson } from '../types'
import { ago } from '../util'
import { Budget } from './Budget'
import { Markdown, sourceIndex } from './Markdown'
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
}

export function Editor({ lesson, value, dirty, saving, restored, onChange, onSave, onDiscard, onRegenerate, busy, editing, onEditing, paper, aside }: Props) {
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
  return (
    <>
      {lesson.timing && <Budget timing={lesson.timing} />}
      {restored && (
        <div className="notice warn" style={{ marginBottom: 12 }}>
          <p>Restored unsaved edits from your last visit. Save them, or discard to go back to the saved version.</p>
        </div>
      )}
      <div className="editor-bar">
        <div className="seg" role="group" aria-label="View">
          <button aria-pressed={!editing} onClick={() => onEditing(false)}>Read</button>
          <button aria-pressed={editing} onClick={() => onEditing(true)}>Edit</button>
        </div>
        <span className={`save-state ${dirty ? 'dirty' : ''}`}>
          {saving ? 'Saving…' : dirty ? 'Unsaved changes' : `Saved ${ago(lesson.updated_at)}`}
        </span>
        <span className="spacer" />
        <button className="btn" disabled={busy || dirty} onClick={onRegenerate} title="Write a new draft from the same research">
          Regenerate draft
        </button>
        {dirty && (
          <button className="btn" onClick={onDiscard}>
            Discard changes
          </button>
        )}
        {(editing || dirty) && (
          <button className="btn primary" disabled={!dirty || saving} onClick={onSave} title="Ctrl+S or ⌘S">
            Save changes
          </button>
        )}
      </div>
      {editing ? (
      <div className="split">
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          spellCheck
          aria-label="Lesson text in Markdown"
        />
        <div className="live">
          <div className="pane-label">Live preview</div>
          <div className="prose">
            <Markdown text={value} sources={sources} />
          </div>
        </div>
      </div>
      ) : (
        <div className="reading">
          <article className={`prose ${value.startsWith(`# ${lesson.title}\n`) ? 'titled' : ''}`} ref={paper}>
            <Markdown text={value} sources={sources} />
          </article>
          <aside className="recs" aria-label="Recommendations">{aside}</aside>
        </div>
      )}
    </>
  )
}
