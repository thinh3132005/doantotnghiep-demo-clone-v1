import { issue, sizeLabel } from './pendingEvidence'
import { useEffect, useRef, type InputHTMLAttributes, type ReactNode } from 'react'
import type { Confirmation, Controller, Evidence } from './types'
import { evidenceLabel } from './workflow'

export function QCIcon({ name, size = 20 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    box: <><path d="m12 3 9 5v8l-9 5-9-5V8zM3 8l9 5 9-5M12 13v8" /><path d="m7 5 10 5" /></>,
    check: <><path d="m8 12 3 3 5-6" /><path d="m12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6z" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    alert: <><path d="m12 3 10 18H2zM12 9v5M12 17v.1" /></>,
    search: <><circle cx="10" cy="10" r="6" /><path d="m15 15 6 6" /></>,
    arrow: <path d="m10 6 6 6-6 6M4 12h12" />,
    back: <path d="m10 6-6 6 6 6M4 12h16" />,
    file: <><path d="M14 3H5v18h14V8zM14 3v6h5M8 13h8M8 17h5" /></>,
    settings: <><path d="M4 6h16M4 12h16M4 18h16" /><circle cx="8" cy="6" r="2" /><circle cx="16" cy="12" r="2" /><circle cx="9" cy="18" r="2" /></>,
    refresh: <><path d="M20 10a8 8 0 1 0-1 7M20 4v6h-6" /></>,
    close: <path d="m6 6 12 12M18 6 6 18" />,
    upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6" /></>,
  }
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.box}</svg>
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) { return <span className={`qcw-badge qcw-badge--${tone}`}>{children}</span> }
export function Field({ label, className = '', ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) { return <label className={`qcw-field ${className}`}><span>{label}</span><input {...props} /></label> }
export function Empty({ title, children }: { title: string; children?: ReactNode }) { return <div className="qcw-empty"><span className="qcw-empty-icon"><QCIcon name="box" size={26} /></span><h3>{title}</h3>{children && <p>{children}</p>}</div> }
export function Tabs({ items, current, onChange, label }: { items: { id: string; label: string; count?: number }[]; current: string; onChange: (id: string) => void; label: string }) {
  return <div className="qcw-tabs" role="tablist" aria-label={label}>{items.map((item, index) => <button key={item.id} type="button" role="tab" aria-selected={current === item.id} tabIndex={current === item.id ? 0 : -1} onClick={() => onChange(item.id)} onKeyDown={event => {
    const direction = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (direction) { event.preventDefault(); const next = (index + direction + items.length) % items.length; onChange(items[next].id); (event.currentTarget.parentElement?.querySelectorAll('button')[next] as HTMLButtonElement)?.focus() }
  }}>{item.label}{item.count !== undefined && <span>{item.count}</span>}</button>)}</div>
}
export function ConfirmDialog({ confirmation, busy, error, onCancel, onConfirm }: { confirmation: Confirmation; busy: boolean; error: string; onCancel: () => void; onConfirm: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { const dialog = ref.current; dialog?.showModal(); return () => { dialog?.close() } }, [])
  return <dialog ref={ref} className="qcw-dialog" aria-labelledby="qc-confirm-title" onCancel={event => { event.preventDefault(); if (!busy) onCancel() }}>
    <div className={`qcw-dialog-symbol ${confirmation.danger ? 'is-danger' : ''}`}><QCIcon name={confirmation.danger ? 'alert' : 'check'} size={28} /></div>
    <h2 id="qc-confirm-title">{confirmation.title}</h2><p>{confirmation.description}</p>
    {error && <div className="qcw-message qcw-message--error" role="alert">{error}</div>}
    <div className="qcw-dialog-actions"><button type="button" className="qcw-button" autoFocus disabled={busy} onClick={onCancel}>Quay lại</button><button type="button" className={`qcw-button ${confirmation.danger ? 'qcw-button--danger' : 'qcw-button--primary'}`} disabled={busy} onClick={onConfirm}>{busy ? 'Đang xác nhận…' : confirmation.label}</button></div>
  </dialog>
}
export function EvidenceList({ items }: { items: Evidence[] }) {
  return items.length ? <ul aria-label="Bằng chứng đã lưu" className="qcw-files">{items.map(item => <li key={item.id}><span className="qcw-file-icon"><QCIcon name="file" /></span><div><a href={`/api/inventory/qc/evidence/${item.id}/`} target="_blank" rel="noreferrer">{item.name}</a><small>{evidenceLabel(item.purpose)} · Hồ sơ #{item.id}</small></div>{item.retention_hold && <Badge tone="warning">Đang giữ lưu trữ</Badge>}</li>)}</ul> : <p className="qcw-muted">Chưa có bằng chứng trong phạm vi này.</p>
}
function Preview({ file }: { file: File }) {
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {
    if (!image.current) return
    const url = URL.createObjectURL(file)
    image.current.src = url
    return () => URL.revokeObjectURL(url)
  }, [file])
  return <img ref={image} alt={`Xem trước ${file.name}`} />
}

export function Upload({ controller: c, scopeKey, payload, title = 'Tải bằng chứng' }: { controller: Controller; scopeKey: string; payload: Record<string, string>; title?: string }) {
  const picker = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const pending = c.files[scopeKey] ?? []
  const limit = c.data.evidence_config?.max_file_bytes ?? 0
  const blocked = pending.some(item => item.uncertain || issue(item.file, limit))

  function remove(id: string, index: number) {
    const buttons = list.current?.querySelectorAll('button')
    const next = buttons?.[index + 1] ?? buttons?.[index - 1] ?? picker.current
    c.removeFile(scopeKey, id)
    next?.focus()
  }

  return <form className="qcw-upload" onSubmit={event => { event.preventDefault(); void c.upload(scopeKey, payload) }}>
    <div>
      <strong>{title}</strong>
      <small>JPG, PNG hoặc PDF · {limit ? `Tối đa ${sizeLabel(limit)} / tệp` : 'Cần cấu hình giới hạn tệp trước khi tải'}</small>
      <span role="status">Chờ tải lên · {pending.length} tệp</span>
    </div>
    <label className="qcw-button qcw-pick">
      <QCIcon name="upload" size={16} />{pending.length ? 'Chọn thêm' : 'Chọn tệp'}
      <input ref={picker} className="qcw-sr-only" type="file" multiple aria-label={title} accept=".jpg,.jpeg,.png,.pdf"
        disabled={c.busy || !limit} onChange={event => {
          const chosen = Array.from(event.currentTarget.files ?? [])
          event.currentTarget.value = ''
          void c.addFiles(scopeKey, chosen)
        }} />
    </label>
    {!!pending.length && <>
      <ul className="qcw-pending" aria-label="Tệp chờ tải lên" ref={list}>
        {pending.map(({ id, file, uncertain }, index) => {
          const type = file.name.split('.').pop()?.toUpperCase()
          const problem = issue(file, limit)
          return <li key={id}>
            {/\.(jpe?g|png)$/i.test(file.name) ? <Preview file={file} /> : <span className="qcw-file-icon"><QCIcon name="file" /></span>}
            <div>
              <strong>{file.name}</strong>
              <small>{type} · {sizeLabel(file.size)}</small>
              {problem && <small role="alert">{problem}</small>}
              {uncertain && <small role="alert">Chưa rõ tệp đã lưu chưa. Đối chiếu hồ sơ, bỏ khỏi hàng chờ và chỉ chọn lại nếu chưa lưu.</small>}
            </div>
            <button type="button" className="qcw-button" disabled={c.busy} onClick={() => remove(id, index)}
              aria-label={`Bỏ chọn ${file.name}, tệp thứ ${index + 1}`}>Bỏ chọn</button>
          </li>
        })}
      </ul>
      <div><small>Bỏ chọn chỉ gỡ tệp đang chờ. {blocked ? 'Kiểm tra các tệp có cảnh báo trước khi tải.' : 'Các tệp sẽ được tải lần lượt.'}</small></div>
    </>}
    <button type="submit" className="qcw-button qcw-button--primary" disabled={c.busy || !pending.length || !limit || blocked}>Tải lên</button>
  </form>
}
