import type { Lesson, Step, StepName } from '../types'
import { STEP_ORDER, clockTime, materialStep } from '../util'
import { Icon } from './Icon'

type Shown = StepName | 'material'
const NAMES: Record<Shown, string> = {
  research: 'Research',
  draft: 'Draft',
  qc_facts: 'Fact check',
  qc_teaching: 'Teaching review',
  material: 'Material',
}

const RUNNING: Record<Shown, string> = {
  research: 'Searching web, books and YouTube…',
  draft: 'Writing the lesson…',
  qc_facts: 'Checking claims against sources…',
  qc_teaching: 'Reviewing against the objective…',
  material: 'Making slides, worksheets and notes…',
}

function doneText(lesson: Lesson, step: Shown): string {
  const r = lesson.research
  switch (step) {
    case 'research':
      return r ? `${r.web.length} pages, ${r.books.length} books, ${r.videos.length} videos` : 'Done'
    case 'draft':
      return lesson.timing ? `${lesson.timing.words.toLocaleString()} words, about ${Math.round(lesson.timing.estimated_total)} min` : 'Done'
    case 'qc_facts':
      if (lesson.qc_facts?.counts) {
        const c = lesson.qc_facts.counts, all = Object.values(c).reduce((a, b) => a + b, 0)
        return `${(c.supported ?? 0) + (c.well_established ?? 0)} of ${all} claims sound`
      }
      return lesson.qc_facts?.score != null ? `${lesson.qc_facts.score}% of claims sound` : 'Done'
    case 'qc_teaching':
      return lesson.qc_teaching?.score != null ? `Rubric ${lesson.qc_teaching.score} / 5` : 'Done'
    case 'material':
      return 'Ready'
  }
}

export function Steps({ lesson, onRun, busy }: { lesson: Lesson; onRun: (s: Shown) => void; busy: boolean }) {
  const names: Shown[] = materialStep(lesson) ? [...STEP_ORDER, 'material'] : STEP_ORDER
  return (
    <div className={`steps ${names.length > 4 ? 'five' : ''}`} aria-label="Progress">
      {names.map((name) => {
        const step = name === 'material' ? (materialStep(lesson) as Step) : lesson.steps[name]
        const later = step.status === 'failed' ? step.retry_at : null
        const tone =
          step.status === 'done' ? 'ok' : later ? '' : step.status === 'failed' ? 'bad' : step.status === 'running' ? 'busy' : ''
        let state = ''
        if (step.status === 'running') state = RUNNING[name]
        else if (step.status === 'pending') state = 'Queued'
        else if (step.status === 'done') state = doneText(lesson, name)
        else if (later) state = `Waiting until ${clockTime(later)}`
        else if (step.status === 'failed') state = 'Failed'
        else if (step.status === 'blocked') state = step.error ?? 'Waiting'
        else state = 'Not started'
        return (
          <div key={name} className={`step ${step.status === 'failed' && !later ? 'failed' : ''}`}>
            <div className="name">
              {tone === 'ok' ? <Icon name="check" size={14} /> : tone === 'bad' ? <Icon name="alert" size={14} /> : <span className={`dot ${tone}`} />}
              {NAMES[name]}
            </div>
            <div className="state">{state}</div>
            {step.status === 'failed' && (
              <>
                {later ? <div className="muted small">Today’s free AI allowance is used up. Lectern goes on by itself then.</div> : <div className="err">{step.error}</div>}
                <button className="btn" disabled={busy} onClick={() => onRun(name)}>
                  {later ? 'Try now' : 'Retry this step'}
                </button>
              </>
            )}
          </div>
        )
      })}
    </div>
  )
}
