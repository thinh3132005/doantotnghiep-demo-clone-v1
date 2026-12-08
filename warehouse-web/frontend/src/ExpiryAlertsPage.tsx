import { useEffect, useState, type FormEvent } from 'react'

const levels: Record<string, string> = {
  NORMAL: 'Bình thường',
  WARNING: 'Sắp hết hạn',
  URGENT: 'Khẩn',
  TODAY: 'Hết hạn hôm nay',
  EXPIRED: 'Đã hết hạn',
}

function levelBadgeClass(level: string): string {
  if (level === 'EXPIRED' || level === 'TODAY' || level === 'URGENT') return 'qcw-badge qcw-badge--danger'
  if (level === 'WARNING') return 'qcw-badge qcw-badge--warning'
  return 'qcw-badge qcw-badge--success'
}

type Row = {
  lot_id: number
  supplier_lot_code: string
  sku: string
  product_name: string
  location_code: string
  expires_on: string
  remaining_days: number
  level: string
  physical: string
  reserved: string
  available: string
  quarantined: string
  sellable_available: string
  warning_days: number
  urgent_days: number
  policy_id: number | null
}

type Data = {
  business_date: string
  timezone: string
  locations: { code: string; name: string }[]
  can_configure: boolean
  count: number
  page: number
  pages: number
  results: Row[]
}

