import { createApp, ref, computed, nextTick, watch } from 'vue'

const views = {
  issues: {title:'工具概览',note:'按工具和问题聚合。点击工具查看调用，标记后再次发生会重新打开。',columns:['工具','问题','调用数','会话数','最近发生','状态']},
  sessions:{title:'调用时间线',note:'每页 500 次调用，按时间倒序。点击会话查看同一会话中的调用。',columns:['会话','记录时间','工具','L1 执行','L2 业务','L3 Agent 反馈','耗时 ms','错误摘要','调用 ID']},
  tools:{title:'工具健康度',note:'L1 和 L2 独立统计。同一次调用可同时命中，未知业务结果不计入已验证。',columns:['工具','调用数','L1 执行异常','L2 业务异常','业务已验证','P95 ms','≥30 秒']},
  settings:{title:'采集设置',note:'只读配置概览。通过终端安装或更新 Hook。',columns:[]}
}
const labels:Record<string,string>={partial:'部分成功',interrupted:'进程中断',business_error:'业务失败',request_error:'请求异常',authentication:'认证失败',permission:'权限不足',rate_limit:'请求限流',upstream:'上游错误',verified:'已验证',unknown:'未知',timeout:'超时',pending:'未完成',failed:'执行失败',slow:'慢调用','fallback reported':'已报告降级','batch limit?':'疑似批量限制','docs?':'疑似文档过期','failure reported':'报告调用异常','permission reported':'报告权限不足','timeout reported':'报告超时','incomplete?':'疑似结果不全','auth reported':'报告认证问题'}
type Page=keyof typeof views
const page=ref<Page>('issues'),filter=ref(''),search=ref(''),error=ref('')
const scope=ref('external'),agent=ref(''),sourceTotals=ref<Record<string,number>>({})
const scopes={external:'外接工具与 Skill',skill:'Skill 调用',script:'Skill 脚本',mcp:'MCP 工具',cli:'指定 CLI',all:'全部调用'}
type Row=any[]
const data=ref<Row[]>([]), settings=ref({}), totals=ref<Row>([]), trend=ref<Row[]>([])
const days=ref(7), status=ref('all'), sort=ref('impact'), busy=ref(false)
const ranges=[7,30,0],states:Record<string,string>={open:'待处理',resolved:'已解决',ignored:'已忽略',all:'全部'}
const signatures=ref<Row[]>([]),fingerprint=ref('')
const matches=computed(()=>detail.value.filter(r=>!fingerprint.value||r[11]===fingerprint.value))
const errorText:Record<string,string>={
 'Token expired':'令牌已过期','Invalid token':'令牌无效','Permission denied':'权限不足',
 'Action denied by permission classifier':'权限检查拦截了操作','Timeout':'请求超时',
 'Too many arguments':'传入参数过多','Multiple elements matched':'匹配到多个元素',
 'Tab not found':'未找到标签页','Connection refused':'连接被拒绝','Broken pipe':'管道连接已断开',
 'Command not found':'找不到命令','No such file or directory':'文件或目录不存在',
 'Invalid response format':'响应格式无效','Unrecognized command or option':'无法识别命令或选项'
}
/** 仅渲染服务端允许的错误码、原因和已隐藏路径的堆栈位置。 */
function diagnosis(r:Row){
 return [label(r[8]||''),errorText[r[9]]||r[9],r[10]].filter(v=>v&&v!=='—').join(' · ')||'—'
}
const dialog=ref<HTMLDialogElement>(),detail=ref<Row[]>([]),heading=ref(''),detailError=ref('')
let seq=0, drill=0
let callRequest:AbortController|undefined
const view=computed(()=>views[page.value])
const num=(n:number)=>Number(n||0).toLocaleString('zh-CN')
const label=(v:string)=>labels[v]||(v?.startsWith('exit ')?'退出码 '+v.slice(5):v)||'—'
const pad=(n:number)=>String(n).padStart(2,'0')
const fmt=(d:Date)=>pad(d.getMonth()+1)+'/'+pad(d.getDate())
const stamp=(t:number)=>t?fmt(new Date(t))+' '+new Date(t).toTimeString().slice(0,5):'—'
const duration=(n:number)=>n==null?'未知':n<1000?n+' ms':(n/1000).toFixed(1)+' s'
const layers:Record<string,string>={L1:'L1 执行异常',L2:'L2 业务异常',L3:'L3 Agent 反馈',performance:'性能异常'}
const examples:Record<string,string>={L1:'进程失败、超时',L2:'认证失败、权限不足、业务拒绝',L3:'能力不足、改用其他工具',performance:'慢调用 ≥ 30 秒'}
const code=(layer:string)=>layer==='performance'?'性能':layer
const evidenceNames=['L1 执行','L2 业务','L3 Agent 反馈']
/** 明确区分未知业务结果、没有反馈和确实成功。 */
function signal(i:number,v:string){
 if(i===4&&v==='unknown')return '未判定'
 if(i===5&&!v)return '未提取到反馈'
 if(i===3&&v==='exit 0')return '正常退出 · 0'
 return label(v)
}
const type=(n:string)=>n.startsWith('skill:')?'Skill':n.startsWith('script:')?'脚本':n.startsWith('mcp_')?'MCP':scope.value==='all'?'工具':'CLI'
const title=(n:string)=>n.replace(/^(script:|skill:|mcp__?)/,'').replaceAll('__',' / ')
const rate=computed(()=>totals.value[0]?(100*totals.value[2]/totals.value[0]).toFixed(1)+'%':'—')
const open=computed(()=>data.value.filter(r=>r[5]==='open'))
const lead=computed(()=>open.value.find(r=>category.value==='all'||r[9]===category.value))
const maxImpact=computed(()=>Math.max(1,...data.value.map(r=>Number(r[3])||0)))
/** 按本机自然日计算起点，保留当天全部记录。 */
function start(){
 const today=new Date()
 return days.value?new Date(today.getFullYear(),today.getMonth(),today.getDate()-days.value+1).getTime():0
}
/** 根据当前范围读取本机数据，拒绝错误响应。 */
async function read(params:Record<string,string>){
 if(params.page==='overview')params.agent=agent.value
 const res=await fetch('/api?'+new URLSearchParams({scope:scope.value,...params}))
 const value=await res.json()
 if(!res.ok||value.error)throw Error()
 return value
}
/** 过期请求不得覆盖用户刚切换的视图。 */
async function load(){
 const ticket=++seq
 try{
  const home=page.value==='issues'
  const whole=home&&lo.value?read({page:'overview',from:String(start())}):null
  const [value,full]=await Promise.all([read({page:home?'overview':page.value==='sessions'?'timeline':page.value,...(filter.value?{key:filter.value}:{}),offset:String(offset.value),from:home&&lo.value?lo.value:String(start()),to:home?hi.value:''}),whole])
  if(ticket!==seq)return
  if(home){sourceTotals.value=Object.fromEntries(value.sources);tools.value=value.tools;breakdown.value=value.breakdown;data.value=value.issues;totals.value=value.totals[0];trend.value=full?.trend||value.trend;void signals(ticket)}
  else if(page.value==='settings')settings.value=value
  else data.value=page.value==='sessions'?value.map((r:Row)=>[...r.slice(0,7),diagnosis(r),r[7],...r.slice(-2)]):value
  error.value=''
 }catch{if(ticket===seq)error.value='无法读取本机数据，请检查服务后刷新。'}
 finally{if(ticket===seq)busy.value=false}
}
/** 保留时间线来源，便于直接打开调用链接。 */
function timelineCall(row:Row){openCall(row.at(-1),visible.value.map(r=>r.at(-1)),true)}
const offset=ref(0),single=ref(false),message=ref(''),backLabel=ref('')
const category=ref('all')
const mode=ref('all'),lo=ref(''),hi=ref(''),focusKey=ref('')
const report=ref<any>({groups:[],hints:[]}),reportError=ref(false),meta=ref<any>({})
const peers=ref<string[]>([]),current=ref(''),copied=ref('')
const controls={scope,agent,days,category,status,sort,mode,lo,hi}
const info=computed(()=>new Map<string,Row>(report.value.groups.map((r:Row)=>[keyOf(r),r])))
const modes:Record<string,string>={all:'全部问题',fresh:'新增',repeat:'反复发生',back:'解决后复发',hints:'疑似线索'}
/** 新增按所选窗口内首次出现，重复按相同工具与问题统计。 */
function flagged(r:Row,id:string){
 const g=info.value.get(keyOf(r))
 if(id==='fresh')return !!g&&g[2]>=Number(lo.value||start())&&g[2]<Number(hi.value||Infinity)
 if(id==='repeat')return r[2]>=2
 if(id==='back')return !!g?.[3]&&r[4]>g[3]
 return true
}
/** 行为线索按需加载，不阻塞概览。 */
async function signals(ticket:number){
 reportError.value=false
 try{
 const v=await read({page:'signals',agent:agent.value,from:lo.value||String(start()),to:hi.value,offset:String(mode.value==='hints'?offset.value:0)})
 if(seq===ticket)report.value=v
 }catch{if(seq===ticket){reportError.value=true;report.value={groups:[],hints:[]}}}
}
/** 柱图选定一个或连续多个日期，保留全窗趋势作参照。 */
function period(b?:any,extend=false){
 const a=b?String(extend&&lo.value?Math.min(+lo.value,b.from):b.from):''
 const z=b?String(extend&&hi.value?Math.max(+hi.value,b.to):b.to):''
 const reset=lo.value===a&&hi.value===z
 lo.value=reset?'':a;hi.value=reset?'':z;enter('/')
}
/** 在当前筛选页连续排查并保留原列表位置。 */
function openCall(k:string,keys:string[],timeline=false){
 enter('/calls/'+k,new URLSearchParams(timeline?{base:'sessions'}:{}))
 history.replaceState({...history.state,keys},'');peers.value=keys
}
const index=computed(()=>peers.value.indexOf(current.value))
/** 上下条仅替换当前详情，返回键仍直达原分组。 */
function step(delta:number){
 const key=peers.value[index.value+delta]
 if(!key)return
 history.replaceState({...history.state,inner:0},'','/calls/'+key+location.search)
 void restore()
}
/** 只复制已脱敏的诊断，排除本机建议、标识及上下文。 */
async function copyError(){
 const r=detail.value[0]
 try{await navigator.clipboard.writeText([signal(3,r[3]),signal(4,r[4]),diagnosis(r),message.value].join(' · '));copied.value='已复制'}
 catch{copied.value='复制失败，请手动选择'}
}
/** 从详情进入全部调用并自动定位所属页。 */
function locateCall(r:Row){
 scope.value='all'
 enter('/sessions/'+r[12],new URLSearchParams({focus:current.value,offset:String(meta.value.offset)}),false)
}
/** 对比明确的同类异常次数与工具调用总量。 */
function ratio(n:number,d:number){return d?n+'/'+d+' ('+(100*n/d).toFixed(1)+'%)':'暂无样本'}

