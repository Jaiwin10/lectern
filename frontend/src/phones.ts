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
  answered: number
}

async function call(quizId: string, path = '', init?: RequestInit): Promise<PhoneStatus> {
  let res: Response
  try {
    res = await fetch(`/api/quizzes/${quizId}/phones${path}`, init)
  } catch {
    throw new ApiError('Cannot reach the server. Check that it is running, then try again.', 0)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(typeof body?.detail === 'string' ? body.detail : 'That didn’t work. Try again.', res.status)
  return body
}

export const phones = {
  status: (quizId: string) => call(quizId),
  open: (quizId: string) => call(quizId, '', { method: 'POST' }),
  close: (quizId: string) => call(quizId, '/close', { method: 'POST' }),
  showAnswers: (quizId: string, show: boolean) =>
    call(quizId, '', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ show_answers: show }) }),
}
