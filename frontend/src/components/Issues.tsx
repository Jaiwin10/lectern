import { useEffect, useRef, useState } from 'react'
import { disintegrate } from '../fx/dust'
import type { Issue, Layer } from '../types'
import { Icon } from './Icon'
import { Pill } from './Pill'

export type Action = 'apply' | 'apply-ai' | 'dismiss' | 'reopen'
export type Rec = Issue & { layer: Layer | 'class' }
export const keyOf = (r: Rec) => r.layer + r.id
type OnAction = (layer: Rec['layer'], issueId: string, action: Action) => Promise<void>

const RANK = { high: 0, medium: 1, low: 2 }
const SEVERITY = { high: 'Important', medium: 'Worth fixing', low: 'Minor' }

/** One list for both reviews. One item is open at a time; it stays linked to its passage. */
export function Issues({ issues, dirty, busy, waiting, active, onActive, onHover, onAction }: {
  issues: Rec[]
  dirty: boolean
  busy: boolean
  waiting: string | null
  active: string | null
  onActive: (r: Rec | null, scroll?: boolean) => void
  onHover: (r: Rec | null) => void
  onAction: OnAction
}) {
  const [filter, setFilter] = useState<Issue['status']>('open')
  const [working, setWorking] = useState<Action | null>(null)
  const list = useRef<HTMLOListElement>(null)
  const shown = issues.filter((i) => i.status === filter).sort((a, b) => RANK[a.severity] - RANK[b.severity])
  const count = (s: string) => issues.filter((i) => i.status === s).length
  const at = shown.findIndex((r) => keyOf(r) === active)
  const locked = busy || dirty || working !== null

  const act = async (r: Rec, a: Action) => {
    if (working) return
    setWorking(a)
    const next = shown[shown.indexOf(r) + 1] ?? shown[shown.indexOf(r) - 1] ?? null
    const row = list.current?.querySelector<HTMLElement>('li.open')
    try {
      if (a === 'dismiss' && row) {
        const dust = disintegrate([...row.querySelectorAll('[data-dust]')], 420)
        row.classList.add('leaving')
        await dust
      }
      await onAction(r.layer, r.id, a)
      if (filter === 'open') onActive(next)
    } finally {
      row?.classList.remove('leaving')
      setWorking(null)
    }
  }

  const keys = useRef<(e: KeyboardEvent) => void>(() => undefined)
  keys.current = (e) => {
    const t = e.target as HTMLElement
    if (e.metaKey || e.ctrlKey || e.altKey || t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || filter !== 'open' || !shown.length) return
    const r = shown[at]
    if (e.key === 'j') onActive(shown[Math.min(shown.length - 1, at + 1)], true)
    else if (e.key === 'k') onActive(shown[Math.max(0, at - 1)], true)
    else if (e.key === 'a' && r && r.applicable && !locked) act(r, 'apply')
    else if (e.key === 'd' && r && !working) act(r, 'dismiss')
  }
  useEffect(() => {
    const on = (e: KeyboardEvent) => keys.current(e)
    addEventListener('keydown', on)
    return () => removeEventListener('keydown', on)
  }, [])

  return (
    <>
      <div className="recs-head">
        <h2>{count('open') === 1 ? '1 fix to look at' : `${count('open')} fixes to look at`}</h2>
        <Pill className="filters" aria-label="Show">
          {(['open', 'applied', 'dismissed'] as const).map((f) => (
            <button key={f} aria-pressed={filter === f} onClick={() => { setFilter(f); onActive(null) }}>
              {f[0].toUpperCase() + f.slice(1)} {count(f)}
            </button>
          ))}
        </Pill>
      </div>
      {waiting && <p className="recs-note">{waiting}</p>}
      {dirty && filter === 'open' && !!shown.length && <p className="recs-note">Save your changes before applying a fix.</p>}
      {shown.length === 0 && !waiting && (
        <p className="recs-note">{filter === 'open' ? (issues.length ? 'All done. Nothing left to fix.' : 'The reviewers found nothing to fix.') : `Nothing ${filter} yet.`}</p>
      )}
      <ol ref={list} onPointerLeave={() => onHover(null)}>
        {shown.map((r) => {
          const open = keyOf(r) === active
          const hasFix = r.fix.type !== 'none' && !!r.fix.text
          return (
            <li key={keyOf(r)} className={`${open ? 'open' : ''} ${r.severity}`} onPointerEnter={() => onHover(r)}>
              <button className="rec-line" aria-expanded={open} onClick={() => onActive(open ? null : r, true)}>
                <span className="rec-dot" aria-hidden="true" />
                <span data-dust>{r.problem}</span>
              </button>
              <div className="rec-more" {...(open ? {} : ({ inert: '' } as object))}>
                <div>
                  <p className="rec-meta">{SEVERITY[r.severity]}, {r.layer === 'facts' ? 'fact check' : r.layer === 'teaching' ? 'teaching review' : 'class results'}</p>
                  <p data-dust>{r.suggestion}</p>
                  {(r.excerpt || hasFix) && (
                    <p className="edit" data-dust>
                      {r.excerpt && (r.fix.type === 'replace' && hasFix ? <s>{r.excerpt}</s> : <span>{r.excerpt}</span>)}{' '}
                      {hasFix && <ins>{r.fix.text}</ins>}
                    </p>
                  )}
                  {r.status === 'open' ? (
                    <>
                      {hasFix && !r.applicable && <p className="muted">{r.check && !r.check.ok ? `Can’t be applied. ${r.check.note}` : 'The quoted passage has changed. Use AI, or edit by hand.'}</p>}
                      <div className="actions">
                        {hasFix && r.applicable && (
                          <button className="btn primary" disabled={locked} onClick={() => act(r, 'apply')}>{working === 'apply' ? 'Applying…' : 'Apply'}</button>
                        )}
                        <button className="btn" disabled={locked || (!!r.check && !r.check.ok)} onClick={() => act(r, 'apply-ai')}>{working === 'apply-ai' ? 'Revising…' : 'Apply with AI'}</button>
                        <button className="btn plain" disabled={working !== null} onClick={() => act(r, 'dismiss')}>Dismiss</button>
                      </div>
                    </>
                  ) : r.status === 'applied' ? (
                    <p className="muted"><Icon name="check" /> Applied. The previous text is in History.</p>
                  ) : (
                    <div className="actions"><button className="btn" disabled={working !== null} onClick={() => act(r, 'reopen')}>Reopen</button></div>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ol>
      {filter === 'open' && shown.length > 0 && (
        <p className="keys"><kbd>J</kbd> <kbd>K</kbd> move, <kbd>A</kbd> apply, <kbd>D</kbd> dismiss</p>
      )}
    </>
  )
}