const initial=Object.fromEntries(Object.entries(controls).map(([k,v])=>[k,v.value]))
const params=()=>new URLSearchParams(location.search)
let restoring=false
/** 保存当前滚动位置和本机搜索词，不把搜索内容写进链接。 */
function remember(){
 history.replaceState({...history.state,search:search.value,y:scrollY,inner:dialog.value?.scrollTop||0,
  group:document.querySelector('.reasons')?.scrollTop||0,list:document.querySelector('.scroll')?.scrollTop||0},'')
}
/** 同步可分享的枚举筛选，不为文字输入或轮询增加历史。 */
function options(q:URLSearchParams){
 for(const [k,v] of Object.entries(controls)){
  if(initial[k]===v.value)q.delete(k)
  else q.set(k,String(v.value))
 }
 return q
}
/** 进入下一级并记录真实来源。 */
function enter(path:string,q=new URLSearchParams(),keep=true){
 remember()
 const query=options(q).toString()
 const url=path+(query?'?'+query:'')
 if(url===location.pathname+location.search)return
 const depth=path.startsWith('/calls/')||path.startsWith('/issues/')?(history.state?.depth||0)+1:0
 history.pushState({depth,parent:heading.value&&dialog.value?.open?heading.value:view.value.title,search:keep?search.value:''},'',url)
 void restore()
}
/** 关闭整组抽屉，返回键仍可逐级回溯。 */
function closeDrawer(){
 const n=history.state?.depth
 if(n)history.go(-n)
 else back()
}
/** 独立打开的子页也可以安全返回站内父页。 */
function back(){
 if(history.state?.parent){history.back();return}
 const path=location.pathname.startsWith('/sessions/')||single.value?'/sessions':'/'
 history.replaceState({},'',path+'?scope='+scope.value);void restore()
}
/** 切换顶层页面或查看工具、会话的调用列表。 */
function go(k:Page,key=''){
 const path=k==='issues'?'/':'/'+k
 enter(path+(key?'/'+key:''),new URLSearchParams(),false)
}
/** 问题和图表使用同一种可刷新链接。 */
function inspect(row?:Row,from=Number(lo.value||start()),to=Number(hi.value),_caption=''){
 const q=new URLSearchParams({kind:row?.[1]||'*',from:String(from)})
 if(to)q.set('to',String(to))
 enter('/issues/'+(row?.at(-1)||'range'),q)
}
/** 翻页及切换指纹均可回退。 */
function refine(k:string,v:string){
 const q=params()
 if(k==='fp')q.delete('offset')
 if(v)q.set(k,v);else q.delete(k)
 enter(location.pathname,q)
}
/** 恢复父页面筛选及抽屉，忽略被其他导航取代的响应。 */
async function restore(){
 const [,tab,key]=location.pathname.split('/'),q=params(),state=history.state||{}
 const ticket=++drill
 callRequest?.abort()
 restoring=true
 for(const [k,v] of Object.entries(controls))v.value=k==='days'?Number(q.get(k)??7):q.get(k)??initial[k]
 const previous=page.value
 page.value=tab==='sessions'||tab==='tools'||tab==='settings'?tab:tab==='calls'&&q.get('base')==='sessions'?'sessions':'issues'
 if(previous!==page.value)data.value=[]
 current.value=key||'';peers.value=state.keys||[];copied.value='';focusKey.value=q.get('focus')||''
 offset.value=Math.max(0,Number(q.get('offset'))||0)
 filter.value=tab==='sessions'?key||'':''
 search.value=state.search||'';backLabel.value=state.parent||'上层'
 single.value=tab==='calls';hovered.value=-1;restoring=false
 const modal=tab==='issues'||single.value
 if(!modal)dialog.value?.close()
 busy.value=!modal||!data.value.length
 const background=modal&&data.value.length&&previous===page.value&&!busy.value?Promise.resolve():load()
 if(modal)await drawer(key,q,ticket)
 await background;await nextTick()
 if(ticket===drill){position(state);if(focusKey.value&&state.list==null)document.querySelector('.focus-call')?.scrollIntoView({block:'center'})}
}
/** 恢复页面、时间线与抽屉各自的滚动位置。 */
function position(state:any){
 window.scrollTo(0,state.y||0)
 const list=document.querySelector('.scroll')
 if(list)list.scrollTop=state.list||0
 const reasons=document.querySelector('.reasons')
 if(reasons)reasons.scrollTop=state.group||0
 if(dialog.value)dialog.value.scrollTop=state.inner||0
}
/** 分组查询由服务端先筛选后分页。 */
async function drawer(key:string,q:URLSearchParams,ticket:number){
 detail.value=[];signatures.value=[];message.value='';detailError.value='正在读取…'
 heading.value=single.value?'调用详情':'问题调用'
 fingerprint.value=q.get('fp')||''
 dialog.value?.showModal()
 try{
  if(single.value){await callDetail(key,ticket);return}
  const kind=q.get('kind')||'*'
  const result=await read({page:'overview',...(key==='range'?{}:{key}),kind,fp:fingerprint.value,
   offset:String(offset.value),from:q.get('from')||'0',to:q.get('to')||''})
  if(ticket!==drill)return
  detail.value=result.rows;signatures.value=result.errors
  const name=key==='range'?stamp(Number(q.get('from'))):title(result.rows[0]?.[2]||'工具')
  heading.value=name+' · '+(kind==='*'?'问题调用':label(kind))
  detailError.value=result.rows.length?'':'没有匹配的调用'
 }catch{if(ticket===drill)detailError.value='记录不存在或读取失败，请返回上层'}
}
/** 单次调用只读取对应的脱敏错误。 */
async function callDetail(key:string,ticket:number){
 callRequest=new AbortController()
 const res=await fetch('/api/calls/'+encodeURIComponent(key),{signal:callRequest.signal})
 if(!res.ok)throw Error()
 const value=await res.json()
 if(ticket!==drill)return
 meta.value=value;detail.value=[value.row];message.value=value.message;detailError.value=''
 heading.value=title(value.row[2])+' · 调用详情'
}
watch([status,sort,category,search],()=>{
 if(restoring)return
 const q=options(params()).toString()
 history.replaceState({...history.state,search:search.value},'',location.pathname+(q?'?'+q:''))
},{flush:'sync'})
history.scrollRestoration='manual'
window.addEventListener('popstate',restore)
/** 保存处置状态，保留历史统计。 */
async function mark(row:Row,e:Event){
 const select=e.target as HTMLSelectElement
 try{
  const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify([...row.slice(0,2),select.value])})
  if(!await res.json())throw Error()
  await load()
 }catch{select.value=row[5];error.value='保存失败，请重试'}
}
/** 按记录日期分桶，每个柱子对应可查询的半开区间。 */
function buckets(){
 if(!trend.value.length)return []
 const map=new Map(trend.value.map(r=>[r[0],r]))
 const first=new Date(start()||new Date(trend.value[0][0]+'T00:00:00').getTime())
 const last=days.value?new Date():new Date(trend.value.at(-1)![0]+'T00:00:00')
 const len=Math.round((new Date(last.getFullYear(),last.getMonth(),last.getDate()).getTime()-first.getTime())/86400000)+1
 const step=Math.max(1,Math.ceil(len/32)),out=[]
 const date=(i:number)=>new Date(first.getFullYear(),first.getMonth(),first.getDate()+i)
 for(let i=0;i<len;i+=step){
  const end=Math.min(i+step,len), sums=[0,0,0,0]
  for(let j=i;j<end;j++){
   const d=date(j),r=map.get(d.getFullYear()+'-'+fmt(d).replace('/','-'))
   if(r)sums.forEach((v,k)=>sums[k]=v+Number(r[k+1]))
  }
  const [calls,count,slow,report]=sums
  out.push({from:+date(i),to:+date(end),date:fmt(date(i)),caption:fmt(date(i))+(end>i+1?' – '+fmt(date(end-1)):''),calls,count,slow,report,fail:count-slow-report})
 }
 return out
}
const bins=computed(buckets)
const peak=computed(()=>Math.max(4,Math.ceil(Math.max(0,...bins.value.map(b=>b.count))*1.22/2)*2))
const tools=ref<Row[]>([]), breakdown=ref<Row[]>([])
const groups=layers
const paint:Record<string,string>={L1:'#d65f4d',L2:'#8653d4',performance:'#d79721',L3:'#258572'}
const agents:Record<string,string>={codex:'Codex',claude:'Claude Code',agy:'AGY'}
const agentNames=Object.keys(agents)

