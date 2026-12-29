import { useCallback, useEffect, useState } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api'
import { Footer, Home } from './components/Home'
import { LessonPage } from './components/LessonPage'
import { Library } from './components/Library'
import { Loader } from './components/Loader'
import { Nav } from './components/Nav'
import { NewLesson } from './components/NewLesson'
import { Pen } from './components/Pen'
import { SampleResults } from './components/SampleResults'
import { GoLink } from './fx/go'
import type { LessonSummary, ServerStatus } from './types'

export default function App() {
  const [lessons, setLessons] = useState<LessonSummary[] | null>(null)
  const [status, setStatus] = useState<ServerStatus | null>(null)
  const { pathname } = useLocation()

  const refresh = useCallback(() => {
    api.lessons().then(setLessons, () => setLessons((prev) => prev ?? []))
  }, [])

  useEffect(() => {
    refresh()
    api.status().then(setStatus, () => setStatus(null))
  }, [refresh])

  return (
    <>
      <Loader />
      <Pen />
      <Nav />
      <main>
        <Routes>
          <Route path="/" element={<Home lessons={lessons} status={status} />} />
          <Route path="/new" element={<NewLesson status={status} onCreated={refresh} />} />
          <Route path="/lessons" element={<Library lessons={lessons} />} />
          <Route path="/lessons/:id/:tab?" element={<LessonPage lessons={lessons} onChanged={refresh} />} />
          <Route path="/sample" element={<SampleResults />} />
          <Route
            path="*"
            element={
              <div className="page empty">
                <h1 className="title">This page isn’t in the book</h1>
                <p>The address may be mistyped, or the lesson was deleted.</p>
                <GoLink to="/lessons" className="btn primary">
                  Open your lessons
                </GoLink>
              </div>
            }
          />
        </Routes>
      </main>
      {pathname !== '/' && <Footer status={status} />}
    </>
  )
}
