import * as m from 'motion/react-m'
import { Link } from 'react-router-dom'
import { Avatar, Wordmark } from '../components/Brand.jsx'
import Folder from '../components/Folder.jsx'
import { useAccount } from '../state/context.js'

// A real answer from the built-in Northwind sample.
const QUESTION = 'Show the top 5 most expensive products'
const SQL = 'SELECT product_name, unit_price\nFROM products\nORDER BY unit_price DESC\nLIMIT 5'
const PRODUCTS = [
  ['Thuringer Rostbratwurst', 123.79],
  ['Mishi Kobe Niku', 97.0],
  ['Sir Rodneys Marmalade', 81.0],
  ['Carnarvon Tigers', 62.5],
  ['Rossle Sauerkraut', 45.6],
]

const POINTS = [
  ['Ask, then keep asking', 'Follow-ups such as “now only the top 3” build on the last answer.'],
  ['See the SQL', 'Every answer shows its query. Change it and run it again if you like.'],
  ['Change data safely', 'You see which rows an edit affects before it happens, and you can undo it.'],
  ['Use your own files', 'Load CSV and Excel files side by side, and ask questions that join them.'],
]

function Example() {
  const most = PRODUCTS[0][1]
  return (
    <figure className="flex min-w-0 flex-col gap-4">
      <p className="ml-auto max-w-[85%] rounded-[26px] rounded-br-lg bg-coal px-5 py-3 text-white">{QUESTION}</p>
      <div className="flex gap-2 sm:gap-3">
        <Avatar />
        <Folder
          className="flex-1"
          tab={<p className="text-lg font-medium">Most expensive products</p>}
          bodyClass="px-5 pt-2 pb-5 sm:px-6 sm:pb-6"
        >
          <p className="text-5xl font-medium tracking-tight">{most.toFixed(2)}</p>
          <p className="mt-1 text-muted">{PRODUCTS[0][0]} has the highest unit price.</p>
          <ul className="mt-5 flex flex-col gap-2.5 text-sm">
            {PRODUCTS.map(([name, price], i) => (
              <li key={name} className="grid grid-cols-[7.5rem_1fr_3rem] items-center gap-2 sm:grid-cols-[11rem_1fr_3.5rem]">
                <span className="truncate" title={name}>{name}</span>
                <span className="hatched h-6 rounded-full">
                  <m.span
                    initial={{ width: '8%' }}
                    animate={{ width: `${(price / most) * 100}%` }}
                    transition={{ duration: 0.7, delay: 0.2 + i * 0.07, ease: 'easeOut' }}
                    className={`block h-full rounded-full ${i === 0 ? 'border-[1.5px] border-coal bg-lime' : 'bg-coal'}`}
                  />
                </span>
                <span className="text-right tabular-nums">{price.toFixed(2)}</span>
              </li>
            ))}
          </ul>
          <pre className="mt-5 overflow-x-auto rounded-2xl bg-coal px-4.5 py-4 font-mono text-[13px] leading-relaxed text-cream">{SQL}</pre>
        </Folder>
      </div>
      <figcaption className="pl-10 text-sm text-muted sm:pl-13">An answer from the sample data that comes with Querious.</figcaption>
    </figure>
  )
}

export default function Landing() {
  const { status } = useAccount()
  const loggedOut = status === 'out'
  return (
    <div className="min-h-dvh p-1.5">
      <div className="min-h-[calc(100dvh-0.75rem)] rounded-[30px] bg-shell p-2 sm:p-2.5">
        <Folder
          size="lg"
          tone="panel"
          tab={<Wordmark className="text-[34px] [&>span]:text-shell sm:text-[40px]" />}
          aside={<Link to={loggedOut ? '/login' : '/app'} className="mr-1 rounded-full bg-white px-5 py-2.5 text-sm font-medium whitespace-nowrap hover:bg-lime">{loggedOut ? 'Log in' : 'Open the app'}</Link>}
        >
          <main className="mx-auto max-w-6xl px-5 sm:px-8">
            <section className="grid items-center gap-12 py-12 lg:grid-cols-[1fr_1.15fr] lg:py-16">
              <div className="min-w-0">
                <h1 className="text-5xl leading-[1.05] font-medium tracking-tight text-balance sm:text-7xl">Ask your data a question</h1>
                <p className="mt-6 max-w-[44ch] text-lg leading-relaxed text-muted">
                  Type it in plain English. You get an answer, a chart and the SQL behind it, from the sample data or your own files.
                </p>
                <Link to={loggedOut || status === 'loading' ? '/signup' : '/app'} className="mt-8 inline-block rounded-full bg-lime px-8 py-4 text-lg font-medium transition-colors hover:bg-coal hover:text-lime">Start asking</Link>
              </div>
              <Example />
            </section>
            <section className="grid gap-3 pb-10 sm:grid-cols-2">
              {POINTS.map(([heading, text]) => (
                <div key={heading} className="rounded-3xl bg-card px-6 py-6">
                  <h2 className="text-xl font-medium">{heading}</h2>
                  <p className="mt-1.5 max-w-[48ch] leading-relaxed text-muted">{text}</p>
                </div>
              ))}
            </section>
            <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line py-6 text-sm text-muted">
              <p>© 2026 Anbuselvan A</p>
              <a href="https://github.com/AnbuselvanArumugam/Querious" target="_blank" rel="noreferrer" className="hover:text-ink hover:underline">GitHub</a>
            </footer>
          </main>
        </Folder>
      </div>
    </div>
  )
}