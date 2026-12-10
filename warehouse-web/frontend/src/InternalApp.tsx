import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import AccessPage from './AccessPage'
import LoginPage from './LoginPage'
import WarehouseHistoryPage from './WarehouseHistoryPage'
import PurchaseOrdersPage from './PurchaseOrdersPage'
import PurchaseReceiptsPage from './PurchaseReceiptsPage'
import QCPage from './QCPage'
import ExpiryAlertsPage from './ExpiryAlertsPage'
import TransfersPage from './TransfersPage'
import StocktakesPage from './StocktakesPage'
import DemandForecastsPage from './DemandForecastsPage'
import ReplenishmentPreviewPage from './ReplenishmentPreviewPage'
import DeliveryReturnsPage from './DeliveryReturnsPage'
import LocationCatalog from './catalog/LocationCatalog'
import ProductCatalog from './catalog/ProductCatalog'
import SupplierManagement from './SupplierManagement'
import CatalogLookup from './catalog/CatalogLookup'
import { productUnitLabel } from './catalog/lookup'
import { lookupStockProducts, type Product, type Unit } from './catalog/productDirectory'
import { quantity } from './qc/workflow'

type Area = 'admin' | 'warehouse' | 'sales'
type Session = { authenticated: boolean; username: string | null; csrf_token: string; profiles: string[]; areas: Area[]; purchase_actions: string[]; qc_actions: string[]; location_catalog_actions?: string[]; stock_access: boolean; receiving_access: boolean; receipt_access: boolean; transfer_access: boolean; stocktake_access: boolean; delivery_return_access: boolean }
type StockRow = {
  lot_id: number
  supplier_lot_code: string
  expires_on: string | null
  physical: string
  reserved: string
  quarantined: string
  available: string
}
type StockSnapshot = {
  location_code: string
  sku: string
  physical: string
  reserved: string
  quarantined: string
  available: string
  incoming: string
  transfer_incoming: string
  lots: StockRow[]
}
type Page = 'overview' | 'access' | 'history' | 'stock' | 'ledger' | 'purchase' | 'receiving' | 'qc' | 'expiry' | 'transfers' | 'stocktakes' | 'deliveryReturns' | 'forecasts' | 'replenishment' | 'catalogLocations' | 'catalogStores' | 'catalogSuppliers' | 'catalogProducts' | 'catalogUnits' | 'sales'
type IconName = 'grid' | 'warehouse' | 'sales' | 'users' | 'history' | 'search' | 'logout' | 'arrow' | 'shield' | 'box' | 'chevron' | 'clock' | 'receipt' | 'transfer' | 'clipboard' | 'returnBox' | 'trend' | 'cart'

const iconPaths: Record<IconName, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  warehouse: <><path d="M3 9.5 12 4l9 5.5V20H3z" /><path d="M7 20v-8h10v8M7 15h10" /></>,
  sales: <><path d="M4 7h16v13H4zM8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M4 12h16M10 12v2h4v-2" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3.5 20v-2a5.5 5.5 0 0 1 11 0v2zM16 5a3 3 0 0 1 0 6M17 14a4 4 0 0 1 3.5 4v2" /></>,
  history: <><path d="M3 12a9 9 0 1 0 3-6.7M3 4v5h5" /><path d="M12 7v5l3 2" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 5 5" /></>,
  logout: <><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M15 7l5 5-5 5M8 12h12" /></>,
  arrow: <><path d="M4 12h16M14 6l6 6-6 6" /></>,
  shield: <><path d="M12 2 4 5v6c0 5 3.5 8.5 8 11 4.5-2.5 8-6 8-11V5z" /><path d="m9 12 2 2 4-4" /></>,
  box: <><path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10" /></>,
  chevron: <path d="m6 9 6 6 6-6" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  receipt: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3z" /><path d="M9 8h6M9 12h6M9 16h4" /></>,
  transfer: <><path d="M7 7h11l-3-3M17 17H6l3 3" /></>,
  clipboard: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 2h6v4H9zM9 11h6M9 15h4" /></>,
  returnBox: <><path d="M9 14 4 9l5-5" /><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11" /></>,
  trend: <><path d="M3 17l6-6 4 4 8-8" /><path d="M15 7h6v6" /></>,
  cart: <><circle cx="9" cy="19" r="1.5" /><circle cx="17" cy="19" r="1.5" /><path d="M3 4h2l2.4 10.5h10.2l2-7.5H6.2" /></>,
}

function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{iconPaths[name]}</svg>
}

