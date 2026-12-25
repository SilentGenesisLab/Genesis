import {ctx} from './renderer.js'
import {brain} from './charts.js'

const $=selector=>document.querySelector(selector)
const colors=['#9ebdff','#96f2ab','#f8bd79']
const topics=[
  {key:'energy',tag:'能量与休息',title:'为什么绿球会突然停下？',
   intro:'给绿球一个持续前进的指令，改变它静止时恢复能量的速度。看它能否再次启动。',
   control:'静止时的恢复倍率', options:['0×','1×','2×'],measure:'能量',metric:'energy',max:40,
   note:'开局能量 38，单个绿球占满本组容量。运动会消耗能量，耗尽后进入休息，恢复到 31 点才会重新移动。方向改变来自边界反射。',
   stats:f=>[['当前能量',f.energy.toFixed(1)],['移动速度',f.speed.toFixed(1)],['运动状态',f.rest?'休息':'前进'],['能量上限',100]],
   read:(f,l)=>f.rest?(l?'休息中，能量恢复到 31 就能继续前进':'恢复率为零，绿球无法重新启动'):'绿球在移动，能量随速度消耗'},
  {key:'digestion',tag:'捕食与消化',title:'吃掉六个绿球，能补充几次能量？',
   intro:'同一个红球沿直线穿过六个静止目标。调整消化冷却时间，比较捕食次数与真正获得能量的次数。',
   control:'消化冷却',options:['0 秒','1.5 秒','3 秒'],measure:'有效进食次数',metric:'fed',max:6,
   note:'红球开局能量 26，恒定向前，容量限制为 1。经典规则允许消化中的红球继续捕食。只有冷却结束后，下一次捕食才会补充能量并增加分裂进度。',
   stats:f=>[['累计捕食',f.kills],['有效进食',f.fed],['当前能量',f.energy.toFixed(1)],['冷却剩余',f.cd.toFixed(2)+' s']],
   read:f=>f.kills===6?'6 个目标全部消失，其中 '+f.fed+' 次补充了能量':f.cd>0?'消化期还剩 '+f.cd.toFixed(1)+' 秒，当前捕食不会补能':'冷却结束，下一次捕食可以补充能量'},
  {key:'vision',tag:'视觉与转向',title:'红球怎样看见并追上绿球？',
   intro:'三种教学网络面对相同的三个目标。观察 24 条视线如何触发神经元，让红球转向和加速。',
   control:'预设神经连接',options:['仅直行','视觉转向','视觉驱动'],measure:'累计捕食次数',metric:'kills',max:3,
   note:'这三组连接为手工示范。仅直行使用恒定偏置。视觉转向保留偏置，再用左右视线控制转向。视觉驱动让速度也依赖视线，目标消失后将停下。',
   stats:f=>[['命中射线',f.nodes.slice(0,24).filter(x=>x>0).length+' / 24'],['累计捕食',f.kills],['转向输出',f.nodes[48].toFixed(2)],['速度输出',f.nodes[49].toFixed(2)]],
   read:(f,l)=>l===0?'可以感知目标，但视线没有接入运动神经元':f.kills===3?(l===2?'失去目标，神经网络的速度输出回到零':'所有目标消失，偏置仍提供驱动力'):f.nodes.slice(0,24).some(x=>x>0)?'亮起的射线命中目标，网络据此调整朝向':'当前视线没有命中目标'},
  {key:'heritage',tag:'分裂与变异',title:'静止的初代怎样产生会动的后代？',
   intro:'从一颗没有神经连接的绿球开始。保持世界、初始状态和种子不变，改变子代的突变概率。',
   control:'突变倍率',options:['关闭','1×','2×'],measure:'移动个体数',metric:'active',max:128,
   note:'初代分裂进度 85%，分裂倍率 3×，容量 128。后代继承父代的网络，突变可添加连接。移动按自身速度大于 5 计数，挤压导致的位置变化不计入。',
   stats:f=>[['存活个体',f.bodies.length],['最高代数',f.gen],['有连接的个体',f.linked],['正在移动',f.active]],
   read:(f,l)=>!f.gen?'第一颗绿球正在积累分裂进度':!l?'没有突变，后代依然没有神经连接':'最高第 '+f.gen+' 代，已有 '+f.linked+' 个个体产生神经连接'}
,{key:'alarm',tag:'群体预警',title:'一个绿球发现危险，同伴该不该跑？',
   intro:'三组绿球各有一个带圈的观察者和五个接收者。红球沿其中一行前进，观察者用视觉发信，接收者只能通过信号、偏置和记忆决定速度。',
   control:'通信实验',options:['临时静音','无通信训练','通信训练'],measure:'绿球总能量',metric:'teamEnergy',max:1800,min:1200,
   note:'分工与朝向事先设定，DEAP 演化五个权重。训练目标是剩余总能量，死亡计零。临时静音沿用通信组权重。无通信组独立训练。选一个验证种子，对比是否只有受威胁的一行在移动。',
   stats:f=>[['绿球存活',f.green+' / 18'],['接收者存活',f.receivers+' / 15'],['绿球总能量',f.teamEnergy.toFixed(1)],['已被捕食',f.kills]],
   read:(f,l)=>l===0?'已关闭信号，沿用原通信网络的权重':l===1?'经过无通信训练，三组采用相同的移动策略':f.senders.some(([,x])=>x>0.1)?'金色光圈表示发出正信号，附近绿球开始移动':f.kills?'未受威胁的两组可以减少移动消耗':'蓝色圆圈标出观察者，接收者等待信号'}
]
let topic, runs, level=1, index=0, playing=false, eyes=false, seq=0, wall=0
const cache=new Map()
const timeLabel=n=>n.toFixed(1)+' s'

