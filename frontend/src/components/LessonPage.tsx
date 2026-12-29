import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, errorText } from '../api'
import { GoLink, useGo } from '../fx/go'
import { findPassage, paintMarks } from '../fx/mark'
import { isCalm } from '../fx/motion'
import type { Layer, Lesson, LessonSummary, StepName } from '../types'
import { STEP_ORDER, clockTime, materialStep, planStep, readStorage, resumesAt, writeStorage } from '../util'
import { Editor } from './Editor'
import { ClassLoop } from './class/ClassLoop'
import { Glass } from './Glass'
import { History } from './History'
import { Issues, keyOf, type Rec } from './Issues'
import { KINDS, Material } from './Material'
import { Menu } from './Menu'
import { Pill } from './Pill'
import { Plan } from './Plan'
import { PdfStudio } from './PdfStudio'
import { Preview } from './Preview'
import { Ruler } from './Ruler'
import { Review } from './Review'
import { Sources } from './Sources'
import { Steps } from './Steps'

const DETAILS = [
  { key: 'plan', label: 'Plan' },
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
  const [active, setActive] = useState<string | null>(null)
  const paper = useRef<HTMLElement>(null)
  const storageKey = `lectern:unsaved:${id}`
  const lastStatus = useRef('')

  const load = useCallback(async () => {
    try {
      const l = await api.lesson(id)
      setLesson(l)
      setLoadError(null)
      const status = [planStep(l)?.status, ...STEP_ORDER.map((s) => l.steps[s].status), materialStep(l)?.status].join()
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
    setActive(null)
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

  const polling =
    !!lesson && (lesson.busy || ['running', 'pending'].includes(planStep(lesson)?.status ?? '') || STEP_ORDER.some((s) => ['running', 'pending'].includes(lesson.steps[s].status)))
  useEffect(() => {
    if (!polling) return
    const timer = window.setInterval(load, 1500)
    return () => window.clearInterval(timer)
  }, [polling, load])

  // A lesson that is waiting for tomorrow's allowance starts again without anyone pressing anything.
  const sleeping = !!lesson && !polling && !!resumesAt(lesson)
  useEffect(() => {
    if (!sleeping) return
    const timer = window.setInterval(load, 60_000)
    return () => window.clearInterval(timer)
  }, [sleeping, load])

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
      ...(lesson?.qc_class?.issues ?? []).map((i) => ({ ...i, layer: 'class' as const })),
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
  }, [recs, tab, editing, draft])
  const rangeOf = (r: Rec | null | undefined) =>
    r?.excerpt && r.status === 'open' && paper.current ? findPassage(paper.current, r.excerpt) : null
  const paintActive = (r: Rec | null | undefined) => {
    const range = rangeOf(r)
    paintMarks('passage-on', range ? [range] : [])
    return range
  }
  const activate = (r: Rec | null, scroll = false) => {
    setActive(r && keyOf(r))
    const range = paintActive(r)
    if (!range || !scroll) return
    const box = range.getBoundingClientRect()
    if (box.top > 180 && box.bottom < window.innerHeight - 80) return // already in view
    window.scrollTo({ top: box.top + window.scrollY - window.innerHeight * 0.35, behavior: isCalm() ? 'auto' : 'smooth' })
  }
  // Pressing a marked passage opens the fix that belongs to it.
  const paperClick = (e: React.MouseEvent) => {
    if ((e.target as Element).closest('a')) return
    const hit = recs.find((r) => {
      const range = rangeOf(r)
      return range && [...range.getClientRects()].some((b) => e.clientX >= b.left && e.clientX <= b.right && e.clientY >= b.top - 3 && e.clientY <= b.bottom + 3)
    })
    if (hit) activate(hit)
  }
  useEffect(() => {
    if (lesson) document.title = `${lesson.title} | Lectern`
    return () => { document.title = 'Lectern' }
  }, [lesson?.title]) // eslint-disable-line react-hooks/exhaustive-deps
  // Start with the most serious fix open, once.
  const opened = useRef('')
  useEffect(() => {
    if (!recs.length || opened.current === id || lesson?.id !== id) return
    opened.current = id
    const first = recs.filter((r) => r.status === 'open').sort((x, y) => 'hml'.indexOf(x.severity[0]) - 'hml'.indexOf(y.severity[0]))[0]
    if (first) setActive(keyOf(first))
  }, [recs, id, lesson?.id])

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

  const run = async (step: StepName | 'plan' | 'material', acceptThin = false) => {
    if (!lesson) return
    if (step === 'draft' && lesson.content) {
      const ok = window.confirm('Write a new draft from the same research? The current text stays in History.')
      if (!ok) return
    }
    setActionError(null)
    try {
      setLesson(await api.run(lesson.id, step, acceptThin))
      onChanged()
    } catch (e) {
      setActionError(errorText(e))
    }
  }

  const issueAction = async (layer: Layer | 'class', issueId: string, action: 'apply' | 'apply-ai' | 'dismiss' | 'reopen') => {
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
    <header className="lesson-head">
      <div className="grid head-pane" data-ground="red">
      <Glass seed={1.9} dim={0.7} />
      <h1 className="title">{known?.title ?? 'Opening the lesson'}</h1>
      <p className="objective">{known?.objective}</p>
      </div>
      <div className="lesson-tools">{tools}</div>
    </header>
  )
  if (!lesson)
    return (
      <>
        {head(null)}
        <div className="page">
          <p className="muted" role="status">Loading the text…</p>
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
  const allDone = STEP_ORDER.every((s) => lesson.steps[s].status === 'done') && (materialStep(lesson)?.status ?? 'done') === 'done'
  const allDrafted = !!lesson.content
  const reviewing = (['qc_facts', 'qc_teaching'] as const).filter((s) =>
    ['running', 'pending'].includes(lesson.steps[s].status),
  )
  const waiting = reviewing.length === 2 ? 'Both reviewers are still reading.' : reviewing.length ? 'One reviewer is still reading.' : null
  const unreviewed = !lesson.qc_facts && !lesson.qc_teaching && !waiting ? 'The reviews have not run yet.' : null
  const stale = !waiting && (['facts', 'teaching'] as const).filter((l) => lesson[l === 'facts' ? 'qc_facts' : 'qc_teaching']?.stale)

  // The teacher asked to see the plan first, and nothing has been researched yet.
  const shaping = !!lesson.plan && !lesson.content && !polling && lesson.steps.research.status === 'idle'
  const later = resumesAt(lesson)
  const planFailed = !lesson.content && planStep(lesson)?.status === 'failed'
  const tooFew = !lesson.content && lesson.steps.research.status === 'failed' && !later && !!lesson.research?.thin

  return (
    <>
      {head(
        <>
          <Pill aria-label="Lesson">
          <GoLink kind="tab" to={`/lessons/${lesson.id}`} aria-current={tab === 'lesson' ? 'page' : undefined}>
            Lesson
          </GoLink>
          <GoLink kind="tab" to={`/lessons/${lesson.id}/class`} aria-current={tab === 'class' ? 'page' : undefined}>
            Class
          </GoLink>
          <GoLink kind="tab" to={`/lessons/${lesson.id}/pdf`} aria-current={tab === 'pdf' ? 'page' : undefined}>
            PDF
          </GoLink>
          <GoLink kind="tab" to={`/lessons/${lesson.id}/material`} aria-current={tab === 'material' ? 'page' : undefined}>
            Material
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
                <a href={api.exportUrl(lesson.id, 'lesson.html')} target="_blank" rel="noreferrer">Lesson as a web page</a>
                <a href={api.exportUrl(lesson.id, 'bundle')}>Everything as a zip</a>
                {EXPORTS.map(([k, label]) => (
                  <a key={k} href={api.exportUrl(lesson.id, k)}>{label}</a>
                ))}
              </>
            )}
          </Menu>
          </Pill>
          <button className="btn plain delete" onClick={remove} disabled={lesson.busy}>
            Delete lesson
          </button>
        </>,
      )}
    {tab === 'class' && allDrafted && (
      <ClassLoop key={lesson.id} lesson={lesson} dirty={dirty} onLesson={load} onIssue={(i, a) => issueAction('class', i, a)} />
    )}
    <div className="page lesson-body">
      {!allDone && !shaping && !planFailed && !tooFew && (tab !== 'class' || !allDrafted) && <Steps lesson={lesson} onRun={run} busy={lesson.busy} />}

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

      {lesson.content && lesson.research?.thin && tab === 'lesson' && (
        <div className="notice warn"><p><b>Few reliable sources were found for this topic.</b> Check the facts with extra care before you teach it.</p></div>
      )}
      {lesson.content && lesson.plan?.ask_country && tab === 'lesson' && (
        <div className="notice"><p>{lesson.plan.country_note}</p><GoLink kind="tab" className="btn" to={`/lessons/${lesson.id}/plan`}>Choose the country</GoLink></div>
      )}
      {planFailed && (
        later ? <div className="notice"><p><b>Waiting until {clockTime(later)}.</b> Today’s free AI allowance is used up. Lectern goes on by itself then, so you can close this page.</p><button className="btn" onClick={() => run('plan')}>Try now</button></div>
        : <div className="notice bad"><p>The lesson couldn’t be planned. {planStep(lesson)?.error}</p><button className="btn" onClick={() => run('plan')}>Plan it again</button></div>
      )}
      {tooFew && tab === 'lesson' && (
        <div className="too-few">
          <h2 className="big">Not enough good sources to write this safely</h2>
          <p>{lesson.steps.research.error?.replace(/ Add your own material.*/, '').replace('1 reliable source(s) were', '1 reliable source was').replace('source(s)', 'sources')}</p>
          <div className="actions">
            <GoLink className="btn primary large" to="/new">Start again with your own files</GoLink>
            <button className="btn large" onClick={() => run('research', true)}>Write it with a warning</button>
          </div>
          <Sources lesson={lesson} busy={lesson.busy} onRerun={() => run('research')} />
        </div>
      )}
      {(shaping ? tab === 'lesson' || tab === 'plan' : tab === 'plan') && <Plan key={`${lesson.id}-${lesson.steps.draft.finished_at}`} lesson={lesson} onLesson={(l) => { setLesson(l); onChanged(); go(`/lessons/${l.id}`) }} />}
      {tab === 'lesson' && !!lesson.also?.length && materialStep(lesson)?.status === 'done' && !editing && (
        <nav className="also-made" aria-label="Made with this lesson">
          <span>Also ready</span>
          {KINDS.filter((k) => lesson.also!.includes(k.key)).map((k) => <GoLink key={k.key} kind="tab" className="btn" to={`/lessons/${lesson.id}/material#${k.key}`}>{k.name}</GoLink>)}
        </nav>
      )}
      {tab === 'lesson' && !shaping && !planFailed && !tooFew && (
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
          onPaperClick={paperClick}
          ruler={
            <Ruler
              value={draft ?? lesson.content}
              target={lesson.timing?.target ?? 45}
              recs={recs}
              paper={editing ? null : paper}
              active={active}
              editable={!lesson.busy}
              onChange={change}
              onPick={(r) => activate(r, true)}
            />
          }
          aside={
            <Issues
              issues={recs}
              dirty={dirty}
              busy={lesson.busy}
              waiting={waiting ?? unreviewed}
              active={active}
              onActive={activate}
              onHover={(r) => paintActive(r ?? recs.find((x) => keyOf(x) === active))}
              onAction={issueAction}
            />
          }
        />
      )}
      {tab === 'lesson' && !!stale && stale.length > 0 && !editing && (
        <div className="notice after-lesson">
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
      {tab === 'pdf' && (lesson.content ? <PdfStudio lesson={lesson} dirty={dirty} /> : <p className="lead">Your PDF appears here once the lesson is written.</p>)}
      {tab === 'material' && (lesson.content ? <Material lesson={lesson} dirty={dirty} onLesson={load} /> : <p className="lead">You can make slides, worksheets and other versions once the lesson is written.</p>)}
      {tab === 'preview' && <Preview lesson={lesson} dirty={dirty} />}
      {tab === 'history' && <History lesson={lesson} dirty={dirty} onRestore={(l) => setLesson(l)} />}
    </div>
    </>
  )
}
