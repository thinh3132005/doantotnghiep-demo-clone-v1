import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { acceptLookup, exactMatch, lookupEnterAction, type CatalogItem, type CatalogLoader, type CatalogPage } from './lookup'
import './catalog.css'

type Props<T> = {
  label: string
  load: CatalogLoader<T>
  value: T | null
  onChange: (item: T | null) => void
  onNameInput?: (name: string) => void
  onPendingChange?: (pending: boolean) => void
  blocked?: (item:T)=>boolean
  info?: (item:T)=>ReactNode
  details?: (item: T) => ReactNode
  disabled?: boolean
}

type Search<T> = { loading: true } | { loading: false; page?: CatalogPage<T>; error?: string }

function useSearch<T extends CatalogItem>(load: CatalogLoader<T>) {
  const current = useRef<AbortController | null>(null)
  const [state, setState] = useState<Search<T>>({ loading: false })

  useEffect(() => () => current.current?.abort(), [])

  function cancel() {
    current.current?.abort()
    setState({ loading: false })
  }

  function search(query: string, page: number, onExact?: (item: T) => void) {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    const { signal } = controller
    setState({ loading: true })
    void load(query, page, signal).then(result => {
      if (!acceptLookup(signal, current.current?.signal)) return
      const exact = onExact && exactMatch(query, result)
      if (exact) onExact(exact)
      else setState({ loading: false, page: result })
    }).catch(cause => {
      if (acceptLookup(signal, current.current?.signal)) {
        setState({ loading: false, error: cause instanceof Error ? cause.message : 'Không thể tải danh mục.' })
      }
    })
  }

  return { state, search, cancel }
}

function SearchMessage<T>({ state }: { state: Search<T> }) {
  if (state.loading) return <p role="status">Đang tìm…</p>
  if (state.error) return <p role="alert">{state.error}</p>
  if (state.page?.results.length === 0) return <p role="status">{state.page.emptyMessage ?? 'Không tìm thấy kết quả.'}</p>
  return null
}

export function CatalogPagination({ page, pages, onPage }: { page: number; pages: number; onPage: (page: number) => void }) {
  if (pages < 2) return null
  return <div className="catalog-pagination">
    <button type="button" className="secondary-button" disabled={page === 1} onClick={() => onPage(page - 1)}>Trang trước</button>
    <span>Trang {page} / {pages}</span>
    <button type="button" className="secondary-button" disabled={page === pages} onClick={() => onPage(page + 1)}>Trang sau</button>
  </div>
}

