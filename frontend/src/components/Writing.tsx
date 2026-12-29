import type { Lesson } from '../types'
import { STEP_ORDER, planStep } from '../util'
import { Glass } from './Glass'

/** The waiting page. The glass clears as real steps finish, not on a timer. */
export function Writing({ lesson }: { lesson: Lesson }) {
  const done = STEP_ORDER.filter((s) => lesson.steps[s].status === 'done').length
  const plan = planStep(lesson)?.status
  const planning = plan === 'running' || plan === 'pending'
  const sections = lesson.plan?.sections.filter((s) => s.kind !== 'watch') ?? []
  const longest = Math.max(1, ...sections.map((s) => s.minutes))
  const writing = lesson.steps.research.status === 'done'
  return (
    <div className="writing">
      <div className="writing-pane" data-ground="red"><Glass text={lesson.title} clear={(done + 0.12) / 2} top={24} seed={3.1} /></div>
      <p role="status">{planning ? 'Planning the lesson.' : writing ? 'Sources read. Writing the lesson now.' : 'Finding sources that answer each question.'}</p>
      <p className="muted">This takes a few minutes. You can leave; the work carries on.</p>
      {!planning && sections.length > 0 && (
        <ol className="writing-plan" aria-label="The plan">
          {sections.map((s) => (
            <li key={s.title}><span className={`plan-ball ${['practice', 'activity', 'discussion', 'check'].includes(s.kind) ? 'on' : ''}`} style={{ '--d': `${46 + 58 * Math.sqrt(s.minutes / longest)}px` } as React.CSSProperties}><b>{s.minutes}</b><small>min</small></span>{s.title}</li>
          ))}
        </ol>
      )}
    </div>
  )
}
