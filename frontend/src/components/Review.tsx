import { GoLink } from '../fx/go'
import type { Check, FactsReport, Layer, Lesson, TeachingReport } from '../types'
import { ago } from '../util'
import { Icon } from './Icon'

interface Props {
  lesson: Lesson
  layer: Layer
  dirty: boolean
  busy: boolean
  onRerun: () => void
}

const INTRO: Record<Layer, { title: string; text: string }> = {
  facts: {
    title: 'Fact check',
    text: 'An independent reviewer checks each key claim against the collected sources, rates the sources, and looks for gaps or contradictions.',
  },
  teaching: {
    title: 'Teaching review',
    text: 'A separate reviewer, who never sees the sources or the fact check, judges alignment with the objective, clarity, structure, examples, practice and timing.',
  },
}

const VERDICT: Record<string, { label: string; tone: string }> = {
  supported: { label: 'Supported', tone: 'good' },
  well_established: { label: 'Well established', tone: 'accent' },
  unsupported: { label: 'Unsupported', tone: 'warn' },
  misleading: { label: 'Misleading', tone: 'warn' },
  incorrect: { label: 'Incorrect', tone: 'bad' },
}

export function Review({ lesson, layer, dirty, busy, onRerun }: Props) {
  const step = lesson.steps[layer === 'facts' ? 'qc_facts' : 'qc_teaching']
  const report = layer === 'facts' ? lesson.qc_facts : lesson.qc_teaching
  const intro = INTRO[layer]
  const open = report?.issues.filter((i) => i.status === 'open').length ?? 0

  const header = (
    <div className="row" style={{ marginBottom: 22, alignItems: 'flex-start' }}>
      <div style={{ flex: 1, minWidth: 260 }}>
        <h2 className="report-title">
          {intro.title}
        </h2>
        <p className="muted small" style={{ margin: 0, maxWidth: '68ch' }}>
          {intro.text}
        </p>
      </div>
      {report && (
        <button className="btn" disabled={busy || dirty} onClick={onRerun} title={dirty ? 'Save your edits first' : ''}>
          Run review again
        </button>
      )}
    </div>
  )

  if (step.status === 'running' || step.status === 'pending') {
    return (
      <>
        {header}
        <div className="working">
          {step.status === 'running' ? 'Reviewing the lesson…' : 'Queued. Starts after the draft is ready.'}
          <div className="line" />
        </div>
      </>
    )
  }
  if (!report) {
    return (
      <>
        {header}
        {step.status === 'failed' ? (
          <div className="notice bad">
            <p>{step.error}</p>
            <button className="btn small" disabled={busy} onClick={onRerun}>
              Retry review
            </button>
          </div>
        ) : (
          <p className="muted">{step.error ?? 'This review has not run yet.'}</p>
        )}
      </>
    )
  }

  return (
    <>
      {header}
      {step.status === 'failed' && (
        <div className="notice bad" style={{ marginBottom: 16 }}>
          <p>The last run failed: {step.error} Showing the previous report.</p>
          <button className="btn small" disabled={busy} onClick={onRerun}>
            Retry
          </button>
        </div>
      )}
      {report.stale && (
        <div className="notice warn" style={{ marginBottom: 16 }}>
          <p>The lesson has changed since this review. Some findings may already be fixed or out of date.</p>
          <button className="btn small" disabled={busy || dirty} onClick={onRerun}>
            Review the current text
          </button>
        </div>
      )}

      <div className="review-head">
        {layer === 'facts' ? <FactsScore r={report as FactsReport} /> : <TeachingScore r={report as TeachingReport} />}
        <div>
          <p className="summary-text">{report.summary}</p>
          <p className="muted small" style={{ margin: 0 }}>
            Reviewed {ago(report.ran_at)} by {report.model}
          </p>
        </div>
      </div>

      <p className="report-link">
        <GoLink kind="tab" to={`/lessons/${lesson.id}`} className="btn">
          {open ? `Open ${open} ${open === 1 ? 'recommendation' : 'recommendations'} in the lesson` : 'Open the lesson'}
        </GoLink>
      </p>

      {layer === 'facts' ? <FactsDetail r={report as FactsReport} lesson={lesson} /> : <TeachingDetail r={report as TeachingReport} />}

      <h3 className="sub">Automated checks</h3>
      <Checks checks={report.checks} />
    </>
  )
}

// ---------------------------------------------------------------- scores

function FactsScore({ r }: { r: FactsReport }) {
  const counts: Record<string, number> = r.counts ?? r.claims.reduce<Record<string, number>>((acc, c) => ({ ...acc, [c.verdict]: (acc[c.verdict] ?? 0) + 1 }), {})
  const all = Object.values(counts).reduce((x, y) => x + y, 0)
  return (
    <div className="score">
      <div className="big">
        {(counts.supported ?? 0) + (counts.well_established ?? 0)}
        <small> of {all}</small>
      </div>
      <div className="cap">claims are supported by a source or well established</div>
      <div className="verdicts">
        {Object.entries(counts).filter(([, n]) => n > 0).map(([v, n]) => (
          <span key={v} className={`tag ${VERDICT[v]?.tone ?? ''}`}>
            {n} {VERDICT[v]?.label.toLowerCase() ?? v}
          </span>
        ))}
      </div>
    </div>
  )
}

