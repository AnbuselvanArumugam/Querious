const START = /^\s*(select\b[\s\S]*\bfrom\b|with\s+\S+\s+as\s*\(|insert\s+into\b|update\s+\S+\s+set\b|delete\s+from\b|alter\s+table\b)/i
const SYMBOLS = /[*=<>;(]|\b(group|order)\s+by\b|\blimit\s+\d/i
const ENGLISH = /\b(the|me|my|please|whose|which|that)\b|\?\s*$/i

/** Only changes how the box looks while typing. The server decides what is SQL. */
export function looksLikeSql(text) {
  const bare = text.replace(/'[^']*'|"[^"]*"/g, "''")
  return START.test(bare) && SYMBOLS.test(bare) && !ENGLISH.test(bare)
}
