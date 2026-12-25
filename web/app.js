import {openAlignment,refreshAlignment} from './alignment.js'
import {Scope} from './renderer.js'
import {brain,charts,meters,time,num,GREEN,RED} from './charts.js'

const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s))
const icons={
  pause:'M6 5h4v14H6z M14 5h4v14h-4z',play:'M6 4l13 8-13 8z',
  step:'M5 5l11 7-11 7z M19 5v14',down:'M5 9l7 7 7-7',plus:'M12 5v14M5 12h14',minus:'M5 12h14',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2',
  save:'M4 3h13l4 4v13H3V3zM7 3v6h9V3M7 20v-7h10v7',close:'M5 5l14 14M5 19L19 5',
  expand:'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',shrink:'M10 4v6H4M14 4v6h6M20 14h-6v6M4 14h6v6',
  eye:'M2 12Q12-4 22 12Q12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  path:'M5 19C16 21 1 3 12 6Q18 7 19 14M16 12l3 3 2-4M7 19a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  palette:'M13 21a9 9 0 1 1 7-13c3 6-2 8-5 7-4-1 3 6-2 6M7 11h.5M10 7h.5M15 8h.5M17 11h.5',
  fit:'M5 9V5h4M15 5h4v4M19 15v4h-4M9 19H5v-4M8 12h8M12 8v8',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v6l3 2',
  export:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',import:'M12 16V4M7 9l5-5 5 5M4 15v5h16v-5',
  focus:'M5 12a7 7 0 1 1 14 0 7 7 0 1 1-14 0M12 2v5M12 17v5M2 12h5M17 12h5M12 12h.01',
  reset:'M3 11a9 9 0 1 1 2 7M3 5v6h6',help:'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0M9 9a3 3 0 1 1 5 2l-2 2v1M12 17h.01',
  power:'M12 3v9M6 6a9 9 0 1 0 12 0'
}
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[k]}"/></svg>`
all('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)))
const set=(id,v)=>{const el=$('#'+id);if(el.textContent!==String(v))el.textContent=v}
let toastTimer
function notice(value){
  clearTimeout(toastTimer);set('toast',value);$('#toast').hidden=false
  toastTimer=setTimeout(()=>$('#toast').hidden=true,3100)
}
function message(value){
  $('#loading').hidden=false;$('#loading b').textContent=value
}
const scope=new Scope(select,notice)
let latest,frame,series=[],tab='overview',lastUI=0,selection=0,revision=-1,ws,closed=false,oldWarn=''
let timer=0,lapseState=null
let replay=false,buffer=[],bytes=0,playingBefore=false,slideTs=0,replayIndex=0
let lastTrail=0,lastChart='',lastAgent=null,draws=0,fps=0,fpsStart=performance.now(),lastDeath=0

async function api(cmd,fields={}){
  const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd,...fields})})
  const result=await r.json()
  if(!r.ok)throw Error(result.error||'操作失败')
  return result
}
window.addEventListener('unhandledrejection',e=>{notice(e.reason.message||String(e.reason));console.error(e.reason)})
window.addEventListener('resize',()=>{lastChart='';lastUI=0})
function connect(){
  if(closed)return
  const socket=ws=new WebSocket('ws://'+location.host+'/ws')
  let initial=true
  ws.binaryType='arraybuffer'
  function pull(){
    if(socket!==ws||socket.readyState!==1)return
    const same=!initial&&latest?.m.pause&&selection===(latest.m.detail?.uid||0)?latest.m.token:null
    socket.send(JSON.stringify({id:selection,since:initial?-1:(series.at(-1)?.[0]??-1),rev:initial?-1:revision,same}))
  }
  ws.onopen=pull
  ws.onclose=()=>{
    if(closed)return
    message('等待本地引擎重新连接…')
    setTimeout(connect,1600)
  }
  ws.onmessage=e=>{
    const start=performance.now()
    try{
      if(!e.data.byteLength){if(latest&&!replay&&(!lastUI||!lastChart)){show(latest,true)}return}
      const n=new DataView(e.data).getUint32(0,true)
      const m=JSON.parse(new TextDecoder().decode(new Uint8Array(e.data,4,n)))
      const f={m,a:new Float32Array(e.data,n+4),u:new Uint32Array(e.data,n+4),bytes:e.data.byteLength}
      $('#loading').hidden=true
      if(initial||!latest||revision!==m.run||m.step<latest.m.step){
        initial=false
        series=[];stopReplay();replay=false;buffer=[];bytes=0;selection=0;lastAgent=null;lastDeath=0
        lastChart='';scope.reset(f);revision=m.run
        changeTab('overview');initConfig(m)
      }
      if(m.warn&&m.warn!==oldWarn){oldWarn=m.warn;notice(m.warn)}
      series.push(...m.history);if(series.length>1200)series.splice(0,series.length-1200)
      m.history=[]
      const firstFrame=!latest
      latest=f
      if(firstFrame)followProfileLink()
      if(!replay){
        if(!buffer.length||(m.step!==buffer.at(-1).m.step && start-slideTs>=150)){
          buffer.push(f);bytes+=f.bytes;slideTs=start
          while(buffer.length>600||bytes>64*1024*1024&&buffer.length>2)bytes-=buffer.shift().bytes
        }
        show(f,m.pause||!lastUI)
      }
    }finally{
      const wait=document.hidden?650:latest?.m.pause?80:latest?.a.length>400000?66:1000/34
      setTimeout(pull,Math.max(0,wait-(performance.now()-start)))
    }
  }
}
function show(f,force=false){
  frame=f;scope.f=f
  const m=f.m,d=m.detail
  if(selection&&!replay){
    if(d&&d.uid===selection){
      lastAgent=d
      if(m.step!==lastTrail){
        scope.trail.push(d.s.slice(0,2));lastTrail=m.step
        if(scope.trail.length>84)scope.trail.shift()
      }
    }else if(scope.locate(selection)<0&&m.step>lastDeath+2){
      notice('个体 #'+selection+' 已死亡')
      lastDeath=m.step;selection=0;scope.follow(0)
      $('#target').hidden=true;lastUI=0
    }
  }
  scope.draw()
  const now=performance.now()
  draws++
  if(now-fpsStart>1000){fps=Math.round(draws*1000/(now-fpsStart));draws=0;fpsStart=now}
  if(force||replay||now-lastUI>145){
    lastUI=now
    update(m)
  }
}
function update(m){
  const sec=m.step/60,hist=replay?series.filter(r=>r[0]<=m.step):series
  const row=hist.at(-1)||[],d=m.detail
  const key=[m.run,tab,row[0],scope.film,$('#window').value,innerWidth,innerHeight].join(',')
  if(key!==lastChart){charts(hist,scope.film);lastChart=key}
  set('clock',time(sec))
  set('live',replay?'回放中':m.pause?'已暂停':'演化中')
  $('#pulse').classList.toggle('off',replay||m.pause)
  $('#play').innerHTML=icon(m.pause&&!replay?'play':'pause')
  $('#filmPlay').innerHTML=icon(m.pause?'play':'pause')
  $('#replayPlay').hidden=!replay
  $('#speed').value=String(m.rate)
  set('green',num(m.pop[0]));set('red',num(m.pop[1]))
  const total=m.pop[0]+m.pop[1]
  set('total',num(total))
  const extinct=m.interventions?.findLast(item=>item[1]==='extinct')
  const outcome=$('#outcome')
  outcome.hidden=!!(m.pop[0]&&m.pop[1])||m.config.rescue||!extinct
  if(!outcome.hidden){
    const who=total?(m.pop[0]?'生产者存活，消费者灭绝':'消费者存活，生产者灭绝'):'两个种群均已灭绝'
    outcome.innerHTML='<b>'+time(extinct[0]/60)+'</b>　'+who
    outcome.style.color=total?(m.pop[0]?GREEN:RED):'#f1f1f1'
  }
  if($('#groupRows'))displayGroups(m,row)
  $('.ratio div').style.width=m.pop[0]/Math.max(1,total)*100+'%'
  $('.ratio').style.opacity=total?1:0
  set('births',num(m.births));set('kills',num(m.kills));set('deaths',num(m.deaths));set('rescues',m.rescues)
  set('species',num(row[10]||0));set('connections',(row[13]||0).toFixed(1));set('gen',num(m.gen))
  set('tick','T '+num(m.step))
  set('perf',m.backend+' · '+(m.pause?'暂停':m.actual.toFixed(1)+'× · '+(fps||'—')+' FPS'))
  $('#perf').title=m.device+' · '+scope.driver+' · 实际倍率 / 显示帧率'
  set('compute',m.backend)
  if(scope.film){
    $('#film-time').innerHTML=Math.floor(sec/60)+':'+String(Math.floor(sec%60)).padStart(2,'0')+'<small>Ticks: '+m.step+'</small>'
    const holder=$('#film-picked')
    holder.hidden=!d
    if(d){
      if(!$('#filmbrain'))holder.innerHTML='<canvas id="filmbrain"></canvas><div id="filmbars"></div>'
      brain($('#filmbrain'),d,m.config.mode==='eco',false,true)
      $('#filmbars').innerHTML=meters(d,m.config)+'Generation: '+d.b[4]+'<br>Children: '+d.b[6]+'<br>Eaten: '+d.b[5]
    }
  }
  if(tab==='details'||$('#largeBrain'))inspect(d&&d.uid===selection?d:null,m.config)
  $('#target').hidden=!selection||replay
  if(selection)$('#follow').innerHTML=icon('focus')+'#'+selection
  if(tab==='settings')syncSliders(m.config)
  const seek=$('#seek')
  seek.disabled=buffer.length<2;seek.max=String(Math.max(1,buffer.length-1))
  if(!replay)seek.value=seek.max
  seek.style.setProperty('--p',(+seek.value/+seek.max*100)+'%')
  set('timelineLabel',replay?time(sec):'回放')
  set('now',replay?'返回实时':'实时')
  for(const id of ['play','step','speed','create','files'])$('#'+id).disabled=replay
  $('#settings').inert=replay
  refreshAlignment()
}
function changeTab(t){
  tab=t
  all('nav button').forEach(el=>el.classList.toggle('active',el.dataset.tab===t))
  all('.page').forEach(el=>el.hidden=el.id!==t)
  $('.pages').scrollTop=0;lastUI=0;lastChart=''
}
function select(uid){
  if(replay){notice('回放中仅可浏览画面，点击实时返回');return}
  selection=uid;lastAgent=null;scope.follow(uid);lastUI=0
  if(uid){changeTab('details');$('#target').hidden=false}
  else if(tab==='details'){changeTab('overview');$('#target').hidden=true}
}
function inspect(d,cfg){
  const dead=!d&&!selection&&lastAgent
  if(dead)d=lastAgent
  $('#no-pick').hidden=!!d;$('#specimen').hidden=!d
  if(!d)return
  const [id,k,parent,root,gen,kills,children,branch]=d.b,s=d.s,eco=cfg.mode==='eco'
  set('agentName',(k?'消费者':'生产者')+' #'+id+(dead?' · 已死亡':''))
  $('#agentName').style.color=k?RED:GREEN
  set('branch','分支 '+branch)
  $('#agentStats').innerHTML=`<span>代数<b>${gen}</b></span><span>存活<b>${s[10].toFixed(1)}s</b></span><span>子代<b>${children}</b></span>${k?`<span>捕食<b>${kills}</b></span>`:''}`
  $('#bars').innerHTML=meters(d,cfg)
  brain($('#brain'),d,eco)
  if($('#largeBrain'))brain($('#largeBrain'),d,eco,true)
  set('nodeCount',d.body[10]+' 隐藏 · '+d.edges.length+' 连接')
  const v=d.nodes
  set('acts','转向 '+v[48].toFixed(2)+'　速度 '+v[49].toFixed(2)+(eco?'　攻击 '+v[50].toFixed(2)+'　分裂 '+v[51].toFixed(2):''))
  const signals=$('#senses')
  signals.hidden=!eco||!cfg.signals
  if(!signals.hidden){
    const signed=x=>(x>=0?'+':'')+x.toFixed(2)
    signals.innerHTML='<span>通信通道</span><span>收到</span><span>发出</span>'+[0,1,2].map(i=>
      '<span>通道 '+(i+1)+'</span><span>'+signed(v[25+i])+'</span><span>'+signed(s[15+i])+'</span>').join('')
  }
  set('brainHint','24 条射线 · 正值为异类，负值为同类。线越亮，当前信号越强。'+(signals.hidden?'':'青色虚线为 80 单位的通信范围。'))
  $('#genes').innerHTML=['半径','速度上限','视距','视角','代谢','转向上限','分裂阈值','攻击','防御','变异倾向'].map((name,j)=>{
    let val=d.body[j].toFixed(2)
    if(j===3)val=Math.round(d.body[j]*180/Math.PI)+'°'
    if(j===6)val+=k?' 次':' 秒'
    if(!eco&&[4,7,8,9].includes(j))return ''
    return `<span>${name}<b>${val}</b></span>`
  }).join('')
  $('#exportGene').disabled=!!dead||replay
  set('lineCount','始祖 #'+root)
  const chip=(x,dead)=>`<button data-id="${x}" class="${x===id?'current':''}" ${dead?'disabled':''}>#${x}</button>`
  const h=d.family.slice().reverse().map(r=>chip(r[0],r[6]>0||r[0]===id&&dead)).join(' → ')
  const kids=d.children.map(i=>chip(i,false)).join(' ')
  const markup=`<div class="family">${h||'亲代记录已归档'}</div>${kids?'<p>存活子代</p><div class="family">'+kids+'</div>':''}`
  if($('#lineage').innerHTML!==markup&&!$('#lineage').matches(':hover'))$('#lineage').innerHTML=markup
}
$('#lineage').onclick=e=>{
  const id=+e.target.dataset.id
  if(id)scope.locate(id)>=0?select(id):notice('该个体已死亡')
}
function togglePause(){if(!replay&&latest)return api('pause',{value:!latest.m.pause})}
$('#play').onclick=togglePause
$('#step').onclick=()=>api('step')
$('#speed').innerHTML=[.25,.5,1,2,5,10,15,20,50,100,1000].map(n=>`<option value="${n}">${n}×</option>`).join('')
$('#speed').onchange=e=>api('speed',{value:+e.target.value})
$('#window').onchange=()=>{lastChart='';if(frame)update(frame.m)}
$('#in').onclick=()=>scope.zoom(1.35)
$('#out').onclick=()=>scope.zoom(1/1.35)
$('#fit').onclick=()=>{
  scope.track=false
  if(Math.abs(scope.z-1)<.01)scope.focus()
  else{scope.x=scope.y=scope.side*.5;scope.z=1}
  scope.draw()
}
$('#follow').onclick=()=>{scope.track=!scope.track;scope.draw()}
$('#deselect').onclick=()=>select(0)
for(const [id,key] of [['vision','vision'],['paths','paths'],['palette','branches']]){
  $('#'+id).onclick=e=>{
    scope[key]=!scope[key];e.currentTarget.classList.toggle('on',scope[key]);scope.draw()
    if(!selection&&key!=='branches')notice('选中个体后可查看'+(key==='paths'?'运动轨迹':'视觉射线'))
    $('#view-note').hidden=!scope.branches
    set('view-note','按神经网络分支着色')
  }
}
function timeLapse(){
  if(replay||!latest)return
  if(!scope.film)film()
  if(!lapseState){
    lapseState={x:scope.x,y:scope.y,z:scope.z,track:scope.track,rate:latest.m.rate}
    scope.x=scope.y=scope.side/2;scope.z=1;scope.track=false
    document.body.classList.add('lapse')
    api('speed',{value:15})
  }else{
    const {x,y,z,track,rate}=lapseState
    Object.assign(scope,{x,y,z,track})
    api('speed',{value:rate})
    lapseState=null;document.body.classList.remove('lapse')
  }
  lastChart=''
  requestAnimationFrame(()=>{scope.resize();show(latest,true)})
}
$('#timelapse').onclick=timeLapse
$('#filmPlay').onclick=togglePause
let hideControls
function revealFilmControls(){
  if(!scope.film)return
  document.body.classList.remove('quiet')
  clearTimeout(hideControls)
  hideControls=setTimeout(()=>{if(scope.film)document.body.classList.add('quiet')},2000)
}
document.addEventListener('pointermove',revealFilmControls)
function film(){
  if(replay)return
  if(lapseState)timeLapse()
  scope.film=document.body.classList.toggle('film');lastChart=''
  if(scope.film){revealFilmControls();notice('原片视图 · F 或 Esc 返回，空格暂停')}
  else document.body.classList.remove('quiet')
  requestAnimationFrame(()=>{scope.resize();if(frame)show(frame,true)})
}
$('#cinema').onclick=film;$('#back').onclick=film
for(const [name,k] of [['Green',1],['Red',-1]]){
  $('#pick'+name).onclick=()=>{
    const id=scope.hit(scope.w*.5,scope.h*.5,k)
    if(id)select(id);else notice('该种族已灭绝')
  }
  $('#add'+name).onclick=async()=>{
    const r=await api('elite',{kind:+(k<0)})
    select(r.uid);notice('已投放 #'+r.uid)
  }
}
all('nav button').forEach(el=>el.onclick=()=>changeTab(el.dataset.tab))
function stopReplay(){
  clearInterval(timer);timer=0
  $('#replayPlay').innerHTML=icon('play')
}
function autoReplay(){
  if(timer){stopReplay();return}
  if(replayIndex>=buffer.length-1)scrub(0)
  $('#replayPlay').innerHTML=icon('pause')
  timer=setInterval(()=>{
    if(!replay||replayIndex>=buffer.length-1){stopReplay();return}
    scrub(replayIndex+1)
  },160)
}
$('#replayPlay').onclick=autoReplay
function scrub(idx){
  if(!buffer.length)return
  if(!replay){
    playingBefore=!latest.m.pause;replay=true
    if(playingBefore)api('pause',{value:true})
    selection=0;scope.follow(0);scope.trail=[];lastAgent=null
    changeTab('overview')
  }
  replayIndex=Math.max(0,Math.min(idx,buffer.length-1))
  $('#seek').value=String(replayIndex)
  show(buffer[replayIndex],true)
}
function live(){
  if(!replay)return
  stopReplay();replay=false
  if(playingBefore)api('pause',{value:false})
  show(latest,true)
}
$('#seek').oninput=e=>{stopReplay();scrub(+e.target.value)}
$('#now').onclick=live
$('#rewind').onclick=()=>scrub((replay?replayIndex:buffer.length-1)-30)
document.addEventListener('keydown',e=>{
  if($('dialog[open]')||['SELECT','INPUT','TEXTAREA'].includes(e.target.tagName)||e.ctrlKey||e.metaKey)return
  const key=e.key.toLowerCase()
  if(e.key===' '){e.preventDefault();if(!e.repeat)replay?autoReplay():togglePause()}
  if(key==='escape')scope.film?film():replay?live():select(0)
  const id={v:'vision',t:'paths',f:'cinema','0':'fit','.':'step','+':'in','-':'out'}[key]
  if(key==='l')timeLapse()
  if(id)$('#'+id).click()
})

