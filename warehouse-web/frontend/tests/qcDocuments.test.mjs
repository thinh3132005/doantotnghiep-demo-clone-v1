import test from 'node:test'
import assert from 'node:assert/strict'
import { documentChoices, documentLabel, documentList, requiredDocuments, validDocument } from '../src/qc/documents.ts'
import { evidenceLabel } from '../src/qc/workflow.ts'

test('receipt always required, additional documents opt-in and unique', () => {
  assert.deepEqual(requiredDocuments([]), ['DELIVERY_NOTE'])
  assert.deepEqual(requiredDocuments(['INVOICE','DELIVERY_NOTE','CO','INVOICE']), ['DELIVERY_NOTE','INVOICE','CO'])
})
test('custom document remains selectable across refresh and has consistent labels', () => {
  const choices = documentChoices(['LEGACY_1','CO','LEGACY_1'], ['DELIVERY_NOTE','CUSTOM_2'])
  assert.deepEqual(choices, ['DELIVERY_NOTE','INVOICE','CO','CQ','LEGACY_1','CUSTOM_2'])
  for (const code of choices) assert.equal(evidenceLabel('DOCUMENT:' + code),documentLabel(code))
  assert.equal(documentList(['LEGACY_1','INVOICE']), 'Phiếu giao hàng, Chứng từ LEGACY_1, Hóa đơn')
  assert.equal(evidenceLabel('DEFECT'), 'Lỗi chất lượng')
})
test('custom codes match QC contract', () => {
  for (const code of ['A','MY_CODE_03','A'.repeat(23)]) assert.ok(validDocument(code))
  for (const code of ['', 'abc', 'CO,CQ','CO-1','A'.repeat(24),'DOCUMENT:CO']) assert.ok(!validDocument(code))
})
