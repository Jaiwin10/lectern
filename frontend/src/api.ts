import type {
  Course, CourseEntry, CourseSummary, Derived, DerivedKind, Job, Layer, Lesson, LessonPlan, LessonSummary,
  Memory, Misconception, NewLessonOptions, OptionKey, QuestionCounts, Quiz, QuizQuestion, QuizResults,
  ScanOutcome, ServerStatus, StepName, TeachingClass, UploadedDocument, Version,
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
  // The session ended while this page was open. Loading it again shows the sign-in page, then comes back here.
  if (res.status === 401) location.reload()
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
  /** Leave the objective empty and Lectern chooses one for the topic. */
  create: (title: string, objective: string, options: string | NewLessonOptions = {}) =>
    request<Lesson>('/lessons', json({ title, objective, ...(typeof options === 'string' ? { audience: options } : options) })),
  lesson: (id: string) => request<Lesson>(`/lessons/${id}`),
  remove: (id: string) => request<void>(`/lessons/${id}`, { method: 'DELETE' }),
  save: (id: string, content: string, note = '') =>
    request<Lesson>(`/lessons/${id}/content`, { method: 'PUT', body: JSON.stringify({ content, note }) }),
  /** acceptThin: go on although few reliable sources were found. The lesson keeps a warning. */
  run: (id: string, step: StepName | 'plan' | 'material', acceptThin = false) =>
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

/** Adds ?class_id=… . Leave it out for everyone, or use NO_CLASS. */
const forClass = (classId?: string | null) => (classId ? `?class_id=${encodeURIComponent(classId)}` : '')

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
  /** `lessonId` picks the lesson when a review quiz covers several. */
  repair: (quizId: string, classId?: string | null, lessonId?: string) =>
    request<Job<{ repairs: number; starters: number }>>(`/quizzes/${quizId}/repair${forClass(classId)}${lessonId ? `${classId ? '&' : '?'}lesson_id=${lessonId}` : ''}`, { method: 'POST' }),

  quiz: (quizId: string) => request<Quiz>(`/quizzes/${quizId}`),
  editQuiz: (quizId: string, questions: Omit<QuizQuestion, 'id'>[]) => request<Quiz>(`/quizzes/${quizId}`, put({ questions })),
  removeQuiz: (quizId: string) => request<void>(`/quizzes/${quizId}`, { method: 'DELETE' }),
  /** Locks the quiz without printing, for classes whose totals will be typed in. */
  freeze: (quizId: string) => request<Quiz>(`/quizzes/${quizId}/freeze`, { method: 'POST' }),
  /** Locks the quiz and returns a PDF with one numbered sheet per student. */
  sheets: async (quizId: string, count: number) =>
    (await send(`/quizzes/${quizId}/sheets?count=${count}`, { method: 'POST' })).blob(),

  results: (quizId: string, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/results${forClass(classId)}`),
  /** Photos (JPEG, PNG, HEIC) or scanned PDFs. */
  scan: (quizId: string, files: File[], classId?: string | null) => {
    const body = new FormData()
    for (const f of files) body.append('files', f)
    return request<{ files: ScanOutcome[]; results: QuizResults }>(`/quizzes/${quizId}/scans${forClass(classId)}`, { method: 'POST', body })
  },
  /** Counts for answers that weren't photographed. They are added to the scanned sheets. */
  saveTotals: (quizId: string, totals: Record<string, QuestionCounts>, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/totals${forClass(classId)}`, put({ totals })),
  changeSettings: (quizId: string, settings: { excluded?: string[]; same_group?: boolean }, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/settings${forClass(classId)}`, put(settings)),
  settle: (quizId: string, responseId: string, questionId: string, answer: OptionKey | null, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}/settle${forClass(classId)}`, json({ question_id: questionId, answer })),
  /** keep: a photocopied sheet from another student. Otherwise it was the same sheet twice. */
  decideDuplicate: (quizId: string, responseId: string, keep: boolean, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}/duplicate${forClass(classId)}`, json({ keep })),
  removeSheet: (quizId: string, responseId: string, classId?: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/responses/${responseId}${forClass(classId)}`, { method: 'DELETE' }),
}