function currentPage(pathname: string): Page {
  if (pathname.startsWith('/warehouse/catalog/suppliers')) return 'catalogSuppliers'
  if (pathname.startsWith('/warehouse/catalog/stores')) return 'catalogStores'
  if (pathname.startsWith('/warehouse/catalog/products')) return 'catalogProducts'
  if (pathname.startsWith('/warehouse/catalog/units')) return 'catalogUnits'
  if (pathname.startsWith('/warehouse/catalog')) return 'catalogLocations'
  if (pathname.startsWith('/warehouse/replenishment')) return 'replenishment'
  if (pathname.startsWith('/warehouse/demand-forecasts')) return 'forecasts'
  if (pathname.startsWith('/warehouse/delivery-returns')) return 'deliveryReturns'
  if (pathname.startsWith('/warehouse/stocktakes')) return 'stocktakes'
  if (pathname.startsWith('/warehouse/transfers')) return 'transfers'
  if (pathname.startsWith('/warehouse/expiry-alerts')) return 'expiry'
  if (pathname.startsWith('/warehouse/qc')) return 'qc'
  if (pathname.startsWith('/warehouse/purchase-orders')) return 'purchase'
  if (pathname.startsWith('/warehouse/receipts')) return 'receiving'
  if (pathname.startsWith('/warehouse/history')) return 'ledger'
  if (pathname.startsWith('/warehouse')) return 'stock'
  if (pathname.startsWith('/sales')) return 'sales'
  if (pathname.startsWith('/admin/access')) return 'access'
  if (pathname.startsWith('/admin/history')) return 'history'
  return 'overview'
}

function isCatalogPage(page: Page): boolean {
  return page === 'catalogLocations' || page === 'catalogStores' || page === 'catalogSuppliers' || page === 'catalogProducts' || page === 'catalogUnits'
}

function areaForPage(page: Page): Area {
  return page === 'stock' || page === 'ledger' || page === 'purchase' || page === 'receiving' || page === 'qc' || page === 'expiry' || page === 'transfers' || page === 'stocktakes' || page === 'deliveryReturns' || page === 'forecasts' || page === 'replenishment' || isCatalogPage(page) ? 'warehouse' : page === 'sales' ? 'sales' : 'admin'
}

function canOpenLocationCatalog(session: Session): boolean {
  return Boolean(session.stock_access || (session.location_catalog_actions?.length ?? 0) > 0)
}

function canOpenSupplierCatalog(session: Session): boolean {
  return Boolean(session.purchase_actions?.length)
}

function canOpenPage(session: Session, page: Page): boolean {
  if (page === 'deliveryReturns' && !session.delivery_return_access) return false
  if (page === 'stocktakes' && !session.stocktake_access) return false
  if (page === 'transfers' && !session.transfer_access) return false
  if (page === 'history') return false // Read-audit API is not available yet.
  if (page === 'expiry' && !session.stock_access && !session.qc_actions?.includes('inventory.qc.configure')) return false
  if (page === 'purchase' && !session.purchase_actions?.length) return false
  if (page === 'receiving' && !session.receipt_access) return false
  if (page === 'qc' && !session.qc_actions?.length) return false
  if ((page === 'catalogLocations' || page === 'catalogStores') && !canOpenLocationCatalog(session)) return false
  if (page === 'catalogSuppliers' && !canOpenSupplierCatalog(session)) return false
  if ((page === 'catalogProducts' || page === 'catalogUnits') && !session.stock_access) return false
  if ((page === 'stock' || page === 'ledger' || page === 'forecasts' || page === 'replenishment') && !session.stock_access) return false
  if (page === 'access' && !session.profiles.includes('ADMINISTRATION')) return false
  return session.areas.includes(areaForPage(page))
}

function firstAvailablePath(session: Session): string | null {
  if (session.areas.includes('admin')) return '/admin'
  if (session.stock_access) return '/warehouse'
  if (canOpenLocationCatalog(session)) return '/warehouse/catalog/locations'
  if (canOpenSupplierCatalog(session)) return '/warehouse/catalog/suppliers'
  if (session.receipt_access) return '/warehouse/receipts'
  if (session.qc_actions?.length) return '/warehouse/qc'
  if (session.delivery_return_access) return '/warehouse/delivery-returns'
  if (session.purchase_actions?.length) return '/warehouse/purchase-orders'
  if (session.areas.includes('sales')) return '/sales'
  return null
}

function formatExpiry(value: string | null): string {
  if (!value) return 'Chưa ghi nhận'
  const [year, month, day] = value.split('-')
  return `${day}/${month}/${year}`
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string }
    return payload.detail || `Yêu cầu thất bại (${response.status}).`
  } catch {
    return `Yêu cầu thất bại (${response.status}).`
  }
}

function NavLink({ href, icon, children, active }: { href: string; icon: IconName; children: ReactNode; active: boolean }) {
  return <a className={`side-link${active ? ' is-active' : ''}`} href={href} aria-current={active ? 'page' : undefined}><Icon name={icon} />{children}</a>
}

function Brand() {
  return <div className="brand"><span className="brand-mark" aria-hidden="true"><span /><span /><span /><span /></span><span><strong>Hệ thống bán lẻ</strong><small>Không gian nội bộ</small></span></div>
}

