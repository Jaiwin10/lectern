import type { Lesson } from '../types'

/** The waiting page while a lesson is being made: a pen writes until the text arrives. */
export function Writing({ lesson }: { lesson: Lesson }) {
  const now =
    lesson.steps.research.status === 'running' || lesson.steps.research.status === 'pending'
      ? 'Reading sources'
      : 'Writing the lesson'
  return (
    <div className="writing" role="status">
      <svg viewBox="0 0 420 210" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <path
            key={i}
            pathLength={1}
            className="writing-line"
            style={{ animationDelay: `${i * 1.1}s` }}
            d={`M20 ${40 + i * 44} q 9 -22 18 0 t 18 0 t 18 -4 t 18 4 q 14 -26 22 0 t 20 0 t 24 -3 t 18 3 q 9 -20 20 0 t 22 0 t 18 -4 t 20 4${i === 3 ? '' : ' q 12 -24 20 0 t 22 0 t 20 -3 t 20 3'}`}
          />
        ))}
      </svg>
      <h2>{now}</h2>
      <p>This usually takes one to two minutes. You can leave the page; the work carries on.</p>
    </div>
  )
}
