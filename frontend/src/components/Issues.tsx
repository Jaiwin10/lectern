import { useRef, useState } from 'react'
import { disintegrate } from '../fx/dust'
import type { Issue, Layer } from '../types'
import { Icon } from './Icon'

export type Action = 'apply' | 'apply-ai' | 'dismiss' | 'reopen'
export type Rec = Issue & { layer: Layer }
type OnAction = (layer: Layer, issueId: string, action: Action) => Promise<void>

const RANK = { high: 0, medium: 1, low: 2 }
const SEVERITY = { high: 'Important', medium: 'Worth fixing', low: 'Minor' }

/** One list for both reviews, serious findings first. */
export function Issues({ issues, dirty, busy, waiting, onAction, onFocusIssue, onShow }: {
  issues: Rec[]
  dirty: boolean
  busy: boolean
  waiting: string | null
  onAction: OnAction
  onFocusIssue: (i: Rec | null) => void
  onShow: (i: Rec) => void
}) {
  const [filter, setFilter] = useState<'open' | 'applied' | 'dismissed'>('open')
  const shown = issues.filter((i) => i.status === filter).sort((a, b) => RANK[a.severity] - RANK[b.severity])
  const count = (s: string) => issues.filter((i) => i.status === s).length
  return (
    <>
      <h2 className="section">Recommendations</h2>
      <div className="filters">
        {(['open', 'applied', 'dismissed'] as const).map((f) => (
          <button key={f} className={`filter ${filter === f ? 'on' : ''}`} aria-pressed={filter === f} onClick={() => setFilter(f)}>
            {f[0].toUpperCase() + f.slice(1)} <span>{count(f)}</span>
          </button>
        ))}
      </div>
      {waiting && <p className="recs-wait">{waiting}</p>}
      {dirty && filter === 'open' && !!shown.length && (
        <div className="notice warn">
          <p>Save your edits before applying a recommendation.</p>
        </div>
      )}
      {shown.length === 0 && !waiting && (
        <p className="muted">
          {filter === 'open' ? (issues.length ? 'Nothing left to fix.' : 'The reviewers found nothing to fix.') : `Nothing ${filter} yet.`}
        </p>
      )}
      {shown.map((issue) => (
        <IssueCard key={issue.layer + issue.id} issue={issue} disabled={busy || dirty} onAction={onAction} onFocusIssue={onFocusIssue} onShow={onShow} />
      ))}
    </>
  )
}

function IssueCard({ issue, disabled, onAction, onFocusIssue, onShow }: {
  issue: Rec
  disabled: boolean
  onAction: OnAction
  onFocusIssue: (i: Rec | null) => void
  onShow: (i: Rec) => void
}) {
  const [working, setWorking] = useState<Action | null>(null)
  const card = useRef<HTMLElement>(null)
  const act = async (a: Action) => {
    setWorking(a)
    onFocusIssue(null)
    try {
      if (a === 'dismiss' && card.current) {
        const dust = disintegrate([...card.current.querySelectorAll('[data-dust]')], 650)
        card.current.classList.add('leaving')
        await dust
      }
      await onAction(issue.layer, issue.id, a)
    } finally {
      card.current?.classList.remove('leaving')
      setWorking(null)
    }
  }
  const hasFix = issue.fix.type !== 'none' && !!issue.fix.text
  return (
    <article
      ref={card}
      className={`issue ${issue.severity} ${issue.status !== 'open' ? 'done' : ''}`}
      onPointerEnter={() => onFocusIssue(issue)}
      onPointerLeave={() => onFocusIssue(null)}
    >
      <p className="issue-top" data-dust>
        <b>{SEVERITY[issue.severity]}</b>
        <span>{issue.layer === 'facts' ? 'Facts' : 'Teaching'}{issue.location && `, ${issue.location}`}</span>
      </p>
      <h3 data-dust>{issue.problem}</h3>
      <p className="suggestion" data-dust>{issue.suggestion}</p>
      {(issue.excerpt || hasFix) && (
        <div className="edit" data-dust>
          {issue.excerpt && (issue.fix.type === 'replace' && hasFix ? <s>{issue.excerpt}</s> : <q>{issue.excerpt}</q>)}
          {hasFix && <ins>{issue.fix.text}</ins>}
        </div>
      )}
      {issue.status === 'open' ? (
        <>
          {hasFix && !issue.applicable && <p className="why-not">The quoted passage has changed. Use AI, or edit by hand.</p>}
          <div className="actions">
            {hasFix && issue.applicable && (
              <button className="btn primary" disabled={disabled || working !== null} onClick={() => act('apply')}>
                {working === 'apply' ? 'Applying…' : 'Apply'}
              </button>
            )}
            <button className="btn" disabled={disabled || working !== null} onClick={() => act('apply-ai')}>
              {working === 'apply-ai' ? 'Revising…' : 'Apply with AI'}
            </button>
            <button className="btn quiet dismiss" disabled={working !== null} onClick={() => act('dismiss')}>
              Dismiss
            </button>
          </div>
          {issue.excerpt && issue.applicable && (
            <button className="linkish" onClick={() => onShow(issue)}>
              Show in lesson
            </button>
          )}
        </>
      ) : (
        <div className="actions">
          <span className="why-not">
            {issue.status === 'applied' ? <><Icon name="check" /> Applied. The previous text is in History.</> : 'Dismissed.'}
          </span>
          {issue.status === 'dismissed' && (
            <button className="btn" disabled={working !== null} onClick={() => act('reopen')}>
              Reopen
            </button>
          )}
        </div>
      )}
    </article>
  )
}
