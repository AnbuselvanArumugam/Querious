import {
  Database, FileSpreadsheet, History, LayoutDashboard, LoaderCircle, MessageSquare, PanelLeft, Table2, Trash2, Undo2, Upload,
} from 'lucide-react'
import { AnimatePresence } from 'motion/react'
import * as m from 'motion/react-m'
import { useRef, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { formatCount } from '../lib/format.js'
import { useAccount, useWorkspace } from '../state/context.js'
import { QMark, Wordmark } from './Brand.jsx'

const LINKS = [
  { to: '/app', label: 'Chat', icon: MessageSquare, end: true },
  { to: '/app/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/app/schema', label: 'Schema', icon: Table2 },
  { to: '/app/history', label: 'History', icon: History },
]
const isPhone = () => window.matchMedia('(max-width: 767px)').matches

export default function Sidebar() {
  const [open, setOpen] = useState(() => !isPhone())
  const closeOnPhone = () => isPhone() && setOpen(false)
  return (
    <>
      {/* Keeps the 64px strip on phones, where the open sidebar covers the page. */}
      <div className="w-16 shrink-0 md:hidden" />
      {open && (
        <button
          type="button"
          aria-label="Close sidebar"
          className="fixed inset-0 z-30 bg-ink/40 md:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <m.aside
        initial={false}
        animate={{ width: open ? 250 : 64 }}
        transition={{ type: 'spring', stiffness: 320, damping: 36 }}
        className="on-dark fixed inset-y-1.5 left-1.5 z-40 flex shrink-0 flex-col overflow-hidden rounded-[30px] bg-coal text-cream md:static md:inset-auto"
      >
        <div className={`flex h-20 shrink-0 items-center ${open ? 'justify-between pr-3 pl-5' : 'justify-center'}`}>
          {open ? (
            <>
              <Link to="/" aria-label="Querious home">
                <Wordmark className="text-[37px]" />
              </Link>
              <button
                type="button"
                aria-label="Collapse sidebar"
                aria-expanded="true"
                onClick={() => setOpen(false)}
                className="grid size-10 place-items-center rounded-full text-coal-muted hover:bg-coal-item hover:text-white"
              >
                <PanelLeft size={19} />
              </button>
            </>
          ) : (
            <button
              type="button"
              aria-label="Expand sidebar"
              aria-expanded="false"
              title="Open sidebar"
              onClick={() => setOpen(true)}
              className="relative grid size-11 place-items-center rounded-full hover:bg-coal-item"
            >
              <QMark className="h-7" />
              <span className="absolute right-1.5 bottom-2 size-2 rounded-full bg-lime" />
            </button>
          )}
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-x-hidden overflow-y-auto px-3 pb-4">
          <nav className="flex flex-col gap-1">
            {LINKS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                title={open ? undefined : label}
                aria-label={label}
                onClick={closeOnPhone}
                className={({ isActive }) =>
                  `flex h-10 items-center gap-3 rounded-full px-2.5 text-sm font-medium transition-colors ${isActive ? 'bg-white text-ink' : 'text-coal-muted hover:bg-coal-item hover:text-white'}`
                }
              >
                <Icon size={20} className="shrink-0" />
                {open && label}
              </NavLink>
            ))}
          </nav>
          <UploadButton open={open} />
          {open ? (
            <>
              <Datasets />
              <Changes />
            </>
          ) : (
            <button
              type="button"
              aria-label="Show datasets"
              title="Datasets"
              onClick={() => setOpen(true)}
              className="grid h-10 shrink-0 place-items-center rounded-full text-coal-muted hover:bg-coal-item hover:text-white"
            >
              <Database size={20} />
            </button>
          )}
        </div>
        <AccountLink open={open} onClick={closeOnPhone} />
        <Connection open={open} />
      </m.aside>
    </>
  )
}

function UploadButton({ open }) {
  const { upload, status } = useWorkspace()
  const [loading, setLoading] = useState(false)
  const input = useRef(null)
  const send = async (event) => {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setLoading(true)
    await upload(file)
    setLoading(false)
  }
  return (
    <>
      <input ref={input} type="file" accept=".csv,.xlsx,.xls" onChange={send} className="hidden" aria-label="Choose a data file" />
      <button
        type="button"
        disabled={loading || status !== 'ready'}
        aria-label="Upload data"
        title="Upload a .csv, .xlsx or .xls file"
        onClick={() => input.current.click()}
        className="flex h-10 shrink-0 items-center justify-center gap-2 rounded-full bg-lime text-sm font-semibold whitespace-nowrap text-ink hover:bg-white disabled:opacity-60"
      >
        {loading ? <LoaderCircle size={18} className="motion-safe:animate-spin" /> : <Upload size={18} />}
        {open && (loading ? 'Loading file' : 'Upload data')}
      </button>
    </>
  )
}

function Datasets() {
  const { datasets, toggleDataset, removeDataset } = useWorkspace()
  const [removing, setRemoving] = useState(null)
  return (
    <section aria-label="Datasets" className="w-[226px]">
      <h2 className="mb-2 px-1 text-sm font-medium">Datasets</h2>
      <ul className="flex flex-col gap-2">
        {datasets.map((dataset) => (
          <li
            key={dataset.id}
            className={`transition-colors ${removing === dataset.id ? 'rounded-3xl' : 'rounded-[26px]'} ${dataset.active ? 'bg-lime text-ink' : 'bg-coal-item'}`}
          >
            <div className="flex items-center">
              <button
                type="button"
                aria-pressed={dataset.active}
                title={dataset.active ? 'Used for questions. Click to switch off.' : 'Not used. Click to switch on.'}
                onClick={() => toggleDataset(dataset)}
                className="flex min-w-0 flex-1 items-center gap-2.5 rounded-full py-1.5 pl-1.5 text-left"
              >
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-white text-ink">
                  {dataset.source === 'upload' ? <FileSpreadsheet size={16} /> : <Database size={16} />}
                </span>
                <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{dataset.name}</span>
                <span className={`block text-xs ${dataset.active ? 'text-ink/75' : 'text-coal-muted'}`}>
                  {formatCount(dataset.row_count, 'row')}
                  {dataset.active ? '' : ', off'}
                </span>
                </span>
              </button>
              <button
                type="button"
                aria-label={`Remove ${dataset.name}`}
                title="Remove"
                onClick={() => setRemoving(removing === dataset.id ? null : dataset.id)}
                className="mr-1 grid size-9 shrink-0 place-items-center rounded-full opacity-60 hover:opacity-100"
              >
                <Trash2 size={15} />
              </button>
            </div>
            {removing === dataset.id && (
              <div className="flex items-center justify-between gap-2 px-4 pt-1 pb-3 text-xs">
                Remove this dataset?
                <span className="flex gap-3">
                  <button type="button" className="font-bold underline" onClick={() => removeDataset(dataset)}>
                    Remove
                  </button>
                  <button type="button" className="underline" onClick={() => setRemoving(null)}>
                    Keep
                  </button>
                </span>
              </div>
            )}
          </li>
        ))}
      </ul>
      {!datasets.length && <p className="text-sm text-coal-muted">No data yet. Upload a file to start.</p>}
    </section>
  )
}

function Changes() {
  const { changes, undo } = useWorkspace()
  const [working, setWorking] = useState(false)
  if (!changes.length) return null
  return (
    <section aria-label="Data changes" className="w-[226px]">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="px-1 text-sm font-medium">Data changes</h2>
        <button
          type="button"
          disabled={working}
          onClick={async () => {
            setWorking(true)
            await undo()
            setWorking(false)
          }}
          className="flex items-center gap-1.5 rounded-full bg-coal-item px-3 py-1.5 text-xs font-medium hover:bg-white hover:text-ink disabled:opacity-50"
        >
          <Undo2 size={13} /> Undo last
        </button>
      </div>
      <ul className="flex flex-col gap-1.5">
        <AnimatePresence initial={false}>
          {changes.map((change) => (
            <m.li
              key={change.id}
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden rounded-2xl bg-coal-item px-3.5 py-2.5 text-xs"
            >
              {change.summary}
              <span className="block text-coal-muted">in {change.table}</span>
            </m.li>
          ))}
        </AnimatePresence>
      </ul>
    </section>
  )
}

function AccountLink({ open, onClick }) {
  const { user } = useAccount()
  if (!user) return null
  return (
    <NavLink
      to="/app/account"
      aria-label="Your account"
      title={open ? undefined : user.email}
      onClick={onClick}
      className={({ isActive }) =>
        `mx-3 flex shrink-0 items-center gap-2.5 rounded-full p-1 text-sm transition-colors ${isActive ? 'bg-white text-ink' : 'text-coal-muted hover:bg-coal-item hover:text-white'}`
      }
    >
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-cream font-semibold text-ink uppercase">
        {(user.name || user.email)[0]}
      </span>
      {open && <span className="truncate font-medium">{user.name || user.email}</span>}
    </NavLink>
  )
}

function describe(health) {
  if (!health) return ['bg-coal-muted', 'Checking connection', '']
  if (health.status === 'unreachable') return ['bg-[#E5745C]', 'Server not reachable', 'Start the backend, then reload.']
  if (!health.database.connected) return ['bg-[#E5745C]', 'Storage problem', health.database.detail]
  if (!health.llm.connected) return ['bg-[#F0A93B]', 'AI not connected', health.llm.detail]
  if (health.mysql.connected === false) return ['bg-[#F0A93B]', 'MySQL not connected', health.mysql.detail]
  return ['bg-lime', 'Connected', health.mysql.configured ? health.mysql.detail : health.llm.model]
}

function Connection({ open }) {
  const { health } = useWorkspace()
  const [color, label, detail] = describe(health)
  return (
    <div
      className={`flex shrink-0 items-start gap-2.5 py-4 text-xs ${open ? 'px-5' : 'justify-center'}`}
      title={open ? undefined : `${label}. ${detail}`}
    >
      <span className={`mt-1 size-2 shrink-0 rounded-full ${color}`} />
      {open ? (
        <span className="w-[200px]">
          <span className="font-semibold">{label}</span>
          {detail && <span className="block text-coal-muted [overflow-wrap:anywhere]">{detail}</span>}
        </span>
      ) : (
        <span className="sr-only">{label}</span>
      )}
    </div>
  )
}
