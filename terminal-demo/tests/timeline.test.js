import test from 'node:test'
import assert from 'node:assert/strict'
import {plan} from '../src/timeline.js'

test('按字素推进，静止时间合并，回车后开始新行', () => {
  const frames = plan({steps: [{type:'A👩‍💻', ms:200}, {key:'Enter'}, {output:'ok'}, {wait:900}]})
  assert.equal(frames[0].lines[0].text,'A')
  assert.equal(frames[1].lines[0].text,'A👩‍💻')
  assert.equal(frames[2].key,'Enter')
  assert.equal(frames.at(-1).lines[1].text,'ok')
  assert.equal(frames.at(-1).ms,900)
})
test('缩放后还原，时长精确', () => {
  const frames = plan({steps:[{output:'ok', ms:500},{focus:1, zoom:1.5, ms:1200}]})
  assert.equal(frames.reduce((n,f)=>n+f.ms,0),1700)
  assert.equal(Math.max(...frames.map(f=>f.scale)),1.5)
  assert.equal(frames.at(-1).scale,1)
})
test('拒绝未知动作、无效时间、越界聚焦和过长脚本', () => {
  for (const item of [{run:'ls'},{focus:2},{type:'a',key:'Tab'},{wait:-1},{output:'x',zoom:2},
    {focus:1,zoom:3},{wait:120000},{type:'a',ms:NaN},{type:'abc',ms:50}]) {
    assert.throws(()=>plan({steps:[{output:'ok'},item]}))
  }
})
test('滚屏后仍可聚焦早先的输出，且不能修改历史帧', () => {
  const lines = Array.from({length:9}, (_,i)=>({output:String(i)}))
  const frames = plan({steps:[...lines,{focus:2}]})
  assert.equal(frames[0].lines.length,1)
  assert.equal(frames.at(-1).row,2)
  assert.equal(frames.at(-1).lines[1].text,'1')
})
