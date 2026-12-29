import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, api, errorText } from '../api'
import { Mark } from './Logo'
import { useGo } from '../fx/go'
import { TOPICS } from '../sample'
import { longest } from '../util'
import type { ServerStatus } from '../types'

export function NewLesson({ status, onCreated }: { status: ServerStatus | null; onCreated: () => void }) {
  const go = useGo()
  const [params] = useSearchParams()
  const picked = params.has('topic') ? TOPICS[Number(params.get('topic'))] : undefined
  const [title, setTitle] = useState(picked?.title ?? '')
  const [objective, setObjective] = useState(picked?.objective ?? '')
  const [audience, setAudience] = useState('')
  const [fields, setFields] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const local: Record<string, string> = {}
    if (!title.trim()) local.title = 'Enter a lesson title.'
    if (!objective.trim()) local.objective = 'Enter a learning objective.'
    else if (objective.trim().split(/\s+/).length < 4) local.objective = 'Write the objective as a full sentence.'
    setFields(local)
    setError(null)
    if (Object.keys(local).length) return
    setSending(true)
    try {
      const lesson = await api.create(title, objective, audience)
      onCreated()
      go(`/lessons/${lesson.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      setError(errorText(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="page new-lesson">
      <div className="new-form">
        <h1 className="title big">What are you teaching?</h1>
        <form onSubmit={submit} noValidate>
          <div className={`field ${fields.title ? 'invalid' : ''}`}>
            <label htmlFor="title">Topic</label>
            <input id="title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Photosynthesis" maxLength={150} aria-invalid={!!fields.title} aria-describedby={fields.title ? 'title-error' : undefined} />
            {fields.title && <span className="error" id="title-error">{fields.title}</span>}
          </div>
          <div className={`field ${fields.objective ? 'invalid' : ''}`}>
            <label htmlFor="objective">By the end, students can</label>
            <textarea
              id="objective"
              rows={3}
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              placeholder="Explain how plants make glucose from water, carbon dioxide and light."
              aria-invalid={!!fields.objective}
              aria-describedby="objective-help"
            />
            {fields.objective ? (
              <span className="error" id="objective-help">{fields.objective}</span>
            ) : (
              <span className="hint" id="objective-help">Both reviewers check the lesson against this sentence, so make it specific.</span>
            )}
          </div>
          <div className="field">
            <label htmlFor="audience">
              Who it is for <span className="muted">(optional)</span>
            </label>
            <input id="audience" value={audience} onChange={(e) => setAudience(e.target.value)} placeholder="Grade 9, new to the topic" />
          </div>
          {error && (
            <div className="notice bad" role="alert">
              <p>{error}</p>
            </div>
          )}
          <button className="btn primary large" type="submit" disabled={sending || status?.llm.configured === false}>
            {sending ? 'Starting…' : 'Write the lesson'}
          </button>
          <p className="hint">You get a 45-minute lesson in about two minutes. You can leave the page while it works.</p>
          {status?.llm.configured === false && (
            <div className="notice bad" role="alert">
              <p>
                No API key is set for <b>{status.llm.provider}</b>. Add it to the <code>.env</code> file and restart the server.
              </p>
            </div>
          )}
        </form>
      </div>
      {/* The cover fills in as you type. */}
      <div className="new-book" aria-hidden="true">
        <div className="book tilt">
          <div className="book-front cloth" data-ground="red">
            <span className={`t ${title.trim() ? '' : 'blank'}`} style={{ '--w': longest(title || 'topic') } as React.CSSProperties}>{title.trim() || 'Your topic'}</span>
            {audience.trim() && <span className="for">{audience.trim()}</span>}
            <Mark size={34} />
          </div>
          <div className="book-spine cloth" />
          <div className="book-pages" />
        </div>
      </div>
    </div>
  )
}
