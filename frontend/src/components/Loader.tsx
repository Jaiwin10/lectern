import { useEffect, useState } from 'react'
import { isCalm } from '../fx/motion'
import { Mark } from './Logo'

const KEY = 'lectern:opened'
const seen = () => { try { return sessionStorage.getItem(KEY) === '1' } catch { return false } }

/** Opening page: A bubble swells around the mark, then opens onto the page. About a second, once per visit. */
export function Loader() {
  const [stage, setStage] = useState<'print' | 'lift' | 'gone'>(() => (isCalm() || seen() ? 'gone' : 'print'))
  useEffect(() => {
    if (stage === 'gone') return
    if (stage === 'lift') {
      const t = window.setTimeout(() => setStage('gone'), 520)
      return () => window.clearTimeout(t)
    }
    try { sessionStorage.setItem(KEY, '1') } catch { /* it will simply play again */ }
    const lift = () => setStage('lift')
    const cap = window.setTimeout(lift, 3000)
    let live = true
    Promise.all([new Promise((r) => window.setTimeout(r, 780)), document.fonts.ready]).then(() => live && lift())
    addEventListener('pointerdown', lift)
    addEventListener('keydown', lift)
    return () => {
      live = false
      window.clearTimeout(cap)
      removeEventListener('pointerdown', lift)
      removeEventListener('keydown', lift)
    }
  }, [stage])
  if (stage === 'gone') return null
  return (
    <div className={`loader ${stage}`} data-ground="red" role="status" aria-label="Opening Lectern">
      <div className="loader-b"><Mark size={92} /></div>
    </div>
  )
}
