import test from 'node:test'
import assert from 'node:assert/strict'
import { expiryLabel, levels } from '../src/expiryLevels.ts'

test('Expiry filter retains API keys and display labels', () => {
  assert.deepEqual(Object.keys(levels), ['NORMAL', 'WARNING', 'URGENT', 'TODAY', 'EXPIRED'])
  assert.deepEqual(Object.keys(levels).map(expiryLabel), [
    'Bình thường', 'Sắp hết hạn', 'Khẩn', 'Hết hạn hôm nay', 'Đã hết hạn',
  ])
})
test('Unknown levels have a neutral label and do not become filter choices', () => {
  for (const code of ['UNKNOWN', '', null, 'constructor']) {
    assert.equal(expiryLabel(code), 'Chưa xác định')
  }
})
