import type { Lesson } from '../types'
import { STEP_ORDER } from '../util'
import { Glass } from './Glass'

/** The waiting page. The glass clears as real steps finish, not on a timer. */
export function Writing({ lesson }: { lesson: Lesson }) {
  const done = STEP_ORDER.filter((s) => lesson.steps[s].status === 'done').length
  const writing = lesson.steps.research.status === 'done'
  return (
    <div className="writing">
      <div className="writing-pane" data-ground="red"><Glass text={lesson.title} clear={(done + 0.12) / 2} top={24} seed={3.1} /></div>
      <p role="status">{writing ? 'Sources read. Writing the lesson now.' : 'Reading web pages, books and videos.'}</p>
      <p className="muted">This takes one to two minutes. You can leave; the work carries on.</p>
    </div>
  )
}
