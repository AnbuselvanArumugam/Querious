import { Link } from 'react-router-dom'
import { QMark, Wordmark } from './Brand.jsx'
import Folder from './Folder.jsx'

/** The screens around logging in: the brand on dark, the form in a folder. */
export default function AccountFrame({ title, children }) {
  return (
    <div className="min-h-dvh p-1.5">
      <div className="grid min-h-[calc(100dvh-0.75rem)] gap-2.5 rounded-[30px] bg-shell p-2.5 lg:grid-cols-[1fr_1.1fr]">
        <div className="on-dark relative flex items-start overflow-hidden rounded-[30px] bg-coal p-7 text-cream lg:p-10">
          <Link to="/" aria-label="Querious home" className="relative"><Wordmark className="text-[40px] lg:text-[52px]" /></Link>
          <QMark className="absolute -right-16 -bottom-24 hidden h-[34rem] text-coal-item lg:block" />
          <p className="absolute bottom-10 left-10 hidden max-w-[15ch] text-4xl leading-tight font-medium lg:block">Ask your data a question</p>
        </div>
        <main className="grid items-center justify-items-center px-1 py-6 sm:px-6">
          <Folder
            className="w-full max-w-md"
            tone="panel"
            size="lg"
            tab={<h1 className="text-2xl font-medium tracking-tight sm:text-3xl">{title}</h1>}
            bodyClass="px-6 pt-5 pb-8 sm:px-9"
          >
            {children}
          </Folder>
        </main>
      </div>
    </div>
  )
}
