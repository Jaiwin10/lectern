import type {
  Job, Layer, Lesson, LessonPlan, LessonSummary, Misconception, NewLessonOptions, OptionKey, QuestionCounts, Quiz, QuizQuestion, QuizResults,
  ScanOutcome, ServerStatus, StepName, UploadedDocument, Version,
} from './types'

export class ApiError extends Error {
  status: number
  fields?: Record<string, string>
  constructor(message: string, status: number, fields?: Record<string, string>) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let res: Response
  // For file uploads the browser must set the content type itself.
  const headers: HeadersInit = init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { ...headers, ...(init?.headers ?? {}) },
    })
  } catch {
    throw new ApiError('Cannot reach the server. Check that it is running, then try again.', 0)
  }
  if (!res.ok) {
    let detail: unknown
    try {
      detail = (await res.json()).detail
    } catch {
      /* not JSON */
    }
    if (typeof detail === 'string') throw new ApiError(detail, res.status)
    if (detail && typeof detail === 'object' && 'message' in detail) {
      const d = detail as { message: string; fields?: Record<string, string> }
      throw new ApiError(d.message, res.status, d.fields)
    }
    throw new ApiError(`The server returned an error (${res.status}). Try again.`, res.status)
  }
  return res
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await send(path, init)
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })
const put = (body: unknown): RequestInit => ({ method: 'PUT', body: JSON.stringify(body) })

export const api = {
  status: () => request<ServerStatus>('/status'),
  lessons: () => request<LessonSummary[]>('/lessons'),
  create: (title: string, objective: string, options: string | NewLessonOptions = {}) =>
    request<Lesson>('/lessons', json({ title, objective, ...(typeof options === 'string' ? { audience: options } : options) })),
  lesson: (id: string) => request<Lesson>(`/lessons/${id}`),
  remove: (id: string) => request<void>(`/lessons/${id}`, { method: 'DELETE' }),
  save: (id: string, content: string, note = '') =>
    request<Lesson>(`/lessons/${id}/content`, { method: 'PUT', body: JSON.stringify({ content, note }) }),
  /** acceptThin: go on although few reliable sources were found. The lesson keeps a warning. */
  run: (id: string, step: StepName | 'plan', acceptThin = false) =>
    request<Lesson>(`/lessons/${id}/run`, json({ step, accept_thin: acceptThin })),
  plan: (id: string) => request<{ plan: LessonPlan | null; misconceptions: Misconception[] }>(`/lessons/${id}/plan`),
  /** Section minutes must add up to the lesson's length. */
  savePlan: (id: string, changes: Partial<Pick<LessonPlan, 'sections' | 'needs' | 'forms'>> & { country?: string }) =>
    request<{ plan: LessonPlan; misconceptions: Misconception[] }>(`/lessons/${id}/plan`, put(changes)),
  documents: () => request<UploadedDocument[]>('/documents'),
  /** PDF, Word, PowerPoint or text. */
  upload: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<UploadedDocument>('/documents', { method: 'POST', body })
  },
  removeDocument: (id: string) => request<void>(`/documents/${id}`, { method: 'DELETE' }),
  issue: (id: string, layer: Layer | 'class', issueId: string, action: 'apply' | 'apply-ai' | 'dismiss' | 'reopen') =>
    request<Lesson>(`/lessons/${id}/qc/${layer}/issues/${issueId}/${action}`, { method: 'POST' }),
  versions: (id: string) => request<Version[]>(`/lessons/${id}/versions`),
  version: (id: string, versionId: number) => request<Version>(`/lessons/${id}/versions/${versionId}`),
  restore: (id: string, versionId: number) =>
    request<Lesson>(`/lessons/${id}/versions/${versionId}/restore`, { method: 'POST' }),
  exportUrl: (id: string, kind: string) => `/api/lessons/${id}/export/${kind}`,
}

export function errorText(err: unknown): string {
  return err instanceof Error ? err.message : 'Something went wrong. Try again.'
}

/** The learning loop: misunderstandings, quiz, answers, results, repair. */
export const loop = {
  overview: (lessonId: string) => request<{ misconceptions: Misconception[]; quizzes: Quiz[] }>(`/lessons/${lessonId}/loop`),
  /** Up to 3. Send `excerpt` only to change the linked passage. */
  saveMisconceptions: (lessonId: string, items: { id?: string; text: string; excerpt?: string }[]) =>
    request<Misconception[]>(`/lessons/${lessonId}/misconceptions`, put({ items })),

  // These start AI work and return at once. Wait for them with `finished`.
  suggestMisconceptions: (lessonId: string) =>
    request<Job<{ added: number }>>(`/lessons/${lessonId}/misconceptions/suggest`, { method: 'POST' }),
  createQuiz: (lessonId: string, parentId?: string) =>
    request<Job<{ quiz_id: string; warnings: number }>>(`/lessons/${lessonId}/quizzes`, json({ parent_id: parentId ?? null })),
  repair: (quizId: string) =>
    request<Job<{ repairs: number; starters: number }>>(`/quizzes/${quizId}/repair`, { method: 'POST' }),

  quiz: (quizId: string) => request<Quiz>(`/quizzes/${quizId}`),
  editQuiz: (quizId: string, questions: Omit<QuizQuestion, 'id'>[]) => request<Quiz>(`/quizzes/${quizId}`, put({ questions })),
  removeQuiz: (quizId: string) => request<void>(`/quizzes/${quizId}`, { method: 'DELETE' }),
  /** Locks the quiz without printing, for classes whose totals will be typed in. */
  freeze: (quizId: string) => request<Quiz>(`/quizzes/${quizId}/freeze`, { method: 'POST' }),
  /** Locks the quiz and returns a PDF with one numbered sheet per student. */
  sheets: async (quizId: string, count: number) =>
    (await send(`/quizzes/${quizId}/sheets?count=${count}`, { method: 'POST' })).blob(),

  results: (quizId: string) => request<QuizResults>(`/quizzes/${quizId}/results`),
  /** Photos (JPEG, PNG, HEIC) or scanned PDFs. */
  scan: (quizId: string, files: File[]) => {
    const body = new FormData()
    for (const f of files) body.append('files', f)
    return request<{ files: ScanOutcome[]; results: QuizResults }>(`/quizzes/${quizId}/scans`, { method: 'POST', body })
  },
  /** Counts for answers that weren't photographed. They are added to the scanned sheets. */
  saveTotals: (quizId: string, totals: Record<string, QuestionCounts>) =>
    request<QuizResults>(`/quizzes/${quizId}/totals`, put({ totals })),
  changeSettings: (quizId: string, settings: { excluded?: string[]; same_group?: boolean }) =>
    request<QuizResults>(`/quizzes/${quizId}/settings`, put(settings)),
  settle: (quizId: string, responseId: string, questionId: string, answer: OptionKey | null) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}/settle`, json({ question_id: questionId, answer })),
  /** keep: a photocopied sheet from another student. Otherwise it was the same sheet twice. */
  decideDuplicate: (quizId: string, responseId: string, keep: boolean) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}/duplicate`, json({ keep })),
  removeSheet: (quizId: string, responseId: string) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}`, { method: 'DELETE' }),
}

/** Wait for a job. Resolves with its result, or throws with a message to show. */
export async function finished<T>(job: Job<T>, signal?: AbortSignal): Promise<T> {
  let current = job
  while (current.status === 'pending' || current.status === 'running') {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    signal?.throwIfAborted()
    current = await request<Job<T>>(`/jobs/${job.id}`)
  }
  if (current.status === 'failed') throw new ApiError(current.error ?? 'That did not work. Try again.', 500)
  return current.result as T
}
