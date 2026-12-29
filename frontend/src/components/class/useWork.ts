import { useCallback, useEffect, useRef, useState } from 'react'
import { errorText, finished } from '../../api'
import type { Job } from '../../types'

export interface Work { label: string; since: number }

/** Runs one slow or quick action at a time and keeps its label and error for the screen. */
export function useWork() {
  const [work, setWork] = useState<Work | null>(null)
  const [error, setError] = useState<string | null>(null)
  const stop = useRef<AbortController | null>(null)
  useEffect(() => () => stop.current?.abort(), [])

  /** `null` label: a quick call that needs no waiting screen. Resolves to undefined on failure. */
  const run = useCallback(async <T,>(label: string | null, action: () => Promise<T>): Promise<T | undefined> => {
    setError(null)
    if (label) setWork({ label, since: Date.now() })
    try {
      return await action()
    } catch (e) {
      if (!(e instanceof DOMException && e.name === 'AbortError')) setError(errorText(e))
      return undefined
    } finally {
      setWork(null)
    }
  }, [])
  const job = useCallback(<T,>(label: string, start: () => Promise<Job<T>>) => run(label, async () => {
    stop.current = new AbortController()
    return finished(await start(), stop.current.signal)
  }), [run])
  return { work, error, setError, run, job }
}
