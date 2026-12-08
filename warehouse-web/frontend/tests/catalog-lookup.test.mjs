import { test } from 'node:test'
import assert from 'node:assert/strict'
import { acceptLookup, exactMatch, pricesForSupplier } from '../src/catalog/lookup.ts'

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

test('chỉ giữ giá của nhà cung cấp hiện tại và xoá lựa chọn giá khi mã mất hiệu lực', () => {
  const firstPrice = { supplier_code: first.code, id: 1 }
  const secondPrice = { supplier_code: second.code, id: 2 }
  const prices = [firstPrice, secondPrice]
  assert.deepEqual(pricesForSupplier(prices, first.code), [firstPrice])
  assert.deepEqual(pricesForSupplier(prices, second.code), [secondPrice])
  assert.deepEqual(pricesForSupplier(prices, undefined), [])
})