/** Classes keep results apart. Everything in `loop` that takes a classId works on one class. */
export const classes = {
  list: () => request<TeachingClass[]>('/classes'),
  create: (name: string) => request<TeachingClass>('/classes', json({ name })),
  rename: (id: string, name: string) => request<TeachingClass>(`/classes/${id}`, put({ name })),
  /** Its answers stay, without a class. */
  remove: (id: string) => request<void>(`/classes/${id}`, { method: 'DELETE' }),
  /** Move a pile added under the wrong class. Null means "no class". Returns the target's results. */
  move: (quizId: string, source: string | null, target: string | null) =>
    request<QuizResults>(`/quizzes/${quizId}/move`, json({ source, target })),
  /** What a class has been checked on over time, and what to check next. */
  memory: (classId?: string | null) => request<Memory>(`/memory${forClass(classId)}`),
  /** Writes a quiz on the three most overdue ideas. Wait for it with `finished`. */
  review: (classId?: string | null) =>
    request<Job<{ quiz_id: string; warnings: number }>>(`/memory/review${forClass(classId)}`, { method: 'POST' }),
}

/** Easier and harder versions, notes, worksheet and slides, all made from the checked lesson. */
export const derived = {
  list: (lessonId: string) => request<Derived[]>(`/lessons/${lessonId}/derived`),
  /** Making a kind again replaces it. Wait for it with `finished`. */
  make: (lessonId: string, kind: DerivedKind) =>
    request<Job<{ kind: DerivedKind; notes: number }>>(`/lessons/${lessonId}/derived`, json({ kind })),
  save: (lessonId: string, kind: DerivedKind, content: string) =>
    request<Derived>(`/lessons/${lessonId}/derived/${kind}`, put({ content })),
  remove: (lessonId: string, kind: DerivedKind) => request<void>(`/lessons/${lessonId}/derived/${kind}`, { method: 'DELETE' }),
  // Download links. `student` leaves out teacher notes, and a worksheet's answers.
  lessonWordUrl: (lessonId: string, student = false) => `/api/lessons/${lessonId}/docx?student=${student}`,
  wordUrl: (lessonId: string, kind: DerivedKind, student = false) => `/api/lessons/${lessonId}/derived/${kind}/docx?student=${student}`,
  slidesUrl: (lessonId: string) => `/api/lessons/${lessonId}/pptx`,
}

export const courses = {
  list: () => request<CourseSummary[]>('/courses'),
  /** Maps the syllabus. Wait for `job` with `finished`, then read the course. */
  /** Give `syllabus`, or `syllabus_document` (an uploaded file's id), or both. */
  create: (course: { title: string; syllabus?: string; syllabus_document?: string; lessons?: number; class_id?: string | null } & NewLessonOptions) =>
    request<{ id: string; job: Job<{ lessons: number }> }>('/courses', json(course)),
  read: (id: string) => request<Course>(`/courses/${id}`),
  /** Links may only point to earlier lessons. Leave out an entry's id to add a new one. */
  save: (
    id: string,
    changes: { title?: string; class_id?: string | null; entries?: (Pick<CourseEntry, 'title' | 'objective' | 'needs'> & { id?: string })[] },
  ) => request<Course>(`/courses/${id}`, put(changes)),
  /** Only before any lesson is written. */
  remap: (id: string) => request<Job<{ lessons: number }>>(`/courses/${id}/map`, { method: 'POST' }),
  /** Compare the map with the syllabus again. Result: settings.coverage. */
  checkCoverage: (id: string) => request<Job<{ checked: boolean; missing: string[]; extra: string[] }>>(`/courses/${id}/coverage`, { method: 'POST' }),
  /** The course plan as a Word file. */
  planUrl: (id: string) => `/api/courses/${id}/docx`,
  /** Its lessons stay in the library. */
  remove: (id: string) => request<void>(`/courses/${id}`, { method: 'DELETE' }),
  /** Stops after the plan unless reviewPlan is false. */
  startLesson: (id: string, entryId: string, reviewPlan = true) =>
    request<{ lesson_id: string }>(`/courses/${id}/entries/${entryId}/lesson`, json({ review_plan: reviewPlan })),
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
