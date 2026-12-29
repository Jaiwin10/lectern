/** The teacher's side of a quiz answered on phones (backend/app/phones.py). */
import { ApiError } from './api'

export interface PhoneStatus {
  open: boolean
  /** Opened at least once, so it has a code. */
  used: boolean
  code: string | null
  address: string | null
  url: string | null
  /** The QR code as rows of 0 and 1. */
  qr: string[] | null
  show_answers: boolean
  /** Where answers sent now are filed. */
  class_id: string | null
  answered: number
  swap: SwapOutcome | null
}

/** Students teaching each other (backend/app/swap.py). */
export interface SwapOutcome {
  state: 'talk' | 'again' | 'done'
  groups: number
  /** Groups where everyone explains something and hears something. */
  both_ways: number
  started_at: number
  /** Students who had something explained, how many tried again, and how many were right. */
  asked: number
  answered: number
  right: number
  ideas: Record<string, { asked: number; still: number }>
}
/** What results also carry. `guess` is the teacher's prediction in percent, by wrong idea. */
/** On a review quiz: how common each idea was the last time it was checked. */
export interface LastSeen { last?: { at: number; choices: number; answers: number; rate: number } | null }
export interface ResultExtras { guess?: Record<string, number> | null; swap?: SwapOutcome | null }

async function call(quizId: string, path = 'phones', init?: RequestInit): Promise<PhoneStatus> {
  let res: Response
  try {
    res = await fetch(`/api/quizzes/${quizId}/${path}`, init)
  } catch {
    throw new ApiError('Cannot reach the server. Check that it is running, then try again.', 0)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(typeof body?.detail === 'string' ? body.detail : 'That didn’t work. Try again.', res.status)
  return body
}

export const phones = {
  /** Match students so each explains something to the other. */
  swap: (quizId: string) => call(quizId, 'swap', { method: 'POST' }),
  swapTo: (quizId: string, step: 'again' | 'done') => call(quizId, `swap/${step}`, { method: 'POST' }),
  status: (quizId: string) => call(quizId),
  /** With a class, answers are filed under it. */
  open: (quizId: string, classId?: string | null) => call(quizId, `phones${classId ? `?class_id=${classId}` : ""}`, { method: 'POST' }),
  close: (quizId: string) => call(quizId, 'phones/close', { method: 'POST' }),
  showAnswers: (quizId: string, show: boolean) =>
    call(quizId, 'phones', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ show_answers: show }) }),
}

export async function saveGuess(quizId: string, guess: Record<string, number>): Promise<void> {
  const res = await fetch(`/api/quizzes/${quizId}/guess`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ guess }) }).catch(() => null)
  if (!res) throw new ApiError('Cannot reach the server. Check that it is running, then try again.', 0)
  if (!res.ok) throw new ApiError((await res.json().catch(() => null))?.detail ?? 'Your guess wasn’t saved. Try again.', res.status)
}
