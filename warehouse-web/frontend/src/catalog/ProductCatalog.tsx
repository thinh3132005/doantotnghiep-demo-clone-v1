import { useEffect, useState } from 'react'
import { quantity } from '../qc/workflow'
import CatalogLookup, { CatalogPagination } from './CatalogLookup'
import { productUnitLabel } from './lookup'
import { listDirectory, lookupProducts, lookupUnits, readDirectory, type DirectoryKind, type DirectoryPage, type Product, type Unit } from './productDirectory'

function hasBaseUnit(item: Unit): item is Product {
  return 'base_unit' in item
}

export default function ProductCatalog({ kind, initialUnit, onProducts }: {
  kind: DirectoryKind; initialUnit: Unit | null; onProducts: (unit: Unit) => void
}) {
  const products = kind === 'products'
  const [query, setQuery] = useState('')
  const [unit, setUnit] = useState(initialUnit)
  const [unresolvedUnit, setUnresolvedUnit] = useState(false)
  const [filters, setFilters] = useState({ q: '', unit: initialUnit?.code ?? '', page: 1 })
  const [listing, setListing] = useState<DirectoryPage<Unit> | null>(null)
  const [selected, setSelected] = useState<Unit | null>(null)
  const id = selected?.id ?? null
  const [detail, setDetail] = useState<Unit | null>(null)
  const [listError, setListError] = useState('')
  const [detailError, setDetailError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    listDirectory(kind, new URLSearchParams({ ...filters, page: String(filters.page) }), controller.signal)
      .then(result => { if (!controller.signal.aborted) setListing(result) })
      .catch(cause => { if (!controller.signal.aborted) setListError(String(cause.message)) })
    return () => controller.abort()
  }, [kind, filters])

  useEffect(() => {
    if (id === null) return
    const controller = new AbortController()
    readDirectory(kind, id, controller.signal)
      .then(result => { if (!controller.signal.aborted) setDetail(result) })
      .catch(cause => { if (!controller.signal.aborted) setDetailError(String(cause.message)) })
    return () => controller.abort()
  }, [id, kind])

  function open(item: Unit | null) {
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
    <h2>{products ? 'Sản phẩm' : 'Đơn vị tính'}</h2>
    <p>Nguồn dữ liệu Bán hàng · Kho có quyền tra cứu.</p>
    {products
      ? <CatalogLookup key="products" label="Tra SKU" load={lookupProducts}
          value={selected && hasBaseUnit(selected) ? selected : null} onChange={open} details={productUnitLabel} />
      : <CatalogLookup key="units" label="Tra đơn vị tính" load={lookupUnits} value={selected} onChange={open} />}
    <form className="po-form" onSubmit={event => {
      event.preventDefault()
      if (!unresolvedUnit) search(1, query, unit?.code || '')
    }}>
      <label>Tìm theo mã hoặc tên<input maxLength={255} value={query} onChange={event => setQuery(event.target.value)} /></label>
      {products && <CatalogLookup label="Lọc theo đơn vị cơ sở" load={lookupUnits} value={unit}
        onChange={setUnit} onPendingChange={setUnresolvedUnit} />}
      <button className="primary-button" type="submit" disabled={unresolvedUnit}>Tìm kiếm</button>
    </form>
    {listError ? <p role="alert">{listError}</p> : !listing ? <p role="status">Đang tải danh mục…</p> :
      listing.results.length === 0 ? <p>Không có kết quả phù hợp.</p> : <>
        <div className="qcw-table-wrap"><table className="qcw-table">
          <thead><tr><th>Mã</th><th>Tên</th>{products && <><th>Đơn vị cơ sở</th><th>Bước số lượng</th></>}<th>Hồ sơ</th></tr></thead>
          <tbody>{listing.results.map(item => <tr key={item.id}>
            <td>{item.code}</td><td>{item.name}</td>
            {hasBaseUnit(item) && <><td>{item.base_unit.code} · {item.base_unit.name}</td>
              <td>{item.quantity_step === null ? 'Chưa cấu hình' : quantity(item.quantity_step)}</td></>}
            <td><button type="button" className="secondary-button" aria-label={`Xem ${item.code}`} onClick={() => open(item)}>Chi tiết</button></td>
          </tr>)}</tbody>
        </table></div>
        <CatalogPagination {...listing} onPage={page => search(page)} />
      </>}
    {detailError ? <p role="alert">{detailError}</p> : id !== null && !detail ? <p role="status">Đang tải hồ sơ…</p> : detail &&
      <section aria-label="Chi tiết danh mục" className="catalog-selection">
        <h3>{detail.code} · {detail.name}</h3>
        {hasBaseUnit(detail) ? <><span>{productUnitLabel(detail)}</span><p>Bước số lượng {detail.quantity_step === null ? 'chưa cấu hình' : quantity(detail.quantity_step)}</p></> :
          <button type="button" className="secondary-button" onClick={() => onProducts(detail)}>Xem sản phẩm dùng đơn vị này</button>}
      </section>}
  </section>
}
