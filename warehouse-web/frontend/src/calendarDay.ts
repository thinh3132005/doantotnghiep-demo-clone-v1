// Date-only values never pass through a timezone or browser date parser.
export function parseDay(text: string): string | null {
  const parts = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text)
  if (!parts) return null
  const [, dd, mm, yyyy] = parts
  const year = Number(yyyy)
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
  if (!year || Number(dd) < 1 || !(Number(dd) <= days[Number(mm) - 1])) return null
  return yyyy + '-' + mm + '-' + dd
}

export function showDay(value?: string | null): string {
  if (!value) return ''
  return value.replace(/^(\d{4})-(\d{2})-(\d{2})$/, '$3/$2/$1')
}

// Insert separators only at unambiguous boundaries. Preserve incomplete
// segments and extra digits for correction instead of silently truncating.
export function editDay(previous: string, draft: string, caret: number, inputType = '') {
  if (caret < draft.length && previous[caret] === '/' && draft === previous.slice(0, caret) + previous.slice(caret + 1)) {
    const backward = inputType === 'deleteContentBackward'
    const remove = backward ? caret - 1 : caret + 1
    if ((backward || inputType === 'deleteContentForward') && /\d/.test(previous[remove] ?? '')) {
      return {
        text: previous.slice(0, remove) + previous.slice(remove + 1),
        caret: remove,
      }
    }
  }
  let text = draft
  if (/^\d{3,8}$/.test(text)) {
    text = text.slice(0, 2) + '/' + text.slice(2)
    if (caret > 2) caret++
  }
  if (/^\d{2}\/\d{3,6}$/.test(text)) {
    text = text.slice(0, 5) + '/' + text.slice(5)
    if (caret > 5) caret++
  }
  return { text, caret }
}
