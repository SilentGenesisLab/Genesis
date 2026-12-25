// Display-only comparison. No reference samples are sent to the simulator.
import {ctx} from './renderer.js'
import {GREEN,RED,time} from './charts.js'
const by=id=>document.getElementById(id)
const mmss=t=>time(t).slice(3)
const labels=['生产者','消费者'], colors=[GREEN,RED]
let view=null
// Match Python round() in tools/compare.py when an observation is exactly halfway.
function second(tick){
  const t=tick/60, lower=Math.floor(t)
  return t-lower===.5 ? lower+lower%2 : Math.round(t)
}
async function get(url,format='text'){
  const r=await fetch(url)
  if(!r.ok)throw Error('未能读取本机对照数据')
  return r[format]()
}
async function measure(file,count){
  const text=await get('/reports/'+file+'.csv')
  const rows=text.trim().split(/\r?\n/).slice(1).map(line=>{
    const [,tick,green,red]=line.split(',')
    return [second(+tick),+green,+red]
  })
  if(rows.length!==count||rows.some(r=>r.some(v=>!Number.isFinite(v))))throw Error('参考数据不完整')
  return rows
}
function metrics(x,y){
  const n=x.length
  if(!n)return ['—','—']
  const mean=a=>a.reduce((s,v)=>s+v,0)/n, ax=mean(x),ay=mean(y)
  let abs=0,xx=0,yy=0,xy=0
  x.forEach((v,i)=>{
    const a=v-ax,b=y[i]-ay
    abs+=Math.abs(v-y[i]);xx+=a*a;yy+=b*b;xy+=a*b
  })
  const cor=n>=3&&xx>1e-10&&yy>1e-10?(xy/Math.sqrt(xx*yy)).toFixed(3):'—'
  return [(100*abs/n).toFixed(1),cor]
}
function plot(el,observed,ref,k,cursor){
  const [c,w,h]=ctx(el)
  const l=40,r=w-19,top=10,base=h-22
  const X=t=>l+(r-l)*t/900, Y=v=>base-(base-top)*v
  c.font='11px Consolas,monospace';c.textBaseline='middle'
  c.fillStyle='#a0afb6';c.strokeStyle='#2e3c43';c.textAlign='right'
  for(const y of [0,.5,1]){
    c.beginPath();c.moveTo(l,Y(y));c.lineTo(r,Y(y));c.stroke()
    c.fillText(100*y+'%',l-7,Y(y))
  }
  c.textAlign='center'
  for(let t=0;t<=900;t+=w<460?300:150)c.fillText(mmss(t),X(t),h-7)
  const curve=(points,ink,dash)=>{
    c.beginPath();c.strokeStyle=ink;c.lineWidth=dash?1.4:2.1;c.lineJoin='round'
    c.setLineDash(dash?[5,4]:[])
    let prev=-2
    for(const row of points){
      const cmd=dash||row[0]===prev+1?'lineTo':'moveTo'
      c[cmd](X(row[0]),Y(row[k+1]));prev=row[0]
    }
    c.stroke();c.setLineDash([])
  }
  curve(ref,'#b6c6cf',true);curve(observed,colors[k],false)
  if(!cursor)return
  const [sample,local]=cursor,x=X(sample[0])
  c.beginPath();c.strokeStyle='#597079';c.lineWidth=1;c.moveTo(x,top);c.lineTo(x,base);c.stroke()
  for(const [point,color,radius] of [[sample,'#d2e0e7',5],[local,colors[k],3]]){
    c.beginPath();c.arc(x,Y(point[k+1]),radius,0,Math.PI*2)
    c.fillStyle=point===local?color:'#11191d';c.strokeStyle=color;c.lineWidth=1.6;c.fill();c.stroke()
  }
}
export async function openAlignment(modal,read,togglePause){
  const run=read().m.run
  modal('本轮与参考片对照','<p id="waitCompare">正在核对本轮的逐秒记录…</p>',true)
  const waiting=by('waitCompare')
  try{
    const [first,extra,local]=await Promise.all([
      measure('reference-curve',62),measure('interleaved',60),get('/api/populations','json')
    ])
    if(!waiting.isConnected)return
    if(run!==local.run||run!==read().m.run)throw Error('世界已切换，请重新打开对照。')
    modal('本轮与参考片对照',`<div id="runCompare">
      <div class="matchControls">
        <select id="pointSet" aria-label="原片采样点"><option value="1">60 个留出点</option><option value="0">62 个筛选点</option></select>
        <span id="matchCount"></span><button id="matchPlay" type="button"></button>
      </div>
      <div class="matchLegend"><span>本轮种群占容量比例</span><span>参考片估计</span><b id="matchTime"></b></div>
      `+labels.map((label,k)=>`<div class="matchHeading" style="color:${colors[k]}"><b>${label}</b><span id="reading${k}"></span></div>
      <canvas id="matchPlot${k}" aria-label="${label}的参考值和实测值"></canvas>`).join('')+`
      <div class="matchControls"><input id="readingIndex" type="range" aria-label="选择已到达的采样点" min="0" max="1" value="0"><button id="followReading">跟随最新</button></div>
      <table><thead><tr><th>已到达的观测点</th><th>生产者</th><th>消费者</th></tr></thead>
      <tbody><tr><td>平均绝对误差（百分点）</td><td id="mae0"></td><td id="mae1"></td></tr>
      <tr><td>相关系数</td><td id="corr0"></td><td id="corr1"></td></tr></tbody></table>
      <p id="matchNote"></p><a href="/reports/alignment.html" target="_blank" rel="noopener">查看三组预录实验和测量方法 ↗</a>
    </div>`,true)
    const root=by('runCompare')
    const data=new Map(local.rows.map(r=>[r[0]/60,r]))
    view={run,root,sets:[first,extra],data,at:null,stamp:'',read}
    const draw=()=>refreshAlignment(true)
    by('pointSet').onchange=()=>{view.at=null;draw()}
    by('matchPlay').onclick=togglePause
    by('followReading').onclick=()=>{view.at=null;draw()}
    by('readingIndex').oninput=e=>{view.at=+e.target.value;draw()}
    for(const k of [0,1]){
      const el=by('matchPlot'+k)
      const choose=e=>{
        if(!view.pairs.length)return
        const t=(e.clientX-el.getBoundingClientRect().left-40)*900/(el.clientWidth-59)
        view.at=view.pairs.reduce((a,[s],i)=>Math.abs(t-s[0])<Math.abs(t-view.pairs[a][0][0])?i:a,0)
        draw()
      }
      el.onpointerdown=choose
      el.onpointermove=e=>{if(e.buttons===1)choose(e)}
    }
    draw()
  }catch(e){
    if(waiting.isConnected)waiting.textContent=e.message
    else throw e
  }
}
export function refreshAlignment(force=false){
  if(!view)return
  if(!view.root.isConnected){view=null;return}
  const {m,series,replay}=view.read()
  if(m.run!==view.run){
    view.root.textContent='世界已切换，请重新打开对照。'
    view=null;return
  }
  const end=Math.min(900,Math.floor(m.step/60)), cap=m.cap
  const stamp=[end,m.pause,replay,innerWidth,innerHeight,m.rescues,m.added].join()
  if(!force&&stamp===view.stamp)return
  view.stamp=stamp
  for(const r of series)if(r[0]<=54000)view.data.set(r[0]/60,r)
  const observed=[]
  for(let t=0;t<=end;t++){
    const r=view.data.get(t)
    if(r)observed.push([t,r[1]/cap[0],r[2]/cap[1]])
  }
  const indexed=new Map(observed.map(r=>[r[0],r]))
  const ref=view.sets[+by('pointSet').value]
  const pairs=view.pairs=ref.filter(r=>indexed.has(r[0])).map(r=>[r,indexed.get(r[0])])
  const n=pairs.length,index=Math.min(view.at??n-1,n-1),cursor=pairs[index]
  const play=by('matchPlay')
  play.disabled=replay;play.textContent=replay?'回放中':m.pause?'继续演化':'暂停演化'
  by('matchCount').textContent=mmss(end)+' · 已对照 '+n+' / '+ref.length
  by('matchTime').textContent=cursor?mmss(cursor[0][0]):'—'
  const range=by('readingIndex')
  range.max=Math.max(1,n-1);range.value=Math.max(0,index);range.disabled=n<2
  range.style.setProperty('--p',100*range.value/range.max+'%')
  by('followReading').disabled=view.at===null
  for(const k of [0,1]){
    const [mae,corr]=metrics(pairs.map(p=>p[1][k+1]),pairs.map(p=>p[0][k+1]))
    by('mae'+k).textContent=mae;by('corr'+k).textContent=corr
    by('reading'+k).textContent=cursor?(cursor[1][k+1]*100).toFixed(1)+'%　参考约 '+(cursor[0][k+1]*100).toFixed(1)+'%':'尚未到达采样点'
    plot(by('matchPlot'+k),observed,ref,k,cursor)
  }
  by('matchNote').textContent='本轮种子 '+m.config.seed+'，容量 '+cap.join(' / ')+'。'+(m.config.profile==='trace'?'已使用离线筛选的随机子流。':'')+
    '只比较前 15 分钟已有的整秒记录。'+(observed.length<end+1?'存档缺失的早期数据已排除。':'')+
    '样本不足或种群占比恒定时，相关系数留空。两组采样来自同一视频。'
}
