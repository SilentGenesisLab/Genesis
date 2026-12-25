import {ctx} from './renderer.js'
export const GREEN='#73ee94', RED='#ff696d'
export const num=n=>Number(n).toLocaleString('en-US')
export const time=seconds=>[Math.floor(seconds/3600),Math.floor(seconds%3600/60),Math.floor(seconds%60)].map(v=>String(v).padStart(2,'0')).join(':')
const $=s=>document.querySelector(s)

function line(c,points,color,base,film){
  if(!points.length)return
  const gradient=c.createLinearGradient(0,0,0,base)
  gradient.addColorStop(0,color+(film?'b0':'5f'))
  gradient.addColorStop(1,color+(film?'70':'02'))
  c.beginPath()
  c.moveTo(...points[0])
  for(let i=1;i<points.length;i++)c.lineTo(...points[i])
  c.lineWidth=film?1.6:1.7;c.strokeStyle=color;c.lineJoin='round'
  c.save()
  if(film){c.shadowColor=color;c.shadowBlur=8}
  c.stroke();c.restore()
  const [x,y]=points.at(-1)
  c.lineTo(x,base);c.lineTo(points[0][0],base);c.closePath();c.fillStyle=gradient;c.fill()
  if(!film){c.fillStyle=color;c.beginPath();c.arc(x,y,2.7,0,Math.PI*2);c.fill()}
}
function plot(el,data,idx){
  if(!el.clientWidth||!data.length)return
  const [c,w,h]=ctx(el)
  const left=0,base=h-21,right=w-6,xmax=right-39
  const max=Math.max(2,...data.map(r=>Math.max(r[idx],r[idx+1])))
  const unit=max>750?500:max>150?100:max>60?20:max>12?10:2
  const top=Math.ceil(max/unit)*unit
  c.font='11px Consolas, monospace';c.textAlign='right';c.textBaseline='middle'
  for(let j=0;j<=2;j++){
    const y=7+(base-7)*j/2
    c.beginPath();c.moveTo(left,y);c.lineTo(xmax,y);c.strokeStyle='#2b353b';c.lineWidth=1;c.stroke()
    c.fillStyle='#91a2aa';c.fillText((top*(1-j/2)).toString(),w-1,y)
  }
  const X=i=>left+(xmax-left)*i/Math.max(1,data.length-1)
  const Y=v=>base-v/top*(base-7)
  for(let j=0;j<2;j++)line(c,data.map((r,i)=>[X(i),Y(r[idx+j])]),j?RED:GREEN,base,false)
  for(let j=0;j<=2;j++){
    const at=Math.round((data.length-1)*j/2)
    c.textAlign=['left','center','right'][j]
    c.fillStyle='#8899a1'
    if(data.length>4||j===0)c.fillText(time(data[at][0]/60).slice(data.at(-1)[0]>=216000?0:3),X(at),h-6)
  }
  const tip=$('#tooltip')
  el.onpointermove=e=>{
    const i=Math.max(0,Math.min(data.length-1,Math.round(e.offsetX/(xmax-left)*(data.length-1))))
    const r=data[i],s=idx===3?'s':''
    tip.hidden=false
    tip.textContent=time(r[0]/60)+'\n生产者  '+r[idx]+s+'\n消费者  '+r[idx+1]+s
    tip.style.left=Math.max(8,e.clientX-154)+'px';tip.style.top=Math.max(8,e.clientY-96)+'px'
  }
  el.onpointerleave=()=>tip.hidden=true
}
export function charts(history,film){
  const lapse=film&&document.body.classList.contains('lapse')
  const data=history.slice(lapse?-61:-Number($('#window').value))
  if(!data.length)return
  if(!film){
    plot($('#population'),data,1);plot($('#ages'),data,3)
    return
  }
  const [c,w,h]=ctx($('#filmchart'))
  const panels=lapse?[3,4,1,2]:[1,2]
  const height=(h-8*(panels.length-1))/panels.length
  for(let i=0;i<panels.length;i++){
    const key=panels[i]
    c.save();c.translate(0,i*(height+8))
    c.fillStyle='#09090ab9';c.fillRect(0,0,w,height)
    c.strokeStyle='#e8eeee';c.strokeRect(.5,.5,w-1,height-1)
    const peak=Math.max(1,...(lapse?history:data).map(row=>row[key]))
    const pts=data.map((r,j)=>[3+j*(w-6)/Math.max(1,data.length-1),height-3-r[key]/peak*(height-9)])
    line(c,pts,['','#87ff85','#ff777d','#afa5ff','#f5d86c'][key],height-2,true)
    c.font='13px Consolas,monospace';c.fillStyle='black'
    c.fillRect(1,1,key>2?224:128,18);c.fillStyle='white'
    c.fillText(['','Preys ','Predators ','Preys · Avg life ','Predators · Avg life '][key]+data.at(-1)[key]+(key>2?' s':''),5,14)
    c.restore()
  }
}
export function brain(el,d,eco,large=false,film=false){
  if(!el?.clientWidth)return
  const [c,w,h]=ctx(el),xy=[],n=d.nodes
  const more=eco?32:25,outputs=eco?7:2
  const hidden=d.body[10]
  const gap=Math.max(1,(h-24)/(more-1))
  const col=large?Math.min(96,Math.max(26,w*.19)):15
  for(let j=0;j<more;j++)xy[j]=[col,12+j*gap]
  for(let j=0;j<outputs;j++)xy[j+48]=[w-col,h/2+(j-(outputs-1)/2)*Math.min(42,h/(outputs+1))]
  const layers=[]
  for(let j=0;j<hidden;j++){
    const sources=d.edges.filter(([u,v])=>v===32+j&&u>=32)
    layers.push(sources.length?1+Math.max(...sources.map(([u])=>layers[u-32])):0)
  }
  const width=(w-col*2)/(Math.max(0,...layers)+2)
  layers.forEach((l,j)=>{
    const same=layers.filter(a=>a===l).length
    const index=layers.slice(0,j).filter(a=>a===l).length
    xy[j+32]=[col+width*(l+1),h*(index+1)/(same+1)]
  })
  for(let [u,v,weight] of d.edges){
    if(!xy[u]||!xy[v])continue
    const power=Math.min(1,Math.abs(n[u]*weight))
    const color=weight<0?'#ff8999':'#98bddf'
    c.strokeStyle=film?(weight>0?'#aab0ff':'#ff9b96'):color
    c.lineWidth=(large?1.5:.75)+power*2.2;c.globalAlpha=.24+.72*power
    c.beginPath();c.moveTo(...xy[u]);c.lineTo(...xy[v]);c.stroke()
  }
  c.globalAlpha=1
  xy.forEach(([x,y],j)=>{
    let sz=large?(j<32?Math.min(5,gap*.35):5):j<32?Math.min(3,gap*.31):4
    const a=n[j]
    c.fillStyle=j===24?'#f8d887':a<-.01?'#ff8999':a>.01?'#96ebc0':'#45575f'
    if(Math.abs(a)>.2){c.shadowColor=c.fillStyle;c.shadowBlur=7}
    c.beginPath()
    if(film)c.rect(x-sz,y-sz,2*sz,2*sz)
    else c.arc(x,y,sz,0,Math.PI*2)
    c.fill();c.shadowBlur=0
    if(large){
      if(j<24&&gap<12&&j%4!==0)return
      const label=j<24?'视线 '+String(j+1).padStart(2,'0'):
        j<32?['偏置','信号 A','信号 B','信号 C','记忆 1','记忆 2','能量','密度'][j-24]:
        j<48?'H'+(j-31):['转向','速度','攻击','分裂','发送 A','发送 B','发送 C'][j-48]
      c.fillStyle='#cad8dc';c.font='11px Consolas,Microsoft YaHei';c.textAlign=j<32?'right':'left'
      c.fillText(label,x+(j<32?-10:10),y+4)
    }
  })
  if(!d.edges.length&&!film){
    c.fillStyle='#a3b6bf';c.textAlign='center';c.font='12px Microsoft YaHei'
    c.fillText('初代 · 暂无连接',w/2,h/2)
  }
}
export function meters(d,config){
  const s=d.s,pred=d.b[1]===1
  const rows=[['能量',s[4]/100,GREEN],['速度',s[3]/d.body[1],'#9fcafe'],['分裂',s[5],'#bc9dff']]
  if(pred)rows.push(['消化',s[6]/Math.max(.01,config.digestion),'#ffd280'])
  if(config.mode==='eco')rows.push(['生命',s[18],'#ff959c'])
  return rows.map(([k,v,col])=>{
    const p=Math.round(Math.max(0,Math.min(v,1))*100)
    return `<div class="meter">${k}<i><u style="width:${p}%;background:${col}"></u></i><b>${p}%</b></div>`
  }).join('')
}
