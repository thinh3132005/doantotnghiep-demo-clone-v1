import test from 'node:test'
import assert from 'node:assert/strict'
import { checkChanges, decimal, lotState, postQC, QCRequestError, quantity, readQC, responseBody, saveChecksSequentially, unallocated, units } from '../src/qc/workflow.ts'

test('quantity display preserves exact six-decimal precision and does not lose large quantities', () => {
  assert.equal(quantity('3.000000'), '3')
  assert.equal(quantity('999999999999.123456'), '999.999.999.999,123456')
  assert.equal(quantity('0.000001'), '0,000001')
  assert.equal(quantity('-1234.500000'), '-1.234,5')
  assert.equal(decimal(units('0.1') + units('0.2')), '0.3')
  assert.equal(unallocated({ received_quantity: '4.000000', parts: [{ quantity: '1' }, { quantity: '3' }] }), '0')
  assert.throws(() => units('1e8'))
})

test('unchecked criteria never become PASS and PASS needs an explicit inspection note', () => {
  const part = { id: 7, checks: [] }
  assert.deepEqual(checkChanges(part, ['SKU', 'QUANTITY'], {}), [])
  const drafts = { 'check-7-SKU-result': 'PASS' }
  assert.throws(() => checkChanges(part, ['SKU', 'QUANTITY'], drafts), /ghi chú/)
  assert.deepEqual(drafts, { 'check-7-SKU-result': 'PASS' })
  assert.deepEqual(checkChanges(part, ['SKU', 'QUANTITY'], { ...drafts, 'common-7': '  Đã đối chiếu thực tế  ' }), [{ criterion: 'SKU', result: 'PASS', note: 'Đã đối chiếu thực tế' }])
})

test('FAIL and NA require their own explanation, not the common PASS note', () => {
  const part = { id: 2, checks: [] }
  for (const result of ['FAIL', 'NA']) {
    assert.throws(() => checkChanges(part, ['LABEL'], { 'check-2-LABEL-result': result, 'common-2': 'Ghi chú chung' }), /ghi chú/)
    assert.deepEqual(checkChanges(part, ['LABEL'], { 'check-2-LABEL-result': result, 'check-2-LABEL-note': 'Lý do riêng' }), [{ criterion: 'LABEL', result, note: 'Lý do riêng' }])
  }
})

test('saving unchanged server rows sends no redundant changes; edits remain independent per part', () => {
  const part = { id: 1, checks: [{ criterion: 'SKU', result: 'PASS', note: 'Đã kiểm tra' }] }
  assert.deepEqual(checkChanges(part, ['SKU'], { 'check-2-SKU-result': 'FAIL', 'check-2-SKU-note': 'Lỗi phần khác' }), [])
  assert.deepEqual(checkChanges(part, ['SKU'], { 'check-1-SKU-result': 'PASS', 'check-1-SKU-note': 'Đã kiểm tra' }), [])
})

test('sequential checklist save stops at failure and confirms only successful responses', async () => {
  const changes = ['SKU', 'QUANTITY', 'LABEL'].map(criterion => ({ criterion, result: 'PASS', note: 'Đã kiểm tra' }))
  const sent = [], acknowledged = []
  const result = await saveChecksSequentially(changes, async change => {
    sent.push(change.criterion)
    if (change.criterion === 'QUANTITY') throw new Error('Mất kết nối')
  }, (change, count) => acknowledged.push([change.criterion, count]))
  assert.deepEqual(sent, ['SKU', 'QUANTITY'])
  assert.deepEqual(acknowledged, [['SKU', 1]])
  assert.deepEqual(result, { confirmed: ['SKU'], failed: 'QUANTITY', error: 'Mất kết nối' })
  assert.equal(changes.length, 3)
})

test('a first-request failure never reports any row as saved', async () => {
  const result = await saveChecksSequentially([{ criterion: 'SKU', result: 'PASS', note: 'Đã kiểm tra' }], async () => { throw new QCRequestError('Không có quyền', 403) }, () => assert.fail('Should not acknowledge failed rows'))
  assert.deepEqual(result.confirmed, [])
  assert.equal(result.failed, 'SKU')
})

