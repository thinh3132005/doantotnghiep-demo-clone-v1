export type PendingFile = { id: string; file: File; uncertain?: boolean }
export type Queues = Record<string, PendingFile[]>

export function issue(file: File, limit: number) {
  if (!file.size) return 'Tệp trống'
  if (file.size > limit) return 'Vượt giới hạn dung lượng'
  if (!/\.(jpe?g|png|pdf)$/i.test(file.name)) return 'Định dạng không hỗ trợ'
  return ''
}

export function sizeLabel(bytes: number) {
  if (bytes < 1024) return `${bytes} byte`
  const unit = bytes >= 1048576 ? 1048576 : 1024
  const value = (bytes / unit).toLocaleString('vi-VN', { maximumFractionDigits: 2 })
  return `${value} ${unit === 1024 ? 'KiB' : 'MiB'}${bytes % unit ? ` (${bytes.toLocaleString('vi-VN')} byte)` : ''}`
}

// Names and timestamps alone cannot distinguish pictures from different folders.
async function sameFile(a: File, b: File) {
  if (a.name !== b.name || a.size !== b.size) return false
  for (let start = 0; start < a.size; start += 65536) {
    const left = new Uint8Array(await a.slice(start, start + 65536).arrayBuffer())
    const right = new Uint8Array(await b.slice(start, start + 65536).arrayBuffer())
    if (!left.every((byte, i) => byte === right[i])) return false
  }
  return true
}

export async function appendFiles(current: PendingFile[], chosen: File[]) {
  const next = [...current]
  outer: for (const file of chosen) {
    for (const item of next) if (await sameFile(item.file, file)) continue outer
    next.push({ file, id: crypto.randomUUID() })
  }
  return next
}

export function updateFile(queues: Queues, key: string, id: string, uncertain = false): Queues {
  const list = queues[key] ?? []
  return { ...queues, [key]: uncertain
    ? list.map(item => item.id === id ? { ...item, uncertain: true } : item)
    : list.filter(item => item.id !== id) }
}