function button(el,text,fn){
  const b=document.createElement('button')
  b.textContent=text;b.onclick=fn;el.append(b);return b
}
function highlight(el,i){
  Array.from(el.children).forEach((b,j)=>b.setAttribute('aria-pressed',i===j?'true':'false'))
}
const nav=$('nav')
topics.forEach((topic,i)=>{
  const b=button(nav,topic.tag,()=>{location.hash=topic.key})
  const n=document.createElement('small')
  n.textContent='0'+(i+1);b.prepend(n)
})
async function prepare(){
  const token=++seq
  topic=topics.find(x=>x.key===location.hash.slice(1))||topics[0]
  const t=topic
  const alarm=t.key==='alarm'
  $('#sample').hidden=!alarm
  const id=alarm?t.key+'-'+$('#sample').value:t.key
  $('#rate').value=alarm?'0.5':'1'
  playing=false;runs=null;index=0;level=alarm?2:1
  $('#busy').hidden=false;$('#busy').textContent='正在计算三组实验…'
  $('#playbar').inert=true;$('#options').inert=true
  $('h1').textContent=t.title;$('#intro').textContent=t.intro
  $('#setting').textContent=t.control;$('#explain').textContent=t.note
  $('#measure').textContent=t.measure+'对照'
  $('#network').hidden=t.key!=='vision'
  highlight(nav,topics.indexOf(t))
  const options=$('#options');options.replaceChildren()
  t.options.forEach((text,j)=>button(options,text,()=>{level=j;draw()}))
  highlight(options,level)
  $('.readouts').innerHTML='<div><span></span><strong></strong></div>'.repeat(4)
  $('#legend').innerHTML=t.options.map((label,i)=>'<span><i style="background:'+colors[i]+'"></i>'+label+'</span>').join('')
  try{
    if(!cache.has(id)){
      const batch=await Promise.all(t.options.map(async (_,j)=>{
        const r=await fetch('/api/lesson/'+t.key+'?level='+j+(alarm?'&seed='+$('#sample').value:''))
        if(!r.ok)throw new Error('计算失败')
        return r.json()
      }))
      cache.set(id,batch)
    }
    if(seq!==token)return
    runs=cache.get(id)
    $('#playbar').inert=false;$('#options').inert=false;$('#busy').hidden=true
    $('#progress').max=runs[0].frames.length-1
    play(true)
  }catch{
    if(seq===token)$('#busy').textContent='无法获取实验数据，请检查本地引擎后刷新'
  }
}
function plot(){
  const [c,w,h]=ctx($('#plot'))
  const left=topic.min?35:26,base=h-22,right=w-8
  const min=topic.min||0
  const x=i=>left+i*(right-left)/(runs[0].frames.length-1),y=v=>base-(v-min)/(topic.max-min)*(base-12)
  c.font='11px Consolas,monospace';c.textBaseline='middle'
  for(const v of [min,(min+topic.max)/2,topic.max]){
    c.beginPath();c.moveTo(left,y(v));c.lineTo(right,y(v))
    c.strokeStyle='#304047';c.stroke();c.fillStyle='#a5b4bb';c.textAlign='right'
    c.fillText(String(v),left-5,y(v))
  }
  c.textAlign='left';c.fillText('0 s',left,h-6)
  c.textAlign='right';c.fillText(runs[0].seconds+' s',right,h-6)
  for(const i of [0,1,2].filter(i=>i!==level).concat([level])){
    c.strokeStyle=colors[i];c.globalAlpha=i===level?1:.55;c.lineWidth=i===level?2.25:1.3
    c.beginPath();runs[i].frames.forEach((f,n)=>c.lineTo(x(n),y(f[topic.metric])));c.stroke()
  }
  c.globalAlpha=1;c.lineWidth=1;c.strokeStyle='#dce9eaaf'
  c.beginPath();c.moveTo(x(index),8);c.lineTo(x(index),base);c.stroke()
  c.fillStyle=colors[level];c.beginPath();c.arc(x(index),y(runs[level].frames[index][topic.metric]),4,0,7);c.fill()
}
function paint(run,f){
  const [c,w,h]=ctx($('#surface'))
  if(w<36||h<36)return
  const group=topic.key==='heritage'||topic.key==='alarm'
  const scale=Math.min((w-20)/320,(h-25)/(group?320:150))
  const left=w/2-160*scale,top=h/2-160*scale
  c.fillStyle='#454747';c.fillRect(0,0,w,h)
  c.translate(left,top);c.scale(scale,scale)
  c.fillStyle='#6c6e6e';c.fillRect(0,0,320,320)
  for(let x=0;x<=320;x+=10){
    c.strokeStyle=x%50?'#ffffff0a':'#ffffff16';c.lineWidth=(x%50?1:2)/scale
    c.beginPath();c.moveTo(0,x);c.lineTo(320,x);c.moveTo(x,0);c.lineTo(x,320);c.stroke()
  }
  if(!group){
    c.lineWidth=2/scale;c.strokeStyle='#e4ffef9c';c.beginPath()
    for(let n=0;n<=index;n++){
      const frame=run.frames[n],p=frame.bodies[frame.main];c.lineTo(p[0],p[1])
    }
    c.stroke()
  }
  if(topic.key==='vision'){
    const [x,y,a]=f.bodies[f.main]
    for(let j=0;j<24;j++){
      const val=f.nodes[j],dist=run.body[2]*(1-Math.abs(val)),r=a+(j-11.5)*run.body[3]/23
      const u=x+dist*Math.cos(r),v=y+dist*Math.sin(r)
      c.strokeStyle=val?'#ffffdc':'#ffffff42';c.lineWidth=(val?1.7:1)/scale
      c.beginPath();c.moveTo(x,y);c.lineTo(u,v);c.stroke()
      if(val){c.fillStyle='#fffaca';c.beginPath();c.arc(u,v,2.4/scale,0,7);c.fill()}
    }
  }
  if(topic.key==='alarm'){
    for(const [i,v] of f.senders){
      const [x,y]=f.bodies[i]
      if(v>0){
        c.fillStyle='#ffd68820';c.beginPath();c.arc(x,y,80,0,7);c.fill()
        c.strokeStyle='#fdd18b94';c.lineWidth=1/scale;c.stroke()
      }
      c.strokeStyle=v>.1?'#ffd488':'#a0eeff';c.lineWidth=2/scale
      c.beginPath();c.arc(x,y,8.2,0,7);c.stroke()
    }
  }
  for(const [x,y,a,rad] of f.bodies){
    c.save();c.translate(x,y);c.rotate(a)
    const color=rad>0?'#48fe33':'#f01b38',r=Math.abs(rad)
    if(!eyes){
      c.lineWidth=r*.19;c.strokeStyle=color;c.beginPath();c.moveTo(0,0);c.lineTo(2*r,0);c.stroke()
    }
    c.beginPath();c.fillStyle=color;c.arc(0,0,r,0,7);c.fill()
    if(eyes)for(const dy of [-1,1]){
      c.beginPath();c.fillStyle='white';c.arc(.63*r,dy*.29*r,r*.295,0,7);c.fill()
      c.beginPath();c.fillStyle='#0c1718';c.arc(.69*r,dy*.29*r,r*.165,0,7);c.fill()
    }
    c.restore()
  }
}
function draw(){
  if(!runs)return
  const r=runs[level],f=r.frames[index]
  $('#progress').value=index;$('#clock').textContent=timeLabel(index/r.fps)
  $('#state').textContent=topic.tag+'　'+topic.options[level]
  $('#reading').textContent=topic.read(f,level)
  highlight($('#options'),level)
  const stats=topic.stats(f)
  document.querySelectorAll('.readouts div').forEach((el,i)=>{
    el.children[0].textContent=stats[i][0]
    el.children[1].textContent=stats[i][1]
  })
  paint(r,f);plot()
  if(topic.key==='vision')brain($('#network'),{nodes:f.nodes,edges:r.edges,body:r.body},false,true)
}
function play(on){
  if(!runs)return
  playing=on
  if(on&&index===runs[0].frames.length-1)index=0
  wall=performance.now()-1000*index/(runs[0].fps*Number($('#rate').value))
  $('#play').textContent=on?'暂停':index===runs[0].frames.length-1?'重播':'播放'
  draw()
}
function seek(n){
  if(!runs)return
  index=Math.min(runs[0].frames.length-1,Math.max(0,n));play(false)
}
function tick(ts){
  if(playing&&runs){
    const next=Math.max(0,Math.floor((ts-wall)/1000*runs[0].fps*Number($('#rate').value)))
    if(next>=runs[0].frames.length-1)seek(runs[0].frames.length-1)
    else if(next!==index){index=next;draw()}
  }
  requestAnimationFrame(tick)
}
$('#progress').oninput=e=>seek(+e.target.value)
$('#play').onclick=()=>play(!playing)
$('#rate').onchange=()=>play(playing)
$('#reset').onclick=()=>{index=0;play(true)}
$('#style').onclick=()=>{eyes=!eyes;$('#style').textContent=eyes?'显示朝向':'显示眼睛';draw()}
$('#next').onclick=()=>{location.hash=topics[(topics.indexOf(topic)+1)%topics.length].key;scrollTo(0,0)}
$('#plot').onclick=e=>{
  const margin=topic.min?35:26
  if(runs)seek(Math.round((e.offsetX-margin)/(e.target.clientWidth-margin-8)*(runs[0].frames.length-1)))
}
for(let seed=4911;seed<=4934;seed++)$('#sample').add(new Option('种子 '+seed,seed))
$('#sample').onchange=prepare
window.addEventListener('keydown',e=>{
  if(e.target.tagName==='SELECT'||e.altKey||e.ctrlKey||e.metaKey)return
  if(e.code==='Space'){e.preventDefault();play(!playing)}
  if(e.code==='ArrowRight'||e.code==='ArrowLeft'){e.preventDefault();seek(index+(e.code==='ArrowRight'?1:-1))}
})
window.addEventListener('hashchange',prepare)
window.addEventListener('resize',draw)
prepare();requestAnimationFrame(tick)
