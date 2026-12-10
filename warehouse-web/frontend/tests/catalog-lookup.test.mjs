import { test } from 'node:test'
import assert from 'node:assert/strict'
import { acceptLookup, exactMatch, lookupEnterAction, productUnitLabel, selectPurchaseProduct, updatePurchaseLine } from '../src/catalog/lookup.ts'

const first = { code: 'NCC-1', name: 'Nhà cung cấp An' }
const second = { code: 'NCC-10', name: 'Nhà cung cấp An Bình' }
const page = (results, exact = null) => ({ results, exact, page: 1, pages: 1 })

test('mã chính xác chọn bản ghi chuẩn dù kết quả còn có mã gần giống', () => {
  assert.equal(exactMatch('  ncc-1 ', page([first, second], first)), first)
})

test('mã một phần, tên và mã không tồn tại cần chọn rõ ràng hoặc giữ trống', () => {
  assert.equal(exactMatch('NCC-', page([first, second])), null)
  assert.equal(exactMatch('An Bình', page([second])), null)
  assert.equal(exactMatch('NCC-99', page([])), null)
  assert.equal(exactMatch('NCC-10', page([first], first)), null)
})

test('bỏ qua phản hồi bị huỷ hoặc phản hồi của yêu cầu cũ', () => {
  const previous = new AbortController()
  const current = new AbortController()
  assert.equal(acceptLookup(previous.signal, current.signal), false)
  assert.equal(acceptLookup(current.signal, current.signal), true)
  current.abort()
  assert.equal(acceptLookup(current.signal, current.signal), false)
})

test('SKU và đơn vị cơ sở lấy từ bản ghi chính xác, không đoán từ tên trùng', () => {
  const product = { id: 12, code: 'SKU-12', name: 'Sản phẩm', base_unit: { code: 'HOP', name: 'Hộp' } }
  const similar = { ...product, id: 123, code: 'SKU-123' }
  assert.equal(exactMatch('Sản phẩm', page([product, similar])), null)
  assert.equal(exactMatch('  sku-12 ', page([similar], product)), product)
  assert.equal(productUnitLabel(product), 'Đơn vị cơ sở HOP · Hộp')
})

test('SKU mất hiệu lực xóa giá cũ và đề xuất mua của dòng', () => {
  const product = { id: 12, prices: [{ id: 10 }] }
  const next = { id: 13, prices: [{ id: 20 }, { id: 21 }] }
  assert.deepEqual(selectPurchaseProduct(null, product, '4'), { product: null, priceId: '', proposalId: '' })
  assert.deepEqual(selectPurchaseProduct(product, product, '4'), { product, priceId: '10', proposalId: '4' })
  assert.deepEqual(selectPurchaseProduct(next, product, '4'), { product: next, priceId: '', proposalId: '' })
})

test('Enter chỉ chọn gợi ý hoặc chặn gửi form, kể cả khi mã đã được chọn', () => {
  assert.equal(lookupEnterAction('Enter', false, false), 'prevent-submit')
  assert.equal(lookupEnterAction('Enter', false, true), 'select')
  assert.equal(lookupEnterAction('Enter', true, true), null)
  assert.equal(lookupEnterAction('F4', false, true), null)
})

test('phản hồi PO cập nhật theo ID dòng dù dòng đứng trước đã bị xóa', () => {
  const first = { id: 2, sku: '', quantity: '3' }
  const second = { id: 3, sku: '', quantity: '4' }
  assert.deepEqual(updatePurchaseLine([first, second], 2, () => ({ sku: 'SKU-2' })),
    [{ ...first, sku: 'SKU-2' }, second])
  assert.deepEqual(updatePurchaseLine([second], 2, () => ({ sku: 'SKU-2' })), [second])
})
