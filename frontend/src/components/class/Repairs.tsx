import { useRef, useState } from 'react'
import { disintegrate } from '../../fx/dust'
import type { ClassReport, Issue, Research } from '../../types'
import { Icon } from '../Icon'
import { Markdown, sourceIndex } from '../Markdown'

const OFF = { inert: '' } as object // React 18 has no typed `inert`

/** One sheet per idea that didn't land: the repair on the front, a starter on the back. */
export function Repairs({ report, research, locked, dirty, onAct, onAgain, onSecond, hasSecond }: {
  report: ClassReport
  research: Research | null
  locked: boolean
  dirty: boolean
  onAct: (issueId: string, a: 'apply' | 'dismiss' | 'reopen') => Promise<void>
  onAgain: () => void
  onSecond: () => void
  hasSecond: boolean
}) {
  const applied = report.issues.some((i) => i.status === 'applied')
  return (
    <div className="repairs">
      <div className="grid"><h2 className="mega">{applied ? 'Repaired. Now ask again' : 'Fix the passage, not the whole lesson'}</h2></div>
      {dirty && <div className="grid"><p className="sample-note">You have unsaved edits in the lesson. Save them before applying a repair.</p></div>}
      {report.issues.map((i) => (
        <Sheet key={i.id} issue={i} research={research} starter={report.starters.find((s) => s.misconception_id === i.misconception_id)} locked={locked || dirty} onAct={onAct} />
      ))}
      <div className="grid"><div className="stage-go wide-go">
        <button className={`btn large ${applied && !hasSecond ? 'primary' : ''}`} disabled={locked} onClick={onSecond}>{hasSecond ? 'Open the second quiz' : 'Make a second quiz'}</button>
        <p className="muted">New questions on the same ideas, so you can compare.</p>
        <button className="btn plain far" disabled={locked || dirty} onClick={onAgain}>Write the repairs again</button>
      </div></div>
    </div>
  )
}

function Sheet({ issue, starter, research, locked, onAct }: {
  issue: Issue
  starter?: ClassReport['starters'][number]
  research: Research | null
  locked: boolean
  onAct: (issueId: string, a: 'apply' | 'dismiss' | 'reopen') => Promise<void>
}) {
  const [back, setBack] = useState(false)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const old = useRef<HTMLParagraphElement>(null)
  const act = async (a: 'apply' | 'dismiss' | 'reopen') => {
    setBusy(true)
    if (a === 'apply' && old.current) {
      const dust = disintegrate([old.current], 520)
      old.current.style.color = 'transparent'
      await dust
    }
    await onAct(issue.id, a)
    if (old.current) old.current.style.color = ''
    setBusy(false)
  }
  const refused = issue.check && !issue.check.ok
  return (
    <section className="grid fix">
      <div className="fix-say">
        <h3>{issue.problem}</h3>
        <p>{issue.suggestion}</p>
      </div>
      <div className={`sheet ${back ? 'turned' : ''}`}>
        <div className="sheet-side" {...(back ? OFF : {})}>
          {issue.status !== 'applied' && issue.excerpt && <p className="passage-text was" ref={old}>{issue.excerpt}</p>}
          {issue.fix.text && <p className="passage-text now">{issue.fix.text}</p>}
          {refused && <p className="doubt-note"><Icon name="alert" /> Can’t be applied. {issue.check!.note}</p>}
          <div className="actions">
            {issue.status === 'applied' && <p className="ok"><Icon name="check" /> In the lesson now. The old passage is in History.</p>}
            {issue.status === 'dismissed' && <><p className="muted">Dismissed.</p><button className="btn" disabled={busy} onClick={() => act('reopen')}>Reopen</button></>}
            {issue.status === 'open' && (
              <>
                {issue.fix.text && !refused && <button className="btn primary" disabled={locked || busy || !issue.applicable} onClick={() => act('apply')}>{busy ? 'Applying…' : 'Apply repair'}</button>}
                <button className="btn" disabled={busy} onClick={() => act('dismiss')}>Dismiss</button>
              </>
            )}
            {starter && <button className="btn plain far" onClick={() => setBack(true)}>Turn over for a 5-minute starter</button>}
          </div>
          {issue.status === 'open' && issue.fix.text && !refused && !issue.applicable && <p className="muted small">The linked passage has changed since this was written.</p>}
        </div>
        {starter && (
          <div className="sheet-side sheet-back" data-ground="red" {...(back ? {} : OFF)}>
            <h3>Start the next class with this</h3>
            <div className="starter"><Markdown text={starter.markdown} sources={sourceIndex(research)} /></div>
            {!starter.check.ok && <p className="doubt-note"><Icon name="alert" /> Check this before using it. {starter.check.note}</p>}
            <div className="actions">
              <button className="btn" onClick={() => setBack(false)}>Turn back</button>
              <button className="btn" onClick={() => navigator.clipboard?.writeText(starter.markdown).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 1800) }, () => undefined)}>{copied ? 'Copied' : 'Copy starter'}</button>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
