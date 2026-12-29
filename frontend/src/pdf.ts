/** The PDF routes (backend/app/pdf_api.py). */
import { ApiError } from './api'

export interface PdfOptions { edition: 'teacher' | 'student'; paper: 'a4' | 'letter'; ink: 'full' | 'light' }
export interface PdfInfo { key: string; pages: number; ratio: number; bytes: number; warnings: string[] }

const query = (o: PdfOptions, extra: Record<string, string> = {}) => new URLSearchParams({ ...o, ...extra }).toString()

export const pdf = {
  url: (id: string, o: PdfOptions, inline = false) => `/api/lessons/${id}/pdf?${query(o, inline ? { inline: 'true' } : {})}`,
  page: (id: string, o: PdfOptions, n: number, key: string, width = 1100) => `/api/lessons/${id}/pdf/pages/${n}.jpg?${query(o, { width: String(width), key })}`,
  reportUrl: (quizId: string) => `/api/quizzes/${quizId}/report.pdf`,
  async info(id: string, o: PdfOptions, signal: AbortSignal): Promise<PdfInfo> {
    let res: Response
    try {
      res = await fetch(`/api/lessons/${id}/pdf/info?${query(o)}`, { signal })
    } catch (e) {
      if (signal.aborted) throw e
      throw new ApiError('Cannot reach the server. Check that it is running, then try again.', 0)
    }
    if (!res.ok) {
      const body = await res.json().catch(() => null)
      throw new ApiError(typeof body?.detail === 'string' ? body.detail : 'The PDF could not be made. Try again.', res.status)
    }
    return res.json()
  },
}
