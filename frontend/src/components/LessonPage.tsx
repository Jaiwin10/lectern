import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, errorText } from '../api'
import { GoLink, useGo } from '../fx/go'
import { findPassage, paintMarks } from '../fx/mark'
import { isCalm } from '../fx/motion'
import type { Layer, Lesson, LessonSummary, StepName } from '../types'
import { STEP_ORDER, readStorage, writeStorage } from '../util'
import { Editor } from './Editor'
import { History } from './History'
import { Issues, type Rec } from './Issues'
import { Mark } from './Logo'
import { Menu } from './Menu'
import { Preview } from './Preview'
import { Review } from './Review'
import { Sources } from './Sources'
import { Steps } from './Steps'

const DETAILS = [
  { key: 'sources', label: 'Sources' },
  { key: 'facts', label: 'Fact check' },
  { key: 'teaching', label: 'Teaching review' },
  { key: 'history', label: 'History' },
] as const

const EXPORTS = [
  ['lesson.md', 'Lesson as Markdown'],
  ['references.md', 'References'],
  ['qc1.md', 'Fact check report'],
  ['qc2.md', 'Teaching report'],
] as const

export function LessonPage({ lessons, onChanged }: { lessons: LessonSummary[] | null; onChanged: () => void }) {
  const { id = '', tab = 'lesson' } = useParams()
  const go = useGo()
  const [lesson, setLesson] = useState<Lesson | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [draft, setDraft] = useState<string | null>(null)
  const [restored, setRestored] = useState(false)
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState(false)
  const paper = useRef<HTMLElement>(null)
  const storageKey = `lectern:unsaved:${id}`
  const lastStatus = useRef('')

  const load = useCallback(async () => {
    try {
      const l = await api.lesson(id)
      setLesson(l)
      setLoadError(null)
      const status = STEP_ORDER.map((s) => l.steps[s].status).join()
      if (status !== lastStatus.current) {
        lastStatus.current = status
        onChanged()
      }
      return l
    } catch (e) {
      setLoadError(errorText(e))
      return null
    }
  }, [id, onChanged])

  // Load the lesson; bring back unsaved edits from an earlier visit if there are any.
  useEffect(() => {
    setLesson(null)
    setDraft(null)
    setRestored(false)
    setActionError(null)
    setEditing(false)
    lastStatus.current = ''
    load().then((l) => {
      const stored = readStorage(storageKey)
      if (l && stored !== null && stored !== l.content) {
        setDraft(stored)
        setRestored(true)
        setEditing(true)
      }
    })
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const active =
    !!lesson && (lesson.busy || STEP_ORDER.some((s) => ['running', 'pending'].includes(lesson.steps[s].status)))
  useEffect(() => {
    if (!active) return
    const timer = window.setInterval(load, 1500)
    return () => window.clearInterval(timer)
  }, [active, load])

  const dirty = draft !== null && lesson !== null && draft !== lesson.content
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const recs = useMemo<Rec[]>(
    () => [
      ...(lesson?.qc_facts?.issues ?? []).map((i) => ({ ...i, layer: 'facts' as const })),
      ...(lesson?.qc_teaching?.issues ?? []).map((i) => ({ ...i, layer: 'teaching' as const })),
    ],
    [lesson],
  )
  // Mark every passage an open recommendation talks about.
  useLayoutEffect(() => {
    const el = paper.current
    if (tab !== 'lesson' || editing || !el) return
    const open = recs.filter((r) => r.status === 'open' && r.excerpt)
    paintMarks('passage', open.map((r) => findPassage(el, r.excerpt)).filter((r): r is Range => !!r))
    return () => {
      paintMarks('passage', [])
      paintMarks('passage-on', [])
    }
  }, [recs, tab, editing])
  const focusIssue = (r: Rec | null) => {
    const range = r?.excerpt && r.status === 'open' && paper.current ? findPassage(paper.current, r.excerpt) : null
    paintMarks('passage-on', range ? [range] : [])
  }
  const showIssue = (r: Rec) => {
    const range = paper.current && findPassage(paper.current, r.excerpt)
    if (!range) return
    paintMarks('passage-on', [range])
    const top = range.getBoundingClientRect().top + window.scrollY - window.innerHeight * 0.35
    window.scrollTo({ top, behavior: isCalm() ? 'auto' : 'smooth' })
  }

  const change = (text: string) => {
    setDraft(text)
    writeStorage(storageKey, text)
  }
  const discard = () => {
    setDraft(null)
    setRestored(false)
    writeStorage(storageKey, null)
  }
  const save = async () => {
    if (!lesson || !dirty || draft === null) return
    setSaving(true)
    setActionError(null)
    try {
      const updated = await api.save(lesson.id, draft)
      setLesson(updated)
      setDraft(null)
      setRestored(false)
      writeStorage(storageKey, null)
      onChanged()
    } catch (e) {
      setActionError(`Not saved: ${errorText(e)} Your edits are still here and kept in this browser.`)
    } finally {
      setSaving(false)
    }
  }

  const run = async (step: StepName) => {
    if (!lesson) return
    if (step === 'draft' && lesson.content) {
      const ok = window.confirm('Write a new draft from the same research? The current text stays in History.')
      if (!ok) return
    }
    setActionError(null)
    try {
      setLesson(await api.run(lesson.id, step))
      onChanged()
    } catch (e) {
      setActionError(errorText(e))
    }
  }

  const issueAction = async (layer: Layer, issueId: string, action: 'apply' | 'apply-ai' | 'dismiss' | 'reopen') => {
    if (!lesson) return
    setActionError(null)
    try {
      setLesson(await api.issue(lesson.id, layer, issueId, action))
    } catch (e) {
      setActionError(errorText(e))
    }
  }

  const remove = async () => {
    if (!lesson || !window.confirm(`Delete “${lesson.title}” and all its versions? This cannot be undone.`)) return
    try {
      await api.remove(lesson.id)
      writeStorage(storageKey, null)
      onChanged()
      go('/lessons')
    } catch (e) {
      setActionError(errorText(e))
    }
  }

  if (loadError && !lesson) {
    return (
      <div className="page narrow">
        <div className="notice bad">
          <p>{loadError}</p>
          <button className="btn small" onClick={load}>
            Try again
          </button>
        </div>
      </div>
    )
  }
  const known = lesson ?? lessons?.find((l) => l.id === id)
  const head = (tools: React.ReactNode) => (
    <header className="lesson-head cloth" data-ground="red">
      <div className="wrap">
        <div className="lesson-name">
          <h1 className="title">{known?.title ?? 'Opening the lesson'}</h1>
          <p className="objective">{known?.objective}</p>
        </div>
        <Mark size={56} />
        <div className="lesson-tools">{tools}</div>
      </div>
    </header>
  )
  if (!lesson)
    return (
      <>
        {head(null)}
        <div className="page">
          <div className="skeleton" role="status" aria-label="Loading the lesson" />
        </div>
      </>
    )

  const detail = DETAILS.find((t) => t.key === tab)
  const openIn = (layer: 'qc_facts' | 'qc_teaching') => lesson[layer]?.issues.filter((i) => i.status === 'open').length
  const counts: Record<string, number | undefined> = {
    sources: lesson.research
      ? lesson.research.web.length + lesson.research.books.length + lesson.research.videos.length
      : undefined,
    facts: openIn('qc_facts'),
    teaching: openIn('qc_teaching'),
    history: lesson.version_count || undefined,
  }
  const allDone = STEP_ORDER.every((s) => lesson.steps[s].status === 'done')
  const reviewing = (['qc_facts', 'qc_teaching'] as const).filter((s) =>
    ['running', 'pending'].includes(lesson.steps[s].status),
  )
  const waiting = reviewing.length === 2 ? 'Both reviewers are still reading.' : reviewing.length ? 'One reviewer is still reading.' : null
  const unreviewed = !lesson.qc_facts && !lesson.qc_teaching && !waiting ? 'The reviews have not run yet.' : null
  const stale = !waiting && (['facts', 'teaching'] as const).filter((l) => lesson[l === 'facts' ? 'qc_facts' : 'qc_teaching']?.stale)

  return (
    <>
      {head(
        <>
          <GoLink kind="tab" to={`/lessons/${lesson.id}`} className={`btn ${tab === 'lesson' ? 'on' : ''}`}>
            Lesson
          </GoLink>
          <Menu label={detail ? detail.label : 'Details'} active={!!detail}>
            {DETAILS.map((t) => (
              <GoLink key={t.key} kind="tab" to={`/lessons/${lesson.id}/${t.key}`} aria-current={tab === t.key ? 'page' : undefined}>
                {t.label}
                {counts[t.key] !== undefined && <span className="count">{counts[t.key]}</span>}
              </GoLink>
            ))}
          </Menu>
          <Menu label="Export" active={tab === 'preview'}>
            <GoLink kind="tab" to={`/lessons/${lesson.id}/preview`}>Preview with references</GoLink>
            {lesson.content && (
              <>
                <a href={api.exportUrl(lesson.id, 'lesson.html')} target="_blank" rel="noreferrer">Print or save as PDF</a>
                <a href={api.exportUrl(lesson.id, 'bundle')}>Everything as a zip</a>
                {EXPORTS.map(([k, label]) => (
                  <a key={k} href={api.exportUrl(lesson.id, k)}>{label}</a>
                ))}
              </>
            )}
          </Menu>
          <button className="btn delete" onClick={remove} disabled={lesson.busy}>
            Delete lesson
          </button>
        </>,
      )}
    <div className="page lesson-body">
      {!allDone && <Steps lesson={lesson} onRun={run} busy={lesson.busy} />}

      {loadError && (
        <div className="notice warn">
          <p>Lost contact with the server: {loadError} Retrying…</p>
        </div>
      )}
      {actionError && (
        <div className="notice bad">
          <p>{actionError}</p>
          <button className="btn quiet small" onClick={() => setActionError(null)}>
            Close
          </button>
        </div>
      )}

      {tab === 'lesson' && (
        <Editor
          lesson={lesson}
          value={draft ?? lesson.content}
          dirty={dirty}
          saving={saving}
          restored={restored && dirty}
          onChange={change}
          onSave={save}
          onDiscard={discard}
          onRegenerate={() => run('draft')}
          busy={lesson.busy}
          editing={editing}
          onEditing={setEditing}
          paper={paper}
          aside={
            <Issues
              issues={recs}
              dirty={dirty}
              busy={lesson.busy}
              waiting={waiting ?? unreviewed}
              onAction={issueAction}
              onFocusIssue={focusIssue}
              onShow={showIssue}
            />
          }
        />
      )}
      {tab === 'lesson' && !!stale && stale.length > 0 && !editing && (
        <div className="notice warn after-lesson">
          <p>The lesson has changed since {stale.length === 2 ? 'both reviews' : stale[0] === 'facts' ? 'the fact check' : 'the teaching review'}.</p>
          {stale.map((l) => (
            <button key={l} className="btn" disabled={lesson.busy || dirty} onClick={() => run(l === 'facts' ? 'qc_facts' : 'qc_teaching')}>
              {l === 'facts' ? 'Check facts again' : 'Review teaching again'}
            </button>
          ))}
        </div>
      )}
      {tab === 'sources' && <Sources lesson={lesson} busy={lesson.busy} onRerun={() => run('research')} />}
      {(tab === 'facts' || tab === 'teaching') && (
        <Review
          key={tab}
          lesson={lesson}
          layer={tab}
          dirty={dirty}
          busy={lesson.busy}
          onRerun={() => run(tab === 'facts' ? 'qc_facts' : 'qc_teaching')}
        />
      )}
      {tab === 'preview' && <Preview lesson={lesson} dirty={dirty} />}
      {tab === 'history' && <History lesson={lesson} dirty={dirty} onRestore={(l) => setLesson(l)} />}
    </div>
    </>
  )
}
