import { useEffect, useRef, useState } from 'react'
import { api, errorText } from '../api'
import type { NewLessonOptions, ServerStatus, UploadedDocument } from '../types'
import { readStorage, writeStorage } from '../util'
import { Icon } from './Icon'
import { Menu } from './Menu'
import { Pill } from './Pill'

export const LENGTHS = [20, 30, 45, 60, 90, 120]
const KEY = 'lectern:setup'
type Setup = Required<Pick<NewLessonOptions, 'level' | 'minutes' | 'language' | 'document_ids'>>

/** Level, length and language are remembered, because a teacher rarely changes them. */
export function useSetup() {
  const [setup, setSetup] = useState<Setup>(() => {
    const base: Setup = { level: 'upper_secondary', minutes: 45, language: 'en', document_ids: [] }
    try { return { ...base, ...JSON.parse(readStorage(KEY) ?? '{}'), document_ids: [] } } catch { return base }
  })
  const change = (next: Partial<Setup>) => setSetup((s) => {
    const now = { ...s, ...next }
    writeStorage(KEY, JSON.stringify({ level: now.level, minutes: now.minutes, language: now.language }))
    return now
  })
  return [setup, change] as const
}

const short = (label: string) => label.replace(/\s*\(.*/, '')

export function SetupRow({ status, setup, onChange, drop }: {
  status: ServerStatus | null
  setup: Setup
  onChange: (next: Partial<Setup>) => void
  /** The area files can be dropped on. */
  drop: React.RefObject<HTMLElement>
}) {
  const [files, setFiles] = useState<UploadedDocument[]>([])
  const [sending, setSending] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const chosen = useRef(setup.document_ids)
  chosen.current = setup.document_ids
  useEffect(() => { api.documents().then((d) => setFiles(Array.isArray(d) ? d : []), () => undefined) }, [])

  const toggle = (id: string) => onChange({ document_ids: chosen.current.includes(id) ? chosen.current.filter((x) => x !== id) : [...chosen.current, id] })
  const upload = async (list: FileList | File[]) => {
    setError(null)
    for (const file of Array.from(list)) {
      setSending((n) => n + 1)
      try {
        const doc = await api.upload(file)
        setFiles((f) => [doc, ...f.filter((x) => x.id !== doc.id)])
        if (!chosen.current.includes(doc.id)) { chosen.current = [...chosen.current, doc.id]; onChange({ document_ids: chosen.current }) }
      } catch (e) {
        setError(`${file.name}: ${errorText(e)}`)
      } finally {
        setSending((n) => n - 1)
      }
    }
  }
  const send = useRef(upload)
  send.current = upload
  useEffect(() => {
    const el = drop.current
    if (!el) return
    const over = (e: DragEvent) => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); el.classList.add('dropping') } }
    const out = (e: DragEvent) => { if (!el.contains(e.relatedTarget as Node)) el.classList.remove('dropping') }
    const put = (e: DragEvent) => { if (e.dataTransfer?.files.length) { e.preventDefault(); el.classList.remove('dropping'); send.current(e.dataTransfer.files) } }
    el.addEventListener('dragover', over)
    el.addEventListener('dragleave', out)
    el.addEventListener('drop', put)
    return () => { el.removeEventListener('dragover', over); el.removeEventListener('dragleave', out); el.removeEventListener('drop', put) }
  }, [drop])

  // Said before a file is chosen, because it can't be taken back afterwards.
  const privacy = !status || status.llm.stays_here ? null
    : status.llm.provider === 'gemini' ? 'Text from your file is sent to Google. With a free key, Google may use it to improve its products, and people may read it. Don’t upload anything confidential.'
    : 'Text from your file is sent to an AI company. Don’t upload anything confidential.'
  useEffect(() => { drop.current?.setAttribute('data-drop', `Drop your file to build the lesson on it.${privacy ? ` ${privacy}` : ''}`) }, [drop, privacy])
  const levels = status?.levels ?? [], languages = status?.languages ?? []
  const level = levels.find((l) => l.id === setup.level), language = languages.find((l) => l.id === setup.language)
  const mine = files.filter((f) => setup.document_ids.includes(f.id))
  return (
    <div className="setup">
      <Pill aria-label="Lesson settings" className="on-glass">
        <Menu label={level ? short(level.label) : 'Level'} up>
          {levels.map((l) => <button type="button" key={l.id} aria-current={l.id === setup.level || undefined} onClick={() => onChange({ level: l.id })}>{l.label}</button>)}
        </Menu>
        <Menu label={`${setup.minutes} min`} up>
          {LENGTHS.map((m) => <button type="button" key={m} aria-current={m === setup.minutes || undefined} onClick={() => onChange({ minutes: m })}>{m} minutes</button>)}
        </Menu>
        <Menu label={language?.name ?? 'English'} up wide>
          {languages.map((l) => <button type="button" key={l.id} aria-current={l.id === setup.language || undefined} onClick={() => onChange({ language: l.id })}>{l.name}</button>)}
        </Menu>
        <Menu label={sending ? 'Reading…' : 'Your files'} up>
          {privacy && <p className="menu-note">{privacy}</p>}
          <button type="button" onClick={() => input.current?.click()}><b>Choose a file</b><span>PDF, Word, PowerPoint, text</span></button>
          {files.slice(0, 6).map((f) => (
            <button type="button" key={f.id} aria-current={setup.document_ids.includes(f.id) || undefined} onClick={() => toggle(f.id)}>
              <em>{f.title}</em>{setup.document_ids.includes(f.id) && <Icon name="check" size={16} />}
            </button>
          ))}
        </Menu>
      </Pill>
      <input ref={input} type="file" hidden multiple accept=".pdf,.docx,.pptx,.txt,.md" aria-label="Upload your material" onChange={(e) => { if (e.target.files) upload(e.target.files); e.target.value = '' }} />
      {(mine.length > 0 || error) && (
        <ul className="files" aria-label="Material this lesson will use">
          {mine.map((f) => (
            <li key={f.id}><span>{f.title}</span><small>{f.pages} {f.pages === 1 ? 'page' : 'pages'}</small>
              <button type="button" aria-label={`Do not use ${f.title}`} onClick={() => toggle(f.id)}>×</button></li>
          ))}
          {error && <li className="error" role="alert">{error}</li>}
        </ul>
      )}
    </div>
  )
}
