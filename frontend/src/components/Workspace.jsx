import { X } from 'lucide-react'
import { AnimatePresence } from 'motion/react'
import * as m from 'motion/react-m'
import { Suspense } from 'react'
import { Outlet } from 'react-router-dom'
import { useWorkspace } from '../state/context.js'
import WorkspaceProvider from '../state/WorkspaceProvider.jsx'
import { Avatar } from './Brand.jsx'
import Page from './Page.jsx'
import Sidebar from './Sidebar.jsx'
import { Button, ErrorNote, IconButton } from './ui.jsx'

export default function Workspace() {
  return (
    <WorkspaceProvider>
      <div className="h-dvh p-1.5">
        <div className="flex h-full overflow-hidden rounded-[30px] bg-shell">
          <Sidebar />
          <main className="relative flex min-w-0 flex-1 flex-col p-2 sm:p-2.5">
            <Notice />
            <Body />
          </main>
        </div>
      </div>
    </WorkspaceProvider>
  )
}

function Body() {
  const { status, failure, retryOpen } = useWorkspace()
  if (status === 'ready')
    return (
      <Suspense fallback={null}>
        <Outlet />
      </Suspense>
    )
  return (
    <Page title="Querious">
      <div className="grid h-full place-items-center p-4">
        {status === 'opening' ? (
          <p className="flex items-center gap-3 text-muted" role="status">
            <Avatar busy /> Getting your data ready
          </p>
        ) : (
          <div className="max-w-md">
            <ErrorNote error={failure}>
              <Button variant="primary" className="mt-4" onClick={retryOpen}>Try again</Button>
            </ErrorNote>
          </div>
        )}
      </div>
    </Page>
  )
}

function Notice() {
  const { notice, dismissNotice } = useWorkspace()
  return (
    <AnimatePresence>
      {notice && (
        <m.div
          key={notice.message}
          role={notice.tone === 'error' ? 'alert' : 'status'}
          initial={{ opacity: 0, y: -12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -12 }}
          className="absolute inset-x-5 top-4 z-20 mx-auto flex max-w-2xl items-start gap-3 rounded-[26px] bg-coal py-2 pr-2 pl-5 text-sm text-white shadow-xl shadow-ink/20"
        >
          <span className={`mt-4 size-2 shrink-0 rounded-full ${notice.tone === 'error' ? 'bg-[#f0826e]' : 'bg-lime'}`} />
          <p className="max-h-32 flex-1 overflow-y-auto py-2.5 [overflow-wrap:anywhere]">
            <span className="font-semibold">{notice.message}</span> {notice.next_step}
          </p>
          <IconButton label="Dismiss" onClick={dismissNotice} className="bg-coal-item text-white hover:bg-coal-line">
            <X size={16} />
          </IconButton>
        </m.div>
      )}
    </AnimatePresence>
  )
}
