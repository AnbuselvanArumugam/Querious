const TEXTS = {
  'invalid-credential': 'That email and password do not match an account.',
  'wrong-password': 'That password is not right.',
  'user-not-found': 'That email and password do not match an account.',
  'email-already-in-use': 'There is already an account with that email. Log in instead.',
  'invalid-email': 'That email address does not look right.',
  'missing-password': 'Type your password.',
  'weak-password': 'That password is too easy to guess. Try a longer one.',
  'password-does-not-meet-requirements': 'That password is too easy to guess. Try a longer one with numbers and symbols.',
  'user-disabled': 'This account has been switched off.',
  'user-token-expired': 'Your login has ended. Log in again.',
  'too-many-requests': 'Too many tries. Wait a few minutes, then try again.',
  'quota-exceeded': 'No more emails can be sent today. Try again tomorrow.',
  'network-request-failed': 'The login service cannot be reached. Check your connection and try again.',
  'popup-blocked': 'Your browser blocked the Google window. Allow pop-ups for this site, then try again.',
  'user-mismatch': 'That is a different Google account. Choose the one you logged in with.',
  'account-exists-with-different-credential': 'You already have an account with that email. Log in with your password.',
  'operation-not-allowed': 'This way of logging in is switched off. Turn it on in Firebase, under Authentication, Sign-in method.',
  'unauthorized-domain': 'This web address is not allowed yet. Add it in Firebase, under Authentication, Settings, Authorized domains.',
  'configuration-not-found': 'Logins are not set up. Open Authentication in Firebase and press Get started.',
  'api-key-not-valid.-please-pass-a-valid-api-key.': 'The Firebase key is not valid. Check FIREBASE_API_KEY in backend/.env.',
  'invalid-api-key': 'The Firebase key is not valid. Check FIREBASE_API_KEY in backend/.env.',
}
// Closing the Google window is a choice, not an error.
const SILENT = ['popup-closed-by-user', 'cancelled-popup-request', 'user-cancelled']

export function explain(error) {
  const code = String(error?.code ?? '').replace('auth/', '')
  const clear = new Error(TEXTS[code] ?? 'That did not work. Try again in a moment.')
  clear.code = code || 'unknown'
  clear.silent = SILENT.includes(code)
  if (!TEXTS[code] && !clear.silent) console.error(error)
  return clear
}
