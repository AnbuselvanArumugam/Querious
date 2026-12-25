// The only file that talks to Firebase. It is loaded only when accounts are on.
import { initializeApp } from 'firebase/app'
import {
  connectAuthEmulator, createUserWithEmailAndPassword, deleteUser, EmailAuthProvider, getAuth, getIdToken, getIdTokenResult, GoogleAuthProvider,
  onIdTokenChanged, reauthenticateWithCredential, reauthenticateWithPopup, reload, sendEmailVerification, sendPasswordResetEmail,
  signInWithEmailAndPassword, signInWithPopup, signOut, updateProfile,
} from 'firebase/auth'
import { explain } from './authErrors.js'

export function connect(config) {
  const auth = getAuth(initializeApp(config))
  auth.useDeviceLanguage()
  // Only for the automatic tests. Without this setting the line is not in the build.
  if (import.meta.env.VITE_FIREBASE_EMULATOR)
    connectAuthEmulator(auth, import.meta.env.VITE_FIREBASE_EMULATOR, { disableWarnings: true })

  const google = new GoogleAuthProvider()
  google.setCustomParameters({ prompt: 'select_account' })
  const usesPassword = () => auth.currentUser.providerData.some((p) => p.providerId === 'password')
  const sendLink = async (user) => {
    try {
      await sendEmailVerification(user, { url: `${window.location.origin}/app` })
    } catch (error) {
      // This address is not on Firebase's list yet. The email works without the way back.
      if (!/continue-uri/.test(error.code)) throw error
      await sendEmailVerification(user)
    }
  }
  /** Turns Firebase's error codes into something a person can act on. */
  const clearly = (action) => async (...args) => {
    try {
      return await action(...args)
    } catch (error) {
      throw explain(error)
    }
  }

  return {
    /** Calls back with the user, or null, now and after every change. */
    watch: (callback) =>
      onIdTokenChanged(auth, (user) =>
        callback(user && {
          id: user.uid, email: user.email, name: user.displayName, verified: user.emailVerified,
          usesPassword: usesPassword(),
        }),
      ),
    token: clearly(async (fresh = false) => auth.currentUser && getIdToken(auth.currentUser, fresh)),
    signUp: clearly(async (name, email, password) => {
      const { user } = await createUserWithEmailAndPassword(auth, email, password)
      if (name) await updateProfile(user, { displayName: name })
      await sendLink(user)
    }),
    logIn: clearly((email, password) =>
      signInWithEmailAndPassword(auth, email, password).catch((error) => {
        // The same words for a wrong password and an unknown email.
        throw /wrong-password|user-not-found/.test(error.code) ? { code: 'auth/invalid-credential' } : error
      }),
    ),
    withGoogle: clearly(() => signInWithPopup(auth, google)),
    logOut: clearly(() => signOut(auth)),
    resendLink: clearly(() => sendLink(auth.currentUser)),
    sendReset: clearly(async (email) => {
      try {
        await sendPasswordResetEmail(auth, email)
      } catch (error) {
        // Do not show strangers which addresses have an account.
        if (error.code !== 'auth/user-not-found') throw error
      }
    }),
    /** Has the link in the email been opened? */
    checkVerified: clearly(async () => {
      const user = auth.currentUser
      if (!user) return
      // The token first: reload() opens the app, and the server only trusts the token.
      const { claims } = await getIdTokenResult(user, true)
      if (claims.email_verified) await reload(user)
    }),
    confirmIdentity: clearly((password) =>
      usesPassword()
        ? reauthenticateWithCredential(auth.currentUser, EmailAuthProvider.credential(auth.currentUser.email, password)).catch(
            (error) => {
              throw error.code === 'auth/invalid-credential' ? { code: 'auth/wrong-password' } : error
            },
          )
        : reauthenticateWithPopup(auth.currentUser, google),
    ),
    remove: clearly(() => deleteUser(auth.currentUser)),
  }
}