function TeachingScore({ r }: { r: TeachingReport }) {
  const covered = r.coverage.filter((c) => c.coverage === 'full').length
  return (
    <div className="score">
      <div className="big">
        {r.score ?? '–'}
        <small> / 5</small>
      </div>
      <div className="cap">
        average rubric score, {covered} of {r.coverage.length} parts of the objective fully covered
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- details

function FactsDetail({ r, lesson }: { r: FactsReport; lesson: Lesson }) {
  const titles: Record<string, string> = {}
  for (const s of [...(lesson.research?.web ?? []), ...(lesson.research?.books ?? [])]) titles[s.id] = s.title
  return (
    <>
      <h3 className="sub">Claims checked</h3>
      <div className="table-box"><table className="table">
        <thead>
          <tr>
            <th style={{ width: '46%' }}>Claim</th>
            <th>Verdict</th>
            <th>Sources</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {r.claims.map((c, i) => (
            <tr key={i}>
              <td className="claim">{c.claim}</td>
              <td>
                <span className={`tag ${VERDICT[c.verdict]?.tone ?? ''}`}>{VERDICT[c.verdict]?.label ?? c.verdict}</span>
              </td>
              <td>
                {c.sources.map((s) => (
                  <span key={s} className="id-chip" title={titles[s]} style={{ marginRight: 6 }}>
                    {s}
                  </span>
                ))}
              </td>
              <td className="note">{c.note}</td>
            </tr>
          ))}
        </tbody>
      </table></div>

      <div className="two-col">
        <div>
          <h3 className="sub">Source reliability</h3>
          <div className="table-box"><table className="table">
            <tbody>
              {r.source_review.map((s) => (
                <tr key={s.source_id}>
                  <td style={{ width: 44 }}>
                    <span className="id-chip">{s.source_id}</span>
                  </td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      <span className="tag">relevance {s.relevance}</span>
                      <span className={`tag ${s.reliability === 'high' ? 'good' : s.reliability === 'low' ? 'bad' : ''}`}>
                        reliability {s.reliability}
                      </span>
                    </div>
                    <div className="note" style={{ marginTop: 4 }}>
                      {s.note}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </div>
        <div>
          <h3 className="sub">Gaps and inconsistencies</h3>
          {r.gaps.length ? (
            <ul className="bullets small">
              {r.gaps.map((g, i) => (
                <li key={i}>{g}</li>
              ))}
            </ul>
          ) : (
            <p className="muted small">None found.</p>
          )}
        </div>
      </div>
    </>
  )
}

function TeachingDetail({ r }: { r: TeachingReport }) {
  return (
    <>
      <h3 className="sub">Objective coverage</h3>
      <div className="table-box"><table className="table">
        <thead>
          <tr>
            <th>Part of the objective</th>
            <th>Coverage</th>
            <th>Practised</th>
            <th>Where / note</th>
          </tr>
        </thead>
        <tbody>
          {r.coverage.map((c, i) => (
            <tr key={i}>
              <td className="claim">{c.component}</td>
              <td>
                <span className={`tag ${c.coverage === 'full' ? 'good' : c.coverage === 'missing' ? 'bad' : 'warn'}`}>
                  {c.coverage}
                </span>
              </td>
              <td>{c.practiced ? 'Yes' : <span className="bad-text">No</span>}</td>
              <td className="note">
                {c.where && <b style={{ fontWeight: 500, color: 'var(--ink)' }}>{c.where}. </b>}
                {c.note}
              </td>
            </tr>
          ))}
        </tbody>
      </table></div>

      <div className="two-col">
        <div>
          <h3 className="sub">Rubric</h3>
          <div className="rubric">
            {r.rubric.map((x) => (
              <Row key={x.dimension} dimension={x.dimension} score={x.score} reason={x.reason} />
            ))}
          </div>
        </div>
        <div>
          <h3 className="sub">What works</h3>
          <ul className="bullets small">
            {r.strengths.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
      </div>
    </>
  )
}

function Row({ dimension, score, reason }: { dimension: string; score: number; reason: string }) {
  return (
    <>
      <div style={{ fontWeight: 500 }}>{dimension}</div>
      <div>
        <span className="pips" aria-label={`${score} out of 5`}>
          {[1, 2, 3, 4, 5].map((n) => (
            <i key={n} className={n <= score ? 'on' : ''} />
          ))}
        </span>
      </div>
      <div className="reason note" style={{ color: 'var(--ink-2)', fontSize: 13 }}>
        {reason}
      </div>
    </>
  )
}

function Checks({ checks }: { checks: Check[] }) {
  const mark = { pass: 'check', warn: 'alert', fail: 'cross' } as const
  return (
    <ul className="checks">
      {checks.map((c) => (
        <li key={c.id} className={c.status}>
          <span className="mark"><Icon name={mark[c.status]} /></span>
          <span>
            {c.label}
            <div className="d">{c.detail}</div>
          </span>
        </li>
      ))}
    </ul>
  )
}
