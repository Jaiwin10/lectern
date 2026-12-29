import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { errorText } from '../../api'
import { phones, type PhoneStatus } from '../../phones'
import { Pit } from '../Pit'
import { Roll } from '../Roll'

const plain = (url: string) => url.replace(/^https?:\/\//, '')

function Qr({ rows, label }: { rows: string[]; label: string }) {
  const n = rows.length
  const d = rows.map((r, y) => [...r].map((c, x) => (c === '1' ? `M${x} ${y}h1v1h-1z` : '')).join('')).join('')
  return <svg className="qr" viewBox={`-3 -3 ${n + 6} ${n + 6}`} role="img" aria-label={label} shapeRendering="crispEdges"><rect x="-3" y="-3" width={n + 6} height={n + 6} rx="3" fill="#fff" /><path d={d} fill="#1b0206" /></svg>
}

/** Open a quiz for students' phones, watch answers arrive, and close it. */
export function Phones({ quizId, title, locked, onUsed, onAnswers }: {
  quizId: string
  title: string
  locked: boolean
  /** The quiz was opened, which locks its questions. */
  onUsed: () => void
  onAnswers: () => void
}) {
  const [s, setS] = useState<PhoneStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [board, setBoard] = useState(false)
  const seen = useRef<number | null>(null)
  const tell = useRef(onAnswers)
  tell.current = onAnswers

  const take = useCallback((next: PhoneStatus) => {
    if (seen.current !== null && next.answered !== seen.current) tell.current()
    seen.current = next.answered
    setS(next)
  }, [])
  useEffect(() => { phones.status(quizId).then(take, (e) => setError(errorText(e))) }, [quizId, take])
  const open = !!s?.open
  useEffect(() => {
    if (!open) return
    const t = window.setInterval(() => { if (!document.hidden) phones.status(quizId).then((n) => { take(n); setError(null) }, (e) => setError(errorText(e))) }, 2000)
    return () => window.clearInterval(t)
  }, [open, quizId, take])
  const act = async (fn: () => Promise<PhoneStatus>, after?: () => void) => {
    setBusy(true)
    setError(null)
    try { take(await fn()); after?.() } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const close = () => act(() => phones.close(quizId), () => { setBoard(false); onAnswers() })
  const count = s?.answered ?? 0
  const people = `${count === 1 ? 'student has' : 'students have'} answered`

  return (
    <section className={`phones ${open ? 'on' : ''}`} data-ground="red">
      {count > 0 && <Pit wrong={count} answers={count} dark label={`${count} ${people} on a phone`} />}
      <div className="phones-say">
        {open && s?.url ? (
          <>
            <h2 className="big">Scan it, or go to</h2>
            <p className="join-at"><span>{plain(s.address!)}</span> <b className="code">{s.code}</b></p>
            <p className="phones-n" aria-live="polite"><b><Roll value={count} /></b> {people}</p>
            <div className="actions">
              <button className="btn large" onClick={() => setBoard(true)}>Show it to the class</button>
              <button className="btn large" disabled={busy} onClick={close}>Close the quiz</button>
            </div>
          </>
        ) : (
          <>
            <h2 className="big">{s?.used ? 'Phones are closed' : 'Let students answer on their phones'}</h2>
            <p>{s?.used
              ? `${count} ${people} this way.${count ? ' They can now see the right answers.' : ''}`
              : 'They scan a code on the same Wi-Fi as this computer. No app, no sign-in, no names. Opening it locks the questions.'}</p>
            <div className="actions">
              <button className="btn large" disabled={busy || locked || !s} onClick={() => act(() => phones.open(quizId), onUsed)}>{busy ? 'Opening…' : s?.used ? 'Open it again' : 'Open the quiz on phones'}</button>
            </div>
          </>
        )}
        {s?.used && open && (
          <label className="switch"><input type="checkbox" checked={s.show_answers} disabled={busy} onChange={(e) => act(() => phones.showAnswers(quizId, e.target.checked))} /><span aria-hidden="true" />{s.show_answers ? 'Each student sees the answers after sending' : 'Answers stay hidden until you close the quiz'}</label>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      {open && s?.qr && <Qr rows={s.qr} label={`QR code for ${s.url}`} />}
      {board && open && s && createPortal(<Board s={s} title={title} count={count} people={people} busy={busy} onShut={() => setBoard(false)} onClose={close} />, document.body)}
    </section>
  )
}

/** For the projector: nothing but how to join and how many have answered. It never shows results. */
function Board({ s, title, count, people, busy, onShut, onClose }: { s: PhoneStatus; title: string; count: number; people: string; busy: boolean; onShut: () => void; onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const shut = useRef(onShut)
  shut.current = onShut
  useEffect(() => {
    const root = document.getElementById('root')!
    const was = document.activeElement as HTMLElement | null
    root.inert = true
    document.documentElement.style.overflow = 'hidden'
    box.current?.focus()
    document.documentElement.requestFullscreen?.().catch(() => undefined)
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') shut.current() }
    // Leaving full screen with Escape doesn't send the key, so watch for that too.
    const full = () => { if (!document.fullscreenElement) shut.current() }
    addEventListener('keydown', key)
    document.addEventListener('fullscreenchange', full)
    return () => {
      removeEventListener('keydown', key)
      document.removeEventListener('fullscreenchange', full)
      root.inert = false
      document.documentElement.style.overflow = ''
      if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined)
      was?.focus()
    }
  }, [])
  return (
    <div className="board" data-ground="red" role="dialog" aria-modal="true" aria-label="Join screen for the class" tabIndex={-1} ref={box}>
      {count > 0 && <Pit wrong={count} answers={count} dark label={`${count} ${people}`} />}
      <div className="board-in">
        <div>
          <p className="board-t">{title}</p>
          <p className="board-at">Scan the code, or go to<b>{plain(s.address!)}</b></p>
          <p className="board-code" aria-label={`Code ${s.code}`}>{[...s.code!].map((c, i) => <i key={i}>{c}</i>)}</p>
          <p className="board-n" aria-live="polite"><b><Roll value={count} /></b> {people}</p>
        </div>
        {s.qr && <Qr rows={s.qr} label={`QR code for ${s.url}`} />}
      </div>
      <div className="board-go"><button className="btn" onClick={onShut}>Back to Lectern</button><button className="btn" disabled={busy} onClick={onClose}>Close the quiz</button></div>
    </div>
  )
}
