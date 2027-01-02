import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { Mark } from '../components/Logo'
import { type Chosen, type Key, Refused, type View, look, send, sendAgain, store } from './api'
import { dirOf, fill, wordsFor } from './words'

const Markdown = lazy(() => import('../components/Markdown').then((m) => ({ default: m.Markdown })))
/** Equations and code need the big renderer; everything else is plain text and loads at once. */
const Text = ({ children }: { children: string }) =>
  /\$[^$]+\$|`[^`]+`/.test(children)
    ? <span className="rich"><Suspense fallback={children}><Markdown text={children} sources={{}} /></Suspense></span>
    : <>{children}</>

const codeIn = () => decodeURIComponent(location.pathname.slice(1)).toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6)

export function Join() {
  const [code, setCode] = useState(codeIn)
  const [view, setView] = useState<View | null>(null)
  const [trouble, setTrouble] = useState<'' | 'offline' | 'noCode'>('')
  const w = wordsFor(view?.language ?? navigator.language)

  const load = useCallback(async (c: string) => {
    try {
      const v = await look(c)
      setView(v)
      setTrouble('')
      if (location.pathname !== `/${c}`) history.replaceState(null, '', `/${c}`)
    } catch (e) {
      setTrouble(e instanceof Refused && e.status === 404 ? 'noCode' : 'offline')
    }
  }, [])
  useEffect(() => { if (code.length === 6) load(code) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!view) return
    document.documentElement.lang = view.language
    document.documentElement.dir = dirOf(view.language)
    document.title = view.title
  }, [view])
  // Once sent, wait for the teacher to close the quiz.
  const waiting = !!view?.sent && !view.key
  useEffect(() => {
    if (!waiting) return
    const t = setInterval(() => { if (!document.hidden) load(code) }, 3000)
    const back = () => { if (!document.hidden) load(code) }
    document.addEventListener('visibilitychange', back)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', back) }
  }, [waiting, code, load])

  return (
    <div className="phone">
      <header><Mark size={24} /><span>{view?.title ?? 'Lectern'}</span></header>
      {!view ? (
        <Enter code={code} setCode={setCode} onGo={() => load(code)} trouble={trouble && w[trouble]} w={w} />
      ) : view.key && view.answers ? (
        <Shown view={view} w={w} />
      ) : view.swap ? (
        <Swap key={view.swap.state} code={code} view={view} swap={view.swap} onView={setView} w={w} />
      ) : view.sent ? (
        <section className="say-it" role="status"><i className="sent-ball" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 12.5 10 17.5 19.5 7" /></svg></i><h1>{w.sent}</h1><p>{w.wait}</p></section>
      ) : !view.open ? (
        <section className="say-it"><h1>{w.closed}</h1><p>{w.closedMore}</p></section>
      ) : (
        <Quiz code={code} view={view} onView={setView} w={w} />
      )}
    </div>
  )
}

type W = ReturnType<typeof wordsFor>

function Enter({ code, setCode, onGo, trouble, w }: { code: string; setCode: (c: string) => void; onGo: () => Promise<void>; trouble: string; w: W }) {
  const [busy, setBusy] = useState(false)
  return (
    <form className="enter" onSubmit={async (e) => { e.preventDefault(); if (code.length < 6) return; setBusy(true); await onGo(); setBusy(false) }}>
      <label htmlFor="code"><h1>{w.code}</h1></label>
      <div className="code-box">
        <input id="code" value={code} maxLength={12} autoComplete="off" autoCapitalize="characters" autoCorrect="off" spellCheck={false} inputMode="text"
          onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6))} />
        <span aria-hidden="true">{Array.from({ length: 6 }, (_, i) => <i key={i} className={code[i] ? 'on' : i === code.length ? 'next' : ''}>{code[i] ?? ''}</i>)}</span>
      </div>
      {trouble && <p className="oops" role="alert">{trouble}</p>}
      <button className="go" disabled={code.length < 6 || busy}>{w.open}</button>
      <p className="quiet">{w.private} <a href="/privacy">Privacy</a></p>
    </form>
  )
}

function Pick({ q, label, chosen, onPick, head }: { q: View['questions'][number]; label: string; chosen: Key | null; onPick: (k: Key) => void; head?: React.RefObject<HTMLHeadingElement> }) {
  return (
    <fieldset>
      <legend><small>{label}</small><h1 ref={head} tabIndex={-1}><Text>{q.text}</Text></h1></legend>
      {q.options.map((o) => (
        <label key={o.key} className="pick" onPointerDown={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          e.currentTarget.style.setProperty('--x', `${e.clientX - r.left}px`)
          e.currentTarget.style.setProperty('--y', `${e.clientY - r.top}px`)
        }}>
          <input type="radio" name={q.id} checked={chosen === o.key} onChange={() => onPick(o.key)} />
          <b>{o.key}</b><span><Text>{o.text}</Text></span>
        </label>
      ))}
    </fieldset>
  )
}

function Quiz({ code, view, onView, w }: { code: string; view: View; onView: (v: View) => void; w: W }) {
  const saved = `lectern:quiz:${code}`
  const all = view.questions.length
  const [chosen, setChosen] = useState<Chosen>(() => {
    try { return JSON.parse(store.get(saved) ?? '{}') } catch { return {} }
  })
  const [at, setAt] = useState(0) // `all` is the last look before sending
  const [back, setBack] = useState(false)
  const [busy, setBusy] = useState(false)
  const [oops, setOops] = useState('')
  const head = useRef<HTMLHeadingElement>(null)
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    head.current?.focus({ preventScroll: true })
    scrollTo({ top: 0 })
  }, [at])

  const pick = (id: string, key: Key | null) => setChosen((c) => {
    const next = { ...c, [id]: key }
    store.set(saved, JSON.stringify(next))
    return next
  })
  const move = (n: number) => { setOops(''); setBack(n < at); setAt(n) }
  const submit = async () => {
    if (!Object.values(chosen).some(Boolean)) return setOops(w.need)
    setBusy(true)
    setOops('')
    try {
      const v = await send(code, chosen)
      store.set(saved, null)
      onView(v)
    } catch (e) {
      if (e instanceof Refused && e.status === 409) onView({ ...view, open: false })
      else setOops(w.offline)
      setBusy(false)
    }
  }
  const q = view.questions[at]
  const left = view.questions.filter((x) => !chosen[x.id]).length

  return (
    <>
      <nav className="track">
        {view.questions.map((x, i) => (
          <button key={x.id} type="button" className={chosen[x.id] ? 'done' : ''} aria-current={i === at ? 'step' : undefined} aria-label={fill(w.question, { n: i + 1, all })} onClick={() => move(i)}>{i + 1}</button>
        ))}
      </nav>
      {q ? (
        <section className={`ask-one ${back ? 'back' : ''}`} key={q.id}>
          <Pick q={q} label={fill(w.question, { n: at + 1, all })} chosen={chosen[q.id] ?? null} onPick={(k) => pick(q.id, k)} head={head} />
        </section>
      ) : (
        <section className={`ask-one ${back ? 'back' : ''}`} key="review">
          <h1 ref={head} tabIndex={-1}>{w.review}</h1>
          <ol className="recap">
            {view.questions.map((x, i) => {
              const o = x.options.find((y) => y.key === chosen[x.id])
              return <li key={x.id}><button type="button" onClick={() => move(i)}><b className={o ? 'on' : ''}>{o?.key ?? '–'}</b><span><small><Text>{x.text}</Text></small>{o ? <Text>{o.text}</Text> : w.none}</span></button></li>
            })}
          </ol>
          {left > 0 && <p className="quiet">{fill(w.without, { n: left })}</p>}
          {oops && <p className="oops" role="alert">{oops}</p>}
        </section>
      )}
      <footer>
        {at > 0 && <button type="button" className="ghost" disabled={busy} onClick={() => move(at - 1)}>{w.back}</button>}
        {q
          ? <button type="button" className="go" onClick={() => { if (!chosen[q.id]) pick(q.id, null); move(at + 1) }}>{chosen[q.id] ? w.next : w.unsure}</button>
          : <button type="button" className="go" disabled={busy} onClick={submit}>{busy ? w.sending : w.send}</button>}
      </footer>
    </>
  )
}

/** Two phones share a number. Each owner explains one question and hears one, then tries theirs again. */
function Swap({ code, view, swap, onView, w }: { code: string; view: View; swap: NonNullable<View['swap']>; onView: (v: View) => void; w: W }) {
  const [key, setKey] = useState<Key | null>(null)
  const [busy, setBusy] = useState(false)
  const [oops, setOops] = useState('')
  const q = (id: string | null) => view.questions.find((x) => x.id === id)
  const gives = q(swap.gives), gets = q(swap.gets), both = q(swap.compare)
  const said = gives?.options.find((o) => o.key === view.answers?.[gives.id])
  if (swap.state === 'again') {
    if (!gets || swap.done) return <section className="say-it" role="status"><h1>{gets ? w.up : w.sent}</h1></section>
    return (
      <>
        <section className="ask-one retry">
          <Pick q={gets} label={w.once} chosen={key} onPick={setKey} />
          {oops && <p className="oops" role="alert">{oops}</p>}
        </section>
        <footer><button type="button" className="go" disabled={!key || busy} onClick={async () => {
          setBusy(true); setOops('')
          try { onView(await sendAgain(code, key)) } catch (e) {
            if (e instanceof Refused && e.status === 409) look(code).then(onView, () => setOops(w.offline))
            else setOops(w.offline)
            setBusy(false)
          }
        }}>{busy ? w.sending : w.keepIt}</button></footer>
      </>
    )
  }
  return (
    <section className="swap" role="status">
      <b className="swap-n">{swap.number}</b>
      <h1>{swap.size > 2 ? w.findTwo : w.find}</h1>
      {gives && <article className="mine"><small>{w.explain}</small><h2><Text>{gives.text}</Text></h2>{said && <p><small>{w.chose}</small><span><b>{said.key}</b> <Text>{said.text}</Text></span></p>}<em>{w.reasons}</em></article>}
      {gets && <article><small>{w.listen}</small><h2><Text>{gets.text}</Text></h2></article>}
      {both && <article className="mine"><small>{w.together}</small><h2><Text>{both.text}</Text></h2><em>{w.reasons}</em></article>}
    </section>
  )
}

function Shown({ view, w }: { view: View; w: W }) {
  const key = view.key!, mine = view.answers!
  const good = view.questions.filter((q) => mine[q.id] === key[q.id].right).length
  return (
    <section className="shown">
      <h1>{fill(w.score, { n: good, all: view.questions.length })}</h1>
      <ol>
        {view.questions.map((q) => {
          const text = (k: Key | null) => q.options.find((o) => o.key === k)?.text
          const ok = mine[q.id] === key[q.id].right
          return (
            <li key={q.id}>
              <h2><Text>{q.text}</Text></h2>
              {!ok && <p className="was"><b>{mine[q.id] ?? '–'}</b><span><small>{w.yours}</small>{mine[q.id] ? <Text>{text(mine[q.id])!}</Text> : w.none}</span></p>}
              <p className="is"><b>{key[q.id].right}</b><span><small>{ok ? `${w.yours}. ${w.right}` : w.right}</small><Text>{text(key[q.id].right) ?? ''}</Text></span></p>
              {key[q.id].why && <p className="why"><Text>{key[q.id].why}</Text></p>}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
