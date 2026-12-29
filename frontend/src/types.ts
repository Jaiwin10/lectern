export type StepName = 'research' | 'draft' | 'qc_facts' | 'qc_teaching'
export type StepStatus = 'idle' | 'pending' | 'running' | 'done' | 'failed' | 'blocked'

export interface Step {
  status: StepStatus
  error: string | null
  started_at: number | null
  finished_at: number | null
}

export interface WebSource {
  id: string
  /** 'upload' is the teacher's own page; its url opens inside Lectern. 'study' is research on student misunderstandings. */
  kind: 'web' | 'upload' | 'study'
  title: string
  url: string
  domain: string
  tier: 'high' | 'good' | 'fair' | 'unknown' | 'low'
  tier_label: string
  content: string
  provider: string
  query?: string
}

export interface Book {
  id: string
  kind: 'book'
  title: string
  authors: string[]
  year?: string
  publisher?: string
  url: string
  description?: string
  provider: string
}

export interface Video {
  id: string
  kind: 'video'
  video_id: string
  title: string
  channel?: string
  url: string
  duration_sec?: number | null
  views?: number | null
  verified: boolean
  provider: string
}

export interface Research {
  queries: string[]
  web: WebSource[]
  books: Book[]
  videos: Video[]
  notes: string[]
  providers: Record<string, string>
  /** Missing on lessons made before the research agent. */
  images?: Picture[]
  coverage?: { id: string; question: string; status: 'full' | 'partial' | 'none'; sources: string[]; missing: string }[]
  /** What the agent did in each round. */
  trace?: { round: number; queries: string[]; found: Record<string, number>; covered?: number; questions?: number; missing?: string[] }[]
  /** Few reliable sources: always show a warning on the lesson. */
  thin?: boolean
  collected_at: number
}

export interface Issue {
  id: string
  severity: 'high' | 'medium' | 'low'
  category: string
  location: string
  excerpt: string
  problem: string
  suggestion: string
  fix: { type: 'replace' | 'insert_after' | 'none'; text: string }
  status: 'open' | 'applied' | 'dismissed'
  applicable?: boolean
  /** Classroom repairs only. `check` is null when there was no text to check. */
  misconception_id?: string
  check?: FactCheck | null
}

export interface Check {
  id: string
  label: string
  status: 'pass' | 'warn' | 'fail'
  detail: string
}

export interface Claim {
  claim: string
  verdict: 'supported' | 'well_established' | 'unsupported' | 'misleading' | 'incorrect'
  sources: string[]
  note: string
}

interface ReportBase {
  summary: string
  issues: Issue[]
  checks: Check[]
  content_hash: string
  ran_at: number
  model: string
  stale?: boolean
}

export interface FactsReport extends ReportBase {
  score: number | null
  /** Prefer these plain counts to `score`. Missing on older reviews. */
  counts?: Record<Claim['verdict'], number>
  claims: Claim[]
  source_review: { source_id: string; relevance: string; reliability: string; note: string }[]
  gaps: string[]
}

export interface TeachingReport extends ReportBase {
  score: number | null
  coverage: { component: string; coverage: 'full' | 'partial' | 'missing'; where: string; practiced: boolean; note: string }[]
  rubric: { dimension: string; score: number; reason: string }[]
  strengths: string[]
}

export interface TimingSection {
  heading: string
  planned: number | null
  words: number
  code_lines: number
  reading: number
  estimated: number
  kind: 'activity' | 'reading'
  optional: boolean
}

export interface Timing {
  sections: TimingSection[]
  planned_total: number
  estimated_total: number
  words: number
  wpm: number
  target: number
  fits: boolean
  warnings: string[]
}

export interface Lesson {
  id: string
  title: string
  objective: string
  audience: string
  /** Empty on older lessons. Labels come from `status().levels`. */
  level: string
  minutes: number
  language: string
  country: string
  plan: LessonPlan | null
  document_ids: string[] | null
  content: string
  research: Research | null
  qc_facts: FactsReport | null
  qc_teaching: TeachingReport | null
  qc_class: ClassReport | null
  steps: Record<StepName, Step>
  created_at: number
  updated_at: number
  timing: Timing | null
  busy: boolean
  version_count: number
}

export interface LessonSummary {
  id: string
  title: string
  objective: string
  steps: Record<StepName, Step>
  created_at: number
  updated_at: number
}

export interface Version {
  id: number
  note: string
  author: 'ai' | 'instructor' | 'qc'
  created_at: number
  size: number
  content?: string
}

