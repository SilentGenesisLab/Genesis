const TAU=Math.PI*2, $=s=>document.querySelector(s)
const vs=`#version 300 es
precision highp float;
layout(location=0) in vec4 body;
layout(location=1) in vec4 motion;
layout(location=2) in vec3 lineage;
uniform vec2 resolution,center;
uniform float scale;
out vec2 loc;
flat out vec4 m;
flat out vec3 dna;
flat out float kind;
flat out float radius;
void main(){
  vec2 corner=vec2((gl_VertexID==0||gl_VertexID==2)?-1.:1.,(gl_VertexID<2)?-1.:1.);
  loc=corner*vec2(2.6,2.0);
  m=motion;dna=lineage;kind=sign(body.w);
  radius=max(1.15,abs(body.w)*scale);
  float t=body.z, c=cos(t), s=sin(t);
  vec2 d=(body.xy-center)*scale + mat2(c,s,-s,c)*loc*radius;
  gl_Position=vec4(d/resolution*vec2(2.,-2.),0,1);
}`
const fs=`#version 300 es
precision highp float;
in vec2 loc;
flat in vec4 m;
flat in vec3 dna;
flat in float kind;
flat in float radius;
uniform bool film,branches;
out vec4 color;
float disk(float d,float r,float aa){return 1.-smoothstep(r-aa,r+aa,d);}
void main(){
  float v=clamp(m.x,0.,1.), k=m.w;
  vec2 p=loc/vec2(1.+.54*v,1.-.29*v);
  p.y*=1.+max(0.,-p.x)*.19*v;
  float d=length(p);
  if(d>1.65)discard;
  float aa=clamp(.64/radius,.014,.3);
  vec3 base=kind>0.?vec3(.12,1.,.32):vec3(1.,.12,.18);
  if(film)base=kind>0.?vec3(.02,1.,.03):vec3(1.,.01,.09);
  if(branches)base=.56+.42*cos(vec3(0.,2.094,4.188)+dna.x*2.39996);
  float shell=disk(d,1.,aa+.045);
  float shine=exp(-3.5*dot(p+vec2(.10,.18),p+vec2(.10,.18)));
  vec3 rgb=base*(.47+.47*(1.-smoothstep(.22,1.05,d))+.1*shine)+.18*shine;
  if(film){
    rgb=base*(.20+.72*exp(-3.*d*d));
    shell=disk(d,.93,aa+.19);
  }else{
    rgb+=base*.41*exp(-260.*(d-.94)*(d-.94))+.17*k;
    rgb+=.18*exp(-70.*dot(p+vec2(.4,.55),p+vec2(.4,.55)));
    rgb*=.84+.16*clamp(dna.y/90.,0.,1.);
  }
  float a=clamp(shell*(film?.8:.97)+(.12+.16*k)*exp(-5.*max(0.,d-.93)),0.,1.);
  if(radius>1.8){
    float side=p.y<0.?-1.:1.;
    vec2 eye=p-vec2(.56,.323*side);
    float ball=disk(length(eye),.305,aa*.82);
    vec2 gaze=vec2(cos(m.y),sin(m.y))*m.z;
    vec2 pup=eye-(.092*gaze+vec2(.048,-.017*side));
    float pupil=disk(length(pup),.135+.057*m.z,aa*.70);
    vec3 iris=mix(vec3(.985,1.,1.),vec3(.018,.038,.042),pupil);
    if(radius>9.)iris+=.96*disk(length(pup-vec2(.031,-.057)),.042,aa*.7);
    rgb=mix(rgb,iris,ball);
    a=max(a,ball);
  }
  color=vec4(rgb*a,a);
}`
function createGL(canvas){
  const gl=canvas.getContext('webgl2',{alpha:true,antialias:false,premultipliedAlpha:true})
  if(!gl)return null
  function shader(type,src){
    const sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh)
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh))
    return sh
  }
  const prog=gl.createProgram()
  gl.attachShader(prog,shader(gl.VERTEX_SHADER,vs));gl.attachShader(prog,shader(gl.FRAGMENT_SHADER,fs));gl.linkProgram(prog)
  if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
  gl.useProgram(prog)
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
  for(let i=0;i<3;i++){
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===2?3:4,gl.FLOAT,false,48,i*16);gl.vertexAttribDivisor(i,1)
  }
  const uni={}
  for(const k of ['resolution','center','scale','film','branches'])uni[k]=gl.getUniformLocation(prog,k)
  gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
  let cache
  return (f,cam)=>{
    gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT)
    if(f!==cache){gl.bufferData(gl.ARRAY_BUFFER,f.a,gl.DYNAMIC_DRAW);cache=f}
    gl.uniform2f(uni.center,cam.x,cam.y);gl.uniform2f(uni.resolution,cam.w,cam.h);gl.uniform1f(uni.scale,cam.scale)
    gl.uniform1i(uni.film,cam.film);gl.uniform1i(uni.branches,cam.branches)
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,f.a.length/12)
  }
}
function fallback(canvas){
  const c=canvas.getContext('2d')
  return ({a},cam)=>{
    c.setTransform(cam.dpr,0,0,cam.dpr,0,0);c.clearRect(0,0,cam.w,cam.h)
    for(let i=0;i<a.length;i+=12){
      const x=cam.sx(a[i]),y=cam.sy(a[i+1]),r=Math.max(.9,Math.abs(a[i+3])*cam.scale)
      if(x<-r*2||x>cam.w+r*2||y<-r*2||y>cam.h+r*2)continue
      const color=cam.branches?'hsl('+(a[i+8]*137.5)+' 87% 60%)':a[i+3]>0?'#29da5e':'#f63043'
      if(r<1.7){c.fillStyle=color;c.fillRect(x-1,y-1,2,2);continue}
      c.save();c.translate(x,y);c.rotate(a[i+2]);c.scale(r*(1+.47*a[i+4]),r*(1-.26*a[i+4]))
      const g=c.createRadialGradient(-.18,-.2,0,0,0,1.1)
      g.addColorStop(0,'#ffffff');g.addColorStop(.23,color);g.addColorStop(.8,color);g.addColorStop(1,'transparent')
      function dot(x,y,r,color){c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,TAU);c.fill()}
      dot(0,0,1.1,g)
      for(const side of [-1,1]){
        dot(.54,.32*side,.30,'white');dot(.59+Math.cos(a[i+5])*a[i+6]*.08,.32*side+Math.sin(a[i+5])*a[i+6]*.08,.14+.046*a[i+6],'#061a22')
      }
      c.restore()
    }
  }
}

