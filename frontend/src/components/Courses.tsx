import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api as lessons, courses as api, errorText, finished } from '../api'
import { GoLink, useGo } from '../fx/go'
import type { Course, CourseEntry, CourseSummary, ServerStatus } from '../types'
import { ago } from '../util'
import { ClassMenu, useClasses } from './ClassMenu'
import { Glass } from './Glass'
import { Menu } from './Menu'
import { SetupRow, useSetup } from './Setup'
import { Waiting } from './class/Waiting'
import { useWork } from './class/useWork'

export function CoursesPage({ status }: { status: ServerStatus | null }) {
  const { id } = useParams()
  return id === 'new' ? <NewCourse status={status} /> : id ? <CoursePage key={id} id={id} /> : <CourseList />
}

function CourseList() {
  const [list, setList] = useState<CourseSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.list().then(setList, (e) => setError(errorText(e))) }, [])
  return (
    <>
      <header className="grid page-top course-top"><h1 className="mega">Courses</h1>{!!list?.length && <GoLink to="/courses/new" className="btn primary large">Plan a course</GoLink>}</header>
      {error && <p className="grid"><span className="error" role="alert">{error}</span></p>}
      {!list && !error && <p className="grid"><span className="muted">Loading your courses…</span></p>}
      {list?.length === 0 && <div className="grid"><div className="empty"><h2>No courses yet</h2><p>Paste a syllabus. Lectern splits it into lessons and shows which ones build on which.</p><GoLink to="/courses/new" className="btn primary">Plan a course</GoLink></div></div>}
      {!!list?.length && (
        <ul className="index">{list.map((c) => (
          <li key={c.id}><GoLink to={`/courses/${c.id}`} className="grid" data-cursor="Open"><span className="index-t">{c.title}</span><span className="index-s"><b>{c.lessons ? `${c.written} of ${c.lessons} written` : 'No map yet'}</b><br />{ago(c.updated_at)}</span></GoLink></li>
        ))}</ul>
      )}
    </>
  )
}

function NewCourse({ status }: { status: ServerStatus | null }) {
  const go = useGo()
  const box = useRef<HTMLElement>(null)
  const [setup, setSetup] = useSetup()
  const klass = useClasses()
  const [title, setTitle] = useState('')
  const [syllabus, setSyllabus] = useState('')
  const [count, setCount] = useState('')
  const [file, setFile] = useState<{ id: string; name: string } | null>(null)
  const [reading, setReading] = useState(false)
  const attach = async (f?: File) => {
    if (!f) return
    setError(null); setReading(true)
    try { const d = await lessons.upload(f); setFile({ id: d.id, name: d.title }) } catch (e) { setError(errorText(e)) } finally { setReading(false) }
  }
  const { work, error, setError, run } = useWork()
  const submit = async () => {
    if (title.trim().length < 3) return setError('Give the course a name.')
    if (!file && syllabus.trim().length < 20) return setError('Paste or upload the syllabus, or list the topics.')
    const n = Number(count)
    if (count && (n < 2 || n > 40)) return setError('Choose from 2 to 40 lessons, or leave it empty.')
    const id = await run('Splitting the syllabus into lessons', async () => {
      const made = await api.create({ title: title.trim(), ...(syllabus.trim() ? { syllabus: syllabus.trim() } : {}), ...(file ? { syllabus_document: file.id } : {}), ...(n ? { lessons: n } : {}), ...setup, class_id: klass.id })
      // The course is kept even if the map fails; its page can try again.
      await finished(made.job).catch(() => undefined)
      return made.id
    })
    if (id) go(`/courses/${id}`)
  }
  if (work) return <div className="class course-wait"><Waiting label={work.label} since={work.since} /></div>
  return (
    <section className="press course-new" data-ground="red" ref={box}>
      <Glass seed={2.6} dim={0.7} />
      <form onSubmit={(e) => { e.preventDefault(); submit() }}>
        <h1 className="mega">Plan a course</h1>
        <label><b>Course name</b><input value={title} maxLength={150} placeholder="Biology, first term" onChange={(e) => setTitle(e.target.value)} /></label>
        <label><b>Syllabus or list of topics</b><textarea value={syllabus} maxLength={20000} rows={7} placeholder={'Cells and organelles\nPhotosynthesis\nRespiration\nFood webs'} onChange={(e) => setSyllabus(e.target.value)} /></label>
        <div className="syllabus-file">{file ? <p><b>{file.name}</b> is the syllabus. <button type="button" className="linky" onClick={() => setFile(null)}>Remove</button></p> : <label className="btn"><input type="file" className="sr" accept=".pdf,.docx,.txt,.md" disabled={reading} onChange={(e) => { attach(e.target.files?.[0]); e.target.value = '' }} />{reading ? 'Reading the file…' : 'Upload a syllabus file'}</label>}</div>
        <SetupRow status={status} setup={setup} onChange={setSetup} drop={box} />
        <div className="course-line">
          <label className="count"><b>Lessons</b><input inputMode="numeric" value={count} placeholder="Any" onChange={(e) => setCount(e.target.value.replace(/\D/g, '').slice(0, 2))} /></label>
          <div><b>Class</b><ClassMenu classes={klass} all="No class" /></div>
        </div>
        <div className="press-go"><button className="btn huge" type="submit">Map the lessons</button>{error ? <p className="error" role="alert">{error}</p> : <p>Nothing is written yet. You see the map first and can change it.</p>}</div>
      </form>
    </section>
  )
}