export interface ServerStatus {
  llm: { provider: string; model: string; qc_model: string; configured: boolean }
  research: { web: string; videos: string; books_provider: string }
  levels: { id: string; label: string }[]
  languages: { id: string; name: string }[]
}

export type Layer = 'facts' | 'teaching'

// ---------------------------------------------------------------- learning loop

export interface FactCheck {
  ok: boolean
  note: string
}

/** Repairs suggested by quiz results. Apply or dismiss its issues with layer 'class'. */
export interface ClassReport extends ReportBase {
  score: null
  quiz_id: string
  starters: { misconception_id: string; text: string; markdown: string; check: FactCheck }[]
}

export interface Job<T = unknown> {
  id: string
  lesson_id: string
  kind: string
  status: 'pending' | 'running' | 'done' | 'failed'
  error: string | null
  result: T | null
}

export interface Misconception {
  id: string
  text: string
  /** Who raised it: the teacher, a quoted source, or the AI on its own. */
  origin: 'teacher' | 'source' | 'ai'
  source_id: string | null
  heading: string
  excerpt: string
  /** False when the passage is missing from the current lesson text. */
  linked: boolean
}

export type OptionKey = 'A' | 'B' | 'C' | 'D'
export type QuestionCounts = Partial<Record<OptionKey | 'blank', number>>

export interface QuizQuestion {
  id: string
  text: string
  options: { key: OptionKey; text: string; correct: boolean; misconception_id: string | null }[]
  explanation: string
}

export interface Quiz {
  id: string
  lesson_id: string
  /** Set on a second quiz: the first quiz it is compared with. */
  parent_id: string | null
  questions: QuizQuestion[]
  misconceptions: { id: string; text: string; heading: string; excerpt: string }[]
  /** Doubts from a second check of the answer key. Show them before the quiz is used. */
  warnings: { question_id: string; note: string }[]
  excluded: string[]
  totals: Record<string, QuestionCounts>
  same_group: boolean
  version_id: number | null
  created_at: number
  /** Set once printed or started. After that the questions can't change. */
  frozen_at: number | null
}

export interface Rate {
  choices: number
  answers: number
  /** 0 to 1, or null when nobody answered a question that tests it. */
  rate: number | null
}

export interface Finding extends Rate {
  misconception_id: string
  text: string
  heading: string
  excerpt: string
  linked: boolean
  flagged: boolean
  questions: { question_id: string; options: OptionKey[]; choices: number; answers: number; excluded: boolean }[]
}

export interface Comparison {
  rows: {
    misconception_id: string
    text: string
    repaired: boolean
    before: Rate
    after: Rate | null
    change: number | null
  }[]
  /** Always show these. They say what the comparison can't prove. */
  notes: string[]
  same_group: boolean
}

export interface QuizResults {
  quiz_id: string
  respondents: number
  /** Fewer than 10 people: too few to draw a conclusion. */
  small_group: boolean
  sheets: number
  counts: Record<string, Record<OptionKey | 'blank', number>>
  findings: Finding[]
  totals: Record<string, QuestionCounts>
  excluded: string[]
  to_settle: { response_id: string; sheet_no: string; question_id: string; marks: OptionKey[]; crop: string | null }[]
  duplicates: { response_id: string; sheet_no: string; answers: Record<string, OptionKey | null> }[]
  comparison: Comparison | null
}

export interface ScanOutcome {
  file: string
  status: 'read' | 'check' | 'duplicate' | 'failed'
  message: string
}

// ---------------------------------------------------------------- topic plan and uploads

export type SectionKind =
  | 'hook' | 'explain' | 'example' | 'practice' | 'activity' | 'discussion' | 'check' | 'recap' | 'watch'

export interface LessonPlan {
  topic_english: string
  forms: string[]
  sections: { title: string; kind: SectionKind; minutes: number; covers: string }[]
  needs: { id: string; question: string; queries: string[] }[]
  /** What differs between countries, when that matters for this topic. */
  country_note: string
  /** Ask the teacher for a country before writing. */
  ask_country: boolean
  studies: { id: string; title: string; url: string }[]
  accept_thin: boolean
}

export interface Picture {
  id: string
  title: string
  description: string
  image: string
  url: string
  author: string
  licence: string
}

export interface UploadedDocument {
  id: string
  title: string
  pages: number
  characters: number
  /** Null while meaning-based search is being prepared. The file is usable already. */
  embedded_with: string | null
  created_at: number
}

export interface NewLessonOptions {
  audience?: string
  level?: string
  minutes?: number
  language?: string
  country?: string
  document_ids?: string[]
  /** Stop after the plan so the teacher can change it. Continue with `run(id, 'research')`. */
  review_plan?: boolean
}
