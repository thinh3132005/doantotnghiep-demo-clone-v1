import { useEffect, useState } from 'react'
import { quantity } from '../qc/workflow'
import CatalogLookup, { CatalogPagination } from './CatalogLookup'
import { catalogRowNumber } from './lookup'
import { productUnitLabel } from './lookup'
import { listDirectory, lookupProducts, lookupUnits, readDirectory, type DirectoryPage, type Product, type Unit } from './productDirectory'

import RegisterItem from './RegisterItem'

export default function ProductCatalog({ csrfToken }: { csrfToken: string }) {
  const [canRegister, setCanRegister] = useState(false)
  const [query, setQuery] = useState('')
  const [unit, setUnit] = useState<Unit | null>(null)
  const [unresolvedUnit, setUnresolvedUnit] = useState(false)
  const [filters, setFilters] = useState({ q: '', unit: '', page: 1 })
  const [listing, setListing] = useState<DirectoryPage<Product> | null>(null)
  const [selected, setSelected] = useState<Product | null>(null)
  const id = selected?.id ?? null
  const [detail, setDetail] = useState<Product | null>(null)
  const [listError, setListError] = useState('')
  const [detailError, setDetailError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    listDirectory<Product>('products', new URLSearchParams({ ...filters, page: String(filters.page) }), controller.signal)
      .then(result => { if (!controller.signal.aborted) { setListing(result); setCanRegister(Boolean(result.can_register)) } })
      .catch(cause => { if (!controller.signal.aborted) setListError(String(cause.message)) })
    return () => controller.abort()
  }, [filters])

  useEffect(() => {
    if (id === null) return
    const controller = new AbortController()
    readDirectory<Product>('products', id, controller.signal)
      .then(result => { if (!controller.signal.aborted) setDetail(result) })
      .catch(cause => { if (!controller.signal.aborted) setDetailError(String(cause.message)) })
    return () => controller.abort()
  }, [id])

  function open(item: Product | null) {
    if ((item?.id ?? null) === id) return
    setSelected(item)
    setDetail(null)
    setDetailError('')
  }

  function search(page: number, q = filters.q, unitCode = filters.unit) {
    setListing(null)
    setListError('')
    setFilters({ q, unit: unitCode, page })
  }

  return <section className="surface-panel access-panel">
    <h2>Sản phẩm</h2>
    {canRegister ? <RegisterItem csrfToken={csrfToken} onSaved={item => {
      setQuery(item.code)
      setUnit(null)
      setUnresolvedUnit(false)
      search(1, item.code, '')
      open(item)
    }} /> : <p>Tra cứu sản phẩm và đơn vị cơ sở trong danh mục dùng chung.</p>}
    <CatalogLookup label="Tra SKU" load={lookupProducts}
      value={selected} onChange={open} details={productUnitLabel} />
    <form className="po-form" onSubmit={event => {
      event.preventDefault()
      if (!unresolvedUnit) search(1, query, unit?.code || '')
    }}>
      <label>Tìm theo mã hoặc tên<input maxLength={255} value={query} onChange={event => setQuery(event.target.value)} /></label>
      <CatalogLookup label="Lọc theo đơn vị cơ sở" load={lookupUnits} value={unit}
        onChange={setUnit} onPendingChange={setUnresolvedUnit} />
      <button className="primary-button" type="submit" disabled={unresolvedUnit}>Tìm kiếm</button>
    </form>
    {listError ? <p role="alert">{listError}</p> : !listing ? <p role="status">Đang tải danh mục…</p> :
      listing.results.length === 0 ? <p>Không có kết quả phù hợp.</p> : <>
        <div className="catalog-table-wrap"><table className="catalog-table">
          <thead><tr><th scope="col">STT</th><th scope="col">Mã</th><th scope="col">Tên</th><th scope="col">Đơn vị cơ sở</th><th scope="col">Bước số lượng</th><th scope="col">Hồ sơ</th></tr></thead>
          <tbody>{listing.results.map((item, index) => <tr key={item.id}>
            <td>{catalogRowNumber(listing.page, index)}</td><td><strong>{item.code}</strong></td><td>{item.name}</td>
            <td>{item.base_unit.code} · {item.base_unit.name}</td>
            <td>{item.quantity_step === null ? 'Chưa cấu hình' : quantity(item.quantity_step)}</td>
            <td><button type="button" className="secondary-button" aria-label={`Xem ${item.code}`} onClick={() => open(item)}>Chi tiết</button></td>
          </tr>)}</tbody>
        </table></div>
        <CatalogPagination {...listing} onPage={page => search(page)} />
      </>}
    {detailError ? <p role="alert">{detailError}</p> : id !== null && !detail ? <p role="status">Đang tải hồ sơ…</p> : detail &&
      <section aria-label="Chi tiết danh mục" className="catalog-selection">
        <h3>{detail.code} · {detail.name}</h3>
        <span>{productUnitLabel(detail)}</span>
        <p>Bước số lượng {detail.quantity_step === null ? 'chưa cấu hình' : quantity(detail.quantity_step)}</p>
      </section>}
  </section>
}