test('permission and malformed error responses remain explicit errors', async () => {
  await assert.rejects(responseBody(new Response(JSON.stringify({ detail: 'Không có quyền tại kho' }), { status: 403 })), error => error instanceof QCRequestError && error.status === 403)
  await assert.rejects(responseBody(new Response('<html>error</html>', { status: 503 })), /503/)
  await assert.rejects(responseBody(new Response('null', { status: 403 })), error => error.status === 403)
})

test('read and write transport use the existing QC endpoint and preserve server errors', async t => {
  const original = globalThis.fetch
  t.after(() => { globalThis.fetch = original })
  const body = { location_code: 'CENTRAL', actions: [], criteria: [], policies: [], orders: [], lots: [], discrepancies: [], evidence: [], verifications: [], exceptions: [] }
  globalThis.fetch = async (url, options) => { assert.equal(url, '/api/inventory/qc/'); assert.equal(options.credentials, 'same-origin'); return new Response(JSON.stringify(body)) }
  assert.equal((await readQC()).lots.length, 0)
  globalThis.fetch = async url => {
    assert.equal(url, '/api/inventory/qc/?q=Kho+B%26B')
    return new Response(JSON.stringify(body))
  }
  assert.equal((await readQC(undefined, 'Kho B&B')).lots.length, 0)
  globalThis.fetch = async () => new Response('{}')
  await assert.rejects(readQC(), /chưa hợp lệ/)
  globalThis.fetch = async (url, options) => {
    assert.equal(url, '/api/inventory/qc/')
    assert.equal(options.headers['X-CSRFToken'], 'test-csrf')
    assert.equal(JSON.parse(options.body).action, 'save_check')
    return new Response(JSON.stringify({ detail: 'Thiếu bằng chứng' }), { status: 400 })
  }
  await assert.rejects(postQC('save_check', {}, 'test-csrf'), /Thiếu bằng chứng/)
})

test('overview distinguishes partial release, unresolved discrepancy and full release', () => {
  const data = { discrepancies: [], criteria: ['SKU'] }
  const lot = { lot_id: 6, received_quantity: '4', parts: [{ id: 1, quantity: '1', status: 'RELEASED', checks: [] }, { id: 2, quantity: '3', status: 'PENDING', checks: [] }] }
  assert.equal(lotState(lot, data), 'partial')
  assert.equal(lotState(lot, { ...data, discrepancies: [{ lot_id: 6, resolved_by: null }] }), 'discrepancy')
  assert.equal(lotState({ ...lot, parts: [{ quantity: '4', status: 'RELEASED', checks: [] }] }, data), 'released')
  assert.equal(lotState({ ...lot, parts: [] }, data), 'waiting')
})

test('recount uses net quantity, never counts a superseded checklist as active', () => {
  const lot = { lot_id: 1, received_quantity: '100', net_received: '99',
    history: [{quantity:'100', status:'PENDING', checks:[{criterion:'SKU'}]}],
    parts:[{quantity:'99', status:'PENDING', checks:[]}] }
  const data = {criteria:['SKU'], discrepancies:[]}
  assert.equal(unallocated(lot),'0')
  assert.equal(lotState(lot,data),'checking')
  assert.equal(lotState(lot,{...data, discrepancies:[{lot_id:1}]}),'discrepancy')
  assert.equal(lotState({...lot,parts:[{quantity:'99',status:'RELEASED'}]},data),'released')
  assert.equal(lotState({...lot,net_received:'0',parts:[]},data),'missing')
})
test('splitting present items changes neither physical allocation nor remaining release gate', () => {
  const lot={received_quantity:'100',net_received:'100',parts:[{quantity:'99',status:'RELEASED'},{quantity:'1',status:'REJECTED'}]}
  assert.equal(unallocated(lot),'0')
  assert.equal(lotState(lot,{discrepancies:[],criteria:['SKU']}),'rejected')
})
