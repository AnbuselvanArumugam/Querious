import { Eye, EyeOff } from 'lucide-react'
import { useId, useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import AccountFrame from '../components/AccountFrame.jsx'
import { Waiting } from '../components/RequireLogin.jsx'
import { Button } from '../components/ui.jsx'
import { useAccount } from '../state/context.js'

const TITLES = { login: 'Log in', signup: 'Create an account', reset: 'Reset your password' }
const SHORTEST = 8

/** Log in, sign up and forgotten password. */
export default function Login({ mode }) {
  const account = useAccount()
  const { state } = useLocation()
  const [email, setEmail] = useState(state?.email ?? '')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [sent, setSent] = useState(false)

  if (['off', 'in', 'unverified'].includes(account.status)) return <Navigate to={state?.from ?? '/app'} replace />
  if (account.status !== 'out') return <Waiting />

  const attempt = async (action) => {
    setError(null)
    setBusy(true)
    try {
      await action()
    } catch (problem) {
      if (!problem.silent) setError(problem)
    }
    setBusy(false)
  }
  const submit = (event) => {
    event.preventDefault()
    const address = email.trim()
    if (mode === 'signup' && password.length < SHORTEST)
      return setError(new Error(`Use at least ${SHORTEST} characters for your password.`))
    attempt(async () => {
      if (mode === 'login') await account.logIn(address, password)
      if (mode === 'signup') await account.signUp(name.trim(), address, password)
      if (mode === 'reset') {
        await account.sendReset(address)
        setSent(true)
      }
    })
  }
  const keep = { ...state, email: email.trim() }

  if (sent)
    return (
      <AccountFrame title="Check your email">
        <p className="leading-relaxed">
          If <strong className="font-semibold [overflow-wrap:anywhere]">{email.trim()}</strong> has an account, a link to set a
          new password is on its way. Look in your spam folder too.
        </p>
        <Link to="/login" state={keep} className="mt-6 inline-block rounded-full bg-lime px-5 py-2.5 text-sm font-medium hover:bg-coal hover:text-lime">
          Back to log in
        </Link>
      </AccountFrame>
    )

  return (
    <AccountFrame title={TITLES[mode]}>
      {mode === 'reset' ? (
        <p className="mb-5 text-muted">Type your email and we will send you a link to set a new password.</p>
      ) : (
        <>
          <Button className="w-full py-3" disabled={busy} onClick={() => attempt(account.withGoogle)}>Continue with Google</Button>
          <p className="my-5 flex items-center gap-3 text-sm text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">
            or use your email
          </p>
        </>
      )}
      <form onSubmit={submit} className="flex flex-col gap-4">
        {mode === 'signup' && (
          <Field label="Name" hint="Optional" value={name} onChange={setName} autoComplete="name" maxLength={80} />
        )}
        <Field label="Email" type="email" required value={email} onChange={setEmail} autoComplete="email" autoFocus={!email} />
        {mode !== 'reset' && (
          <Field
            label="Password"
            type="password"
            required
            value={password}
            onChange={setPassword}
            autoFocus={Boolean(email)}
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
            hint={mode === 'signup' ? `At least ${SHORTEST} characters` : null}
          />
        )}
        {error && <p role="alert" className="text-sm font-medium text-danger">{error.message}</p>}
        <Button type="submit" variant="primary" disabled={busy} className="mt-1 w-full py-3">
          {busy ? 'One moment' : { login: 'Log in', signup: 'Create account', reset: 'Send the link' }[mode]}
        </Button>
      </form>
      <div className="mt-6 flex flex-wrap justify-between gap-x-6 gap-y-2 text-sm text-muted">
        {mode === 'login' && (
          <>
            <span>New here? <TextLink to="/signup" state={keep}>Create an account</TextLink></span>
            <TextLink to="/reset" state={keep}>Forgot password?</TextLink>
          </>
        )}
        {mode === 'signup' && <span>Have an account? <TextLink to="/login" state={keep}>Log in</TextLink></span>}
        {mode === 'reset' && <TextLink to="/login" state={keep}>Back to log in</TextLink>}
      </div>
    </AccountFrame>
  )
}

const TextLink = (props) => <Link className="font-medium text-ink underline" {...props} />

export function Field({ label, hint, type = 'text', onChange, ...props }) {
  const [shown, setShown] = useState(false)
  const id = useId()
  return (
    <div className="text-sm">
      <div className="mb-1.5 flex justify-between px-1">
        <label htmlFor={id} className="font-medium">{label}</label>
        {hint && <span id={`${id}-hint`} className="text-muted">{hint}</span>}
      </div>
      <div className="relative">
        <input
          id={id}
          aria-describedby={hint ? `${id}-hint` : undefined}
          type={shown ? 'text' : type}
          onChange={(event) => onChange(event.target.value)}
          className={`w-full rounded-full bg-white px-5 py-3 text-base ${type === 'password' ? 'pr-13' : ''}`}
          {...props}
        />
        {type === 'password' && (
          <button
            type="button"
            aria-label={shown ? 'Hide password' : 'Show password'}
            onClick={() => setShown(!shown)}
            className="absolute inset-y-0 right-1.5 my-auto grid size-10 place-items-center rounded-full text-muted hover:text-ink"
          >
            {shown ? <EyeOff size={18} /> : <Eye size={18} />}
          </button>
        )}
      </div>
    </div>
  )
}
