/** Turns chunks of a Server-Sent Events stream into { event, data } objects. */
export function createEventParser() {
  let buffer = ''
  return (chunk) => {
    buffer += chunk
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop()
    return blocks.flatMap((block) => {
      const fields = {}
      for (const line of block.split('\n')) {
        const at = line.indexOf(': ')
        if (at > 0) fields[line.slice(0, at)] = line.slice(at + 2)
      }
      return fields.data ? [{ event: fields.event, data: JSON.parse(fields.data) }] : []
    })
  }
}