/** Syllabus topics the map leaves out. After an edit the old answer no longer holds, so it isn't shown as if it did. */
function Coverage({ c, onCheck }: { c: Course; onCheck: () => void }) {
  const found = c.settings.coverage
  if (!found) return null
  const list = (xs: string[]) => xs.join(', ')
  return (
    <div className="grid"><div className="cover">
      {!found.checked ? <p>The map changed since it was compared with the syllabus. <button className="linky" onClick={onCheck}>Compare again</button></p>
        : !found.missing.length && !found.extra.length ? <p>Every topic in the syllabus has a lesson.</p>
          : <>
            {found.missing.length > 0 && <p><b>In the syllabus, but in no lesson:</b> {list(found.missing)}</p>}
            {found.extra.length > 0 && <p><b>Not asked for by the syllabus:</b> {list(found.extra)}</p>}
          </>}
    </div></div>
  )
}

type Draft = Pick<CourseEntry, 'title' | 'objective' | 'needs'> & { id: string }
const STATE = { none: 'Not written yet', writing: 'Being written', ready: 'Written', failed: 'Needs attention' }

/** The course as a path: one bubble per lesson, solid once it is written. */
function CoursePage({ id }: { id: string }) {
  const go = useGo()
  const klass = useClasses()
  const [c, setC] = useState<Course | null>(null)
  const [draft, setDraft] = useState<Draft[] | null>(null)
  const { work, error, setError, run, job } = useWork()
  const load = useCallback(() => api.read(id).then(setC, (e) => setError(errorText(e))), [id, setError])
  useEffect(() => { load() }, [load])
  const writing = c?.entries.some((e) => e.state === 'writing')
  useEffect(() => {
    if (!writing || draft) return
    const t = window.setInterval(load, 5000)
    return () => window.clearInterval(t)
  }, [writing, draft, load])
  useEffect(() => { if (c) document.title = `${c.title} | Lectern`; return () => { document.title = 'Lectern' } }, [c])

  if (work) return <div className="class course-wait"><Waiting label={work.label} since={work.since} /></div>
  if (!c) return <p className="grid">{error ? <span className="error" role="alert">{error}</span> : <span className="muted">Opening the course…</span>}</p>
  const remap = async () => { await job('Splitting the syllabus into lessons', () => api.remap(id)); load() }
  const start = async (e: CourseEntry) => { const r = await run(null, () => api.startLesson(id, e.id)); if (r) go(`/lessons/${r.lesson_id}`) }
  const save = async () => {
    if (!draft) return
    const r = await run(null, () => api.save(id, { entries: draft }))
    if (r) { setC(r); setDraft(null) }
  }
  const remove = async () => { if (window.confirm(`Delete “${c.title}”? Lessons already written stay in your library.`)) { await run(null, () => api.remove(id)); go('/courses') } }
  const name = klass.list.find((x) => x.id === c.class_id)?.name
  const written = c.entries.filter((e) => e.state === 'ready').length

  return (
    <>
      <header className="grid page-top course-top">
        <h1 className="mega">{c.title}</h1>
        <div className="course-tools">
          <ClassMenu classes={{ ...klass, id: c.class_id, name, choose: () => undefined }} all="No class" onChoose={async (x) => { const r = await run(null, () => api.save(id, { class_id: x })); if (r) setC(r) }} />
          {c.entries.length > 0 && !draft && <button className="btn" onClick={() => setDraft(c.entries.map(({ id: x, title, objective, needs }) => ({ id: x, title, objective, needs })))}>Change the map</button>}
          {c.entries.length > 0 && !draft && <a className="btn" href={api.planUrl(id)} download>Course plan in Word</a>}
          <button className="btn plain far" onClick={remove}>Delete course</button>
        </div>
      </header>
      {error && <div className="grid"><p className="doubt-note" role="alert">{error}</p></div>}
      {!c.entries.length ? (
        <div className="grid"><div className="empty"><h2>The map isn’t ready</h2><p>The syllabus is saved. Mapping it may have been cut off.</p><button className="btn primary" onClick={remap}>Map the lessons</button></div></div>
      ) : draft ? <Edit draft={draft} fixed={new Set(c.entries.filter((e) => e.lesson_id).map((e) => e.id))} setDraft={setDraft} onSave={save} onCancel={() => { setDraft(null); setError(null) }} /> : (
        <>
          <div className="grid"><p className="lead">{written} of {c.entries.length} written.{name && ` What ${name} still gets wrong shapes the next lesson.`}</p></div>
          <Coverage c={c} onCheck={async () => { await job('Comparing the map with the syllabus', () => api.checkCoverage(id)); load() }} />
          <ol className="path">
            {c.entries.map((e, i) => (
              <li key={e.id} className={e.state}>
                <span className={`plan-ball ${e.state === 'ready' ? 'on' : ''}`} style={{ '--d': '84px' } as React.CSSProperties} aria-hidden="true"><b>{i + 1}</b></span>
                <div>
                  <h2>{e.lesson_id ? <GoLink to={`/lessons/${e.lesson_id}`}>{e.title}</GoLink> : e.title}</h2>
                  <p>{e.objective}</p>
                  {e.needs.length > 0 && <p className="muted">Builds on {e.needs.map((n) => c.entries.find((x) => x.id === n)?.title).filter(Boolean).join(', ')}</p>}
                  {e.weak.length > 0 && <p className="path-weak">{name ?? 'Students'} still {e.weak.length === 1 ? 'shows' : 'show'}: {e.weak.map((w) => `“${w.text}”`).join(', ')}</p>}
                  {e.refresh.length > 0 && <p className="path-weak">Opens with a reminder about {e.refresh.map((r) => `“${r}”`).join(', ')}</p>}
                </div>
                <div className="path-go">{e.lesson_id ? <GoLink to={`/lessons/${e.lesson_id}`} className="btn">{e.state === 'ready' ? 'Open lesson' : STATE[e.state]}</GoLink> : <button className={`btn ${!c.next || c.next === e.id ? 'primary' : ''}`} onClick={() => start(e)}>Plan this lesson</button>}</div>
              </li>
            ))}
          </ol>
          {!c.entries.some((e) => e.lesson_id) && <div className="grid"><p><button className="btn plain" onClick={() => window.confirm('Map the syllabus again? This replaces the map you see.') && remap()}>Map it again</button></p></div>}
        </>
      )}
    </>
  )
}