export default function CatalogLookup<T extends CatalogItem>({ label, load, value, onChange, onNameInput, onPendingChange, details, blocked, info, disabled }: Props<T>) {
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const composing = useRef(false)
  const [draft, setDraft] = useState('')
  const [show, setShow] = useState(false)
  const [highlight, setHighlight] = useState(-1)
  const [popupQuery, setPopupQuery] = useState('')
  const suggestions = useSearch(load)
  const popup = useSearch(load)
  const options = suggestions.state.loading ? [] : suggestions.state.page?.results ?? []
  const popupPage = popup.state.loading ? undefined : popup.state.page
  const text = value ? (onNameInput ? value.name : value.code) : draft

  function select(item: T) {
    if (blocked?.(item)) return
    onNameInput?.('')
    onChange(item)
    onPendingChange?.(false)
    setDraft('')
    suggestions.cancel()
    setShow(false)
    if (dialog.current?.open) dialog.current.close()
  }

  function type(query: string, isComposing = false) {
    if (value) onChange(null)
    onPendingChange?.(Boolean(query.trim()))
    onNameInput?.(query)
    setDraft(query)
    setHighlight(-1)
    setShow(Boolean(query.trim()) && !isComposing)
    if (query.trim() && !isComposing) suggestions.search(query, 1, !onNameInput && query.trim().length > 1 ? select : undefined)
    else suggestions.cancel()
  }

  function browse() {
    setShow(false)
    suggestions.cancel()
    const query = value ? '' : draft
    setPopupQuery(query)
    dialog.current?.showModal()
    popup.search(query, 1)
  }

  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (composing.current || event.nativeEvent.isComposing) return
    const enter = lookupEnterAction(event.key, event.nativeEvent.isComposing, show && Boolean(options[highlight]))
    if (enter) {
      event.preventDefault()
      if (enter === 'select') select(options[highlight])
      else if (!value) {
        setShow(true)
        setHighlight(-1)
        suggestions.search(draft.trim(), 1, !onNameInput && draft.trim().length > 1 ? select : undefined)
      }
    } else if (event.key === 'F4') {
      event.preventDefault()
      browse()
    } else if (event.key === 'Escape') {
      setShow(false)
      suggestions.cancel()
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!options.length) return
      event.preventDefault()
      setShow(true)
      setHighlight(current => event.key === 'ArrowDown'
        ? (current + 1) % options.length
        : (current <= 0 ? options.length - 1 : current - 1))
    }
  }

  return <div className="catalog-lookup">
    <label htmlFor={id}>{label}</label>
    <div className="catalog-field">
      <input id={id} role="combobox" autoComplete="off" aria-autocomplete="list"
        aria-expanded={show} aria-controls={show ? `${id}-options` : undefined}
        aria-activedescendant={show && options[highlight] ? `${id}-option-${highlight}` : undefined}
        disabled={disabled} maxLength={255} placeholder="Nhập mã hoặc tên" value={text}
        onChange={event => type(event.target.value, composing.current)} onKeyDown={keyDown}
        onCompositionStart={() => { composing.current = true }}
        onCompositionEnd={event => { composing.current = false; type(event.currentTarget.value) }}
        onFocus={() => { if (!value && draft.trim() && options.length) setShow(true) }}
        onBlur={() => setShow(false)} />
      <button type="button" className="secondary-button" onClick={browse} disabled={disabled}
        aria-label={`Tra cứu ${label.toLowerCase()}`} title="F4">Tra cứu</button>
    </div>
    {value && <div className="catalog-selection"><strong>{onNameInput ? value.code : value.name}</strong>{details?.(value)}</div>}
    {show && <div className="catalog-suggestions">
      {onNameInput && !suggestions.state.loading && suggestions.state.page?.results.length === 0
        ? <p role="status">Tên mới sẽ được kiểm tra khi lưu SKU.</p> : <SearchMessage state={suggestions.state} />}
      <ul id={`${id}-options`} role="listbox" aria-label={`Gợi ý ${label.toLowerCase()}`}>
        {options.map((item, index) => <li key={item.code} id={`${id}-option-${index}`} role="option" aria-disabled={blocked?.(item)}
          aria-selected={highlight === index} onMouseDown={event => event.preventDefault()}
          onClick={() => select(item)}><strong>{item.code}</strong> · {item.name}{info?.(item)}</li>)}
      </ul>
    </div>}
    <dialog ref={dialog} className="catalog-dialog" aria-labelledby={`${id}-title`} onClose={popup.cancel}>
      <div className="panel-title">
        <h2 id={`${id}-title`}>Tra cứu {label.toLowerCase()}</h2>
        <button className="secondary-button" type="button" onClick={() => dialog.current?.close()}>Đóng</button>
      </div>
      <label>Mã hoặc tên<input autoFocus maxLength={255} value={popupQuery} onKeyDown={event => {
        if (event.key === 'Enter' && !composing.current && !event.nativeEvent.isComposing) {
          event.preventDefault()
          popup.search(popupQuery.trim(), 1)
        }
      }} onCompositionStart={() => { composing.current = true; popup.cancel() }}
      onCompositionEnd={event => { composing.current = false; popup.search(event.currentTarget.value, 1) }}
      onChange={event => {
        const query = event.target.value
        setPopupQuery(query)
        if (!composing.current) popup.search(query, 1)
      }} /></label>
      <SearchMessage state={popup.state} />
      {!!popupPage?.results.length && <ul className="catalog-picks">
        {popupPage.results.map(item => <li key={item.code}><button type="button" disabled={blocked?.(item)} onClick={() => select(item)}>
          <strong>{item.code}</strong><span>{item.name}</span>{info?.(item)}
        </button></li>)}
      </ul>}
      {popupPage && <CatalogPagination {...popupPage} onPage={page => popup.search(popupQuery, page)} />}
    </dialog>
  </div>
}
