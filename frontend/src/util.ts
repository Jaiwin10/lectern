import type { LessonSummary, Step, StepName } from './types'

export function ago(ts: number | null | undefined): string {
  if (!ts) return ''
  const s = Math.max(0, Date.now() / 1000 - ts)
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return new Date(ts * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

export function stamp(ts: number): string {
  return new Date(ts * 1000).toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function duration(sec?: number | null): string {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

/** The step that makes slides, a worksheet and so on. Only lessons that asked for them have it. */
export const materialStep = (l: Pick<LessonSummary, 'steps'>) => (l.steps as Record<string, Step | undefined>).material

export const STEP_ORDER: StepName[] = ['research', 'draft', 'qc_facts', 'qc_teaching']

/** The planning step, which older lessons don't have. */
export const planStep = (l: Pick<LessonSummary, 'steps'>) => (l.steps as Record<string, Step | undefined>).plan

/** When Lectern will go on by itself because today's free AI allowance ran out, or null. */
export function resumesAt(l: Pick<LessonSummary, 'steps'>): number | null {
  const times = [planStep(l), ...STEP_ORDER.map((s) => l.steps[s]), materialStep(l)].filter((s) => s?.status === 'failed' && s.retry_at).map((s) => s!.retry_at!)
  return times.length ? Math.min(...times) : null
}
/** "about 08:00", with the day when it isn't today. */
export function clockTime(ts: number): string {
  const d = new Date(ts * 1000)
  const time = d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  return d.toDateString() === new Date().toDateString() ? `about ${time}` : `about ${time} on ${d.toLocaleDateString(undefined, { weekday: 'long' })}`
}

/** One short phrase for the sidebar. */
export function lessonState(l: Pick<LessonSummary, 'steps'>): { label: string; tone: 'busy' | 'bad' | 'ok' | 'idle' } {
  const steps = STEP_ORDER.map((s) => l.steps[s])
  const plan = planStep(l)
  const later = resumesAt(l)
  if (later) return { label: `Waiting until ${clockTime(later)}`, tone: 'idle' }
  if (plan && ['running', 'pending'].includes(plan.status)) return { label: 'Planning…', tone: 'busy' }
  if (plan?.status === 'failed') return { label: 'Needs attention', tone: 'bad' }
  if (plan?.status === 'done' && steps.every((s) => s.status === 'idle')) return { label: 'Plan ready', tone: 'idle' }
  if (steps.some((s) => s.status === 'running' || s.status === 'pending')) {
    const running = STEP_ORDER.find((s) => l.steps[s].status === 'running')
    const label = { research: 'Researching', draft: 'Writing', qc_facts: 'Fact-checking', qc_teaching: 'Reviewing' }
    return { label: running ? `${label[running]}…` : 'Queued…', tone: 'busy' }
  }
  if (steps.some((s) => s.status === 'failed')) return { label: 'Needs attention', tone: 'bad' }
  if (['running', 'pending'].includes(materialStep(l)?.status ?? '')) return { label: 'Making material…', tone: 'busy' }
  if (steps.every((s) => s.status === 'done')) return { label: 'Reviewed', tone: 'ok' }
  return { label: 'Draft', tone: 'idle' }
}

export function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function writeStorage(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    /* storage unavailable: the server copy is still safe */
  }
}
