import { study } from './m5Study'
import './forecast-review.css'

const percent = (v: number) => v.toLocaleString('vi-VN', {style:'percent', minimumFractionDigits:2, maximumFractionDigits:2})
const number = (v: number) => v.toLocaleString('vi-VN', {maximumFractionDigits:1})

export function ForecastStudy() {
  return <section className="qcw-panel forecast-explain" aria-label="Nguồn dự báo">
    <h2>Vận hành · Trung bình 28 ngày</h2>
    <p>Kho chỉ lập đề xuất từ dữ liệu bán tại quầy đã xác minh đủ 28 ngày. Poisson đang ở giai đoạn nghiên cứu, chưa được kiểm định trên lịch sử bán tại cửa hàng.</p>
    <details>
      <summary>Nghiên cứu M5 · So sánh sai số dự báo</summary>
      <p>Kết quả ngoại tuyến trên {number(study.poisson.n)} cửa sổ SKU–cửa hàng. Sai số WAPE đo trên tổng lượng trong từng kỳ, càng thấp càng tốt. Dữ liệu này không tham gia tính đơn mua hay điều chuyển.</p>
      <div className="qcw-table-wrap"><table className="qcw-table">
        <thead><tr><th>Kỳ</th><th>TB 28 ngày</th><th>Poisson</th></tr></thead>
        <tbody>{[7,14,30].map((days,i) => <tr key={days}><th scope="row">{days} ngày</th>
          <td>{percent(study.mean28.wape[i])}</td><td>{percent(study.poisson.wape[i])}</td></tr>)}</tbody>
      </table></div>
      <p>Kỳ bổ sung 29/04–12/05/2016 có WAPE 14 ngày lần lượt là {percent(study.mean28.extra)} và {percent(study.poisson.extra)}.</p>
      <p><strong>Cần kiểm tra SKU bán chậm.</strong> Với SKU không bán trong 28 ngày trước dự báo, WAPE 30 ngày của Poisson là {percent(study.poisson.silent)}, cao hơn mức {percent(study.mean28.silent)} của trung bình 28 ngày.</p>
      <p>Trong {study.poisson.zeros} cửa sổ thực tế không bán được hàng, Poisson dự báo tổng {number(study.poisson.over)} đơn vị, trung bình 28 ngày dự báo {number(study.mean28.over)} đơn vị.</p>
      <small>Nguồn M5 · Zenodo 12636070 · Ba mốc kiểm tra lịch sử từ tháng 1 đến tháng 3/2016.</small>
    </details>
  </section>
}
