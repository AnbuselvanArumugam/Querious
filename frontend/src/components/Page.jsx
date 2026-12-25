import Folder from './Folder.jsx'

/** One screen: a large folder with the page title in its tab. */
export default function Page({ title, aside, footer, children }) {
  return (
    <Folder
      size="lg"
      tone="panel"
      tab={<h1 className="truncate text-2xl font-medium tracking-tight sm:text-3xl">{title}</h1>}
      aside={aside}
      className="min-h-0 flex-1"
      bodyClass="flex flex-col"
    >
      <div className="fade-edges min-h-0 flex-1 overflow-y-auto px-4 sm:px-8">{children}</div>
      {footer}
    </Folder>
  )
}
