const native=window.chrome?.webview
const events=new EventTarget()
const bridge=native||events
const respond=data=>events.dispatchEvent(new MessageEvent('message',{data}))
const send=(cmd,extra={})=>native?.postMessage({cmd,...extra})
const waiting=new Map()
let seq=0,csrf='',snapshot,busy=0,chain=Promise.resolve(),failure='',draftError=false
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('')
async function rpc(body){
 if(native)return new Promise((resolve,reject)=>{
   waiting.set(++seq,{resolve,reject})
   send('rpc',{seq,body})
 })
 const res=await fetch('/api/modules/workboard/data',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)})
 if(res.status===401){location.href='/login';throw Error('请先登录')}
 const data=await res.json()
 if(data.failed||!res.ok)throw Error(data.failed||'读取失败，请重新登录')
 return data
}
function statusLine(){
 const bar=$('reviewBtn')
 if(!bar||!snapshot)return
 const num=Object.values(snapshot.queue).filter(p=>p.state==='pending').length
 const n=Object.keys(snapshot.conflicts).length
 bar.textContent='AI 待确认 '+num+'　·　'+(failure||snapshot.error||(snapshot.waiting?'确认等待同步':n?n+' 项冲突':snapshot.local?'本机模式':snapshot.dirty?'等待同步':snapshot.last?'上次同步 '+new Date(snapshot.last*1000).toLocaleTimeString('zh-CN',{hour12:false}):native?'尚未同步':'网页端'))
 bar.classList.toggle('attention',!!(failure||snapshot.error||n||num))
}
function operation(body,after){
 busy++
 chain=chain.then(async()=>{
  if(draftError)return
  if(body.cmd==='save')body.version=snapshot.version
  const result=await rpc(body)
  const before=snapshot
  const changed=result.version!==snapshot.version
  snapshot=result;failure=''
  if(changed&&body.cmd==='view'&&(busy>1||subDrag||document.querySelector('dialog[open],.inline,#quickInput'))){snapshot=before;return}
  if(changed&&body.cmd!=='save'){
   tasks=structuredClone(result.tasks);open=-1;deletions.length=0;draw()
  }
  after?.()
 }).catch(e=>{
   failure=e.message
   if(body.cmd==='save')draftError=true
   if($('reviewPage').open)$('reviewError').textContent=failure
 }).finally(()=>{busy--;statusLine()})
}
function persist(){
 for(const t of tasks){
  t[7]??=[];t[8]??=uuid()
  for(const s of t[7])s.id??=uuid()
 }
 saveSettings()
 operation({cmd:'save',tasks:structuredClone(tasks)})
}
function saveSettings(){
 const state={colors,show,theme,filter,split,subOrders:Object.fromEntries(subOrders),expansion:Object.fromEntries(expansion)}
 if(native)send('save',{state:{...state,clips}})
 else localStorage.setItem('wb-settings',JSON.stringify(state))
}
function reviewPage(historyOnly=false){
 const page=$('reviewPage')
 page.innerHTML='<div class="reviewTop"><strong></strong><button id="leave">返回工作板</button></div><div id="reviewError"></div><div id="requests"></div><div id="reviewBottom"></div>'
 $('leave').onclick=()=>page.close()
 const list=$('requests')
 const bottom=$('reviewBottom')
 const add=(parent,tag,content,cls='')=>{
   const el=document.createElement(tag);el.textContent=content;el.className=cls;parent.append(el);return el
 }
 $('reviewError').textContent=failure||snapshot.error
 if(!page.open)page.showModal()
 if(historyOnly){
  page.querySelector('strong').textContent='历史归档'
  for(const t of snapshot.history)add(list,'div',t[5]+' · '+names[t[1]]+'　'+t[0]+'\n'+t[4]+'\n'+t[7].map(s=>(s.done?'✓ ':'○ ')+s.name).join('\n'),'proposal')
  if(!snapshot.history.length)add(list,'p','暂无归档')
  return
 }
 const q=snapshot.queue
 const ids=Object.keys(q).filter(k=>q[k].state==='pending').sort((a,b)=>q[a].at-q[b].at||q[a].batch.localeCompare(q[b].batch)||q[a].number-q[b].number)
 page.querySelector('strong').textContent='AI 操作确认 · '+ids.length
 if(draftError){
  add(list,'p','当前清单未保存。请复制下面的草稿后重新加载。')
  add(list,'textarea',JSON.stringify(tasks,null,2))
  add(list,'button','放弃草稿并刷新').onclick=()=>{draftError=false;failure='';page.close();operation({cmd:'view'},()=>{tasks=structuredClone(snapshot.tasks);open=-1;deletions.length=0;draw()})}
  return
 }
 if(native&&!snapshot.local)add(list,'button','立即同步').onclick=()=>{operation({cmd:'sync'});page.close()}
 if(snapshot.waiting)add(list,'p','确认已提交，等待服务器回执。')
 for(const [key,c] of Object.entries(snapshot.conflicts)){
  const block=add(list,'div','同步冲突','proposal')
  for(const [side,title,t] of [['local','本机修改',c.local],['remote','当前清单',snapshot.tasks.find(t=>t[8]===c.id)||snapshot.history.find(t=>t[8]===c.id)]]){
   const summary=!t?'已删除':Array.isArray(t)?[t[0],names[t[1]],t[2]/2+' 星',t[3],t[4],...t[7].map(s=>(s.done?'✓ ':'○ ')+s.name)].join('\n'):[t.title,names[t.status[0]],t.stars+' 星',t.date,t.note,...Object.values(t.subs).map(s=>(s.done?'✓ ':'○ ')+s.name)].join('\n')
   const meta=Array.isArray(t)?t[9]:t
   const detail=[meta?.daily?'长期日程':'',meta?.progress?.label].filter(Boolean).join(' · ')
   add(block,'p',title+'\n'+summary+(detail?'\n'+detail:''))
   add(block,'button','保留'+title).onclick=()=>operation({cmd:'resolve',key,side,version:snapshot.version},()=>page.close())
  }
 }
 const boxes={}
 if(ids.length)add(list,'p','勾选要批准的操作。提交后，未勾选项将被拒绝。返回可暂不处理。')
 else add(list,'p','没有待确认的操作')
 const update=()=>{
  let yes=0
  for(const id of ids){
   const b=boxes[id]
   b.disabled=q[id].parents.some(k=>!boxes[k]?.checked)
   if(b.disabled)b.checked=false
   if(b.checked)yes++
  }
  $('commitReview').textContent='批准 '+yes+' 条 · 拒绝 '+(ids.length-yes)+' 条'
 }
 let batch=''
 for(const id of ids){
  const p=q[id]
  if(p.batch!==batch){
   add(list,'h4',p.source+'　'+new Date(p.at*1000).toLocaleString('zh-CN'));batch=p.batch
  }
  const label=add(list,'label','','proposal')
  if(p.change?.remove)label.classList.add('destructive')
  const b=boxes[id]=add(label,'input','')
  b.type='checkbox';b.onchange=update
  add(label,'span',p.number+'. '+p.title+(p.parents.length?'\n依赖 '+p.parents.map(k=>'第 '+q[k].number+' 条').join('、'):''))
 }
 const recent=Object.values(q).filter(p=>p.state!=='pending').reverse()
 if(recent.length){
  const log=add(list,'details','')
  add(log,'summary','处理记录 · '+recent.length)
  for(const p of recent)add(log,'div',(p.state==='approved'?'已批准':'已拒绝')+'　'+p.source+'\n'+p.title,'proposal')
 }
 if(!ids.length||snapshot.waiting)return
 add(bottom,'button','全选').onclick=()=>{for(const b of Object.values(boxes))b.checked=true;update()}
 add(bottom,'button','清空').onclick=()=>{for(const b of Object.values(boxes))b.checked=false;update()}
 const commit=add(bottom,'button','','save')
 commit.id='commitReview'
 commit.onclick=()=>{
  const approve=ids.filter(k=>boxes[k].checked)
  if(!confirm('确认'+commit.textContent+'？未勾选的操作不会执行。'))return
  commit.disabled=true
  operation({cmd:'decide',scope:ids,approve},()=>page.close())
  chain.finally(()=>commit.disabled=false)
 }
 update()
}
async function begin(){
 try{
  if(!native){
   document.body.classList.add('browser')
   const session=await (await fetch('/api/auth/session')).json()
   if(!session.authenticated){location.href='/login';return}
   csrf=session.csrf
   $('auto').parentNode.hidden=true
   snapshot=await rpc({cmd:'view'})
   respond({cmd:'init',state:{colors,theme,show,filter,...JSON.parse(localStorage.getItem('wb-settings')||'{}'),tasks:snapshot.tasks}})
  }else send('ready')
  setInterval(()=>{
   if(!busy&&!draftError&&snapshot&&!document.querySelector('dialog[open],.inline,#quickInput')&&!drag&&!subDrag&& !['INPUT','TEXTAREA'].includes(document.activeElement.tagName))operation({cmd:'view'})
  },4000)
 }catch(e){document.body.textContent='工作板加载失败，请重新登录或刷新。'+e.message}
}
