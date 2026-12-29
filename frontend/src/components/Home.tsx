import { useEffect, useRef, useState } from 'react'
import { ClothCover } from '../fx/cloth'
import { GoLink } from '../fx/go'
import { useCalm } from '../fx/motion'
import { drawText } from '../fx/words'
import type { LessonSummary, ServerStatus } from '../types'
import { Carousel } from './Carousel'
import { Flythrough } from './Flythrough'
import { Mark } from './Logo'
import { MotionSwitch } from './Nav'

/** The cover. Moving over it opens a liquid hole onto the marked-up page below. */
function Cover({ hasLessons }: { hasLessons: boolean }) {
  const calm = useCalm()
  const box = useRef<HTMLElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [live, setLive] = useState(false)

  useEffect(() => {
    const el = box.current
    const c = canvas.current
    if (!el || !c) return
    let cloth: ClothCover
    try {
      cloth = new ClothCover(
        c,
        (ctx) => {
          const r = el.getBoundingClientRect()
          el.querySelectorAll('[data-foil]').forEach((n) => drawText(ctx, n, r.left, r.top, '#fff'))
        },
        calm,
      )
    } catch {
      setLive(false)
      return
    }
    let dead = false
    const fit = () => !dead && cloth.resize()
    document.fonts.ready.then(() => {
      if (dead) return
      fit()
      setLive(true)
      seen.observe(el)
    })
    const ro = new ResizeObserver(fit)
    ro.observe(el)
    const seen = new IntersectionObserver(([e]) => cloth.play(e.isIntersecting))
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect()
      cloth.point(e.clientX - r.left, e.clientY - r.top)
    }
    el.addEventListener('pointermove', move, { passive: true })
    return () => {
      dead = true
      cloth.play(false)
      ro.disconnect()
      seen.disconnect()
      el.removeEventListener('pointermove', move)
    }
  }, [calm, hasLessons])

  return (
    <section className={`cover cloth ${live ? 'live' : ''}`} ref={box} data-ground="red" data-noink>
      <div className="cover-under" aria-hidden="true">
        <div className="under-page">
          <p>
            Roots take in water and minerals from the soil. Leaves take in carbon dioxide through small pores called stomata <sup>S1</sup>.
          </p>
          <p>
            <s>Plants take in carbon dioxide and give out oxygen.</s> <ins>That oxygen comes from the water.</ins> Chlorophyll absorbs light,
            mostly red and blue, and the energy turns water and carbon dioxide into glucose <sup>S2</sup>.
          </p>
          <p>
            A young willow gains many kilograms in five years, yet the soil in its pot <mark>barely changes</mark>. Ask the class where the
            extra mass came from <sup>S1</sup>.
          </p>
          <p>
            In pairs, use counters to move each atom from the starting materials to the products. Then explain the change in one sentence.
          </p>
        </div>
      </div>
      <canvas ref={canvas} aria-hidden="true" />
      <div className="cover-text">
        <h1 data-foil>A lesson you can check line by line</h1>
        <p className="cover-sub" data-foil>
          Name a topic. Lectern writes the lesson, cites its sources, checks the facts and the teaching, and shows you every fix before anything
          changes.
        </p>
        <div className="cover-cta">
          <GoLink to="/new" className="btn cta">
            Write a lesson
          </GoLink>
          <GoLink to={hasLessons ? '/lessons' : '/sample'} className="btn deep">
            {hasLessons ? 'Open your lessons' : 'See sample results'}
          </GoLink>
        </div>
      </div>
    </section>
  )
}

export function Home({ lessons, status }: { lessons: LessonSummary[] | null; status: ServerStatus | null }) {
  return (
    <>
      <Cover hasLessons={!!lessons?.length} />
      <Flythrough />
      <section className="topics">
        <div className="wrap">
          <h2 className="display">Pick a book, start a lesson</h2>
          <p className="lede">Drag to spin the shelf. Each one fills in the form, and you can change every word.</p>
        </div>
        <Carousel />
      </section>
      <Footer status={status} />
    </>
  )
}

export function Footer({ status }: { status: ServerStatus | null }) {
  return (
    <footer className="foot cloth" data-ground="red">
      <div className="wrap foot-in">
        <div className="foot-brand">
          <Mark size={64} />
          <span>Lectern</span>
        </div>
        <nav aria-label="Footer">
          <GoLink to="/new">Write a lesson</GoLink>
          <GoLink to="/lessons">Your lessons</GoLink>
          <GoLink to="/sample">Sample results</GoLink>
        </nav>
        <div className="foot-info">
          {status && (
            <p>
              Writer: {status.llm.model}
              {status.llm.qc_model !== status.llm.model && <>. Reviewers: {status.llm.qc_model}</>}. Web: {status.research.web.split(' (')[0]}.
            </p>
          )}
          <MotionSwitch />
        </div>
      </div>
    </footer>
  )
}
