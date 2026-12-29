import { useEffect, useRef } from 'react'

/** A gap in a sentence that you type straight into. It wraps with the line like any other word. */
export function Blank({ label, value, onChange, placeholder, invalid, onEnter, max = 600, autoFocus }: {
  label: string
  value: string
  onChange: (v: string) => void
  placeholder: string
  invalid?: string
  onEnter: () => void
  max?: number
  autoFocus?: boolean
}) {
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (ref.current && ref.current.textContent !== value) ref.current.textContent = value
  }, [value])
  useEffect(() => { if (autoFocus) ref.current?.focus() }, [autoFocus])
  return (
    <span
      ref={ref}
      className={`blank ${invalid ? 'invalid' : ''}`}
      contentEditable
      suppressContentEditableWarning
      role="textbox"
      tabIndex={0}
      aria-label={label}
      aria-invalid={!!invalid}
      aria-describedby={invalid ? 'say-error' : undefined}
      data-placeholder={placeholder}
      spellCheck={false}
      onInput={(e) => {
        const el = e.currentTarget
        const text = (el.textContent ?? '').replace(/\s*\n\s*/g, ' ')
        if (text.length > max) { el.textContent = value; return }
        if (!text.trim() && el.innerHTML) el.innerHTML = '' // browsers leave a stray <br>
        onChange(text)
      }}
      onPaste={(e) => {
        e.preventDefault()
        const text = e.clipboardData.getData('text/plain').replace(/\s+/g, ' ')
        document.execCommand('insertText', false, text)
      }}
      onDrop={(e) => e.preventDefault()}
      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); onEnter() } }}
    />
  )
}
