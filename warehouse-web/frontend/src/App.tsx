import InternalApp from './InternalApp'
import './styles.css'
import './warehouse.css'

function App() {
  if (/^\/(admin|warehouse|sales)(\/|$)/.test(window.location.pathname)) return <InternalApp />

  return <main className="public-page"><div className="public-card"><span className="public-kicker">ĐỒ ÁN TỐT NGHIỆP · WEBSITE KHÁCH</span><h1>Website bán hàng</h1><p>Khu vực khách hàng sẽ phục vụ đặt hàng online theo đặc tả đã chốt.</p><a href="/admin">Đến ứng dụng nội bộ <span aria-hidden="true">→</span></a></div></main>
}

export default App
