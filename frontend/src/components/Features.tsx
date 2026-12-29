import { useRef, useState } from 'react'
import cover from '../assets/pdf-cover.webp'
import handout from '../assets/pdf-handout.webp'
import inside from '../assets/pdf-lesson.webp'
import { Icon } from './Icon'
import { Pill } from './Pill'
import { Pit } from './Pit'
import { Roll } from './Roll'

/** Each part of the loop is its own object, with its own ground and its own thing to do. */
export function Features() {
  return (
    <section className="feats" aria-label="What happens in class">
      <Ask />
      <Scan />
      <See />
      <Repair />
      <Print />
    </section>
  )
}

const ASK = [
  { t: 'Glucose', say: 'Other mistake. Lectern won’t force a meaning onto it.' },
  { t: 'Carbon dioxide', say: 'This counts towards one wrong idea: oxygen comes from carbon dioxide.', hit: true },
  { t: 'Water', say: 'Right. Nothing to repair here.', right: true },
  { t: 'Chlorophyll', say: 'Other mistake. Lectern won’t force a meaning onto it.' },
]
function Ask() {
  const [at, setAt] = useState<number | null>(null)
  return (
    <article className="feat ask">
      <h2 className="big">Ask questions that reveal the mistake</h2>
      <p className="feat-q">A plant gives out oxygen. Which molecule was that oxygen part of?</p>
      <div className="ask-row" role="group" aria-label="Answers">
        {ASK.map((o, i) => (
          <button key={o.t} type="button" aria-pressed={at === i} onClick={() => setAt(i)}>
            <span className="bubble" aria-hidden="true">{'ABCD'[i]}</span>{o.t}
          </button>
        ))}
      </div>
      <p className={`ask-say ${at === null ? 'idle' : ''}`} aria-live="polite" key={at}>{at === null ? 'Answer it. Every choice tells Lectern something different.' : ASK[at].say}</p>
    </article>
  )
}

const SLIPS = [
  { full: 'A', faint: 'C', note: 'A is dark, C is half rubbed out.' },
  { full: 'B', faint: 'D', note: 'Two marks, and one is crossed.' },
  { full: '', faint: 'B', note: 'Only a faint line at B.' },
]
function Scan() {
  const [n, setN] = useState(0)
  const [said, setSaid] = useState<string | null>(null)
  const s = SLIPS[n % SLIPS.length]
  const choose = (k: string) => { setSaid(k === '0' ? 'Counted as blank.' : `Counted as ${k}.`); setN(n + 1) }
  return (
    <article className="feat scan" data-ground="night">
      <h2 className="big">Photograph the paper, settle the smudges</h2>
      <div className="slip-demo" key={n} role="img" aria-label={`A marked answer row. ${s.note}`}>
        {['A', 'B', 'C', 'D'].map((k) => (
          <svg key={k} viewBox="0 0 60 60">
            <circle cx="30" cy="30" r="23" fill="none" stroke="#3c2a2e" strokeWidth="2" />
            {s.full === k && <path d="M14 24 44 14M12 32 48 20M13 39 49 27M17 45 48 35M24 50 45 43" stroke="#1d1114" strokeWidth="7" strokeLinecap="round" />}
            {s.faint === k && <path d="M17 26 42 18M15 35 46 26M20 44 44 36" stroke="#1d1114" strokeOpacity=".38" strokeWidth="4" strokeLinecap="round" />}
            {s.full !== k && s.faint !== k && <text x="30" y="37" textAnchor="middle" fontSize="19" fontWeight="600" fill="#3c2a2e">{k}</text>}
          </svg>
        ))}
      </div>
      <div className="keys-row" role="group" aria-label="What did they mean?">
        {['A', 'B', 'C', 'D'].map((k) => <button key={k} type="button" className="key" onClick={() => choose(k)}>{k}</button>)}
        <button type="button" className="key wide-key" onClick={() => choose('0')}>Blank</button>
      </div>
      <p aria-live="polite">{said ?? 'You decide what they meant. Photos never go to an AI.'}</p>
    </article>
  )
}

