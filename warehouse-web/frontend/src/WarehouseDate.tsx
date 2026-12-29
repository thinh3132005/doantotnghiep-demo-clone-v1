import { useId, useRef, useState } from 'react'
import { editDay, parseDay, showDay } from './calendarDay'
import './warehouseDate.css'

type Props = {
  label: string
  name?: string
  value: string
  required?: boolean
  disabled?: boolean
  compact?: boolean
  help?: string
  onFocus?: () => void
  onValue: (value: string) => void
}

export function WarehouseDate({ label, name, value, required, disabled, compact, help, onFocus, onValue }: Props) {
  const id = useId()
  const picker = useRef<HTMLInputElement>(null)
  const [editing, setEditing] = useState(false)
  const composing = useRef(false)
  const [composition, setComposition] = useState<string | null>(null)
  const selection = useRef<{ text: string; caret: number } | null>(null)
  const text = composition ?? showDay(value)

  function update(input: HTMLInputElement, inputType = '') {
    const result = editDay(showDay(value), input.value, input.selectionStart ?? input.value.length, inputType)
    selection.current = result.text !== input.value ? result : null
    onValue(parseDay(result.text) ?? result.text)
  }

  const iso = parseDay(text)
  const error = text && !iso ? 'Nhập ngày hợp lệ theo dd/mm/yyyy.' : ''
  const visibleError = editing && text.length < 10 ? '' : error
  return <div className={'wh-day' + (compact ? ' wh-day--compact' : '')}>
    {!compact && <label htmlFor={id}>{label}</label>}
    <div className="wh-day-control">
      <input id={id} aria-label={label} type="text" inputMode="numeric" placeholder="dd/mm/yyyy" autoComplete="off"
        aria-invalid={!!visibleError} aria-describedby={visibleError || help ? id + '-hint' : undefined}
        required={required} disabled={disabled} value={text} onFocus={() => { setEditing(true); onFocus?.() }} onBlur={() => setEditing(false)}
        onInvalid={() => setEditing(false)}
        ref={node => {
          if (!node) return
          node.setCustomValidity(error)
          const next = selection.current
          if (next && node.value === next.text && node === document.activeElement) {
            node.setSelectionRange(next.caret, next.caret)
          }
          selection.current = null
        }}
        onCompositionStart={() => { composing.current = true }}
        onCompositionEnd={event => {
          composing.current = false
          setComposition(null)
          update(event.currentTarget)
        }}
        onChange={event => {
          if (composing.current) setComposition(event.currentTarget.value)
          else update(event.currentTarget, (event.nativeEvent as InputEvent).inputType)
        }} />
      <input type="date" tabIndex={-1} aria-hidden="true" className="wh-day-native"
        ref={picker} disabled={disabled} value={iso ?? ''} max="9999-12-31"
        onChange={event => onValue(event.target.value)} />
      <button type="button" disabled={disabled} aria-label={'Mở lịch ' + label}
        onClick={() => {
          onFocus?.()
          const input = picker.current
          if (input?.showPicker) input.showPicker()
          else input?.click()
        }}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <rect x="3" y="5" width="18" height="16" rx="2" /><path d="M7 3v4m10-4v4M3 10h18" />
        </svg>
      </button>
    </div>
    {name && <input type="hidden" name={name} disabled={disabled} value={iso ?? ''} />}
    {(visibleError || help) && <small id={id + '-hint'} className={visibleError ? 'wh-day-error' : ''}>{visibleError || help}</small>}
  </div>
}
