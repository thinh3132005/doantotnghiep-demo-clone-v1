import test from 'node:test'
import assert from 'node:assert/strict'
import { editDay, parseDay, showDay } from '../src/calendarDay.ts'

test('Vietnamese day first and timezone-free roundtrip', () => {
  for (const [text, iso] of [['02/03/2026','2026-03-02'],['29/02/2028','2028-02-29'],['29/02/2000','2000-02-29'],['31/12/2026','2026-12-31']]) {
    assert.equal(parseDay(text), iso)
    assert.equal(showDay(iso), text)
  }
})
test('invalid, ambiguous or partial dates never parse', () => {
  for (const bad of ['31/02/2026','29/02/1900','29/02/2026','31/04/2026','00/01/2026','01/13/2026','01/01/0000','01/01/26','2/3/2026','2026-03-02','']) assert.equal(parseDay(bad), null)
  assert.equal(showDay(null),'')
  assert.equal(showDay('2026-12-24T00:00:00Z'),'2026-12-24T00:00:00Z')
})

test('typed and pasted compact digits preserve day/month order and year', () => {
  let value = ''
  const steps = [...'01122024'].map(digit => {
    const result = editDay(value, value + digit, value.length + 1)
    assert.equal(result.caret, result.text.length)
    value = result.text
    return value
  })
  assert.deepEqual(steps, ['0','01','01/1','01/12','01/12/2','01/12/20','01/12/202','01/12/2024'])
  for (const [raw, iso] of [['01122024','2024-12-01'],['01120224','0224-12-01'],['02032026','2026-03-02'],['29022028','2028-02-29'],['01/12/2024','2024-12-01']]) {
    assert.equal(parseDay(editDay('',raw,raw.length).text),iso)
  }
  for (const raw of ['31022024','29022023','011224','011220241','01/12/24','01a22024','12/1/22024','']) {
    assert.equal(parseDay(editDay('',raw,raw.length).text),null)
  }
})
test('editing either side of a slash preserves the other date segments', () => {
  const original = '01/12/2024'
  assert.deepEqual(editDay(original,'0112/2024',2,'deleteContentBackward'),{text:'0/12/2024',caret:1})
  assert.deepEqual(editDay(original,'01/122024',5,'deleteContentForward'),{text:'01/12/024',caret:6})
  assert.deepEqual(editDay(original,'01/11/2024',5),{text:'01/11/2024',caret:5})
})

test('backspace over a trailing separator keeps the last digit', () => {
  assert.deepEqual(editDay('01/12/', '01/12', 5, 'deleteContentBackward'), {text:'01/12',caret:5})
})
