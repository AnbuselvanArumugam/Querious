import assert from 'node:assert/strict'
import { test } from 'node:test'
import { fileName, toCsv } from '../src/lib/csv.js'
import { createEventParser } from '../src/lib/events.js'
import { formatValue } from '../src/lib/format.js'
import { looksLikeSql } from '../src/lib/sql.js'

test('CSV escapes quotes, commas and line breaks in cells and headers', () => {
  const csv = toCsv([{ name: 'a, b' }, { name: 'c' }], [['say "hi"', 'x\ny'], [null, 1.5]])
  assert.equal(csv, '"a, b",c\r\n"say ""hi""","x\ny"\r\n,1.5')
})

test('file names are safe', () => {
  assert.equal(fileName('Top 5: products/"price"'), 'top-5-products-price.csv')
  assert.equal(fileName('???'), 'result.csv')
})

test('events survive being cut at any point, and keep-alives are ignored', () => {
  const text = 'event: step\ndata: {"step":"a: b"}\n\n: keep-alive\n\nevent: result\ndata: {"x":1}\n\n'
  for (let cut = 1; cut < text.length; cut++) {
    const parse = createEventParser()
    const events = [...parse(text.slice(0, cut)), ...parse(text.slice(cut))]
    assert.deepEqual(events, [
      { event: 'step', data: { step: 'a: b' } },
      { event: 'result', data: { x: 1 } },
    ])
  }
})

test('ids and years have no commas, other numbers do', () => {
  assert.equal(formatValue(2026, 'order_year'), '2026')
  assert.equal(formatValue(10248, 'order_id'), '10248')
  assert.equal(formatValue(12345.678, 'total'), '12,345.68')
  assert.equal(formatValue(null), '')
})

test('the box shows SQL as SQL, and questions as questions', () => {
  for (const sql of ['SELECT * FROM orders', "update t set a = 'the'", 'with a as (select 1) select * from a'])
    assert.equal(looksLikeSql(sql), true, sql)
  for (const text of ['Select customers from London', 'select the best = 1 from x', 'Orders per month?', ''])
    assert.equal(looksLikeSql(text), false, text)
})
