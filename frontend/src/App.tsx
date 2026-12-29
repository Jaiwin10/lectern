import { useCallback, useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { api } from './api'
import { Cursor } from './components/Cursor'
import { Home } from './components/Home'
import { LessonPage } from './components/LessonPage'
import { Library } from './components/Library'
import { Loader } from './components/Loader'
import { Footer, Nav } from './components/Nav'
import { Sample } from './components/Sample'
import { ClassesPage } from './components/ClassesPage'
import { CoursesPage } from './components/Courses'
import { whoAmI, type Me } from './account'
import { SignIn } from './components/SignIn'
import { GoLink } from './fx/go'
import type { LessonSummary, ServerStatus } from './types'

export default function App() {
  const [lessons, setLessons] = useState<LessonSummary[] | null>(null)
  const [status, setStatus] = useState<ServerStatus | null>(null)

  const [me, setMe] = useState<Me | null>(null)
  // An older server has no accounts, and one that can't be reached shows its own message on each page.
  useEffect(() => { whoAmI().then(setMe, () => setMe({ enabled: false, user: null })) }, [])
  const inside = !!me && (!me.enabled || !!me.user)

  const refresh = useCallback(() => {
    api.lessons().then(setLessons, () => setLessons((prev) => prev ?? []))
  }, [])

  useEffect(() => {
    if (!inside) return
    refresh()
    api.status().then(setStatus, () => setStatus(null))
  }, [refresh, inside])

  // The loader stays the first child in every case, so signing in doesn't cut its opening short.
  if (!me) return <><Loader />{null}</>
  if (!inside) return <><Loader /><Cursor /><main><SignIn /></main></>

  const home = <Home lessons={lessons} status={status} onCreated={refresh} />
  return (
    <>
      <Loader />
      <Cursor />
      <Nav user={me.user} />
      <main>
        <Routes>
          <Route path="/" element={home} />
          <Route path="/new" element={home} />
          <Route path="/lessons" element={<Library lessons={lessons} />} />
          <Route path="/lessons/:id/:tab?" element={<LessonPage lessons={lessons} onChanged={refresh} />} />
          <Route path="/classes/:id?" element={<ClassesPage />} />
          <Route path="/courses/:id?" element={<CoursesPage status={status} />} />
          <Route path="/sample" element={<Sample />} />
          <Route
            path="*"
            element={
              <div className="page empty">
                <h1 className="title">There is no page here</h1>
                <p>The address may be mistyped, or the lesson was deleted.</p>
                <GoLink to="/lessons" className="btn primary">
                  Open your lessons
                </GoLink>
              </div>
            }
          />
        </Routes>
      </main>
      <Footer status={status} />
    </>
  )
}