export default function ExpiryAlertsPage({ csrfToken }: { csrfToken: string }) {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    fetch(`/api/inventory/expiry-alerts/?${query}`, { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        const body = await response.json()
        if (!response.ok) throw new Error(body.detail || 'Không tải được cảnh báo.')
        return body as Data
      })
      .then(setData)
      .catch(cause => {
        if (!controller.signal.aborted) setError(String(cause.message))
      })
    return () => controller.abort()
  }, [query, refresh])

  async function configure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const scope = fields.get('scope')
      const response = await fetch('/api/inventory/expiry-alerts/', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          sku: scope === 'sku' ? fields.get('code') : '',
          group_code: scope === 'group' ? fields.get('code') : '',
          warning_days: Number(fields.get('warning')),
          urgent_days: Number(fields.get('urgent')),
        }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'Không lưu được cấu hình.')
      setNotice(`Đã lưu phiên bản cấu hình #${body.id}.`)
      setRefresh(current => current + 1)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không lưu được cấu hình.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="content-heading">
        <div>
          <h1>Cảnh báo hạn dùng</h1>
          <p className="page-description">
            Tính theo ngày Việt Nam {data?.business_date} · Asia/Ho_Chi_Minh. Cảnh báo không thay đổi số dư tồn.
          </p>
        </div>
      </div>

      {error && <p className="alert-message" role="alert">{error}</p>}
      {notice && <p className="access-success" role="status">{notice}</p>}

      <section className="surface-panel access-panel">
        <form
          className="ledger-form"
          style={{ marginTop: 0 }}
          onSubmit={event => {
            event.preventDefault()
            setError('')
            const params = new URLSearchParams()
            new FormData(event.currentTarget).forEach((value, key) => {
              if (String(value)) params.set(key, String(value))
            })
            setQuery(params.toString())
            setRefresh(current => current + 1)
          }}
        >
          <label>
            Điểm tồn
            <select name="location">
              <option value="">Tất cả điểm được cấp quyền</option>
              {data?.locations.map(item => (
                <option key={item.code} value={item.code}>
                  {item.code} — {item.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            SKU
            <input name="sku" placeholder="Ví dụ: SP004" />
          </label>
          <label>
            Mức cảnh báo
            <select name="level">
              <option value="">Tất cả mức</option>
              {Object.entries(levels).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="primary-button">
            Lọc / Làm mới
          </button>
        </form>

        <p className="ledger-note">
          Mặc định: sắp hết hạn ≤30 ngày, khẩn ≤7 ngày; SKU ưu tiên nhóm. Ngưỡng này tách biệt ngưỡng QC đầu vào.
        </p>
        <p className="ledger-note" style={{ marginTop: 6 }}>
          Khả dụng sổ = vật lý − giữ chỗ − cách ly. Lô đã hết hạn không được bán dù số dư khả dụng sổ còn dương. Lô không có ngày hạn dùng không được suy đoán thành lô hết hạn.
        </p>

        {!data && !error && <p className="ledger-status">Đang tải…</p>}

        {data && (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {[
                      'SKU / tên hàng',
                      'Lô',
                      'Điểm tồn',
                      'Hạn dùng',
                      'Ngày còn lại',
                      'Mức',
                      'Vật lý',
                      'Giữ chỗ',
                      'Cách ly',
                      'Khả dụng sổ',
                      'Khả dụng theo hạn',
                      'Ngưỡng sắp/khẩn',
                    ].map(title => (
                      <th key={title}>{title}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.results.map(row => (
                    <tr key={`${row.location_code}-${row.lot_id}`}>
                      <td>
                        <strong>{row.sku}</strong>
                        <br />
                        <span style={{ color: '#64748b', fontSize: 12 }}>{row.product_name}</span>
                      </td>
                      <td>
                        <strong>#{row.lot_id}</strong>
                        <br />
                        <span style={{ color: '#64748b', fontSize: 12 }}>
                          {row.supplier_lot_code || 'Chưa có mã NCC'}
                        </span>
                      </td>
                      <td>{row.location_code}</td>
                      <td>{row.expires_on}</td>
                      <td>{row.remaining_days}</td>
                      <td>
                        <span className={levelBadgeClass(row.level)}>
                          {levels[row.level] || row.level}
                        </span>
                      </td>
                      <td>{row.physical}</td>
                      <td>{row.reserved}</td>
                      <td>{row.quarantined}</td>
                      <td className="available-cell">{row.available}</td>
                      <td>{row.sellable_available}</td>
                      <td>
                        {row.warning_days}/{row.urgent_days}
                        <br />
                        <span style={{ color: '#64748b', fontSize: 11 }}>
                          {row.policy_id ? `#${row.policy_id}` : 'Mặc định'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {data.results.length === 0 && (
              <p className="lot-empty">Không có lô phù hợp trong phạm vi được cấp quyền.</p>
            )}

            <div className="ledger-pagination">
              <span>
                {data.count} lô · trang {data.page}/{data.pages}
              </span>
              <div>
                {[data.page - 1, data.page + 1]
                  .filter(page => page > 0 && page <= data.pages)
                  .map(page => (
                    <button
                      key={page}
                      type="button"
                      className="secondary-button"
                      onClick={() => {
                        const params = new URLSearchParams(query)
                        params.set('page', String(page))
                        setQuery(params.toString())
                      }}
                    >
                      Trang {page}
                    </button>
                  ))}
              </div>
            </div>
          </>
        )}
      </section>

      {data?.can_configure && (
        <section className="surface-panel access-panel">
          <div className="panel-title">
            <h2>Cấu hình cảnh báo theo SKU/nhóm</h2>
          </div>
          <p className="panel-intro">
            Mỗi lần lưu tạo phiên bản mới và audit. Không thay chính sách QC. Nhóm chỉ dùng khi Bán hàng đã cung cấp mã nhóm chuẩn.
          </p>
          <form className="po-form" onSubmit={event => void configure(event)}>
            <label>
              Phạm vi
              <select name="scope">
                <option value="sku">SKU</option>
                <option value="group">Nhóm hàng chuẩn</option>
              </select>
            </label>
            <label>
              Mã SKU/nhóm
              <input name="code" placeholder="Ví dụ: SP004" required />
            </label>
            <label>
              Sắp hết hạn (ngày)
              <input name="warning" type="number" min="2" required defaultValue="30" />
            </label>
            <label>
              Khẩn (ngày)
              <input name="urgent" type="number" min="1" required defaultValue="7" />
            </label>
            <button type="submit" className="primary-button" disabled={busy}>
              {busy ? 'Đang lưu…' : 'Lưu cấu hình cảnh báo'}
            </button>
          </form>
        </section>
      )}
    </>
  )
}
