import { useState } from 'react'

const STEPS = [
  {
    name: 'Write',
    line: 'A lesson with a source on every fact',
    show: <p className="w-prose">Leaves take in carbon dioxide through small pores called stomata <sup>S1</sup>. Chlorophyll absorbs mostly red and blue light <sup>S2</sup>.</p>,
  },
  {
    name: 'Ask',
    line: 'Five questions, built around the mistakes students make',
    show: (
      <ol className="w-opts" type="A">
        <li>From the water</li>
        <li className="on">From the carbon dioxide</li>
        <li>From the soil</li>
        <li>From the air</li>
      </ol>
    ),
  },
  {
    name: 'Scan',
    line: 'Photograph the paper. You settle anything unclear',
    show: (
      <div className="w-marks">
        {['A', 'B', 'C', 'D'].map((k) => <span key={k} className={k === 'B' ? 'full' : k === 'C' ? 'faint' : ''}>{k}</span>)}
        <em>Is this B or C?</em>
      </div>
    ),
  },
  {
    name: 'See',
    line: 'What didn’t land, in plain counts',
    show: (
      <div className="w-dots">
        <b>25</b> of 64 answers
        <div>{Array.from({ length: 64 }, (_, i) => <i key={i} className={i < 25 ? 'on' : ''} />)}</div>
      </div>
    ),
  },
  {
    name: 'Repair',
    line: 'The linked passage, rewritten and checked',
    show: <p className="w-prose"><s>Plants take in carbon dioxide and give out oxygen.</s> <ins>The oxygen comes from the water.</ins></p>,
  },
]

/** The loop as five panes of glass. The one you choose clears. */
export function Walk() {
  const [at, setAt] = useState(0)
  return (
    <section className="walk" aria-labelledby="walk-h">
      <div className="grid"><h2 id="walk-h" className="big">Teach it, test it, fix what didn’t land</h2></div>
      <div className="walk-row">
        {STEPS.map((s, i) => (
          <div key={s.name} className={`walk-p ${i === at ? 'open' : ''}`} style={{ '--i': i } as React.CSSProperties} onPointerEnter={(e) => e.pointerType === 'mouse' && setAt(i)}>
            <button type="button" aria-expanded={i === at} onClick={() => setAt(i)} onFocus={() => setAt(i)}>
              <span className="walk-n">{s.name}</span>
              <span className="walk-l">{s.line}</span>
            </button>
            <div className="walk-show" aria-hidden={i !== at}>{s.show}</div>
          </div>
        ))}
      </div>
    </section>
  )
}
