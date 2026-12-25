import * as m from 'motion/react-m'
import { useDrift } from '../lib/useDrift.js'

const VARIANTS = {
  primary: 'bg-lime text-ink hover:bg-coal hover:text-lime',
  dark: 'bg-coal text-white hover:bg-shell',
  quiet: 'bg-white text-ink hover:bg-coal hover:text-white',
}

export function Button({ variant = 'quiet', className = '', ...props }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-full px-4.5 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}

/** A round white button, as beside the title of a card. */
export function IconButton({ label, className = 'bg-white text-ink hover:bg-coal hover:text-white', ...props }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`grid size-10 shrink-0 place-items-center rounded-full transition-colors disabled:opacity-40 ${className}`}
      {...props}
    />
  )
}

export function Card({ className = '', ...props }) {
  return <div className={`rounded-3xl bg-card ${className}`} {...props} />
}

/** A card that leans slightly toward a nearby cursor. */
export function DriftCard({ as = 'div', className = '', ...props }) {
  const { ref, style } = useDrift()
  const Tag = as === 'button' ? m.button : m.div
  return <Tag ref={ref} style={style} className={className} {...props} />
}

/** Says what went wrong and what to do next. */
export function ErrorNote({ error, children }) {
  return (
    <div role="alert" className="rounded-3xl bg-card px-5 py-4 text-sm">
      <p className="flex gap-2.5 font-semibold text-danger">
        <span className="mt-1.5 size-2 shrink-0 rounded-full bg-danger" />
        <span className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{error.message}</span>
      </p>
      <div className="pl-4.5">
        {(error.next_step ?? error.nextStep) && <p className="mt-1">{error.next_step ?? error.nextStep}</p>}
        {children}
      </div>
    </div>
  )
}

export function SearchBox({ label, ...props }) {
  return (
    <input
      type="search"
      aria-label={label}
      placeholder={label}
      className="w-full max-w-72 min-w-0 rounded-full bg-white px-5 py-2.5 text-sm placeholder:text-muted"
      {...props}
    />
  )
}

export function Empty({ title, children }) {
  return (
    <div className="rounded-3xl bg-card px-6 py-16 text-center">
      <p className="text-2xl font-medium">{title}</p>
      <div className="mx-auto mt-2 max-w-md text-muted">{children}</div>
    </div>
  )
}
