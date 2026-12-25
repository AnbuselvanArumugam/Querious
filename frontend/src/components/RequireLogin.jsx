import { useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAccount } from '../state/context.js'
import AccountFrame from './AccountFrame.jsx'
import { Avatar } from './Brand.jsx'
import { Button, ErrorNote } from './ui.jsx'

// Fetch the app while the login is being checked, instead of after it.
import('./Workspace.jsx').catch(() => {})
import('../pages/Chat.jsx').catch(() => {})

/** Shows the app to people who may use it, and everyone else what to do first. */
export default function RequireLogin({ children }) {
  const { status, user } = useAccount()
  const { pathname } = useLocation()
  if (status === 'off') return children
  // The key gives another account a clean start, with nothing left on screen.
  if (status === 'in') return <div key={user.id}>{children}</div>
  // After logging out on the account page, the next login should open the chat.
  if (status === 'out') return <Navigate to="/login" replace state={pathname === '/app/account' ? null : { from: pathname }} />
  if (status === 'unverified') return <ConfirmEmail />
  return <Waiting />
}

/** While the login service is starting, or when it could not. */
export function Waiting() {
  const { status, failure, retry } = useAccount()
  return (
    <AccountFrame title="Querious">
      {status === 'failed' ? (
        <ErrorNote error={failure}>
          <Button variant="primary" className="mt-4" onClick={retry}>Try again</Button>
        </ErrorNote>
      ) : (
        <p className="flex items-center gap-3 text-muted" role="status"><Avatar busy /> Opening Querious</p>
      )}
    </AccountFrame>
  )
}

function ConfirmEmail() {
  const { user, checkVerified, resendLink, logOut } = useAccount()
  const [note, setNote] = useState(null)
  const [busy, setBusy] = useState(false)

  // The link opens in another tab or on a phone, so look now and then.
  useEffect(() => {
    const look = () => document.visibilityState === 'visible' && checkVerified().catch(() => {})
    const timer = setInterval(look, 5000)
    document.addEventListener('visibilitychange', look)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', look)
    }
  }, [checkVerified])

  const act = (action, done) => async () => {
    setBusy(true)
    try {
      await action()
      setNote({ text: done })
    } catch (error) {
      setNote({ text: error.message, bad: true })
    }
    setBusy(false)
  }

  return (
    <AccountFrame title="Check your email">
      <p className="leading-relaxed">
        We sent a link to <strong className="font-semibold [overflow-wrap:anywhere]">{user.email}</strong>. Open it to
        confirm the address is yours. This page then carries on by itself.
      </p>
      <p className="mt-3 text-sm text-muted">Nothing there after a minute? Look in your spam folder.</p>
      <div className="mt-6 flex flex-wrap gap-2">
        <Button variant="primary" disabled={busy} onClick={act(checkVerified, 'Not confirmed yet. Open the link in the email first.')}>
          I opened the link
        </Button>
        <Button disabled={busy} onClick={act(resendLink, 'A new link is on its way.')}>Send it again</Button>
      </div>
      {note && <p role={note.bad ? 'alert' : 'status'} className={`mt-4 text-sm ${note.bad ? 'text-danger' : ''}`}>{note.text}</p>}
      <p className="mt-8 text-sm text-muted">
        Wrong address? <button type="button" className="font-medium text-ink underline" onClick={() => logOut()}>Use another account</button>
      </p>
    </AccountFrame>
  )
}
