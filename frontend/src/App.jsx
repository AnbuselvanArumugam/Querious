import { LazyMotion, MotionConfig } from 'motion/react'
import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Landing from './pages/Landing.jsx'
import AccountProvider from './state/AccountProvider.jsx'

// The landing page loads on its own; charts and the rest come with the app.
const RequireLogin = lazy(() => import('./components/RequireLogin.jsx'))
const Login = lazy(() => import('./pages/Login.jsx'))
const Account = lazy(() => import('./pages/Account.jsx'))
const Workspace = lazy(() => import('./components/Workspace.jsx'))
const Chat = lazy(() => import('./pages/Chat.jsx'))
const Schema = lazy(() => import('./pages/Schema.jsx'))
const History = lazy(() => import('./pages/History.jsx'))
const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))

const animations = () => import('./lib/motion.js').then((file) => file.default)

export default function App() {
  return (
    <LazyMotion features={animations} strict>
      <MotionConfig reducedMotion="user">
        <BrowserRouter>
          <AccountProvider>
            <Suspense fallback={null}>
              <Routes>
                <Route path="/" element={<Landing />} />
                <Route path="/login" element={<Login key="login" mode="login" />} />
                <Route path="/signup" element={<Login key="signup" mode="signup" />} />
                <Route path="/reset" element={<Login key="reset" mode="reset" />} />
                <Route path="/app" element={<RequireLogin><Workspace /></RequireLogin>}>
                  <Route index element={<Chat />} />
                  <Route path="schema" element={<Schema />} />
                  <Route path="history" element={<History />} />
                  <Route path="dashboard" element={<Dashboard />} />
                  <Route path="account" element={<Account />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </AccountProvider>
        </BrowserRouter>
      </MotionConfig>
    </LazyMotion>
  )
}
