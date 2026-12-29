import { useState } from 'react'
import { deleteAccount, signOut, type Account } from '../account'
import { Menu } from './Menu'

export function AccountMenu({ user }: { user: Account }) {
  const [broken, setBroken] = useState(false)
  const remove = async () => {
    const typed = window.prompt(`This deletes your account with every lesson, class, course and file in it, for good.\n\nType ${user.email} to go ahead.`)
    if (typed === null) return
    const problem = await deleteAccount(typed)
    if (problem) window.alert(problem)
  }
  const face = user.picture && !broken ? <img src={user.picture} alt="" referrerPolicy="no-referrer" onError={() => setBroken(true)} /> : <b aria-hidden="true">{(user.name || user.email).trim().charAt(0).toUpperCase()}</b>
  return (
    <div className="me">
      <Menu label={<><span className="sr">Your account</span>{face}</>}>
        <p className="menu-note"><b>{user.name}</b><br />{user.email}</p>
        <button type="button" onClick={signOut}>Sign out</button>
        <button type="button" onClick={remove}>Delete my account…</button>
      </Menu>
    </div>
  )
}
