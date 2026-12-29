import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { errorText } from '../../api'
import { phones, type PhoneStatus, type SwapOutcome } from '../../phones'
import type { Classes } from '../ClassMenu'
import { boardWords, fill } from '../../board'
import { dirOf } from '../../join/words'
import { Pit } from '../Pit'
import { Roll } from '../Roll'

const plain = (url: string) => url.replace(/^https?:\/\//, '')

function Qr({ rows, label }: { rows: string[]; label: string }) {
  const n = rows.length
  const d = rows.map((r, y) => [...r].map((c, x) => (c === '1' ? `M${x} ${y}h1v1h-1z` : '')).join('')).join('')
  return <svg className="qr" viewBox={`-3 -3 ${n + 6} ${n + 6}`} role="img" aria-label={label} shapeRendering="crispEdges"><rect x="-3" y="-3" width={n + 6} height={n + 6} rx="3" fill="#fff" /><path d={d} fill="#1b0206" /></svg>
}

/** Open a quiz for students' phones, watch answers arrive, and close it. */
export function Phones({ quizId, title, language, locked, onUsed, onAnswers, classes }: {
  classes: Classes
  quizId: string
  title: string
  /** The class reads the full-screen view in the lesson's language. */
  language: string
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
    const now = next.answered + (next.swap?.answered ?? 0) / 10_000
    if (seen.current !== null && now !== seen.current) tell.current()
    seen.current = now
    setS(next)
  }, [])
  useEffect(() => { phones.status(quizId).then(take, (e) => setError(errorText(e))) }, [quizId, take])
  const open = !!s?.open
  const swap = s?.swap && s.swap.state !== 'done' ? s.swap : null
  const live = open || !!swap
  useEffect(() => {
    if (!live) return
    const t = window.setInterval(() => { if (!document.hidden) phones.status(quizId).then((n) => { take(n); setError(null) }, (e) => setError(errorText(e))) }, 2000)
    return () => window.clearInterval(t)
  }, [live, quizId, take])
  const act = async (fn: () => Promise<PhoneStatus>, after?: () => void) => {
    setBusy(true)
    setError(null)
    try { take(await fn()); after?.() } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const close = () => act(() => phones.close(quizId), () => { setBoard(false); onAnswers() })
  const teach = () => act(() => phones.swap(quizId), () => setBoard(true))
  const again = () => act(() => phones.swapTo(quizId, 'again'))
  const finish = () => act(() => phones.swapTo(quizId, 'done'), () => { setBoard(false); onAnswers() })
  const count = s?.answered ?? 0
  const filed = classes.list.find((c) => c.id === s?.class_id)?.name
  // Answers would land under the wrong class if the teacher switched here but not on the phones.
  const elsewhere = open && (s?.class_id ?? null) !== classes.id
  const people = `${count === 1 ? 'student has' : 'students have'} answered`

  return (
    <section className={`phones ${live ? 'on' : ''}`} data-ground="red">
      {count > 0 && <Pit wrong={count} answers={count} dark label={`${count} ${people} on a phone`} />}
      <div className="phones-say">
        {swap ? (
          <>
            <h2 className="big">{swap.state === 'talk' ? `${swap.groups} ${swap.groups === 1 ? 'pair is' : 'pairs are'} talking` : 'They’re trying again'}</h2>
            <p>{swap.state === 'talk'
              ? `${swap.both_ways === swap.groups ? 'In every pair, each student' : `In ${swap.both_ways} of them, each student`} explains something the other missed. Give them about four minutes.`
              : `Each student answers only the question a partner explained. ${swap.answered} of ${swap.asked} done, ${swap.right} now right.`}</p>
            <div className="actions">
              {swap.state === 'talk' && <button className="btn large" disabled={busy} onClick={again}>Ask them again</button>}
              {swap.state === 'again' && <button className="btn large" disabled={busy} onClick={finish}>Finish and show the answers</button>}
              <button className="btn large" onClick={() => setBoard(true)}>Show it to the class</button>
            </div>
          </>
        ) : open && s?.url ? (
          <>
            <h2 className="big">Scan it, or go to</h2>
            <p className="join-at"><span>{plain(s.address!)}</span> <b className="code">{s.code}</b></p>
            {elsewhere ? <p><b>Answers are going to {filed ?? 'no class'}.</b> <button className="btn" disabled={busy} onClick={() => act(() => phones.open(quizId, classes.id), onAnswers)}>Switch to {classes.name ?? 'no class'}</button></p> : filed && <p>Answers go to <b>{filed}</b>.</p>}
            <p className="phones-n" aria-live="polite"><b><Roll value={count} /></b> {people}</p>
            <div className="actions">
              <button className="btn large" onClick={() => setBoard(true)}>Show it to the class</button>
              {count > 1 && !s.show_answers && <button className="btn large" disabled={busy} onClick={teach}>Let them teach each other</button>}
              <button className="btn large" disabled={busy} onClick={close}>Close the quiz</button>
            </div>
          </>
        ) : (
          <>
            <h2 className="big">{s?.swap?.asked ? `After talking, ${s.swap.right} of ${s.swap.answered} got it right` : s?.used ? 'Phones are closed' : 'Let students answer on their phones'}</h2>
            <p>{s?.swap?.asked
              ? 'These students had missed the question their partner explained. They had just heard the answer, so a second quiz is the real test.'
              : s?.used
              ? `${count} ${people} this way.${count ? ' They can now see the right answers.' : ''}`
              : 'They scan a code on the same Wi-Fi as this computer. No app, no sign-in, no names. Opening it locks the questions.'}</p>
            <div className="actions">
              <button className="btn large" disabled={busy || locked || !s} onClick={() => act(() => phones.open(quizId, classes.id), onUsed)}>{busy ? 'Opening…' : s?.used ? 'Open it again' : 'Open the quiz on phones'}</button>
            </div>
          </>
        )}
        {s?.used && open && (
          <label className="switch"><input type="checkbox" checked={s.show_answers} disabled={busy} onChange={(e) => act(() => phones.showAnswers(quizId, e.target.checked))} /><span aria-hidden="true" />{s.show_answers ? 'Each student sees the answers after sending' : 'Answers stay hidden until you close the quiz'}</label>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      {open && s?.qr && <Qr rows={s.qr} label={`QR code for ${s.url}`} />}
      {board && swap && createPortal(<Talk language={language} swap={swap} busy={busy} onShut={() => setBoard(false)} onAgain={again} onDone={finish} />, document.body)}
      {board && open && s && createPortal(<Board language={language} s={s} title={title} count={count} people={people} busy={busy} onShut={() => setBoard(false)} onClose={close} onTeach={count > 1 && !s.show_answers ? teach : undefined} />, document.body)}
    </section>
  )
}

/** Takes over the screen, and gives it back. */
function useBoard(onShut: () => void) {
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
  return box
}

/** For the projector: nothing but how to join and how many have answered. It never shows results. */
function Board({ s, title, count, people, busy, onShut, onClose, onTeach, language }: { language: string; onTeach?: () => void; s: PhoneStatus; title: string; count: number; people: string; busy: boolean; onShut: () => void; onClose: () => void }) {
  const box = useBoard(onShut)
  const w = boardWords(language)
  return (
    <div className="board" data-ground="red" role="dialog" aria-modal="true" aria-label="Join screen for the class" tabIndex={-1} ref={box}>
      {count > 0 && <Pit wrong={count} answers={count} dark label={`${count} ${people}`} />}
      <div className="board-in" lang={language} dir={dirOf(language)}>
        <div>
          <p className="board-t">{title}</p>
          <p className="board-at">{w.scan}<b dir="ltr">{plain(s.address!)}</b></p>
          <p className="board-code" dir="ltr" aria-label={`Code ${s.code}`}>{[...s.code!].map((c, i) => <i key={i}>{c}</i>)}</p>
          <Count text={w.answered} n={count} />
        </div>
        {s.qr && <Qr rows={s.qr} label={`QR code for ${s.url}`} />}
      </div>
      <div className="board-go"><button className="btn" onClick={onShut}>Back to Lectern</button>{onTeach && <button className="btn" disabled={busy} onClick={onTeach}>Let them teach each other</button>}<button className="btn" disabled={busy} onClick={onClose}>Close the quiz</button></div>
    </div>
  )
}

/** "13 answered" with the number rolling, wherever the language puts it. */
function Count({ text, n }: { text: string; n: number }) {
  const [before, after] = text.split(/\{n\}|-1/)
  return <p className="board-n" aria-live="polite">{before}<b dir="ltr"><Roll value={n} /></b>{after}</p>
}

const clock = (from: number) => { const n = Math.max(0, Math.floor(Date.now() / 1000 - from)); return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}` }

/** For the projector while students teach each other. */
function Talk({ swap, busy, onShut, onAgain, onDone, language }: { language: string; swap: SwapOutcome; busy: boolean; onShut: () => void; onAgain: () => void; onDone: () => void }) {
  const box = useBoard(onShut)
  const w = boardWords(language)
  const [, tick] = useState(0)
  useEffect(() => { const t = window.setInterval(() => tick((n) => n + 1), 1000); return () => window.clearInterval(t) }, [])
  const talk = swap.state === 'talk'
  return (
    <div className="board" data-ground="red" role="dialog" aria-modal="true" aria-label="Instructions for the class" tabIndex={-1} ref={box}>
      {!talk && swap.answered > 0 && <Pit wrong={swap.answered} answers={swap.answered} dark label={`${swap.answered} have answered again`} />}
      <div className="board-in" lang={language} dir={dirOf(language)}>
        {talk ? (
          <div className="talk">
            <h2>{w.find}</h2>
            <ol><li><i>1</i>{w.explain}</li><li><i>2</i>{w.listen}</li><li><i>3</i>{w.ask}</li></ol>
          </div>
        ) : (
          <div className="talk"><h2>{w.again}</h2><Count text={fill(w.done, { all: swap.asked, n: -1 })} n={swap.answered} /></div>
        )}
        {talk && <p className="talk-clock" role="timer" dir="ltr"><b>{clock(swap.started_at)}</b></p>}
      </div>
      <div className="board-go"><button className="btn" onClick={onShut}>Back to Lectern</button>{talk ? <button className="btn" disabled={busy} onClick={onAgain}>Ask them again</button> : <button className="btn" disabled={busy} onClick={onDone}>Finish and show the answers</button>}</div>
    </div>
  )
}