const pct=(n:number,total:number)=>total?(100*n/total).toFixed(1)+'%':'—'
const toolMap=computed(()=>new Map(tools.value.map(r=>[r[0],r])))
const topTools=computed(()=>tools.value.filter(r=>r[2]).slice(0,5))
const keyOf=(r:Row)=>JSON.stringify(r.slice(0,2))
const parts=computed(()=>Object.keys(groups).map(k=>({
 id:k,label:groups[k],count:data.value.reduce((s,r)=>s+(r[9]===k?r[2]:0),0)
})))
/** 同一轮数据一次汇总，绘制客户端分布和每组问题的时序。 */
const series=computed(()=>{
 const map=new Map<string,{clients:Record<string,number>,values:number[]}>()
 for(const r of breakdown.value){
  const key=keyOf(r)
  const item=map.get(key)||{clients:{} as Record<string,number>,values:bins.value.map(()=>0)}
  item.clients[r[2]]=(item.clients[r[2]]||0)+r[4]
  const date=+new Date(r[3]+'T00:00:00')
  const i=bins.value.findIndex(b=>date>=b.from&&date<b.to)
  if(i>=0)item.values[i]+=r[4]
  map.set(key,item)
 }
 return map
})
const seriesOf=(r:Row)=>series.value.get(keyOf(r))||{clients:{} as Record<string,number>,values:[]}
const clientList=(r:Row)=>Object.entries(seriesOf(r).clients).sort((a,b)=>b[1]-a[1])
const clients=computed(()=>agentNames.map(id=>{
 const matrix=parts.value.map(p=>breakdown.value.reduce((n,r)=>n+(r[2]===id&&r[5]===p.id?r[4]:0),0))
 return {id,name:agents[id],matrix,total:matrix.reduce((s,n)=>s+n,0)}
}))
/** 按真实问题调用数分配流宽，无记录时不连线。 */
const links=computed(()=>{
 const links=[],offset=parts.value.map(()=>0)
 const max=Math.max(1,...parts.value.map(p=>p.count),...clients.value.map(c=>c.total))
 for(const [i,c] of clients.value.entries()){
  let cursor=0
  for(const [j,n] of c.matrix.entries()){
   if(!n)continue
   const a=20+i*40+(cursor+(n-c.total)/2)*21/max
   const b=15+j*30+(offset[j]+(n-parts.value[j].count)/2)*21/max
   links.push({d:'M0 '+a+' C90 '+a+' 110 '+b+' 200 '+b,width:Math.max(.9,n*21/max),id:parts.value[j].id,
    title:c.name+' · '+parts.value[j].label+' '+n+' 次'})
   cursor+=n;offset[j]+=n
  }
 }
 return links
})
/** 小图使用本组最大值定标，柱子和趋势图使用相同时间边界。 */
function spark(r:Row){
 const a=seriesOf(r).values,peak=Math.max(1,...a)
 return a.map((n,i)=>({h:n?Math.max(3,Math.round(n/peak*19)):2,caption:bins.value[i].caption+' · '+n+' 次',n}))
}
/** 按客户端切换整个概览，保留当前问题层级、搜索和状态。 */
function chooseAgent(id:string){
 agent.value=agent.value===id?'':id
 hovered.value=-1
 enter('/')
}
/** 右侧层级仅筛选问题列表，保留已选客户端。 */
function choose(id:string){
 category.value=category.value===id?'all':id
 status.value='all';search.value=''
}
function order(id:string){
 sort.value=id
}
const latest=computed(()=>totals.value[4]?new Date(totals.value[4]).getFullYear()+'/'+stamp(totals.value[4]):'')
const hovered=ref(-1)
const highlight=computed(()=>bins.value[hovered.value])
const visible=computed(()=>{
 const home=page.value==='issues'
 const rows=data.value.filter(r=>(!home||(flagged(r,mode.value)&&(status.value==='all'||status.value===r[5])&&(category.value==='all'||r[9]===category.value)))&&
  (r.join(' ')+' '+label(String(r[1]))+' '+(home?layers[r[9]]:'')).toLowerCase().includes(search.value.trim().toLowerCase()))
 if(home){
  const field:Record<string,number>={recent:4,count:2,impact:3,average:6,max:7}
  const score=(r:Row)=>sort.value==='ratio'?r[2]/(toolMap.value.get(r[0])?.[1]||1):r[field[sort.value]]??-1
  rows.sort((a,b)=>score(b)-score(a))
 }
 return rows
})
/** 只为调用证据标记颜色。 */
function color(i:number,v:string){
 if(i<3||i>5||!v)return ''
 if(['exit 0','verified','completed'].includes(v))return 'tag ok'
 return ['unknown','pending','cancelled','no match'].includes(v)?'tag':'tag layer'+(i-2)
}
createApp({setup:()=>({mode,modes,period,lo,hi,focusKey,meta,peers,index,step,openCall,copyError,copied,report,reportError,locateCall,ratio,flagged,closeDrawer,timelineCall,data,enter,back,backLabel,refine,offset,single,message,agent,chooseAgent,sourceTotals,scope,scopes,view,views,labels,page,visible,settings,go,mark,color,load,filter,search,error,
 days,ranges,states,status,sort,totals,lead,open,maxImpact,num,label,stamp,duration,examples,signal,evidenceNames,code,type,title,rate,
 bins,peak,category,groups,paint,agents,pct,toolMap,topTools,parts,clients,links,spark,clientList,choose,order,latest,hovered,highlight,dialog,inspect,detail,signatures,fingerprint,matches,errorText,diagnosis,heading,detailError,busy})}).mount('#app')
void restore()
setInterval(()=>{if(!document.hidden&&!dialog.value?.open&&document.activeElement?.tagName!=='SELECT'&&!busy.value)void load()},15000)
