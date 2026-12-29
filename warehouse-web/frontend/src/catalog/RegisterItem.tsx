import { useState, type FormEvent } from 'react'
import CatalogLookup from './CatalogLookup'
import { request } from './locationDirectory'
import { lookupUnits, type Product, type Unit } from './productDirectory'

export default function RegisterItem({ csrfToken, onSaved }: { csrfToken: string; onSaved: (item: Product) => void }) {
  const [open, setOpen] = useState(false)
  const [unitName, setUnitName] = useState('')
  const [unit, setUnit] = useState<Unit | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')


  function register<T>(kind: string, data: object) {
    return request<T>(`/api/inventory/registration/${kind}/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
      body: JSON.stringify(data),
    })
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || (!unit && !unitName.trim())) return
    const form = new FormData(event.currentTarget)
    const data = { code: form.get('code'), name: form.get('name') }
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const base = unit ? { base_unit_id: unit.id } : { base_unit_name: unitName }
      const saved = await register<Product>('products', { ...data, ...base, quantity_step: form.get('step') })
      onSaved(saved)
      setOpen(false)
      setUnit(null)
      setUnitName('')
      setNotice(`Đã đăng ký ${saved.code} · ${saved.base_unit.name}. Chưa phát sinh tồn kho. Để lập đơn mua, cần giá nhà cung cấp đã duyệt và còn hiệu lực.`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không lưu được hồ sơ.')
    } finally {
      setBusy(false)
    }
  }

  return <>
    {!open && <button className="primary-button" onClick={() => {
      setOpen(true); setError(''); setNotice('')
    }} type="button">Đăng ký SKU</button>}
    {open && <section className="catalog-edit-panel" aria-label="Đăng ký SKU">
      <h3>Đăng ký SKU</h3>
      <p>Tra mã hoặc tên trước để dùng lại danh mục đã có. Không thể sửa mã và đơn vị cơ sở tại đây sau khi lưu.</p>
      <form className="po-form" onSubmit={save}>
        <label>Mã SKU<input name="code" required maxLength={128} disabled={busy} /></label>
        <label>Tên sản phẩm<input name="name" required maxLength={255} disabled={busy} /></label>
        <CatalogLookup label="Đơn vị cơ sở" load={lookupUnits} value={unit} onChange={setUnit}
          onNameInput={setUnitName} disabled={busy} />
        <label>Bước số lượng<input name="step" required inputMode="decimal" maxLength={32} disabled={busy} /></label>
        <p className="po-reason">Nhập bước dương theo đơn vị cơ sở, tối đa 6 chữ số thập phân.</p>
        <p className="po-reason">Chọn đơn vị có sẵn hoặc gõ tên như Hộp, Chai, Chiếc. Khi lưu SKU, hệ thống dùng lại tên trùng hoặc tạo đơn vị mới.</p>
        <button type="button" className="secondary-button" disabled={busy} onClick={() => {
          setOpen(false); setUnitName(''); setUnit(null); setError(''); setNotice('')
        }}>Hủy đăng ký</button>
        <button type="submit" className="primary-button" disabled={busy || (!unit && !unitName.trim())}>Lưu SKU</button>
      </form>
    </section>}
    {busy && <p role="status">Đang lưu…</p>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
  </>
}
