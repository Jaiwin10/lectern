import { useCallback, useEffect, useRef, useState } from 'react'
import { errorText, loop } from '../../api'
import type { Lesson, Misconception, Quiz, QuizResults, ScanOutcome } from '../../types'
import { pdf } from '../../pdf'
import { useGo } from '../../fx/go'
import { ClassMenu, useClasses } from '../ClassMenu'
import { Icon } from '../Icon'
import { Pill } from '../Pill'
import { Collect } from './Collect'
import { Ideas } from './Ideas'
import { Phones } from './Phones'
import { QuizStage } from './QuizStage'
import { Repairs } from './Repairs'
import { Results } from './Results'
import { useWork } from './useWork'
import { Waiting } from './Waiting'

type Stage = 'ideas' | 'quiz' | 'collect' | 'results' | 'repair'
const STAGES: { key: Stage; label: string }[] = [
  { key: 'ideas', label: 'Wrong ideas' },
  { key: 'quiz', label: 'Quiz' },
  { key: 'collect', label: 'Answers' },
  { key: 'results', label: 'Results' },
  { key: 'repair', label: 'Repair' },
]

/** One lesson's loop: wrong ideas, quiz, answers, results, repair, then a second quiz. */
export function ClassLoop({ lesson, dirty, onLesson, onIssue }: {
  lesson: Lesson
  dirty: boolean
  onLesson: () => Promise<unknown>
  onIssue: (issueId: string, a: 'apply' | 'dismiss' | 'reopen') => Promise<void>
}) {
  const [ideas, setIdeas] = useState<Misconception[] | null>(null)
  const [quizzes, setQuizzes] = useState<Quiz[]>([])
  const [qid, setQid] = useState<string | null>(null)
  const [results, setResults] = useState<QuizResults | null>(null)
  const [stage, setStage] = useState<Stage | null>(null)
  const [scanning, setScanning] = useState(0)
  const [outcomes, setOutcomes] = useState<ScanOutcome[]>([])
  const { work, error, setError, run, job } = useWork()
  const klass = useClasses()
  const cid = klass.id
  const at = useRef<string | null>(null)
  at.current = cid
  const go = useGo()
  const quiz = quizzes.find((q) => q.id === qid) ?? null
  const top = useRef<HTMLDivElement>(null)

  const refresh = useCallback(async () => {
    const o = await loop.overview(lesson.id)
    // A repair may come from a review quiz that belongs to another lesson. Show that quiz here too.
    const from = lesson.qc_class?.quiz_id
    if (from && !o.quizzes.some((q) => q.id === from)) {
      const extra = await loop.quiz(from).catch(() => null)
      if (extra) o.quizzes.push(extra)
    }
    setIdeas(o.misconceptions)
    setQuizzes(o.quizzes)
    return o
  }, [lesson.id, lesson.qc_class?.quiz_id])
  const readResults = useCallback(async (q: Quiz | undefined | null) => {
    const r = q?.frozen_at ? await loop.results(q.id, at.current) : null
    setResults(r)
    return r
  }, [])
  const report = lesson.qc_class && lesson.qc_class.quiz_id === qid ? lesson.qc_class : null

  /** Open a quiz at the furthest step that has something to do. */
  const openQuiz = useCallback(async (q: Quiz | undefined, repairedQuiz?: string) => {
    setQid(q?.id ?? null)
    setOutcomes([])
    const r = await readResults(q)
    setStage(!q ? 'ideas' : !q.frozen_at ? 'quiz' : !r?.respondents || r.to_settle.length ? 'collect' : repairedQuiz === q.id ? 'repair' : 'results')
  }, [readResults])

  // First load, and again whenever background work on the lesson ends.
  const loaded = useRef(false)
  useEffect(() => {
    if (!klass.ready || (lesson.busy && loaded.current)) return
    let live = true
    refresh().then((o) => {
      if (!live || loaded.current) return
      loaded.current = true
      return openQuiz(o.quizzes[o.quizzes.length - 1], lesson.qc_class?.quiz_id)
    }).catch((e) => live && setError(errorText(e)))
    return () => { live = false }
  }, [refresh, openQuiz, lesson.busy, klass.ready]) // eslint-disable-line react-hooks/exhaustive-deps

  // Another class: the same quiz, its own answers.
  const swapClass = async () => {
    setOutcomes([])
    const r = await run(null, () => readResults(quiz))
    if (r !== undefined && !r?.respondents && (stage === 'results' || stage === 'repair')) setStage('collect')
  }
  useEffect(() => { if (loaded.current) swapClass() }, [cid]) // eslint-disable-line react-hooks/exhaustive-deps

  const goStage = (s: Stage) => {
    setStage(s)
    setError(null)
    const y = (top.current?.getBoundingClientRect().top ?? 0) + window.scrollY
    if (window.scrollY > y) window.scrollTo({ top: y })
  }
  const can: Record<Stage, boolean> = {
    ideas: true, quiz: !!quiz, collect: !!quiz, results: !!results?.respondents, repair: !!report,
  }

  const suggest = async () => { if (await job('Looking for the mistakes students make', () => loop.suggestMisconceptions(lesson.id))) await run(null, refresh); onLesson() }
  const make = async (parent?: string) => {
    const made = await job(parent ? 'Writing a second quiz on the same ideas' : 'Writing five questions and checking the answer key', () => loop.createQuiz(lesson.id, parent))
    onLesson()
    if (!made) return
    await run(null, async () => {
      const o = await refresh()
      await openQuiz(o.quizzes.find((q) => q.id === made.quiz_id))
      goStage('quiz')
    })
  }
  const repair = async () => {
    if (!quiz) return
    if (report) return goStage('repair')
    await writeRepair()
  }
  const writeRepair = async () => {
    const ok = await job('Rewriting the linked passages and checking them against the sources', () => loop.repair(quiz!.id, cid))
    await onLesson()
    if (ok) goStage('repair')
  }
  /** A review quiz covers several lessons, so each one is repaired in its own place. */
  const repairLesson = async (lessonId: string) => {
    const ok = await job('Rewriting the linked passages and checking them against the sources', () => loop.repair(quiz!.id, cid, lessonId))
    if (!ok) return
    if (lessonId === lesson.id) { await onLesson(); goStage('repair') } else go(`/lessons/${lessonId}/class`)
  }
  const update = async (label: string | null, action: () => Promise<QuizResults>) => {
    const r = await run(label, action)
    if (r) setResults(r)
    return !!r
  }
  const swapQuiz = (q: Quiz) => setQuizzes((all) => all.map((x) => (x.id === q.id ? q : x)))

  if (!ideas) return error ? <div className="grid"><p className="error" role="alert">{error}</p></div> : <p className="grid muted"><span>Loading your class…</span></p>
  if (!lesson.content) return <div className="grid"><p className="lead">The class part opens once the lesson is written.</p></div>
  const second = quiz && quizzes.find((q) => q.parent_id === quiz.id)
  const waiting = work ?? (lesson.busy ? { label: 'Lectern is still working on this lesson', since: undefined } : null)
  const name = (q: Quiz, i: number) => {
    if (q.kind === 'review') return `Review, ${new Date(q.created_at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`
    if (q.parent_id) return 'Second quiz'
    const firsts = quizzes.filter((x) => !x.parent_id && x.kind !== 'review')
    return firsts.length > 1 ? `Quiz ${firsts.indexOf(q) + 1}` : i === 0 ? 'First quiz' : 'Quiz'
  }

  return (
    <div className="class" ref={top}>
      <div className="grid"><div className="rail">
        <Pill aria-label="Class steps" className="steps-pill">
          {STAGES.map((s) => (
            <button key={s.key} disabled={!can[s.key] || !!waiting} aria-current={stage === s.key ? 'step' : undefined} onClick={() => goStage(s.key)}>
              {s.label}
              {s.key === 'collect' && !!results?.to_settle.length && <span className="badge">{results.to_settle.length}</span>}
              {s.key === 'quiz' && !!quiz?.warnings.length && !quiz.frozen_at && <span className="badge">{quiz.warnings.length}</span>}
            </button>
          ))}
        </Pill>
        <div className="rail-end">
        <ClassMenu classes={klass} disabled={!!waiting} />
        {quizzes.length > 1 && (
          <label className="which">Showing <select value={qid ?? ''} disabled={!!waiting} onChange={(e) => run(null, () => openQuiz(quizzes.find((q) => q.id === e.target.value), lesson.qc_class?.quiz_id))}>
            {quizzes.map((q, i) => <option key={q.id} value={q.id}>{name(q, i)}</option>)}
          </select></label>
        )}
        </div>
      </div></div>
      {error && <div className="grid"><p className="notice error" role="alert"><Icon name="alert" /> {error}</p></div>}
      {waiting ? <Waiting label={waiting.label} since={waiting.since} /> : (
        <div className={`stage-in is-${stage}`} key={`${stage}${qid}`}>
          {stage === 'ideas' && (
            <Ideas
              lesson={lesson}
              saved={ideas}
              locked={false}
              onSuggest={suggest}
              onSave={async (items) => { const r = await run(null, () => loop.saveMisconceptions(lesson.id, items)); if (r) setIdeas(r); return !!r }}
              onMake={() => make()}
            />
          )}
          {stage === 'quiz' && quiz && (
            <QuizStage
              quiz={quiz}
              locked={false}
              onSave={async (qs) => { const q = await run(null, () => loop.editQuiz(quiz.id, qs)); if (q) swapQuiz(q); return !!q }}
              onRemove={() => {
                if (!window.confirm(quiz.frozen_at ? 'Delete this quiz and every answer collected for it? This can’t be undone.' : 'Delete this quiz?')) return
                run(null, async () => { await loop.removeQuiz(quiz.id); const o = await refresh(); await openQuiz(o.quizzes[o.quizzes.length - 1]) })
              }}
              onNext={() => goStage('collect')}
            />
          )}
          {stage === 'collect' && quiz && (
            <Collect
              quiz={quiz}
              results={results}
              locked={scanning > 0}
              scanning={scanning}
              onGuessed={() => run(null, async () => swapQuiz(await loop.quiz(quiz.id)))}
              phones={
                <Phones
                  key={quiz.id}
                  quizId={quiz.id}
                  title={lesson.title}
                  language={lesson.language || 'en'}
                  locked={scanning > 0}
                  onUsed={() => run(null, async () => { const q = await loop.quiz(quiz.id); swapQuiz(q); await readResults(q) })}
                  classes={klass}
                  onAnswers={() => { loop.results(quiz.id, at.current).then(setResults, () => undefined) }}
                />
              }
              outcomes={outcomes}
              onPrint={(n) => run(null, async () => {
                const url = URL.createObjectURL(await loop.sheets(quiz.id, n))
                const a = document.createElement('a')
                a.href = url
                a.download = `${lesson.title.replace(/[^\w]+/g, '-').toLowerCase()}-answer-sheets.pdf`
                a.click()
                window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
                const q = await loop.quiz(quiz.id)
                swapQuiz(q)
                await readResults(q)
              })}
              onFreeze={() => run(null, async () => { const q = await loop.freeze(quiz.id); swapQuiz(q); await readResults(q) })}
              onScan={async (files) => {
                setScanning(files.length)
                const done = await run(null, () => loop.scan(quiz.id, files, cid))
                setScanning(0)
                if (done) { setOutcomes(done.files); setResults(done.results) }
              }}
              onSettle={(i, a) => update(null, () => loop.settle(quiz.id, i.response_id, i.question_id, a, cid))}
              onDuplicate={(id, keep) => update(null, () => loop.decideDuplicate(quiz.id, id, keep, cid))}
              onTotals={(t) => update(null, () => loop.saveTotals(quiz.id, t, cid))}
              onNext={() => goStage('results')}
            />
          )}
          {stage === 'results' && quiz && results && (
            <Results
              quiz={quiz}
              r={results}
              onExclude={(excluded) => update(null, () => loop.changeSettings(quiz.id, { excluded }, cid))}
              onSameGroup={(same_group) => update(null, () => loop.changeSettings(quiz.id, { same_group }, cid))}
              onRepair={repair}
              onRepairLesson={quiz.kind === 'review' ? repairLesson : undefined}
              names={klass.list}
              reportUrl={pdf.reportUrl(quiz.id)}
              repairLabel={report ? 'Open the repairs' : 'Write the repairs'}
            />
          )}
          {stage === 'repair' && report && (
            <Repairs
              report={report}
              research={lesson.research}
              locked={false}
              dirty={dirty}
              onAct={onIssue}
              onAgain={writeRepair}
              hasSecond={!!second}
              onSecond={() => (second ? run(null, () => openQuiz(second)) : make(quiz!.id))}
            />
          )}
        </div>
      )}
    </div>
  )
}
