import {createCanvas} from '@napi-rs/canvas'
import gifenc from 'gifenc'
import {setImmediate} from 'node:timers/promises'

const W = 1000, H = 462
const mono = '"Menlo","DejaVu Sans Mono","Consolas","PingFang SC",monospace'
const ink = '#e6e8ec', blue = '#71baff', mint = '#87d5b7', surface = '#151719'

/** 绘制圆角区域，按需添加高亮描边。 */
function box(c,x,y,w,h,r,fill,stroke) {
  c.beginPath()
  c.roundRect(x,y,w,h,r)
  c.fillStyle = fill
  c.fill()
  if (stroke) {
    c.lineWidth = 2
    c.strokeStyle = stroke
    c.stroke()
  }
}

/** 将文字画到画布，超出可见范围就提示拆行。 */
function label(c,text,x,y,color,max) {
  if (c.measureText(text).width > max) throw Error('文字过长，请拆行 / line too wide')
  c.fillStyle = color
  c.fillText(text,x,y)
}

/** 复用终端外观，静态背景只绘制一次。 */
function shell(title) {
  const canvas = createCanvas(W,H), c = canvas.getContext('2d')
  const g = c.createLinearGradient(0,0,900,H)
  g.addColorStop(0,'#416888')
  g.addColorStop(.52,'#17273e')
  g.addColorStop(1,'#2f5c61')
  box(c,0,0,W,H,0,g)
  box(c,20,16,960,430,16,'#2a2c2e','#55606f')
  box(c,20,68,960,378,[0,0,16,16],surface)
  for (const [i,col] of ['#ff5e57','#ffbd2e','#28c841'].entries())
    box(c,42+i*24,35,14,14,7,col)
  c.textAlign = 'center'
  c.font = '22px '+mono
  label(c,title,500,50,'#d5d8de',730)
  return canvas
}

/** 计算可见区域，聚焦历史行时将视口滚回目标。 */
function viewport(c,{lines,row,scale}) {
  const bottom = row ? Math.min(lines.length,row+2) : lines.length
  const start = Math.max(0,bottom-6)
  const index = row ? row-1-start : -1
  const target = lines[row-1]
  const width = target ? c.measureText(target.text).width + (target.prompt ? 68 : 32) : 0
  return {start,index,width,zoom: Math.min(scale,894/width)}
}

/** 固定左边距，并限制纵向偏移，让放大的目标行始终可见。 */
function content(c,frame) {
  c.save()
  c.beginPath()
  c.rect(25,70,950,364)
  c.clip()
  c.font = '32px '+mono
  const {start,index,width,zoom} = viewport(c,frame)
  const center = Math.max(70,123+index*54)
  const offset = index < 2 ? (zoom-1)*(center-80) : 0
  c.translate(44,center+offset)
  c.scale(zoom,zoom)
  c.translate(-44,-center)
  for (const [i,line] of frame.lines.slice(start,start+6).entries()) {
    const y = 134+i*54
    if (index === i) box(c,45,y-37,width,50,8,'#71baff17',blue)
    if (line.prompt) label(c,'❯',58,y,blue,36)
    label(c,line.text,line.prompt ? 94 : 58,y,line.prompt ? ink : mint,line.prompt ? 836 : 872)
  }
  c.restore()
}

/** 叠加按键提示，直接返回不透明画布像素，供本帧编码使用。 */
function draw(canvas,bg,frame) {
  const c = canvas.getContext('2d')
  c.drawImage(bg,0,0)
  content(c,frame)
  if (frame.key) {
    c.font = 'bold 26px '+mono
    const w = c.measureText(frame.key).width+36
    const y = frame.lines.length < 6 ? 375 : 20
    if (y === 20) box(c,143,20,750,45,0,'#2a2c2e')
    box(c,953-w,y,w,44,10,ink)
    label(c,frame.key,971-w,y+31,surface,260)
  }
  return canvas.data()
}

/** 采样几种代表性画面以生成全局调色板，保留第 256 色用于透明差分。 */
function palette(canvas,bg,frames) {
  const sample = createCanvas(500,231*4), c = sample.getContext('2d')
  const picks = [frames.at(-1), ...['key','row'].map(k=>frames.find(f=>f[k])),frames[0]]
  for (const [i,frame] of picks.entries()) {
    draw(canvas,bg,frame ?? frames[0])
    c.drawImage(canvas,0,i*231,500,231)
  }
  const colors = gifenc.quantize(sample.data(),251)
  colors.push([113,186,255],[135,213,183],[230,232,236],[21,23,25])
  while (colors.length < 255) colors.push([21,23,25])
  return colors
}

/** 首帧写调色板，后续帧只更新发生变化的像素。 */
function write(gif,colors,pixels,previous,delay) {
  const opts = {delay,dispose:1,repeat:0}
  if (!previous) {
    gif.writeFrame(pixels,W,H,{...opts,palette:[...colors,[0,0,0]]})
    return
  }
  const delta = pixels.slice()
  for (let i=0; i<delta.length; i++) if (pixels[i] === previous[i]) delta[i] = 255
  gif.writeFrame(delta,W,H,{...opts,transparent:true,transparentIndex:255})
}

/** 逐帧编码并让出事件循环，合并连续相同画面，返回完整 GIF。 */
export async function render(frames,title = 'Terminal') {
  const canvas = createCanvas(W,H), bg = shell(title)
  const colors = palette(canvas,bg,frames), gif = gifenc.GIFEncoder()
  let previous, current, delay = 0
  for (const frame of frames) {
    await setImmediate()
    const next = gifenc.applyPalette(draw(canvas,bg,frame),colors)
    if (current && Buffer.compare(current,next) !== 0) {
      write(gif,colors,current,previous,delay)
      previous = current
      delay = 0
    }
    current = next
    delay += frame.ms
  }
  write(gif,colors,current,previous,delay)
  gif.finish()
  return gif.bytesView()
}
