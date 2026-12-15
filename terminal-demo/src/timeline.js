const actions = ['type', 'key', 'output', 'focus', 'wait']
const segmenter = new Intl.Segmenter(undefined, {granularity: 'grapheme'})

/** 校验输入对象和允许的字段，防止拼错动作后静默忽略。 */
function fields(obj, names) {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj) ||
      Object.keys(obj).some(k => !names.includes(k))) throw Error('未知字段 / invalid fields')
}

/** 检查单行文字，拒绝不可见控制符和过长内容。 */
function checkText(value) {
  if (typeof value !== 'string' || !value.length || value.length > 256 || /\p{Cc}/u.test(value))
    throw Error('需要单行文字 / expected one printable line')
}

/** 检查时长并返回 50 毫秒时间格数。 */
function ticks(ms, min = 1) {
  if (!Number.isInteger(ms) || ms % 50 || ms < min * 50 || ms > 60000)
    throw Error('时长须为 50 ms 的倍数且足够播放 / invalid duration')
  return ms / 50
}

/** 将一次动作转成帧，打字时只复制正在变化的一行。 */
function typing(lines, step, push) {
  checkText(step.type)
  const chars = Array.from(segmenter.segment(step.type), x => x.segment)
  const n = ticks(step.ms ?? chars.length * 50, chars.length)
  let text = ''
  for (const [i, ch] of chars.entries()) {
    text += ch
    const duration = Math.floor((i+1)*n/chars.length) - Math.floor(i*n/chars.length)
    push([...lines, {text, prompt:true}], duration)
  }
}

/** 生成聚焦动画，行号从 1 开始，静止部分只渲染一次。 */
function focus(lines, step, push) {
  const row = step.focus === 'last' ? lines.length : step.focus
  const zoom = step.zoom ?? 1
  if (!Number.isInteger(row) || row < 1 || row > lines.length ||
      !Number.isFinite(zoom) || zoom < 1 || zoom > 2) throw Error('无效行号或倍率 / invalid focus or zoom')
  const n = ticks(step.ms ?? 1500, zoom === 1 ? 1 : 9)
  const ramp = zoom === 1 ? 0 : Math.min(7, Math.floor((n-1)/3))
  for (let i = 1; i <= ramp; i++) push(lines, 1, {row, scale: ease(i/ramp, zoom)})
  push(lines, n - 2*ramp, {row, scale:zoom})
  for (let i = ramp-1; i >= 0; i--) push(lines, 1, {row, scale:ease(i/ramp, zoom)})
}

/** 根据进度和目标倍率返回平滑缩放比例。 */
function ease(t, zoom) {
  return 1 + (zoom-1) * t*t*(3-2*t)
}

/** 将单步追加到时间轴，按键只显示提示，不执行命令。 */
function append(step, lines, push) {
  const action = actions.find(k => Object.hasOwn(step, k))
  if (!action) throw Error('缺少动作 / missing action')
  const extra = action === 'wait' ? [] : action === 'focus' ? ['ms','zoom'] : ['ms']
  fields(step, [action, ...extra])
  if (action === 'type') return typing(lines, step, push)
  if (action === 'focus') return focus(lines, step, push)
  if (action === 'wait') return push(lines, ticks(step.wait))
  checkText(step[action])
  if (action === 'key') return push(lines, ticks(step.ms ?? 400), {key:step.key})
  push([...lines, {text:step.output}], ticks(step.ms ?? 800))
}

/** 解析脚本为轻量帧描述，限制总时间，避免不受控的渲染开销。 */
export function plan(doc) {
  fields(doc, ['title','steps'])
  if (doc.title !== undefined) checkText(doc.title)
  if (!Array.isArray(doc.steps) || !doc.steps.length) throw Error('需要非空 steps 列表 / expected steps')
  const frames = []
  let total = 0
  /** 累加时间格并保存当前画面的文字与效果。 */
  function push(lines, n, extra = {}) {
    total += n
    if (total > 1200) throw Error('最长 60 秒 / limit 60 seconds')
    frames.push({lines, ms:n*50, scale:1, ...extra})
  }
  for (const [i, step] of doc.steps.entries()) {
    try { append(step, frames.at(-1)?.lines ?? [], push) }
    catch (err) { throw Error('steps[' + i + '] ' + err.message) }
  }
  return frames
}
