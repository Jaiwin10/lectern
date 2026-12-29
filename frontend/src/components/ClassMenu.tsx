import { useCallback, useEffect, useState } from 'react'
import { classes, errorText } from '../api'
import type { TeachingClass } from '../types'
import { readStorage, writeStorage } from '../util'
import { Menu } from './Menu'

const KEY = 'lectern:class'

/** The teacher's classes, and the one in use. Null is every class together. */
export function useClasses() {
  const [list, setList] = useState<TeachingClass[] | null>(null)
  const [id, setId] = useState<string | null>(() => readStorage(KEY))
  const refresh = useCallback(() => classes.list().then((l) => { setList(l); return l }, () => { setList((was) => was ?? []); return [] as TeachingClass[] }), [])
  useEffect(() => { refresh() }, [refresh])
  const choose = useCallback((next: string | null) => { writeStorage(KEY, next); setId(next) }, [])
  // A class deleted since the last visit is forgotten.
  const known = list?.some((c) => c.id === id) ? id : null
  return { list: list ?? [], ready: list !== null, id: known, name: list?.find((c) => c.id === known)?.name, choose, refresh }
}
export type Classes = ReturnType<typeof useClasses>

export function ClassMenu({ classes: c, all = 'All classes', disabled, onChoose }: { classes: Classes; all?: string; disabled?: boolean; onChoose?: (id: string | null) => void }) {
  const choose = (id: string | null) => { c.choose(id); onChoose?.(id) }
  if (disabled) return <span className="chip-menu off">{c.name ?? all}</span>
  return (
    <div className="chip-menu">
      <Menu label={c.name ?? all}>
        <button type="button" aria-current={c.id === null || undefined} onClick={() => choose(null)}>{all}</button>
        {c.list.map((x) => <button type="button" key={x.id} aria-current={x.id === c.id || undefined} onClick={() => choose(x.id)}><em>{x.name}</em></button>)}
        <NewClass onMade={async (made) => { await c.refresh(); choose(made.id) }} />
      </Menu>
    </div>
  )
}

export function NewClass({ onMade }: { onMade: (c: TeachingClass) => void }) {
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const add = async () => {
    if (!name.trim()) return
    setError(null)
    try { const made = await classes.create(name.trim()); setName(''); onMade(made) } catch (e) { setError(errorText(e)) }
  }
  return (
    <div className="new-class">
      <label><span>New class</span><input value={name} maxLength={60} placeholder="9B" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }} /></label>
      <span className="btn-like" role="button" tabIndex={0} onClick={add} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); add() } }}>Add</span>
      {error && <p role="alert">{error}</p>}
    </div>
  )
}
