import { LogOut } from 'lucide-react'
import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import Page from '../components/Page.jsx'
import { Button, Card } from '../components/ui.jsx'
import { useAccount } from '../state/context.js'
import { Field } from './Login.jsx'

export default function Account() {
  const { user, logOut } = useAccount()
  if (!user) return <Navigate to="/app" replace />
  return (
    <Page title="Account">
      <div className="flex max-w-2xl flex-col gap-3 py-5">
        <Card className="flex flex-wrap items-center gap-4 px-6 py-5">
          <span className="grid size-14 shrink-0 place-items-center rounded-full bg-coal text-xl font-semibold text-cream uppercase">
            {(user.name || user.email)[0]}
          </span>
          <div className="min-w-0 flex-1">
            {user.name && <p className="truncate text-xl font-medium">{user.name}</p>}
            <p className="[overflow-wrap:anywhere]">{user.email}</p>
            <p className="text-sm text-muted">Logs in with {user.usesPassword ? 'a password' : 'Google'}</p>
          </div>
          <Button variant="dark" onClick={() => logOut()}><LogOut size={16} /> Log out</Button>
        </Card>
        {user.usesPassword && <ChangePassword email={user.email} />}
        <DeleteAccount usesPassword={user.usesPassword} />
      </div>
    </Page>
  )
}

function ChangePassword({ email }) {
  const { sendReset } = useAccount()
  const [note, setNote] = useState(null)
  const send = () =>
    sendReset(email).then(
      () => setNote(`A link to set a new password is on its way to ${email}.`),
      (error) => setNote(error.message),
    )
  return (
    <Card className="flex flex-wrap items-center justify-between gap-4 px-6 py-5">
      <div className="min-w-0 flex-1 basis-60">
        <h2 className="text-lg font-medium">Change your password</h2>
        <p className="text-sm text-muted" role="status">{note ?? 'We email you a link to set a new one.'}</p>
      </div>
      <Button onClick={send}>Send the link</Button>
    </Card>
  )
}

function DeleteAccount({ usesPassword }) {
  const { deleteAccount } = useAccount()
  const [asking, setAsking] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await deleteAccount(password) // the page then goes back to the login by itself
    } catch (problem) {
      if (!problem.silent) setError(problem)
      setBusy(false)
    }
  }
  return (
    <Card className="px-6 py-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0 flex-1 basis-60">
          <h2 className="text-lg font-medium">Delete your account</h2>
          <p className="text-sm text-muted">Removes your login, files, questions and dashboard. This cannot be undone.</p>
        </div>
        {!asking && <Button onClick={() => setAsking(true)}>Delete account</Button>}
      </div>
      {asking && (
        <form onSubmit={submit} className="mt-4 flex max-w-sm flex-col gap-4">
          {usesPassword ? (
            <Field label="Your password, to confirm" type="password" required autoFocus autoComplete="current-password" value={password} onChange={setPassword} />
          ) : (
            <p className="text-sm">Google will ask you to choose your account again, to confirm it is you.</p>
          )}
          {error && <p role="alert" className="text-sm font-medium text-danger">{error.message}</p>}
          <div className="flex gap-2">
            <Button type="submit" variant="dark" disabled={busy}>{busy ? 'Deleting' : 'Delete everything'}</Button>
            <Button onClick={() => setAsking(false)}>Keep my account</Button>
          </div>
        </form>
      )}
    </Card>
  )
}
