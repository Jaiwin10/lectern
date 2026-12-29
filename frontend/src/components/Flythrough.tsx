import { useEffect, useRef } from 'react'
import { useCalm } from '../fx/motion'
import { Icon } from './Icon'

const SHEETS = [
  {
    title: 'It reads before it writes',
    text: 'Web pages, books and videos are collected first, and each publisher is rated for reliability.',
    show: (
      <ul className="fly-rows">
        <li><b>S1</b><span>Encyclopaedia entry</span><em>Established reference</em></li>
        <li><b>S2</b><span>University course notes</span><em>Official or standard</em></li>
        <li><b>S3</b><span>Personal blog post</span><em>User content</em></li>
      </ul>
    ),
  },
  {
    title: 'Every fact carries its source',
    text: 'The draft is timed section by section, and each claim links to the page it came from.',
    show: (
      <p className="fly-prose">
        Leaves take in carbon dioxide through small pores called stomata <sup>S1</sup>. Chlorophyll absorbs light, mostly red and blue <sup>S2</sup>.
      </p>
    ),
  },
  {
    title: 'Two reviewers, kept apart',
    text: 'One checks the facts against the sources. The other checks the teaching, and never sees the first report.',
    show: (
      <ul className="fly-checks">
        <li><Icon name="check" /> Stomata let carbon dioxide in <em>Supported</em></li>
        <li><Icon name="alert" /> Oxygen comes from carbon dioxide <em>Misleading</em></li>
        <li><Icon name="alert" /> The activity has no written answer <em>Practice</em></li>
      </ul>
    ),
  },
  {
    title: 'You hold the pen',
    text: 'Each fix is shown in place. Apply it, let AI rework it, or dismiss it. Every version is kept.',
    show: (
      <p className="fly-prose">
        <s>Plants take in carbon dioxide and give out oxygen.</s> <ins>That oxygen comes from water, not from the carbon dioxide.</ins>
      </p>
    ),
  },
]
const GAP = 1300

/** Scrolling flies the camera through the four pages. Without motion they simply stack. */
export function Flythrough() {
  const calm = useCalm()
  const box = useRef<HTMLElement>(null)

  useEffect(() => {
    const el = box.current
    if (!el || calm) return
    const sheets = [...el.querySelectorAll<HTMLElement>('.fly-sheet')]
    let raf = 0
    const place = () => {
      raf = 0
      const r = el.getBoundingClientRect()
      const raw = Math.max(0, Math.min(1, -r.top / (r.height - innerHeight))) * (SHEETS.length - 1)
      // Rest on each page, then travel to the next.
      const i = Math.min(Math.floor(raw), SHEETS.length - 2)
      const f = Math.max(0, Math.min(1, (raw - i - 0.22) / 0.56))
      const p = i + f * f * (3 - 2 * f)
      const side = innerWidth < 760 ? 60 : 420
      sheets.forEach((s, n) => {
        const d = p - n
        const z = d * GAP
        const x = (n % 2 ? 1 : -1) * side * -d
        s.style.transform = `translate(-50%,-50%) translate3d(${x}px,${-d * 70}px,${z}px) rotateY(${d * (n % 2 ? 16 : -16)}deg)`
        s.style.opacity = String(z > 0 ? Math.max(0, 1 - z / 620) : 1)
        s.style.setProperty('--fog', String(Math.min(0.96, Math.max(0, -z / (GAP * 1.7)))))
        s.style.visibility = z > 620 ? 'hidden' : 'visible'
      })
    }
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(place) }
    place()
    addEventListener('scroll', onScroll, { passive: true })
    addEventListener('resize', onScroll)
    return () => {
      cancelAnimationFrame(raf)
      removeEventListener('scroll', onScroll)
      removeEventListener('resize', onScroll)
      sheets.forEach((s) => s.removeAttribute('style'))
    }
  }, [calm])

  return (
    <section className={`fly cloth ${calm ? 'flat' : ''}`} ref={box} data-ground="red" aria-label="How Lectern works">
      <div className="fly-view">
        <div className="fly-scene">
          {SHEETS.map((s) => (
            <article className="fly-sheet" key={s.title} data-ground="white">
              <h2>{s.title}</h2>
              <p>{s.text}</p>
              {s.show}
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
