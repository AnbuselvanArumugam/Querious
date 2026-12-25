import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as api from '../lib/api.js'
import { AccountContext } from './context.js'

/**
 * Who is using the app. `status` is one of:
 * loading, off (this server has no accounts), out, unverified, in, failed
 */
export default function AccountProvider({ children }) {
  const [state, setState] = useState({ status: 'loading', user: null })
  const [failure, setFailure] = useState(null)
  const [firebase, setFirebase] = useState(null)

  const start = useCallback(async () => {
    try {
      const { accounts } = await api.getConfig()
      if (!accounts) return setState({ status: 'off', user: null })
      const { connect } = await import('../lib/firebase.js')
      const client = connect(accounts)
      setFirebase(client)
      api.setLogin(client.token)
      client.watch((user) => {
        api.switchAccount(user?.id ?? null)
        const status = !user ? 'out' : user.verified ? 'in' : 'unverified'
        setState((now) => (now.status === status && same(now.user, user) ? now : { status, user }))
      })
    } catch (error) {
      setFailure(error)
      setState({ status: 'failed', user: null })
    }
  }, [])

  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    start()
  }, [start])

  const value = useMemo(() => {
    return {
      ...firebase, // signUp, logIn, withGoogle, logOut and the others in lib/firebase.js
      ...state,
      failure,
      retry: () => {
        setState({ status: 'loading', user: null })
        start()
      },
      deleteAccount: async (password) => {
        await firebase.confirmIdentity(password)
        await api.deleteAccountData()
        await firebase.remove()
      },
    }
  }, [firebase, state, failure, start])

  return <AccountContext value={value}>{children}</AccountContext>
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