const params=[
 ['mutation','变异倍率',0,4,.05,1,'×'],['light','静止恢复效率',0,3,.05,1,'×'],
 ['metabolism','代谢消耗',.2,4,.05,1,'×'],['digestion','消化冷却',0,6,.1,1.5,' s'],
 ['fertility','分裂进度增速',.1,3,.05,1,'×'],['feeding','进食对分裂的贡献',.1,3,.05,1,'×']
]
$('#sliders').innerHTML=params.map(([k,l,min,max,step])=>`<div class="slider"><label for="${k}">${l}<b id="${k}Val"></b></label><input type="range" min="${min}" max="${max}" step="${step}" id="${k}"></div>`).join('')
function paintSlider(key,unit){
  const el=$('#'+key)
  el.style.setProperty('--p',100*(+el.value- +el.min)/(+el.max- +el.min)+'%')
  set(key+'Val',Number(el.value).toFixed(2)+unit)
}
function syncSliders(cfg){
  for(const [k,,,,,,unit] of params){
    const el=$('#'+k)
    if(!el.matches(':active')&&document.activeElement!==el){el.value=cfg[k];paintSlider(k,unit)}
  }
  for(const id of ['rescue','signals'])$('#'+id).checked=cfg[id]
  $('#sender').value=cfg.sender||'all';$('#senders').hidden=cfg.mode!=='eco'||!cfg.signals
}
function initConfig(m){
  const c=m.config
  set('scene',c.mode==='classic'?(c.profile==='trace'?'轨迹校准':c.profile?'视频开局':'原片实验'):'扩展生态')
  set('seed','SEED '+c.seed)
  $('#compareRun').hidden=!c.profile
  set('ruleDescription',c.mode==='classic'?'绿球停下恢复，存活达到阈值后分裂。红球接触即捕食，消化期间捕食无法获取能量。默认数值下初代红球进食一次即可首次分裂。':'绿球在拥挤区域恢复较慢。身体性状会遗传变异，个体可记忆、发送信号、控制攻击与分裂。')
  $('#comm').hidden=c.mode!=='eco'
  syncSliders(c)
}
for(const [k,,,,,,unit] of params){
  const el=$('#'+k)
  el.oninput=()=>paintSlider(k,unit)
  el.onchange=()=>api('config',{values:{[k]:+el.value}})
}
for(const id of ['rescue','signals'])$('#'+id).onchange=e=>api('config',{values:{[id]:e.target.checked}})
$('#sender').onchange=e=>api('config',{values:{sender:e.target.value}})
$('#defaults').onclick=async()=>{
  const c=latest.m.config,base=latest.m.profiles[c.profile]||{}
  const values=Object.fromEntries(params.map(r=>[r[0],base[r[0]]??r[5]]))
  await api('config',{values});notice('已恢复默认数值')
}
function chooseMode(mode){
  $('#newForm').dataset.mode=mode
  all('.presets button').forEach(b=>b.classList.toggle('selected',b.dataset.mode===mode))
  const v=latest.m.profiles[$('#profile').value],matched=mode==='video'
  $('#videoProfile').hidden=!matched
  for(const id of ['nGreen','nRed','nStart','nDensity'])$('#'+id).disabled=matched
  $('#nGreen').value=matched?v.green:1000
  $('#nRed').value=matched?v.red:100
  $('#capGreen').value=matched?v.cap_green:0
  $('#capRed').value=matched?v.cap_red:0
  $('#limits').open=false
  $('#nStart').value=mode==='eco'?'random':'empty'
  $('#nDensity').value=matched?'video':'1'
  $('#nSeed').value=matched?v.seed:mode==='eco'?7:314
  $('#nRescue').checked=false
  set('presetInfo',matched&&v.profile==='trace'?'从空网络开始。此演示按原片曲线筛选了分裂时使用的随机子流。按 L 看 15 倍全景，修改种子后结果会改变。':matched?'从零连接开始，默认容量为 '+v.cap_green+' 绿、'+v.cap_red+' 红。可改随机种子。按 L 以 15 倍目标速度观察全景。':mode==='eco'?'身体参数随分裂改变。个体能感知能量、拥挤程度和附近信号，决定是否攻击和分裂。':'绿球靠静止恢复，红球接触即捕食。选择空网络可观察突变如何带来移动能力。')
}
all('.presets button').forEach(b=>b.onclick=()=>chooseMode(b.dataset.mode))
all('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close())
$('#profile').onchange=()=>chooseMode('video')
function openProfile(key='trace'){
  if(!latest||replay||$('dialog[open]'))return
  $('#profile').value=key;$('#nDevice').value='auto';chooseMode('video');$('#newDialog').showModal()
}
$('#create').onclick=()=>openProfile()
function followProfileLink(){
  const match=/^#video-(trace|cycles|outcome)$/.exec(location.hash)
  if(!match||!latest)return
  openProfile(match[1])
  history.replaceState(null,'',location.pathname+location.search)
}
window.addEventListener('hashchange',followProfileLink)
$('#compareRun').onclick=()=>openAlignment(modal,()=>({m:frame.m,series,replay}),togglePause)
async function swap(cmd,p={}){
  $('dialog[open]')?.close();message('正在载入世界…')
  try{await api(cmd,p);notice(cmd==='load'?'已恢复存档，当前暂停':'已载入世界')}
  finally{$('#loading').hidden=true}
}
$('#newForm').onsubmit=e=>{
  e.preventDefault()
  const mode=e.target.dataset.mode
  const base=mode==='video'?latest.m.profiles[$('#profile').value]:{mode,green:+$('#nGreen').value,red:+$('#nRed').value,start:$('#nStart').value,density:+$('#nDensity').value}
  const config={...base,seed:+$('#nSeed').value,backend:$('#nDevice').value,rescue:$('#nRescue').checked,cap_green:+$('#capGreen').value,cap_red:+$('#capRed').value}
  const {green,red,cap_green:cg,cap_red:cr}=config
  if(green+red>100000||green+red<1){
    set('presetInfo','初始总数应为 1 至 100,000。');return
  }
  if([[green,cg],[red,cr]].some(([n,v])=>v&&(v<n||v>Math.max(750,n*10)))||(cg||Math.max(64,Math.floor(1.7*green)))+(cr||Math.max(32,red*6))>600064){
    $('#limits').open=true;set('presetInfo','容量至少为初始数量，最多为 750 和初始数量十倍中的较大值。总容量不超过 600,064。可填 0 自动计算。')
    return
  }
  swap('new',{config})
}
$('#demo').onclick=()=>swap('demo')
$('#crisis').onclick=()=>swap('crisis')
const dialog=$('#dialog')
function modal(title,html,large=false){
  set('dialogTitle',title);$('#dialogBody').innerHTML=html
  dialog.classList.toggle('large',large)
  if(!dialog.open)dialog.showModal()
}
dialog.onclose=()=>$('#dialogBody').replaceChildren()
async function files(note=''){
  const {slots}=await api('slots')
  const rows=['slot1','slot2','slot3','auto'].map((k,i)=>{
    const date=slots[k]?new Date(slots[k]).toLocaleString('zh-CN',{hour12:false}):'空'
    const name=i<3?'存档 0'+(i+1):'自动存档'
    return `<div class="slot"><div>${name}<small>${date}</small></div>
    ${i<3?`<button data-save="${k}">${slots[k]?'覆盖':'保存'}</button>`:''}
    <button data-load="${k}" ${slots[k]?'':'disabled'}>载入</button></div>`
  }).join('')
  modal('世界存档',rows+'<p>存档包含全部个体、基因组、谱系、随机状态及近期曲线。每 2 分钟自动保存，载入会替换当前世界。</p><p>'+note+'</p>')
  all('[data-save]').forEach(b=>b.onclick=async()=>{
    if(slots[b.dataset.save]&&b.textContent!=='确认覆盖'){b.textContent='确认覆盖';return}
    b.disabled=true
    const r=await api('save',{slot:b.dataset.save})
    await files('已保存至第 '+num(r.tick)+' 帧')
  })
  all('[data-load]').forEach(b=>b.onclick=()=>swap('load',{slot:b.dataset.load}))
}
$('#files').onclick=()=>files()
$('#csv').onclick=()=>location.assign('/api/data.csv')
$('#exportGene').onclick=()=>{if(selection)location.assign('/api/genome/'+selection)}
$('#importGene').onclick=()=>$('#geneFile').click()
$('#geneFile').onchange=async e=>{
  const file=e.target.files[0];e.target.value=''
  if(!file)return
  if(file.size>65536){notice('基因文件超过 64 KB');return}
  let individual
  try{individual=JSON.parse(await file.text())}catch{notice('文件不是有效的 JSON');return}
  const r=await api('import',{individual})
  select(r.uid);notice('基因已导入 · #'+r.uid)
}
$('#brainLarge').onclick=()=>{
  modal('神经网络 · #'+(selection||lastAgent?.uid),'<canvas id="largeBrain"></canvas><p>暖色连接为负权重，冷色为正权重。金色节点是恒定偏置，输入值随周围个体的种族和距离改变。</p>',true)
  if(lastAgent)brain($('#largeBrain'),lastAgent,frame.m.config.mode==='eco',true)
}
function displayGroups(m,row){
  const a=frame.a, vx=[0,0],vy=[0,0],moving=[0,0],energy=[0,0]
  for(let i=0;i<a.length;i+=12){
    const k=+(a[i+3]<0)
    energy[k]+=a[i+9]
    if(a[i+4]>.1){vx[k]+=Math.cos(a[i+2]);vy[k]+=Math.sin(a[i+2]);moving[k]++}
  }
  const data=[
    ['群体指标','生产者','消费者'],
    ['当前数量',...m.pop.map(num)],
    ['移动占比',...[0,1].map(k=>m.pop[k]?(100*moving[k]/m.pop[k]).toFixed(1)+'%':'—')],
    ['方向一致度',...[0,1].map(k=>moving[k]>1?(Math.hypot(vx[k],vy[k])/moving[k]).toFixed(3):'—')],
    ['平均能量',...[0,1].map(k=>m.pop[k]?(energy[k]/m.pop[k]).toFixed(1)+'%':'—')],
    ['平均速度',row[19]??'—',row[20]??'—'],
    ['周围个体均值',row[17]??'—',row[18]??'—'],
    ['累计分裂',...row.slice(15,17).map(num)]
  ]
  set('groupTime',time(m.step/60))
  $('#groupRows').innerHTML=data.flat().map(x=>'<span>'+x+'</span>').join('')
}
$('#groupsButton').onclick=()=>{
  modal('群体行为','<div class="heading"><h2>活动与聚集</h2><span id="groupTime"></span></div><div id="groupRows"></div><p>移动占比统计速度超过自身上限 10% 的个体。方向一致度是这些个体的单位朝向向量均值的长度，接近 1 表示多数同向，接近 0 表示方向相互抵消。相反方向的两个队伍也可能得到低分。</p><p>末三行每个仿真秒更新一次。速度单位为世界长度单位每秒，邻居数统计半径 40 内的两类个体。密集聚集、同向运动都不能单独证明协作。</p>')
  const rows=replay?series.filter(r=>r[0]<=frame.m.step):series
  displayGroups(frame.m,rows.at(-1)||[])
}
$('#eventsButton').onclick=()=>{
  const list=[...(frame.m.interventions||[]), ...frame.m.events.filter(r=>['eat','branch'].includes(r[1]))]
  .sort((a,b)=>b[0]-a[0]).map(([t,code,k,id,n])=>{
    const name=k?'消费者':'生产者'
    const label=({eat:`#${id} 捕食 #${n}`,branch:`#${id} 增加神经元 · 分支 ${n}`,
      extinct:name+' 灭绝',config:'调整环境参数',rescue:name+' 自动回补 '+n+' 个',
      elite:name+' 历史基因投放',import:'导入基因 #'+id,cpu:'切换到 CPU'})[code]
    return `<div class="slot"><small>${time(t/60)}</small><span>${label}</span></div>`
  }).join('')
  modal('近期事件',list||'<p>暂无记录</p>')
}
$('#help').onclick=()=>modal('操作说明',`<h2>观察</h2><p>拖动画布移动，滚轮缩放，点击个体跟随。左下角小地图可快速定位。回放条保存当前页面最近的采样帧，回看时暂停模拟，空格播放或暂停回放。点击「实时」返回。</p>
<h2>快捷键</h2><p>空格 暂停 / 运行　 . 单步　 0 全景 / 近景<br>V 视觉射线　 T 运动轨迹　 F 原片视图　 L 15 倍延时总览　 Esc 退出</p>
<h2>实验说明</h2><p>默认样本取自种子 314 的第 480 秒，开启灭绝回补。「视频开局」用画面估算种群参数，从空网络开始。「自由实验」可手动设定数量和密度。「种群危机」从种子 10 的第 750 秒开始，不回补。每秒 60 个物理步，每 4 步感知一次。顶部倍率为目标速度，底部显示实际速度。</p>
<p>「轨迹校准」是按原片种群曲线离线筛选的随机序列。可在「种群变化 → 本轮对照」核对变化，参考数据只用来显示和计算偏差。切换到另两个单种子样本或自由实验可观察其他结局。</p><p>新隐藏神经元会建立新分支。分支数量不代表生物学物种数量。资源上限为生产者 ${frame?.m.cap[0]}、消费者 ${frame?.m.cap[1]}。</p>
<a target='_blank' rel='noopener' href='/lessons.html'>原理演示</a>　<a target='_blank' rel='noopener' href='/reports/alignment.html'>视频曲线对照</a>　<a target='_blank' rel='noopener' href='/reports/experiments.html'>12 个世界的实验记录</a><h2>运行与关闭</h2><p>关闭网页后本地引擎仍继续。请在环境调节页「保存并停止引擎」，或回到启动窗口按 Ctrl+C。再次启动后可以载入存档。</p>`)
$('#stop').onclick=()=>{
  modal('停止本地仿真','<p>当前世界会写入自动存档。要继续实验，请再次运行启动脚本。</p><div class="bottom"><button id="cancelStop">取消</button><button id="confirmStop" class="primary">保存并停止</button></div>')
  $('#cancelStop').onclick=()=>dialog.close()
  $('#confirmStop').onclick=async()=>{
    await api('stop');closed=true;dialog.close();ws?.close();message('世界已保存 · 引擎已停止')
  }
}
connect()

