"use strict";

function terrainSurface(canvas){
  const gl=canvas.getContext('webgl',{alpha:true,antialias:true,preserveDrawingBuffer:true});
  if(!gl)return null;
  const program=gl.createProgram();
  const vertex=`attribute vec3 p;
    uniform vec2 origin,rot,tilt,viewport,uvOrigin;
    uniform float size,ground,vertical,depth,uvSize;
    varying vec2 v;
    void main(){
      vec2 d=origin+p.xy*size;
      float forward=dot(d,vec2(rot.y,rot.x));
      float up=p.z < -90000.0 ? 0.0 : (p.z-ground)*vertical;
      vec2 xy=vec2(dot(d,vec2(rot.x,-rot.y)),forward*tilt.x-up*tilt.y);
      gl_Position=vec4(2.0*xy/viewport*vec2(1.,-1.),-(forward*tilt.y+up*tilt.x)/depth,1.);
      v=uvOrigin+p.xy*uvSize;
    }`;
  for(const [type,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,
    'precision mediump float;varying vec2 v;uniform sampler2D tex;void main(){gl_FragColor=texture2D(tex,v);}']]){
    const shader=gl.createShader(type);gl.shaderSource(shader,src);gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program,shader);gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
  const loc=Object.fromEntries('origin rot tilt viewport uvOrigin size ground vertical depth uvSize'.split(' ').map(k=>[k,gl.getUniformLocation(program,k)]));
  const attr=gl.getAttribLocation(program,'p'),textures=new Map(),indices=gl.createBuffer();
  gl.enableVertexAttribArray(attr);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
  return {
    index(data){gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,data,gl.STATIC_DRAW);},
    begin(c){
      gl.viewport(0,0,canvas.width,canvas.height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.uniform2f(loc.rot,c.c,c.s);gl.uniform2f(loc.tilt,c.cp,c.sp);gl.uniform2f(loc.viewport,c.w,c.h);
      const vertical=c.gain*c.scale/c.metres;
      gl.uniform1f(loc.ground,c.ground);gl.uniform1f(loc.vertical,vertical);gl.uniform1f(loc.depth,4*(c.w+c.h+16000*vertical));
    },
    draw(mesh,img,cam,count){
      if(!mesh.buffer){
        mesh.buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,mesh.buffer);gl.bufferData(gl.ARRAY_BUFFER,mesh.data,gl.STATIC_DRAW);
      }else gl.bindBuffer(gl.ARRAY_BUFFER,mesh.buffer);
      gl.vertexAttribPointer(attr,3,gl.FLOAT,false,0,0);
      if(!textures.has(img.image)){
        const tex=gl.createTexture();textures.set(img.image,tex);gl.bindTexture(gl.TEXTURE_2D,tex);
        for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.LINEAR);
        for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img.image);
      }else gl.bindTexture(gl.TEXTURE_2D,textures.get(img.image));
      gl.uniform2f(loc.origin,(mesh.x-cam.x)*cam.scale,(mesh.y-cam.y)*cam.scale);
      gl.uniform1f(loc.size,mesh.size*cam.scale);
      gl.uniform2f(loc.uvOrigin,img.u,img.v);gl.uniform1f(loc.uvSize,img.size);
      gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_SHORT,0);
    },
    dropMesh(mesh){if(mesh.buffer)gl.deleteBuffer(mesh.buffer);},
    dropImage(img){if(textures.has(img)){gl.deleteTexture(textures.get(img));textures.delete(img);}},
    close(){gl.deleteProgram(program);gl.deleteBuffer(indices);for(const t of textures.values())gl.deleteTexture(t);
      gl.getExtension('WEBGL_lose_context')?.loseContext();}
  };
}