/** Chosen here, so another new lesson can already link to it before it is saved. */
const freshId = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, '0')).join('')
function Edit({ draft, fixed, setDraft, onSave, onCancel }: { draft: Draft[]; fixed: Set<string>; setDraft: (d: Draft[]) => void; onSave: () => void; onCancel: () => void }) {
  /** A lesson can only build on earlier ones, so links that would point forwards are dropped. */
  const put = (next: Draft[]) => setDraft(next.map((e, i) => ({ ...e, needs: e.needs.filter((n) => next.slice(0, i).some((x) => x.id === n)) })))
  const change = (i: number, d: Partial<Draft>) => put(draft.map((e, k) => (k === i ? { ...e, ...d } : e)))
  const move = (i: number, by: number) => { const next = [...draft]; const [e] = next.splice(i, 1); next.splice(i + by, 0, e); put(next) }
  return (
    <div className="grid"><div className="plan">
      <ol className="plan-rows course-rows">
        {draft.map((e, i) => (
          <li key={e.id}>
            <span className="plan-ball" style={{ '--d': '64px' } as React.CSSProperties} aria-hidden="true"><b>{i + 1}</b></span>
            <span className="plan-text">
              <textarea className="plan-title" rows={1} maxLength={150} value={e.title} placeholder="Name this lesson" aria-label={`Lesson ${i + 1} title`} onChange={(x) => change(i, { title: x.target.value.replace(/\n/g, ' ') })} />
              <textarea rows={1} maxLength={600} value={e.objective} placeholder="What students will be able to do" aria-label={`Lesson ${i + 1} objective`} onChange={(x) => change(i, { objective: x.target.value })} />
            </span>
            <span className="plan-tools">
              {i > 0 && <Menu label={e.needs.length ? `Builds on ${e.needs.length}` : 'Builds on'}>{draft.slice(0, i).map((x, n) => <button type="button" key={x.id} aria-current={e.needs.includes(x.id) || undefined} onClick={() => change(i, { needs: e.needs.includes(x.id) ? e.needs.filter((y) => y !== x.id) : [...e.needs, x.id] })}><em>{n + 1}. {x.title}</em></button>)}</Menu>}
              <button type="button" aria-label={`Move ${e.title || 'lesson'} up`} disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
              <button type="button" aria-label={`Move ${e.title || 'lesson'} down`} disabled={i === draft.length - 1} onClick={() => move(i, 1)}>↓</button>
              <button type="button" className="far" aria-label={`Remove ${e.title || 'lesson'}`} disabled={draft.length < 2 || fixed.has(e.id)} title={fixed.has(e.id) ? 'This lesson is already written' : undefined} onClick={() => put(draft.filter((x) => x !== e))}>×</button>
            </span>
          </li>
        ))}
      </ol>
      <button type="button" className="btn plain" onClick={() => setDraft([...draft, { id: freshId(), title: '', objective: '', needs: [] }])}>Add a lesson</button>
      <div className="actions plan-go"><button className="btn primary large" onClick={onSave}>Save the map</button><button className="btn plain" onClick={onCancel}>Cancel</button></div>
    </div></div>
  )
}
