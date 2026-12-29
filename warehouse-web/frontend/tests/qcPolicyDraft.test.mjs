import test from 'node:test'
import assert from 'node:assert/strict'
import { clearPolicyDraft, existingPolicy, policyAcknowledged } from '../src/qc/policyDraft.ts'

test('clear only new policy inputs, preserve adjacent edits', () => {
  const keep = {'cfg-max':'500', 'replacement-policy':'4', 'list-page':'3'}
  const draft = {...keep,'policy-mode':'REQUIRED','policy-na-SEAL':'yes','policy-documents':'DELIVERY_NOTE,CO','policy-start':'2026-12-24','policy-added':'OLD','policy-scope':'group'}
  assert.deepEqual(clearPolicyDraft(draft),keep)
  assert.equal(draft['policy-mode'],'REQUIRED')
})
test('require a positive policy id and matching action', () => {
  for (const id of [undefined,null,0,-1,1.2,'1']) assert.equal(policyAcknowledged({action:'create_policy',id}),false)
  assert.equal(policyAcknowledged({action:'save_check',id:4}),false)
  assert.equal(policyAcknowledged({action:'create_policy',id:4}),true)
})
test('do not repost a saved start date in the same scope', () => {
  const p = {sku:'SKU1',group_code:null,effective_from:'2026-12-24'}
  assert.equal(existingPolicy([p],{...p,sku:'sku1'}),p)
  assert.equal(existingPolicy([p],{...p,sku:null,group_code:'SKU1'}),undefined)
  assert.equal(existingPolicy([p],{...p,effective_from:'2026-12-25'}),undefined)
})
