import { Check, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { formatCount, formatValue, title } from '../lib/format.js'
import { useWorkspace } from '../state/context.js'
import Folder from './Folder.jsx'
import { Button } from './ui.jsx'

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

function describe(edit) {
  if (edit.column_changes.length) return edit.column_changes.join('. ')
  const rows = formatCount(edit.affected_rows, 'row')
  if (edit.added_rows === edit.affected_rows) return `${rows} will be added.`
  if (edit.deleted_rows === edit.affected_rows) return `${rows} of ${edit.total_rows} will be deleted.`
  return `${rows} of ${edit.total_rows} will change.`
}

function Row({ sample, columns }) {
  const { before, after } = sample
  const tone = !before ? 'bg-lime/35' : !after ? 'bg-danger/10' : ''
  return (
    <tr className={`border-b border-line/50 last:border-0 ${tone}`}>
      {columns.map((name, i) => {
        const changed = before && after && !same(before[i], after[i])
        const text = (value) => (value === null ? 'empty' : formatValue(value, name))
        return (
          <td key={name} className="max-w-64 min-w-24 px-4 py-2 align-top break-words">
            {changed ? (
              <>
                <del className="block text-muted">{text(before[i])}</del>
                <ins className="mt-0.5 -ml-2 inline-block rounded-full bg-lime px-2 font-medium no-underline">{text(after[i])}</ins>
              </>
            ) : (
              <span className={after ? '' : 'line-through'}>{text((after ?? before)[i])}</span>
            )}
          </td>
        )
      })}
    </tr>
  )
}

/** A proposed change. Nothing happens to the data until it is confirmed here. */
export default function EditCard({ message }) {
  const { applyEdit, dismissEdit } = useWorkspace()
  const [working, setWorking] = useState(false)
  const { edit } = message
  const open = edit.state === 'proposed' && !message.dismissed
  const everyRow = open && !edit.column_changes.length && edit.total_rows > 1 &&
    edit.affected_rows - edit.added_rows === edit.total_rows

  const apply = async () => {
    setWorking(true)
    await applyEdit(edit.edit_id)
    setWorking(false)
  }
  return (
    <Folder
      tab={<h2 className="text-lg leading-snug font-medium">{edit.summary}</h2>}
      bodyClass="flex flex-col gap-4 px-5 pt-1 pb-5 sm:px-6 sm:pb-6"
    >
      <p className="text-muted">
        {describe(edit)} Table: {edit.table}.
      </p>
      {everyRow && (
        <p className="rounded-2xl bg-lime px-4 py-2.5 text-sm font-medium">This affects every row in the table.</p>
      )}
      <div className="max-h-80 overflow-auto rounded-2xl bg-white">
        <table className="w-full border-collapse text-sm">
          <thead className="sticky top-0 bg-white">
            <tr>
              {edit.columns.map((name) => (
                <th key={name} scope="col" className="border-b border-line px-4 py-3 text-left font-medium text-muted whitespace-nowrap">{title(name)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {edit.samples.map((sample, i) => <Row key={i} sample={sample} columns={edit.columns} />)}
          </tbody>
        </table>
      </div>
      {edit.affected_rows > edit.samples.length && (
        <p className="-mt-2 text-sm text-muted">Showing the first {edit.samples.length} of {edit.affected_rows} rows.</p>
      )}
      {open ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" onClick={apply} disabled={working}>
            <Check size={16} /> {working ? 'Applying' : 'Apply change'}
          </Button>
          <Button onClick={() => dismissEdit(message.id)} disabled={working}>Discard</Button>
          <span className="text-sm text-muted">Your original file is not touched.</span>
        </div>
      ) : (
        <p className="flex items-center gap-2 text-sm font-medium" role="status">
          {edit.state === 'applied' && <><Check size={16} /> Applied. You can undo it from the sidebar.</>}
          {edit.state === 'permanent' && <><Check size={16} /> Applied.</>}
          {edit.state === 'undone' && <><Undo2 size={16} /> Undone. The previous data is back.</>}
          {edit.state === 'removed' && 'This dataset has been removed.'}
          {edit.state === 'proposed' && 'Discarded. Nothing was changed.'}
        </p>
      )}
    </Folder>
  )
}
