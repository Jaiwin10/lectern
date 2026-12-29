import { useEffect, useState } from 'react'
import { isCalm } from '../fx/motion'
import { Mark } from './Logo'

const KEY = 'lectern:opened'
function seen() {
  try {
    return sessionStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

/** Opening page: the mark is stamped into the cover, then the cover opens. Once per visit. */
export function Loader() {
  const [stage, setStage] = useState<'stamp' | 'open' | 'gone'>(() => (isCalm() || seen() ? 'gone' : 'stamp'))

  useEffect(() => {
    if (stage === 'gone') return
    if (stage === 'open') {
      const t = window.setTimeout(() => setStage('gone'), 1000)
      return () => window.clearTimeout(t)
    }
    try {
      sessionStorage.setItem(KEY, '1')
    } catch {
      /* it will simply play again */
    }
    let live = true
    const open = () => live && setStage('open')
    // Never hold the page longer than 4 seconds, even if a font is slow.
    const cap = window.setTimeout(open, 4000)
    Promise.all([new Promise((r) => window.setTimeout(r, 1500)), document.fonts.ready]).then(open)
    addEventListener('pointerdown', open)
    addEventListener('keydown', open)
    return () => {
      live = false
      window.clearTimeout(cap)
      removeEventListener('pointerdown', open)
      removeEventListener('keydown', open)
    }
  }, [stage])

  if (stage === 'gone') return null
  return (
    <div className={`loader ${stage}`} data-ground="red" role="status" aria-label="Opening Lectern">
      <div className="loader-cover cloth">
        <div className="loader-frame" />
        <div className="loader-brand">
          <Mark size={112} />
          <span>Lectern</span>
        </div>
      </div>
    </div>
  )
}