function softwareTile(ctx,mesh,img,cam,slices){
  const at=(u,v)=>{
    const i=Math.round(v*mesh.res)*(mesh.res+1)+Math.round(u*mesh.res);
    const z=mesh.data[3*i+2];
    return cam.project(mesh.x+u*mesh.size,mesh.y+v*mesh.size,z < -90000?cam.ground:z);
  };
  const step=1/slices,points=[];
  for(let y=0;y<=slices;y++)for(let x=0;x<=slices;x++)points.push(at(x*step,y*step));
  const triangles=[];
  for(let y=0;y<slices;y++)for(let x=0;x<slices;x++){
    const i=y*(slices+1)+x,a=points[i],b=points[i+1],c=points[i+slices+1],d=points[i+slices+2];
    triangles.push([a,b,c,x,y,1],[d,c,b,x+1,y+1,-1]);
  }
  triangles.sort((a,b)=>(a[0][2]+a[1][2]+a[2][2])-(b[0][2]+b[1][2]+b[2][2]));
  const pixels=img.image.width*img.size*step;
  for(const [a,b,c,x,y,dir] of triangles){
    ctx.save();ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.lineTo(c[0],c[1]);ctx.closePath();ctx.clip();
    ctx.transform((b[0]-a[0])*dir,(b[1]-a[1])*dir,(c[0]-a[0])*dir,(c[1]-a[1])*dir,a[0],a[1]);
    const offset=dir===1?0:-1;
    ctx.drawImage(img.image,img.u*img.image.width+(x+offset)*pixels,img.v*img.image.height+(y+offset)*pixels,pixels,pixels,offset,offset,1,1);
    ctx.restore();
  }
}

