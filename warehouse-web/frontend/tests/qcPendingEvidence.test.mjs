import test from 'node:test'
import assert from 'node:assert/strict'
import { appendFiles, issue, sizeLabel, updateFile } from '../src/qc/pendingEvidence.ts'
const picture = bytes => new File([bytes], '3.jpg', {lastModified: 1})
test('retain distinct same-name files and skip repeated selection', async () => {
  const initial = await appendFiles([], [picture('a'), picture('b')])
  const next = await appendFiles(initial, [picture('a')])
  assert.equal(next.length, 2)
  assert.notEqual(next[0].id, next[1].id)
  const queues = updateFile({a: next, b: initial}, 'a', next[0].id)
  assert.equal(await queues.a[0].file.text(), 'b')
  assert.equal(queues.b.length, 2)
  assert.equal((await appendFiles(queues.a, [picture('a')])).length,2)
})
test('preserve unconfirmed item without touching later files', async () => {
  const a = await appendFiles([], [picture('a'),picture('b'),picture('c')])
  const after = updateFile(updateFile({a},'a',a[0].id),'a',a[1].id,true)
  assert.equal(after.a.length,2)
  assert.ok(after.a[0].uncertain)
  assert.equal(after.a[1],a[2])
})
test('exact limits and display including small settings', () => {
  assert.equal(sizeLabel(500),'500 byte')
  assert.equal(sizeLabel(1024),'1 KiB')
  assert.equal(sizeLabel(5242880),'5 MiB')
  assert.match(sizeLabel(1025),/1\.025 byte/)
  assert.equal(issue(picture(new Uint8Array(500)),500),'')
  assert.ok(issue(picture(new Uint8Array(501)),500))
  assert.ok(issue(picture(''),500))
  assert.ok(issue(new File(['a'],'bad.exe'),500))
})
