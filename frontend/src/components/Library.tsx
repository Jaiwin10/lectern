import { useState } from 'react'
import { GoLink } from '../fx/go'
import type { LessonSummary } from '../types'
import { ago, lessonState, longest } from '../util'
import { Icon } from './Icon'
import { Mark } from './Logo'

/** A lesson as a real book: it leans open on hover and flips to its back cover. */
function Book({ l }: { l: LessonSummary }) {
  const [back, setBack] = useState(false)
  const st = lessonState(l)
  return (
    <li className="book-slot">
      <div className={`book ${back ? 'flipped' : ''}`}>
        <GoLink to={`/lessons/${l.id}`} className="book-front cloth" data-ground="red" tabIndex={back ? -1 : 0} aria-hidden={back}>
          <span className="t" style={{ '--w': longest(l.title) } as React.CSSProperties}>{l.title}</span>
          <Mark size={30} />
        </GoLink>
        <div className="book-spine cloth" />
        <div className="book-pages" />
        <div className="book-back cloth" data-ground="red" aria-hidden={!back}>
          <p>{l.objective}</p>
          <GoLink to={`/lessons/${l.id}`} className="btn deep" tabIndex={back ? 0 : -1}>
            Open lesson
          </GoLink>
        </div>
      </div>
      <div className="book-meta">
        <span>
          <b>{st.label}</b>
          <span className="muted">Updated {ago(l.updated_at)}</span>
        </span>
        <button className="btn square quiet" aria-pressed={back} onClick={() => setBack(!back)} aria-label={`Flip ${l.title}`} title="Flip the book">
          <Icon name="turn" />
        </button>
      </div>
    </li>
  )
}

export function Library({ lessons }: { lessons: LessonSummary[] | null }) {
  return (
    <div className="page">
      <h1 className="title">Your lessons</h1>
      {lessons === null && <div className="skeleton" aria-label="Loading lessons" />}
      {lessons?.length === 0 && (
        <div className="empty">
          <h2>No lessons yet</h2>
          <p>Each lesson you write becomes a book on this shelf.</p>
          <GoLink to="/new" className="btn primary">
            Write a lesson
          </GoLink>
        </div>
      )}
      {!!lessons?.length && (
        <ul className="books">
          {lessons.map((l) => (
            <Book key={l.id} l={l} />
          ))}
        </ul>
      )}
    </div>
  )
}
