import { useSyncExternalStore } from 'react'
import { readStorage, writeStorage } from '../util'

/** "Calm" turns off the cursor, page turns and effects. It follows the system
 *  reduced-motion setting until the user picks for themselves. */
const KEY = 'lectern:calm'
const media = window.matchMedia('(prefers-reduced-motion: reduce)')
const listeners = new Set<() => void>()

export function isCalm(): boolean {
  const stored = readStorage(KEY)
  return stored === null ? media.matches : stored === '1'
}
function apply() {
  document.documentElement.classList.toggle('calm', isCalm())
  listeners.forEach((l) => l())
}
export function setCalm(on: boolean) {
  writeStorage(KEY, on ? '1' : '0')
  apply()
}
media.addEventListener('change', apply)
document.documentElement.classList.toggle('calm', isCalm())

export function useCalm(): boolean {
  return useSyncExternalStore((cb) => {
    listeners.add(cb)
    return () => listeners.delete(cb)
  }, isCalm)
}
