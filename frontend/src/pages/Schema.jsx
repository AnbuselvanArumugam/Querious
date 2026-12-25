import { ChevronDown, Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import Folder from '../components/Folder.jsx'
import Page from '../components/Page.jsx'
import ResultTable from '../components/ResultTable.jsx'
import { Button, Empty, ErrorNote, IconButton, SearchBox } from '../components/ui.jsx'
import { getSchema } from '../lib/api.js'
import { formatCount } from '../lib/format.js'
import { useWorkspace } from '../state/context.js'

export default function Schema() {
  const { datasets, changes } = useWorkspace()
  const [tables, setTables] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')

  useEffect(() => {
    let current = true
    getSchema(true).then(
      (schema) => current && (setTables(schema.tables), setError(null)),
      (problem) => current && setError(problem),
    )
    return () => { current = false }
  }, [datasets, changes])

  const words = search.toLowerCase().trim()
  const found = (tables ?? []).filter((table) =>
    [table.name, table.dataset_name, ...table.columns.map((c) => c.name)].some((name) => name.toLowerCase().includes(words)))

  return (
    <Page
      title="Schema"
      aside={<SearchBox label="Search tables and columns" value={search} onChange={(e) => setSearch(e.target.value)} />}
    >
      <p className="pt-5 pb-6 text-muted">Every table you can ask about, with its columns and first rows.</p>
      {error && <ErrorNote error={error} />}
      {tables && !error && !found.length && (
        <Empty title={tables.length ? 'Nothing matches that search' : 'No tables yet'}>
          {tables.length ? 'Try part of a table or column name.' : 'Upload a file from the sidebar to get started.'}
        </Empty>
      )}
      <div className="flex flex-col gap-5 pb-8">
        {found.map((table) => <Table key={table.name} table={table} search={words} />)}
      </div>
    </Page>
  )
}

function Table({ table, search }) {
  const { exportTable } = useWorkspace()
  const [open, setOpen] = useState(false)
  return (
    <Folder
      className={table.active ? '' : 'opacity-65'}
      tab={<h2 className="text-lg font-medium [overflow-wrap:anywhere]">{table.name}</h2>}
      aside={
        <>
          <span className="truncate text-sm text-muted max-sm:hidden">
            {formatCount(table.row_count, 'row')} from {table.dataset_name}{table.active ? '' : ' (switched off)'}
          </span>
          <IconButton label={`${open ? 'Hide' : 'Show'} rows of ${table.name}`} aria-expanded={open} onClick={() => setOpen(!open)}>
            <ChevronDown size={18} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
          </IconButton>
        </>
      }
      bodyClass="flex flex-col gap-4 px-5 pt-2 pb-5 sm:px-6"
    >
      <p className="text-sm text-muted sm:hidden">{formatCount(table.row_count, 'row')} from {table.dataset_name}</p>
      <ul className="flex flex-wrap gap-1.5">
        {table.columns.map((column) => (
          <li key={column.name} className={`rounded-full px-3.5 py-1.5 text-sm ${search && column.name.toLowerCase().includes(search) ? 'bg-lime' : 'bg-white'}`}>
            {column.name} <span className="text-muted">{column.type.toLowerCase()}</span>
          </li>
        ))}
      </ul>
      {open && (
        <>
          <ResultTable columns={table.columns} rows={table.sample_rows} />
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => exportTable(table.name, 'csv')}><Download size={15} /> Download CSV</Button>
            <Button onClick={() => exportTable(table.name, 'xlsx')}><Download size={15} /> Download Excel</Button>
            <span className="text-sm text-muted">Includes the changes you applied.</span>
          </div>
        </>
      )}
    </Folder>
  )
}