const QUIZ = { first: { wrong: 25, answers: 64 }, second: { wrong: 9, answers: 60 } }
function See() {
  const [second, setSecond] = useState(false)
  const c = second ? QUIZ.second : QUIZ.first
  return (
    <article className="feat see" data-ground="red">
      <Pit dark wrong={c.wrong} answers={c.answers} label={`${c.wrong} of ${c.answers} answers showed the wrong idea`} />
      <div className="see-say">
        <h2 className="big">See what didn’t land</h2>
        <p>One bubble is one answer. Solid ones said plants get their food from soil.</p>
        <p className="see-n"><b><Roll value={c.wrong} /></b> of {c.answers} answers</p>
        <Pill aria-label="Which quiz to show" className="on-glass">
          <button type="button" aria-pressed={!second} onClick={() => setSecond(false)}>First quiz</button>
          <button type="button" aria-pressed={second} onClick={() => setSecond(true)}>After the repair</button>
        </Pill>
        <p className="small">Example numbers</p>
      </div>
    </article>
  )
}

function Repair() {
  const [at, setAt] = useState(50)
  const box = useRef<HTMLDivElement>(null)
  const drag = (e: React.PointerEvent) => {
    const r = box.current!.getBoundingClientRect()
    setAt(Math.max(4, Math.min(96, ((e.clientX - r.left) / r.width) * 100)))
  }
  return (
    <article className="feat repair">
      <h2 className="big">Repair the passage, not the whole lesson</h2>
      <div
        className="wipe" ref={box} style={{ '--at': `${at}%` } as React.CSSProperties} data-cursor="Drag"
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag(e) }}
        onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) drag(e) }}
      >
        <p className="wipe-a"><b>Taught</b>Plants take in carbon dioxide and give out oxygen, which is why we say they clean the air.</p>
        <p className="wipe-b" data-ground="red"><b>Repaired</b>Plants split water using light. The oxygen they give out comes from that water, not the carbon dioxide.</p>
        <span className="wipe-h" aria-hidden="true"><Icon name="sides" size={22} /></span>
        <input type="range" min={4} max={96} value={at} aria-label="Slide between the taught and the repaired passage" onChange={(e) => setAt(Number(e.target.value))} />
      </div>
    </article>
  )
}

const PAGES = [
  { name: 'Cover', src: cover, say: 'Every bubble is a section, sized by its minutes.', alt: 'Dark red cover titled Photosynthesis, with a bubble for each section' },
  { name: 'Teacher', src: inside, say: 'Notes, answer key, checks and sources, set for reading.', alt: 'A lesson page with minutes in a bubble beside each heading' },
  { name: 'Student', src: handout, say: 'The same lesson with room to write and no answers.', alt: 'A handout page with ruled lines for answers' },
]
function Print() {
  const [at, setAt] = useState(0)
  return (
    <article className="feat print-f">
      <div className="print-say">
        <h2 className="big">Hand it out as a finished PDF</h2>
        <p>Any topic you teach, designed and ready to print.</p>
        <Pill aria-label="Which page to show">
          {PAGES.map((p, i) => <button key={p.name} type="button" aria-pressed={at === i} onClick={() => setAt(i)}>{p.name}</button>)}
        </Pill>
        <p aria-live="polite">{PAGES[at].say}</p>
      </div>
      <div className="fan">
        {PAGES.map((p, i) => (
          <img key={p.name} src={p.src} alt={i === at ? p.alt : ''} width={640} height={906} loading="lazy" data-cursor={i === at ? undefined : 'Bring forward'} onClick={() => setAt(i)}
            style={{ '--d': (i - at + PAGES.length) % PAGES.length } as React.CSSProperties} />
        ))}
      </div>
    </article>
  )
}