function openTerrainFallback(owner,reason){
  const dialog=$('terrainView'),stage=$('terrainStage');if(dialog.open)return;
  const map=owner.map,origin=map.project(map.getCenter(),0);
  const cam=new TerrainCamera(origin.x/256,origin.y/256,map.getZoom());
  const canvas=document.createElement('canvas');canvas.id='terrainSurface';$('terrainSurface').replaceWith(canvas);
  const gpu=terrainSurface(canvas),flat=gpu?null:canvas.getContext('2d'),overlay=$('terrainRoute'),ctx=overlay.getContext('2d');
  const res=gpu?16:8,indices=[];
  for(let y=0;y<res;y++)for(let x=0;x<res;x++){
    const n=y*(res+1)+x;indices.push(n,n+1,n+res+1,n+res+2,n+res+1,n+1);
  }
  gpu?.index(new Uint16Array(indices));
  const events=new AbortController(),signal=events.signal,meshes=new Map();
  const online=$('mapOnline').checked;
  let frame=0,retry=0,active=true,terrainVersion=0,haveGround=false,margin=64;
  const schedule=()=>{if(active&&!frame)frame=requestAnimationFrame(draw);};
  const store=new TerrainTileStore(owner,online,t=>{if(t.provider==='terrain')terrainVersion++;schedule();},img=>gpu?.dropImage(img));
  const placeholder=document.createElement('canvas');placeholder.width=placeholder.height=256;
  const grid=placeholder.getContext('2d');grid.fillStyle='#becbc2';grid.fillRect(0,0,256,256);grid.strokeStyle='#a8bbae';grid.strokeRect(0,0,256,256);
  const blank={image:placeholder,u:0,v:0,size:1};
  const routes=[];
  let referenceHeight=0,nearest=Infinity;
  for(const r of owner.shownRoutes||[])r.segments.forEach((line,i)=>{
    const points=line.map(([lat,lng,z])=>{
      const p=map.project([lat,lng],0),x=p.x/256,y=p.y/256;
      const d=Math.hypot(x+Math.round(cam.x-x)-cam.x,y-cam.y);
      if(Number.isFinite(z)&&d<nearest){referenceHeight=z;nearest=d;}
      return {x,y,z};
    });
    routes.push({points,mode:r.modes?.[i]||'walk'});
  });
  cam.ground=referenceHeight;
  const demLevel=()=>terrainClamp(Math.round(cam.z)-2,0,15);
  function heightAt(x,y){
    const z=demLevel(),n=2**z,tx=Math.floor(x*n),ty=Math.floor(y*n);
    return terrainHeight(store.get(terrainTile('terrain',z,tx,ty)),x*n-tx,y*n-ty);
  }
  const mode=$('terrainMode');mode.value='ground';mode.addEventListener('change',schedule,{signal});
  const drawPhotos=terrainPhotos(owner,cam,heightAt,schedule,signal);
  const nav=terrainNavigation(stage,cam,heightAt,schedule,signal);
  function meshFor(t){
    const key=t.worldX+'/'+t.y+'/'+t.z,old=meshes.get(key);
    if(old&&old.version===terrainVersion)return old;
    if(old)gpu?.dropMesh(old);
    const size=2**-t.z,m={key,x:t.worldX*size,y:t.y*size,size,res,version:terrainVersion,data:new Float32Array((res+1)**2*3),relief:0};
    let i=0;
    for(let j=0;j<=res;j++)for(let k=0;k<=res;k++){
      const u=k/res,v=j/res,h=heightAt(m.x+u*size,m.y+v*size);
      m.data[i++]=u;m.data[i++]=v;m.data[i++]=h??-99999;
      if(h!==null)m.relief=Math.max(m.relief,Math.abs(h-cam.ground));
    }
    meshes.set(key,m);return m;
  }
  function draw(now){
    frame=0;clearTimeout(retry);
    const W=stage.clientWidth,H=stage.clientHeight;if(!W||!H)return;
    cam.update(W,H);nav.tick(now);cam.update(W,H);
    const centerHeight=heightAt(cam.x,cam.y);
    if(centerHeight!==null&&!nav.moving()){
      if(!haveGround)cam.ground=centerHeight;
      else{const diff=centerHeight-cam.ground;cam.ground+=Math.abs(diff)<.25?diff:diff*.22;if(Math.abs(diff)>=.25)schedule();}
      haveGround=true;
    }
    const visible=cam.tiles(margin),requests=[],labels=new Map(),dem=new Map();
    for(const t of visible){
      if(!store.fallback(t))requests.push(terrainParent(t,2));
      const d=terrainParent(t,t.z-demLevel(),'terrain');dem.set(d.key,d);
      const l=terrainParent(t,Math.max(0,t.z-14),'labels'),worldX=Math.floor(t.worldX/2**(t.z-l.z));
      labels.set(l.key+'/'+worldX,{...l,worldX});
    }
    store.want([...requests,...dem.values(),...visible,...labels.values()]);
    const dpr=Math.min(devicePixelRatio||1,gpu?2:1.5);
    for(const c of [canvas,overlay]){
      if(c.width!==Math.round(W*dpr)||c.height!==Math.round(H*dpr)){c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);}
    }
    if(gpu)gpu.begin(cam);else{flat.setTransform(dpr,0,0,dpr,0,0);flat.clearRect(0,0,W,H);}
    const used=new Set();let imageCount=0,detailCount=0,relief=0;
    if(!gpu)visible.sort((a,b)=>((a.worldX-b.worldX)*cam.s+(a.y-b.y)*cam.c));
    for(const t of visible){
      const m=meshFor(t),img=store.fallback(t);used.add(m.key);if(img)imageCount++;
      if(img?.size===1)detailCount++;
      relief=Math.max(relief,m.relief);
      if(gpu)gpu.draw(m,img||blank,cam,indices.length);
      else softwareTile(flat,m,img||blank,cam,nav.moving()?2:4);
    }
    for(const [key,m] of meshes)if(!used.has(key)){gpu?.dropMesh(m);meshes.delete(key);}
    const nextMargin=terrainClamp(Math.ceil(relief*cam.gain*cam.scale/cam.metres*cam.sp/64)*64,64,H);
    if(nextMargin!==margin){margin=nextMargin;schedule();}
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
    const names=[];
    for(const t of labels.values())for(const [rank,name,u,v] of store.get(t)||[]){
      const wx=(t.worldX+u)/2**t.z,wy=(t.y+v)/2**t.z,[x,y]=cam.project(wx,wy,heightAt(wx,wy)??cam.ground);
      if(x>=0&&x<=W&&y>=0&&y<=H)names.push({rank,name,x,y});
    }
    drawMapNames(ctx,names.sort((a,b)=>a.rank-b.rank));
    let low=Infinity,high=-Infinity,seen=false;
    ctx.lineCap=ctx.lineJoin='round';
    for(const path of routes){
      ctx.beginPath();
      let prev=null;
      for(const p of path.points){
        const wx=p.x+Math.round(cam.x-p.x);
        const [x,y]=cam.project(wx,p.y,(mode.value==='gpx'?p.z:null)??heightAt(wx,p.y)??cam.ground);
        if(!prev||Math.abs(wx-prev.wx)>.5)ctx.moveTo(x,y);else ctx.lineTo(x,y);
        if(path.points.length===1)ctx.lineTo(x+.1,y);
        if(x>=0&&x<=W&&y>=0&&y<=H){seen=true;if(Number.isFinite(p.z)){low=Math.min(low,p.z);high=Math.max(high,p.z);}}
        prev={wx};
      }
      ctx.setLineDash(path.mode==='suspect'?[6,5]:[]);ctx.strokeStyle='#18332f';ctx.lineWidth=6;ctx.stroke();
      ctx.strokeStyle=(motionStyles[path.mode]||motionStyles.walk).color;ctx.lineWidth=3.3;ctx.stroke();
    }
    drawPhotos(margin,terrainVersion);
    const failed=store.failed.size>0;
    const groundText=!online?'离线平面':centerHeight!==null?'实景地形':store.failed.has(terrainTile('terrain',demLevel(),Math.floor(cam.x*2**demLevel()),Math.floor(cam.y*2**demLevel())).key)?'地形不可用，使用平面贴图':'地形载入中';
    let imagery='';
    if(online&&imageCount<visible.length)imagery=failed?'部分影像不可用':'影像载入中';
    else if(online&&detailCount<visible.length)imagery=failed?'部分区域使用概览影像':'高清影像载入中';
    stage.dataset.loading=String(online&&(!!imagery||centerHeight===null));
    const message=['兼容视图',groundText,imagery,
      low!==Infinity?'GPX 海拔 '+Math.round(low)+'–'+Math.round(high)+' m':seen?'轨迹按地面显示':''].filter(Boolean).join(' · ');
    if($('terrainStatus').textContent!==message)$('terrainStatus').textContent=message;
    if(failed){$('terrainStatus').title=store.lastError||'';retry=setTimeout(schedule,30000);}
  }
  $('terrainGain').value='1';$('terrainLegend').innerHTML=motionLegend(owner.shownRoutes||[]);
  $('terrainCredit').innerHTML=(online?'<a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md" target="_blank" rel="noopener">高程 © Mapzen 及数据提供方</a> · 影像 © Esri、Vantor、Earthstar Geographics 及 GIS 用户社区 · 地名 © OpenStreetMap · ':'')+
    '<span class="terrain-hint">左键平移 · 右键或 Shift＋拖动旋转 / 俯仰 · 滚轮缩放</span>';
  $('terrainReset').addEventListener('click',()=>{nav.reset();cam.reset();cam.ground=referenceHeight;haveGround=false;$('terrainGain').value='1';schedule();},{signal});
  $('terrainGain').addEventListener('change',e=>{cam.gain=Number(e.target.value);schedule();},{signal});
  $('terrainClose').addEventListener('click',()=>dialog.close(),{signal});
  $('terrainCapture').addEventListener('click',guarded(()=>openMapCapture(owner,owner.shownRoutes||[],stage)),{signal});
  const observer=new ResizeObserver(schedule);observer.observe(stage);
  dialog.addEventListener('close',()=>{
    active=false;events.abort();observer.disconnect();cancelAnimationFrame(frame);clearTimeout(retry);store.close();
    for(const m of meshes.values())gpu?.dropMesh(m);gpu?.close();
  },{once:true});
  $('terrainStatus').title=reason;dialog.showModal();stage.focus();cam.update(stage.clientWidth,stage.clientHeight);schedule();
}
