import { useState } from 'react'
import { GoLink } from '../fx/go'
import type { LessonSummary } from '../types'
import { ago, lessonState } from '../util'

/** An index in large type. A row opens under the pointer, or on focus, to show what it teaches. */
export function LessonIndex({ lessons }: { lessons: LessonSummary[] }) {
  return (
    <ul className="index">
      {lessons.map((l) => {
        const st = lessonState(l)
        return (
          <li key={l.id}>
            <GoLink to={`/lessons/${l.id}`} className="grid" data-cursor="Open" onClick={(e) => { (e.currentTarget.querySelector('.index-t') as HTMLElement).style.viewTransitionName = 'lesson-title' }}>
              <span className="index-t">{l.title}</span>
              <span className="index-s"><b className={st.tone === 'bad' ? 'bad-text' : ''}>{st.label}</b><br />{ago(l.updated_at)}</span>
              <span className="index-o"><span>{l.objective}</span></span>
            </GoLink>
          </li>
        )
      })}
    </ul>
  )
}

export function Library({ lessons }: { lessons: LessonSummary[] | null }) {
  const [q, setQ] = useState('')
  const shown = lessons?.filter((l) => `${l.title} ${l.objective}`.toLowerCase().includes(q.trim().toLowerCase()))
  return (
    <>
      <header className="grid page-top">
        <h1 className="mega">Lessons</h1>
        {!!lessons && lessons.length > 3 && (
          <div className="finder">
            <label htmlFor="finder">Find a lesson</label>
            <input id="finder" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="photosynthesis" />
          </div>
        )}
      </header>
      {lessons === null && <p className="grid"><span className="muted">Loading your lessons…</span></p>}
      {lessons?.length === 0 && (
        <div className="grid"><div className="empty">
          <h2>No lessons yet</h2>
          <p>Every lesson you write is kept here, with all its versions.</p>
          <GoLink to="/new" className="btn primary">Write a lesson</GoLink>
        </div></div>
      )}
      {!!lessons?.length && shown?.length === 0 && (
        <div className="grid"><div className="empty">
          <h2>Nothing matches “{q.trim()}”</h2>
          <p>Search looks at titles and objectives.</p>
          <button className="btn primary" onClick={() => setQ('')}>Clear search</button>
        </div></div>
      )}
      {!!shown?.length && <LessonIndex lessons={shown} />}
    </>
  )
}