export function ctx(el,dpr=Math.min(2,devicePixelRatio||1)){
  const w=el.clientWidth,h=el.clientHeight
  if(el.width!==Math.round(w*dpr)||el.height!==Math.round(h*dpr)){
    el.width=Math.round(w*dpr);el.height=Math.round(h*dpr)
  }
  const c=el.getContext('2d')
  c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h)
  return [c,w,h]
}
export class Scope {
  constructor(select,notice){
    Object.assign(this,{select,notice,x:0,y:0,z:1,side:0,w:1,h:1,scale:1,film:false,branches:false,vision:true,paths:true,track:false,trail:[],id:0})
    this.stage=$('#stage');this.glcanvas=$('#world')
    this.gl=createGL(this.glcanvas)
    this.driver=this.gl?'WebGL 2':'Canvas'
    if(!this.gl)this.gl=fallback(this.glcanvas)
    this.glcanvas.addEventListener('webglcontextlost',e=>{e.preventDefault();notice('视图暂时中断，等待恢复')})
    this.glcanvas.addEventListener('webglcontextrestored',()=>{this.gl=createGL(this.glcanvas);this.draw()})
    this.setupInput()
    new ResizeObserver(()=>{this.resize();this.draw()}).observe(this.stage)
    this.resize()
  }
  resize(){
    this.w=this.stage.clientWidth;this.h=this.stage.clientHeight
    this.dpr=Math.min(2,devicePixelRatio||1)
    this.glcanvas.width=Math.round(this.w*this.dpr)
    this.glcanvas.height=Math.round(this.h*this.dpr)
    this.updateScale()
  }
  updateScale(){
    const lapse=this.film&&document.body.classList.contains('lapse')
    this.fit=Math.max(1,Math.min(this.w-22,lapse?this.h*.925:this.h-(this.film?18:64)))/(this.side||1)
    this.scale=this.fit*this.z
    this.x=Math.min(this.side,Math.max(0,this.x));this.y=Math.min(this.side,Math.max(0,this.y))
  }
  sx(x){return (x-this.x)*this.scale+this.w*.5}
  sy(y){return (y-this.y)*this.scale+this.h*.5}
  focus(kind=0){
    if(!this.f)return
    // Locate an occupied patch containing both guilds without moving the animals.
    const {a}=this.f,res=14,counts=new Float32Array(res*res*2)
    const bin=v=>Math.min(res-1,Math.floor(v/this.side*res))
    for(let i=0;i<a.length;i+=12){
      const x=bin(a[i]),y=bin(a[i+1])
      for(let xx=Math.max(0,x-1);xx<=Math.min(res-1,x+1);xx++)
        for(let yy=Math.max(0,y-1);yy<=Math.min(res-1,y+1);yy++)
          counts[2*(xx+res*yy)+(a[i+3]<0?1:0)]+=1
    }
    let best=-1,where=0
    for(let i=0;i<res*res;i++){
      const x=i%res,y=Math.floor(i/res)
      if(x<3||y<3||x>=res-3||y>=res-3)continue
      const score=(counts[i*2]+1)**.47*(counts[i*2+1]+2)**.53
      if(score>best){best=score;where=i}
    }
    this.x=(where%res+.5)*this.side/res;this.y=(Math.floor(where/res)+.5)*this.side/res
    this.z=Math.max(1.1,Math.min(45,(this.w<600?1.05:1.42)/this.fit));this.updateScale()
  }
  reset(frame){
    this.f=frame;this.side=frame.m.side;this.track=false;this.id=0;this.trail=[]
    this.x=this.y=this.side*.5;this.z=1;this.updateScale()
    if(frame.a.length>3000)this.focus()
  }
  zoom(factor,x=this.w/2,y=this.h/2){
    const before=this.scale
    this.z=Math.max(.6,Math.min(Math.max(40,16/this.fit),this.z*factor))
    this.updateScale()
    if(!this.track){
      this.x+=(x-this.w*.5)*(1/before-1/this.scale)
      this.y+=(y-this.h*.5)*(1/before-1/this.scale)
    }
    this.draw()
  }
  locate(id){
    if(!id||!this.f)return -1
    const u=this.f.u
    for(let i=11;i<u.length;i+=12)if(u[i]===id)return i-11
    return -1
  }
  follow(uid,close=true){
    if(this.id!==uid)this.trail=[]
    this.id=uid;this.track=!!uid
    if(close&&uid)this.z=Math.max(this.z,(this.w<600?2.5:3.8)/this.fit)
    this.draw()
  }
  hit(x,y,filter=0){
    if(!this.f)return 0
    let id=0,d=filter?Infinity:Math.max(13,this.scale*7.5)**2
    const {a,u}=this.f
    for(let i=0;i<a.length;i+=12){
      if(filter&&Math.sign(a[i+3])!==filter)continue
      const r=(this.sx(a[i])-x)**2+(this.sy(a[i+1])-y)**2
      if(r<d){d=r;id=u[i+11]}
    }
    return id
  }
  setupInput(){
    const o=$('#overlay'),map=$('#map'),pts=new Map()
    let start,drag=false
    o.addEventListener('wheel',e=>{e.preventDefault();this.zoom(Math.exp(-Math.min(250,Math.max(-250,e.deltaY))*.0016),e.offsetX,e.offsetY)},{passive:false})
    o.onpointerdown=e=>{
      o.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.offsetX,e.offsetY])
      start=[e.offsetX,e.offsetY];drag=pts.size>1
    }
    const dist=()=>{const [p,q]=pts.values();return Math.hypot(p[0]-q[0],p[1]-q[1])}
    o.onpointermove=e=>{
      const p=pts.get(e.pointerId)
      if(!p){o.style.cursor=this.hit(e.offsetX,e.offsetY)?'pointer':'grab';return}
      const dx=e.offsetX-p[0],dy=e.offsetY-p[1]
      if(pts.size===2){
        const d=dist()
        pts.set(e.pointerId,[e.offsetX,e.offsetY])
        if(d>1)this.zoom(dist()/d)
        return
      }
      pts.set(e.pointerId,[e.offsetX,e.offsetY])
      if(!drag&&Math.hypot(e.offsetX-start[0],e.offsetY-start[1])<4)return
      drag=true;this.track=false;this.x-=dx/this.scale;this.y-=dy/this.scale;o.style.cursor='grabbing';this.draw()
    }
    o.onpointerup=e=>{
      pts.delete(e.pointerId)
      if(!drag && !pts.size)this.select(this.hit(e.offsetX,e.offsetY))
    }
    o.onpointercancel=e=>pts.delete(e.pointerId)
    map.onpointerdown=e=>{this.track=false;this.x=e.offsetX/map.clientWidth*this.side;this.y=e.offsetY/map.clientHeight*this.side;this.draw()}
  }
  draw(){
    if(!this.f||!this.side)return
    const {a,m}=this.f
    const i=this.locate(this.id)
    if(i>=0&&this.track){this.x=a[i];this.y=a[i+1]}
    this.updateScale()
    const {w,h,scale}=this
    const [g]=ctx($('#grid'),this.dpr)
    const left=this.sx(0),top=this.sy(0),len=this.side*scale
    g.fillStyle=this.film?'#424242':'#070e12';g.fillRect(0,0,w,h)
    g.save();g.beginPath();g.rect(left,top,len,len);g.clip()
    g.fillStyle=this.film?'#6c6c6c':'#101b21';g.fillRect(0,0,w,h)
    let gap=(this.film?this.side/32:40)*scale
    if(gap<=0||!Number.isFinite(gap))return
    while(gap<19)gap*=this.film?4:5
    while(gap>116)gap/=this.film?4:5
    for(let k=0;k<2;k++){
      const step=gap*(k?(this.film?4:5):1)
      g.strokeStyle=this.film?(k?'#ffffff12':'#ffffff07'):(k?'#759ba41c':'#759ba40e')
      g.lineWidth=k?1.25:1
      g.beginPath()
      for(let x=left%step;x<w;x+=step){g.moveTo(Math.round(x)+.5,0);g.lineTo(Math.round(x)+.5,h)}
      for(let y=top%step;y<h;y+=step){g.moveTo(0,Math.round(y)+.5);g.lineTo(w,Math.round(y)+.5)}
      g.stroke()
    }
    if(!this.film){
      const vignette=g.createRadialGradient(w/2,h/2,0,w/2,h/2,Math.hypot(w,h)*.58)
      vignette.addColorStop(0,'#1b373f22');vignette.addColorStop(1,'#01090e91')
      g.fillStyle=vignette;g.fillRect(0,0,w,h)
      g.strokeStyle='#47636d';g.strokeRect(left,top,len,len)
    }
    g.restore()
    this.gl(this.f,this)
    const [c]=ctx($('#overlay'),this.dpr)
    if(!this.film){
      for(const [t,kind,x,y] of m.effects){
        const d=(m.step-t)/24
        c.globalAlpha=(1-d)*.64;c.lineWidth=1.1
        c.strokeStyle=['#89ffac','#ff8288','#ff695d'][kind]
        c.beginPath();c.arc(this.sx(x),this.sy(y),scale*(6+15*d),0,TAU);c.stroke()
      }
      c.globalAlpha=1
    }
    if(i>=0){
      const x=this.sx(a[i]),y=this.sy(a[i+1]),r=Math.abs(a[i+3])*scale
      if(this.paths&&this.trail.length){
        c.lineWidth=1.8
        for(let j=1;j<this.trail.length;j++){
          const p=this.trail[j-1],q=this.trail[j]
          c.strokeStyle=`rgba(196,241,255,${.65*j/this.trail.length})`
          c.beginPath();c.moveTo(this.sx(p[0]),this.sy(p[1]));c.lineTo(this.sx(q[0]),this.sy(q[1]));c.stroke()
        }
      }
      const d=m.detail
      if(this.vision&&d&&d.uid===this.id){
        if(!this.film&&m.config.mode==='eco'&&m.config.signals){
          c.save()
          c.setLineDash([4,6]);c.lineWidth=1.3;c.strokeStyle='#73e3de94'
          c.beginPath();c.arc(x,y,80*scale,0,TAU);c.stroke()
          c.restore()
        }
        const fov=d.body[3],step=fov/(fov>6.28?24:23)
        for(let j=0;j<24;j++){
          const t=a[i+2]+step*(j-11.5),val=d.nodes[j],range=d.body[2]*(1-Math.abs(val))*scale
          if(range<r*1.08)continue
          const u=x+Math.cos(t)*range,v=y+Math.sin(t)*range
          c.strokeStyle=this.film?'#ffffff55':val===0?'#d1eceb36':val>0?'#ffac75df':'#8ce6fbb5'
          c.lineWidth=val?1.35:.8;c.beginPath();c.moveTo(x+Math.cos(t)*r,y+Math.sin(t)*r);c.lineTo(u,v);c.stroke()
          if(val){c.fillStyle=c.strokeStyle;c.beginPath();c.arc(u,v,2.7,0,TAU);c.fill()}
        }
      }
      if(!this.film){
        c.strokeStyle='#effffc';c.lineWidth=1.7
        for(let j=0;j<4;j++){
          c.beginPath();c.arc(x,y,r*1.45+7,j*1.571+.3,j*1.571+1.27);c.stroke()
        }
      }
    }
    $('#zoom').textContent=Math.round(this.z*100)+'%'
    $('#follow').classList.toggle('on',this.track)
    if(!this.film)this.map()
  }
  map(){
    if(!$('#map').clientWidth)return
    const [c,w,h]=ctx($('#map')),a=this.f.a,f=w/this.side
    c.fillStyle='#0c171b';c.fillRect(0,0,w,h)
    const skip=12*Math.max(1,Math.floor(a.length/120000))
    for(let i=0;i<a.length;i+=skip){
      const r=a[i+3]>0?1.15:1.8
      c.fillStyle=a[i+3]>0?'#62d682b0':'#ff535b'
      c.fillRect(a[i]*f,a[i+1]*f,r,r)
    }
    c.fillStyle='#d0f5ff10';c.strokeStyle='#cfedefc9'
    const rect=[(this.x-this.w/this.scale*.5)*f,(this.y-this.h/this.scale*.5)*f,this.w/this.scale*f,this.h/this.scale*f]
    c.fillRect(...rect);c.strokeRect(...rect)
  }
}