function Sidebar({ page, session }: { page: Page; session: Session }) {
  const area = areaForPage(page)
  const inCatalog = isCatalogPage(page)
  const inWarehouseOps = area === 'warehouse' && !inCatalog
  const canManageAccess = session.profiles.includes('ADMINISTRATION')
  const showLocationCatalog = canOpenLocationCatalog(session)
  const showSupplierCatalog = canOpenSupplierCatalog(session)
  const hasAnyCatalog = showLocationCatalog || showSupplierCatalog
  const hasWarehouseOps = Boolean(
    session.stock_access || session.purchase_actions?.length || session.receipt_access ||
    session.qc_actions?.length || session.transfer_access || session.stocktake_access || session.delivery_return_access
  )

  const [adminOpen, setAdminOpen] = useState(() => area === 'admin')
  const [catalogOpen, setCatalogOpen] = useState(() => inCatalog)
  const [warehouseOpen, setWarehouseOpen] = useState(() => inWarehouseOps)

  useEffect(() => {
    if (area === 'admin') setAdminOpen(true)
    if (inCatalog) setCatalogOpen(true)
    if (inWarehouseOps) setWarehouseOpen(true)
  }, [area, inCatalog, inWarehouseOps])

  return <aside className="sidebar">
    <Brand />
    <nav className="side-section side-tree" aria-label="Điều hướng chính">
      <p className="side-caption">KHU VỰC LÀM VIỆC</p>

      {session.areas.includes('admin') && (
        <div className="side-accordion side-accordion--first">
          <button
            type="button"
            className={`side-group-toggle${area === 'admin' ? ' is-selected' : ''}`}
            aria-expanded={adminOpen}
            onClick={() => setAdminOpen(open => !open)}
          >
            <span className="side-group-label">
              <Icon name="grid" size={18} />
              <span>Admin Panel</span>
            </span>
            <span className={`side-chevron${adminOpen ? ' is-open' : ''}`} aria-hidden="true">
              <Icon name="chevron" size={15} />
            </span>
          </button>

          {adminOpen && (
            <div className="side-submenu">
              <NavLink href="/admin" icon="grid" active={page === 'overview'}>Tổng quan</NavLink>
              {canManageAccess && <NavLink href="/admin/access" icon="users" active={page === 'access'}>Tài khoản &amp; quyền</NavLink>}
            </div>
          )}
        </div>
      )}

      {session.areas.includes('warehouse') && hasAnyCatalog && (
        <div className="side-accordion">
          <button
            type="button"
            className={`side-group-toggle${inCatalog ? ' is-selected' : ''}`}
            aria-expanded={catalogOpen}
            onClick={() => setCatalogOpen(open => !open)}
          >
            <span className="side-group-label">
              <Icon name="grid" size={18} />
              <span>Danh mục Kho</span>
            </span>
            <span className={`side-chevron${catalogOpen ? ' is-open' : ''}`} aria-hidden="true">
              <Icon name="chevron" size={15} />
            </span>
          </button>

          {catalogOpen && (
            <div className="side-submenu">
              {showLocationCatalog && (
                <>
                  <NavLink href="/warehouse/catalog/locations" icon="warehouse" active={page === 'catalogLocations'}>Kho &amp; điểm tồn</NavLink>
                  <NavLink href="/warehouse/catalog/stores" icon="sales" active={page === 'catalogStores'}>Cửa hàng</NavLink>
                </>
              )}
              {showSupplierCatalog && (
                <NavLink href="/warehouse/catalog/suppliers" icon="users" active={page === 'catalogSuppliers'}>Nhà cung cấp</NavLink>
              )}
              {session.stock_access && (
                <>
                  <NavLink href="/warehouse/catalog/products" icon="box" active={page === 'catalogProducts'}>Sản phẩm (SKU)</NavLink>
                  <NavLink href="/warehouse/catalog/units" icon="grid" active={page === 'catalogUnits'}>Đơn vị tính</NavLink>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {session.areas.includes('warehouse') && hasWarehouseOps && (
        <div className="side-accordion">
          <button
            type="button"
            className={`side-group-toggle${inWarehouseOps ? ' is-selected' : ''}`}
            aria-expanded={warehouseOpen}
            onClick={() => setWarehouseOpen(open => !open)}
          >
            <span className="side-group-label">
              <Icon name="warehouse" size={18} />
              <span>Kho — Vận hành</span>
            </span>
            <span className={`side-chevron${warehouseOpen ? ' is-open' : ''}`} aria-hidden="true">
              <Icon name="chevron" size={15} />
            </span>
          </button>

          {warehouseOpen && (
            <div className="side-submenu">
              {session.stock_access && (
                <>
                  <NavLink href="/warehouse" icon="box" active={page === 'stock'}>Xem tồn kho</NavLink>
                  <NavLink href="/warehouse/history" icon="history" active={page === 'ledger'}>Lịch sử giao dịch</NavLink>
                </>
              )}
              {(session.stock_access || session.qc_actions?.includes('inventory.qc.configure')) && (
                <NavLink href="/warehouse/expiry-alerts" icon="clock" active={page === 'expiry'}>Cảnh báo hạn dùng</NavLink>
              )}
              {session.purchase_actions?.length > 0 && (
                <NavLink href="/warehouse/purchase-orders" icon="receipt" active={page === 'purchase'}>Đơn mua hàng &amp; Bảng giá</NavLink>
              )}
              {session.receipt_access && (
                <NavLink href="/warehouse/receipts" icon="warehouse" active={page === 'receiving'}>Nhận hàng</NavLink>
              )}
              {session.qc_actions?.length > 0 && (
                <NavLink href="/warehouse/qc" icon="shield" active={page === 'qc'}>Kiểm tra chất lượng (QC)</NavLink>
              )}
              {session.transfer_access && (
                <NavLink href="/warehouse/transfers" icon="transfer" active={page === 'transfers'}>Điều chuyển</NavLink>
              )}
              {session.stocktake_access && (
                <NavLink href="/warehouse/stocktakes" icon="clipboard" active={page === 'stocktakes'}>Kiểm kê</NavLink>
              )}
              {session.delivery_return_access && (
                <NavLink href="/warehouse/delivery-returns" icon="returnBox" active={page === 'deliveryReturns'}>Hàng trả tại quầy</NavLink>
              )}
              {session.stock_access && (
                <>
                  <NavLink href="/warehouse/demand-forecasts" icon="trend" active={page === 'forecasts'}>Dự báo nhu cầu</NavLink>
                  <NavLink href="/warehouse/replenishment" icon="cart" active={page === 'replenishment'}>Gợi ý nhập &amp; Bổ sung</NavLink>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {session.areas.includes('sales') && (
        <div className="side-group-items" style={{ marginTop: 8 }}>
          <NavLink href="/sales" icon="sales" active={page === 'sales'}>Bán hàng</NavLink>
        </div>
      )}
    </nav>
    <div className="side-footer"><span className="side-footer-dot" />RetailPro Kho · v0.74</div>
  </aside>
}

const pageLabels: Record<Page, { area: string; name: string }> = {
  overview: { area: 'Admin Panel', name: 'Tổng quan' },
  access: { area: 'Admin Panel', name: 'Tài khoản & quyền' },
  history: { area: 'Admin Panel', name: 'Lịch sử sự kiện' },
  stock: { area: 'Kho — Vận hành', name: 'Xem tồn kho' },
  ledger: { area: 'Kho — Vận hành', name: 'Lịch sử giao dịch' },
  purchase: { area: 'Kho — Vận hành', name: 'Đơn mua hàng & Bảng giá' },
  receiving: { area: 'Kho — Vận hành', name: 'Nhận hàng' },
  qc: { area: 'Kho — Vận hành', name: 'Kiểm tra chất lượng (QC)' },
  expiry: { area: 'Kho — Vận hành', name: 'Cảnh báo hạn dùng' },
  transfers: { area: 'Kho — Vận hành', name: 'Điều chuyển' },
  replenishment: { area: 'Kho — Vận hành', name: 'Gợi ý nhập & Bổ sung' },
  forecasts: { area: 'Kho — Vận hành', name: 'Dự báo nhu cầu' },
  deliveryReturns: { area: 'Kho — Vận hành', name: 'Hàng trả tại quầy' },
  stocktakes: { area: 'Kho — Vận hành', name: 'Kiểm kê' },
  catalogLocations: { area: 'Danh mục Kho', name: 'Kho & điểm tồn' },
  catalogStores: { area: 'Danh mục Kho', name: 'Cửa hàng' },
  catalogSuppliers: { area: 'Danh mục Kho', name: 'Nhà cung cấp' },
  catalogProducts: { area: 'Danh mục Kho', name: 'Sản phẩm (SKU)' },
  catalogUnits: { area: 'Danh mục Kho', name: 'Đơn vị tính' },
  sales: { area: 'Bán hàng', name: 'Không gian Bán hàng' },
}

function WorkspaceLayout({ page, session, onSignOut, signingOut }: { page: Page; session: Session; onSignOut: () => void; signingOut: boolean }) {
  const label = pageLabels[page]
  const canManageAccess = session.profiles.includes('ADMINISTRATION')
  return <div className="app-layout">
    <Sidebar page={page} session={session} />
    <div className="app-main">
      <header className="topbar">
        <div className="breadcrumb"><span>{label.area}</span><span className="breadcrumb-divider">/</span><strong>{label.name}</strong></div>
        <div className="user-tools"><span className="user-avatar" aria-hidden="true">{session.username?.slice(0, 1).toUpperCase() || 'N'}</span><span className="user-name">{session.username}</span><button className="icon-button" type="button" title="Đăng xuất" aria-label="Đăng xuất" onClick={onSignOut} disabled={signingOut}><Icon name="logout" /></button></div>
      </header>
      <main className="page-content">
        {page === 'overview' && <OverviewPage session={session} />}
        {page === 'access' && (canManageAccess ? <AccessPage csrfToken={session.csrf_token} /> : <p className="alert-message" role="alert">Chỉ Quản trị viên được quản lý truy cập.</p>)}
        {page === 'history' && <ComingPage area="Admin Panel" title="Lịch sử sự kiện" description="Nhật ký kiểm toán quan trọng sẽ được hiển thị theo quyền và phạm vi được giao khi API đọc lịch sử sẵn sàng." icon="history" />}
        {page === 'stock' && <StockPage />}
        {page === 'ledger' && <WarehouseHistoryPage />}
        {page === 'purchase' && <PurchaseOrdersPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'receiving' && <PurchaseReceiptsPage csrfToken={session.csrf_token} />}
        {page === 'qc' && <QCPage csrfToken={session.csrf_token} />}
        {page === 'replenishment' && <ReplenishmentPreviewPage csrfToken={session.csrf_token} />}
        {page === 'forecasts' && <DemandForecastsPage csrfToken={session.csrf_token} />}
        {page === 'deliveryReturns' && <DeliveryReturnsPage csrfToken={session.csrf_token} />}
        {page === 'stocktakes' && <StocktakesPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'transfers' && <TransfersPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'expiry' && <ExpiryAlertsPage csrfToken={session.csrf_token} />}
        {page === 'catalogLocations' && <>
          <PageHeading eyebrow="DANH MỤC KHO" title="Kho & điểm tồn" description="Quản lý danh mục kho trung tâm và các điểm tồn nội bộ của chuỗi." />
          <LocationCatalog csrfToken={session.csrf_token} initialKind="locations" />
        </>}
        {page === 'catalogStores' && <>
          <PageHeading eyebrow="DANH MỤC KHO" title="Danh mục Cửa hàng" description="Quản lý danh mục cửa hàng bán lẻ và ánh xạ một-một với điểm tồn hoạt động." />
          <LocationCatalog csrfToken={session.csrf_token} initialKind="stores" />
        </>}
        {page === 'catalogSuppliers' && <>
          <PageHeading eyebrow="DANH MỤC KHO" title="Danh mục Nhà cung cấp" description="Quản lý hồ sơ nhà cung cấp dùng chung cho bảng giá và đơn mua hàng cấp chuỗi (PO)." />
          <SupplierManagement csrfToken={session.csrf_token} />
        </>}
        {page === 'catalogProducts' && <ProductDirectoryPage kind="products" />}
        {page === 'catalogUnits' && <ProductDirectoryPage kind="units" />}
        {page === 'sales' && <ComingPage area="Bán hàng" title="Không gian Bán hàng" description="Các màn xử lý đơn, voucher và phê duyệt sẽ được bổ sung cùng từng nghiệp vụ BE/API của phân hệ Bán hàng." icon="sales" />}
      </main>
    </div>
  </div>
}

function PageHeading({ eyebrow, title, description, aside }: { eyebrow: string; title: string; description: string; aside?: ReactNode }) {
  return <div className="content-heading"><div><p className="page-eyebrow">{eyebrow}</p><h1>{title}</h1><p className="page-description">{description}</p></div>{aside}</div>
}

function OverviewPage({ session }: { session: Session }) {
  const { username, areas } = session
  const canManageAccess = session.profiles.includes('ADMINISTRATION')
  const showLocationCatalog = canOpenLocationCatalog(session)
  const showSupplierCatalog = canOpenSupplierCatalog(session)
  return <>
    <PageHeading eyebrow="ADMIN PANEL" title="Tổng quan hệ thống" description="Theo dõi hoạt động Kho, Danh mục và Phân quyền trong phạm vi được giao." aside={<span className="soft-badge"><Icon name="shield" size={16} />Chỉ đọc số liệu</span>} />
    <section className="welcome-panel" aria-label="Giới thiệu trang tổng quan">
      <div className="welcome-copy"><span className="welcome-tag">KHÔNG GIAN THEO DÕI</span><h2>Chào {username || 'bạn'},<br />mọi khu vực ở một nơi.</h2><p>Điều hướng nhanh tới Danh mục Kho, vận hành Kho hoặc Quản lý truy cập theo đúng quyền và điểm tồn được phân công.</p></div>
      <div className="welcome-art" aria-hidden="true"><span className="art-ring" /><span className="art-card art-card-one" /><span className="art-card art-card-two" /><span className="art-dot" /></div>
    </section>
    <div className="overview-bottom">
      <section className="surface-panel"><div className="panel-title"><div><p className="section-kicker">THEO DÕI</p><h2>Sự kiện quan trọng</h2></div><Icon name="history" size={22} /></div><div className="empty-feed"><span className="empty-feed-icon"><Icon name="history" size={25} /></span><h3>Nhật ký thay đổi theo từng hồ sơ</h3><p>Mỗi thao tác tạo/sửa quyền, danh mục, PO, QC, điều chuyển và kiểm kê đều được ghi audit bất biến tại từng phân hệ.</p></div></section>
      <section className="surface-panel next-panel"><div className="panel-title"><div><p className="section-kicker">LUỒNG LÀM VIỆC</p><h2>Đi tới nghiệp vụ</h2></div></div><p className="panel-intro">Mở khu vực theo nhiệm vụ của bạn. Mọi quyền xem/ghi và phạm vi điểm tồn tiếp tục được backend kiểm tra độc lập.</p>
        {areas.includes('warehouse') && session.stock_access && <a className="quick-link" href="/warehouse"><span className="quick-icon"><Icon name="warehouse" /></span><span><strong>Kho — Vận hành</strong><small>Xem tồn kho, sổ tồn, PO, QC, điều chuyển &amp; dự báo AI</small></span><Icon name="arrow" size={18} /></a>}
        {areas.includes('warehouse') && (showLocationCatalog || showSupplierCatalog) && <a className="quick-link" href={showLocationCatalog ? '/warehouse/catalog/locations' : '/warehouse/catalog/suppliers'}><span className="quick-icon"><Icon name="grid" /></span><span><strong>Danh mục Kho</strong><small>Kho &amp; điểm tồn, Cửa hàng, Nhà cung cấp, Sản phẩm &amp; Đơn vị</small></span><Icon name="arrow" size={18} /></a>}
        {canManageAccess && <a className="quick-link" href="/admin/access"><span className="quick-icon quick-icon-blue"><Icon name="users" /></span><span><strong>Tài khoản &amp; quyền</strong><small>Gán hồ sơ quyền, hành động &amp; phạm vi điểm tồn</small></span><Icon name="arrow" size={18} /></a>}
        {!areas.includes('warehouse') && !canManageAccess && <p className="panel-intro">Chưa có khu nghiệp vụ khác được cấp quyền cho tài khoản này.</p>}
      </section>
    </div>
  </>
}

function ComingPage({ area, title, description, icon }: { area: string; title: string; description: string; icon: IconName }) {
  return <><PageHeading eyebrow={area.toUpperCase()} title={title} description={description} /><section className="coming-panel"><span className="coming-icon"><Icon name={icon} size={36} /></span><span className="welcome-tag coming-tag">KHUNG GIAO DIỆN</span><h2>Khu vực đã có vị trí riêng</h2><p>Chức năng sẽ được nối với BE/API theo từng đầu việc nhỏ để nhóm kiểm tra và review ngay khi hoàn thành.</p></section></>
}

function ProductDirectoryPage({ kind }: { kind: 'products' | 'units' }) {
  const initialUnit: Unit | null = (() => {
    if (kind !== 'products') return null
    const params = new URLSearchParams(window.location.search)
    const code = params.get('unit')
    if (!code) return null
    return {
      id: Number(params.get('unit_id') || 0),
      code,
      name: params.get('unit_name') || code,
    }
  })()

  return <>
    <PageHeading
      eyebrow="DANH MỤC KHO"
      title={kind === 'products' ? 'Danh mục Sản phẩm (SKU)' : 'Danh mục Đơn vị tính'}
      description="Nguồn dữ liệu chuẩn từ Bán hàng (chỉ đọc tại Web Kho). Hỗ trợ tra cứu nhanh theo mã, tên và phím F4."
    />
    <ProductCatalog
      key={`${kind}:${initialUnit?.code || ''}`}
      kind={kind}
      initialUnit={initialUnit}
      onProducts={unit => {
        const params = new URLSearchParams({ unit: unit.code, unit_id: String(unit.id), unit_name: unit.name })
        window.location.assign(`/warehouse/catalog/products?${params}`)
      }}
    />
  </>
}

function StockPage() {
  const [locations, setLocations] = useState<{ code: string; name: string; is_central?: boolean }[]>([])
  const [location, setLocation] = useState('')
  const [availableSkus, setAvailableSkus] = useState<Product[]>([])
  const [product, setProduct] = useState<Product | null>(null)
  const [unresolvedSku, setUnresolvedSku] = useState(false)
  const [activeQuery, setActiveQuery] = useState<{ location: string; sku: string } | null>(null)
  const [stock, setStock] = useState<StockSnapshot | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/inventory/location-catalog/locations/?status=active&page=1', { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        if (!response.ok) return
        const payload = await response.json() as { results?: { code: string; name: string; is_central?: boolean }[] }
        const list = payload.results || []
        if (!controller.signal.aborted && list.length > 0) {
          const ordered = [...list].sort((a, b) => Number(Boolean(b.is_central)) - Number(Boolean(a.is_central)) || a.code.localeCompare(b.code))
          setLocations(ordered)
          setLocation(current => current || ordered[0].code)
        }
      })
      .catch(() => {})
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const loc = location.trim()
    if (!loc) {
      setAvailableSkus([])
      return
    }
    const controller = new AbortController()
    fetch(`/api/inventory/product-catalog/products/?context=stock&location=${encodeURIComponent(loc)}&q=&page=1`, { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        if (!response.ok) return
        const payload = await response.json() as { results?: Product[] }
        const items = payload.results || []
        if (!controller.signal.aborted) {
          setAvailableSkus(items)
          if (items.length > 0) {
            setProduct(items[0])
            setActiveQuery({ location: loc, sku: items[0].sku })
            void fetchSnapshot(loc, items[0].sku, false)
          } else {
            setProduct(null)
            setActiveQuery(null)
            setStock(null)
          }
        }
      })
      .catch(() => {})
    return () => controller.abort()
  }, [location])

  async function fetchSnapshot(loc: string, skuCode: string, silent = false) {
    if (!silent) {
      setBusy(true)
      setMessage('')
      setStock(null)
    }
    try {
      const query = new URLSearchParams({ location: loc, sku: skuCode })
      const response = await fetch(`/api/inventory/stock/?${query}`, { credentials: 'same-origin' })
      if (!response.ok) throw new Error(await readError(response))
      setStock(await response.json() as StockSnapshot)
    } catch (error) {
      if (!silent) {
        setMessage(error instanceof Error ? error.message : 'Không đọc được tồn kho.')
      }
    } finally {
      if (!silent) setBusy(false)
    }
  }

  async function loadStock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const loc = location.trim()
    const skuCode = product?.sku?.trim() || ''
    if (!loc || !skuCode || unresolvedSku) return
    setActiveQuery({ location: loc, sku: skuCode })
    await fetchSnapshot(loc, skuCode, false)
  }

  function quickSelectSku(item: Product) {
    const loc = location.trim()
    if (!loc) return
    setProduct(item)
    setUnresolvedSku(false)
    setActiveQuery({ location: loc, sku: item.sku })
    void fetchSnapshot(loc, item.sku, false)
  }

  useEffect(() => {
    if (!activeQuery) return
    const refresh = () => {
      if (document.visibilityState === 'visible') {
        void fetchSnapshot(activeQuery.location, activeQuery.sku, true)
      }
    }
    const timer = window.setInterval(refresh, 6000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('focus', refresh)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [activeQuery])

  return <>
    <PageHeading eyebrow="VẬN HÀNH KHO" title="Xem tồn kho" description="Tra cứu số dư và lượng đang về theo SKU, điểm tồn được phân công. Số lượng hiển thị theo đơn vị cơ sở của SKU." aside={<span className="soft-badge"><Icon name="warehouse" size={16} />Theo điểm tồn</span>} />
    <section className="surface-panel filter-panel" aria-label="Tra cứu tồn kho">
      <div className="panel-title"><div><h2>Tra cứu tồn theo điểm</h2></div></div>
      <form className="stock-form" onSubmit={loadStock}>
        <label>
          Mã điểm tồn
          {locations.length > 0 ? (
            <select value={location} onChange={event => { setLocation(event.target.value); setProduct(null); setUnresolvedSku(false); setMessage('') }} required>
              {locations.map(item => <option key={item.code} value={item.code}>{item.code} — {item.name}</option>)}
            </select>
          ) : (
            <input value={location} onChange={event => { setLocation(event.target.value); setProduct(null); setUnresolvedSku(false) }} placeholder="Ví dụ: KHO-TT, CH01-LOC" required />
          )}
        </label>
        <CatalogLookup key={location} label="SKU" load={lookupStockProducts(location.trim())} value={product} onChange={item => { setProduct(item); if (item && location.trim()) { setActiveQuery({ location: location.trim(), sku: item.sku }); void fetchSnapshot(location.trim(), item.sku, false) } }} onPendingChange={setUnresolvedSku} disabled={!location.trim()} details={productUnitLabel} />
        <button className="primary-button" type="submit" disabled={busy || !location.trim() || !product || unresolvedSku}><Icon name="search" size={17} />{busy ? 'Đang tra cứu…' : 'Xem tồn kho'}</button>
      </form>
      {availableSkus.length > 0 ? (
        <div className="stock-sku-bar" aria-label="Chọn nhanh SKU có tồn">
          <span className="stock-sku-label">SKU có tồn ({availableSkus.length}):</span>
          <div className="stock-sku-strip">
            {availableSkus.map(item => (
              <button
                key={item.id}
                type="button"
                title={`${item.sku} · ${item.name}`}
                onClick={() => quickSelectSku(item)}
                className={`stock-sku-pill${product?.sku === item.sku ? ' is-active' : ''}`}
              >
                {item.sku}
              </button>
            ))}
          </div>
        </div>
      ) : location.trim() ? (
        <p className="ledger-note">Điểm tồn <strong>{location}</strong> hiện chưa có lô hàng tồn kho. Hãy chọn <strong>KHO-TT</strong> hoặc tạo phiếu điều chuyển từ kho trung tâm.</p>
      ) : null}
    </section>
    {message && <p className="alert-message" role="alert">{message}</p>}
    {stock ? <section className="stock-result" aria-label="Kết quả tồn kho"><div className="result-heading"><div><h2>{stock.sku} <span>tại {stock.location_code}</span></h2></div><span className="result-tag">Dữ liệu hiện tại</span></div><div className="stock-summary"><div><span>Thực tế</span><strong>{quantity(stock.physical)}</strong></div><div><span>Đã giữ</span><strong>{quantity(stock.reserved)}</strong></div><div><span>Cách ly</span><strong>{quantity(stock.quarantined)}</strong></div><div className="available"><span>Khả dụng</span><strong>{quantity(stock.available)}</strong></div><div className="incoming"><span>PO đang về</span><strong>{quantity(stock.incoming)}</strong></div><div className="incoming"><span>Điều chuyển đến</span><strong>{quantity(stock.transfer_incoming || '0')}</strong></div></div><p className="stock-incoming-note">Lượng đang về gồm PO đã duyệt chưa nhận tại kho trung tâm và điều chuyển đang vận chuyển đến; chưa tính vào tồn thực tế hoặc khả dụng.</p><div className="surface-panel lot-panel"><div className="panel-title"><div><h2>Tồn theo lô</h2></div><span className="lot-count">{stock.lots.length} lô</span></div>{stock.lots.length === 0 ? <p className="lot-empty">Chưa có số dư tại điểm này.</p> : <div className="table-wrap"><table><thead><tr><th>Lô nội bộ</th><th>Mã lô nhà cung cấp</th><th>Hạn sử dụng</th><th>Thực tế</th><th>Đã giữ</th><th>Cách ly</th><th>Khả dụng</th></tr></thead><tbody>{stock.lots.map(row => <tr key={row.lot_id}><td><strong>#{row.lot_id}</strong></td><td>{row.supplier_lot_code || 'Chưa ghi nhận'}</td><td>{formatExpiry(row.expires_on)}</td><td>{quantity(row.physical)}</td><td>{quantity(row.reserved)}</td><td>{quantity(row.quarantined)}</td><td className="available-cell">{quantity(row.available)}</td></tr>)}</tbody></table></div>}</div></section> : <section className="stock-empty"><span className="stock-empty-icon"><Icon name="box" size={32} /></span><h2>Tra cứu tồn kho</h2><p>Chọn điểm tồn và SKU ở phía trên để xem số dư và chi tiết các lô hàng.</p></section>}
  </>
}

function NoAreaPage({ username, onSignOut, signingOut }: { username: string | null; onSignOut: () => void; signingOut: boolean }) {
  return <main className="no-area-page"><div className="no-area-card"><span className="no-area-icon"><Icon name="shield" size={26} /></span><p className="page-eyebrow">ỨNG DỤNG NỘI BỘ</p><h1>Chưa có khu vực làm việc khả dụng</h1><p>Tài khoản {username && <strong>{username}</strong>} đã đăng nhập nhưng chưa có quyền thao tác và phạm vi điểm phù hợp với các màn hình hiện có. Hãy liên hệ Quản trị viên để được phân công.</p><button className="primary-button" type="button" onClick={onSignOut} disabled={signingOut}>{signingOut ? 'Đang đăng xuất…' : 'Đăng xuất'}</button></div></main>
}

export default function InternalApp() {
  const [session, setSession] = useState<Session | null>(null)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/admin/session/', { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error(await readError(response))
        setSession(await response.json() as Session)
      })
      .catch(error => {
        if (error.name !== 'AbortError') setMessage('Không kết nối được máy chủ. Hãy thử tải lại trang.')
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!session?.authenticated) return
    const page = currentPage(window.location.pathname)
    if (canOpenPage(session, page)) return
    const path = firstAvailablePath(session)
    if (path) window.location.replace(path)
  }, [session])

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!session) return
    const cleanEmail = username.trim()
    if (!cleanEmail.toLowerCase().endsWith('@gmail.com') || cleanEmail.toLowerCase() === '@gmail.com') {
      setMessage('Vui lòng đăng nhập bằng tài khoản Gmail (@gmail.com).')
      return
    }
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch('/api/admin/login/', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': session.csrf_token }, body: JSON.stringify({ username: cleanEmail, password }) })
      if (!response.ok) throw new Error(await readError(response))
      setSession(await response.json() as Session)
      setPassword('')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không đăng nhập được.')
    } finally {
      setBusy(false)
    }
  }

  async function signOut() {
    if (!session) return
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch('/api/admin/logout/', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': session.csrf_token } })
      if (!response.ok) throw new Error(await readError(response))
      setSession(await response.json() as Session)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không đăng xuất được.')
    } finally {
      setBusy(false)
    }
  }

  if (!session) return <div className="session-loading" role="status"><span className="loading-mark" /><p>{message || 'Đang kiểm tra phiên đăng nhập…'}</p></div>
  if (!session.authenticated) return <LoginPage username={username} password={password} onUsername={setUsername} onPassword={setPassword} onSubmit={signIn} busy={busy} message={message} />
  if (session.areas.length === 0) return <NoAreaPage username={session.username} onSignOut={signOut} signingOut={busy} />
  if (!canOpenPage(session, currentPage(window.location.pathname))) return <div className="session-loading" role="status"><span className="loading-mark" /><p>Đang mở khu vực được phân quyền…</p></div>
  return <><WorkspaceLayout page={currentPage(window.location.pathname)} session={session} onSignOut={signOut} signingOut={busy} />{message && <div className="global-alert" role="alert">{message}</div>}</>
}
