import {parseCatalog,nextIndex} from "./contract.mjs";
const el=id=>document.getElementById(id);
const ui=Object.fromEntries(["model","product","run","sector","map","notice","field","valid","meta","lead","availability","scrub","frames","first","prev","play","next","last","speed","loop","start","end","zoomin","zoomout","resetzoom","viewport"].map(id=>[id,el(id)]));
let catalog,series,index=0,low=0,high=0,playing=false,timer,controller,requestId=0,url=null,zoom=1;
const fmt=t=>t.replace("T"," ").replace(":00Z","Z");
const fhr=f=>"F"+String(f.lead).padStart(3,"0");
const options=(e,items,selected)=>{e.replaceChildren(...items.map(([value,label])=>{const o=document.createElement("option");o.value=value;o.textContent=label;return o}));if(items.some(([v])=>v===selected))e.value=selected};
const uniq=a=>[...new Set(a)];
const clean=()=>{ui.map.hidden=true;ui.map.removeAttribute("src");if(url){URL.revokeObjectURL(url);url=null}};
function pause(){playing=false;clearTimeout(timer);ui.play.textContent="Play";ui.play.setAttribute("aria-label","Play")}
function notice(message){ui.notice.textContent=message;ui.notice.hidden=!message}
function schedule(){clearTimeout(timer);if(playing)timer=setTimeout(()=>{const next=nextIndex(index,low,high,ui.loop.checked);if(next===null){pause();return}void show(next)},Number(ui.speed.value))}
function selectSeries(preferredProduct,preferredRun){
 pause();
 const all=catalog.series.filter(s=>s.model===ui.model.value);
 const products=uniq(all.map(s=>s.product));options(ui.product,products.map(p=>[p,all.find(s=>s.product===p).label]),preferredProduct);
 const subset=all.filter(s=>s.product===ui.product.value);
 options(ui.run,uniq(subset.map(s=>s.runAt)).map(r=>[r,fmt(r)]),preferredRun);
 series=subset.find(s=>s.runAt===ui.run.value);
 const oldLead=Number(ui.lead.dataset.lead);
 low=0;high=series.frames.length-1;const chosen=series.frames.findIndex(f=>f.lead===oldLead);
 ui.scrub.max=String(high);
 options(ui.start,series.frames.map((f,i)=>[String(i),fhr(f)]),"0");
 options(ui.end,series.frames.map((f,i)=>[String(i),fhr(f)]),String(high));
 ui.frames.replaceChildren(...series.frames.map((f,i)=>{const b=document.createElement("button");b.textContent=fhr(f)+(f.status==="unavailable"?" · missing":"");b.dataset.state=f.status;b.setAttribute("aria-label",fhr(f)+(f.status==="unavailable"?" unavailable":" available"));b.onclick=()=>{pause();void show(i)};return b}));
 ui.availability.textContent=series.frames.filter(f=>f.status==="ready").length+" / "+series.frames.length+" frames ready";
 void show(chosen>=0?chosen:0);
}
async function show(i){
 if(!series||i<0||i>=series.frames.length)return;
 clearTimeout(timer);controller?.abort();controller=new AbortController();const id=++requestId;const signal=controller.signal;
 index=i;const f=series.frames[i];clean();ui.field.textContent=series.model+" · "+series.label;
 ui.valid.textContent="Initialized "+fmt(series.runAt)+" · Valid "+fmt(f.validAt);
 ui.lead.textContent=fhr(f)+" · "+fmt(f.validAt);ui.lead.dataset.lead=String(f.lead);ui.scrub.value=String(i);
 [...ui.frames.children].forEach((b,j)=>b.setAttribute("aria-current",String(i===j)));
 ui.meta.textContent=f.status==="ready"?"Native "+f.nativeResolutionKm+" km · "+(100*f.coverage).toFixed(1)+"% mapped coverage · "+f.sourceBytes.toLocaleString()+" source bytes"+(f.intervalStartAt?" · Hourly maximum interval "+fmt(f.intervalStartAt)+" – "+fmt(f.validAt):""):"This exact frame is unavailable; no substitute is displayed.";
 if(f.status!=="ready"){notice("Unavailable "+fhr(f)+": "+f.error);schedule();return}
 notice("Loading and verifying "+fhr(f)+"…");
 try{
  const resp=await fetch("./data/"+f.image,{signal,cache:"force-cache",redirect:"error"});if(!resp.ok)throw Error("HTTP "+resp.status);
  const length=Number(resp.headers.get("Content-Length")||0);if(length>4*1024*1024)throw Error("Image exceeds size limit");
  const body=await resp.arrayBuffer();if(body.byteLength>4*1024*1024)throw Error("Image exceeds size limit");
  const digest=[...new Uint8Array(await crypto.subtle.digest("SHA-256",body))].map(x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==f.imageSHA256)throw Error("Image integrity mismatch");
  if(id!==requestId)return;
  url=URL.createObjectURL(new Blob([body],{type:"image/png"}));
  ui.map.src=url;ui.map.alt=series.model+" "+series.label+" "+fhr(f)+", valid "+fmt(f.validAt);
  await ui.map.decode();
  if(id!==requestId)return;
  ui.map.hidden=false;notice("");
 }catch(e){if(id!==requestId||signal.aborted)return;clean();notice("Frame could not be displayed: "+e.message);pause()}
 if(id===requestId)schedule();
}
function manual(i){pause();void show(Math.max(0,Math.min(series.frames.length-1,i)))}
function changeZoom(z){zoom=Math.max(1,Math.min(3,z));ui.map.style.width=zoom===1?"min(100%, 720px)":(zoom*100)+"%";ui.map.style.maxWidth="none"}
for(const id of ["first","prev","play","next","last","scrub","start","end","speed","loop","zoomin","zoomout","resetzoom","model","product","run","sector"])ui[id].disabled=true;
ui.model.onchange=()=>selectSeries(ui.product.value,ui.run.value);ui.product.onchange=()=>selectSeries(ui.product.value,ui.run.value);ui.run.onchange=()=>selectSeries(ui.product.value,ui.run.value);
ui.scrub.oninput=()=>manual(Number(ui.scrub.value));ui.first.onclick=()=>manual(low);ui.last.onclick=()=>manual(high);ui.prev.onclick=()=>manual(index-1);ui.next.onclick=()=>manual(index+1);
ui.play.onclick=()=>{if(!series)return;if(playing){pause();return}if(low===high){manual(low);return}playing=true;ui.play.textContent="Pause";ui.play.setAttribute("aria-label","Pause");if(index<low||index>=high)void show(low);else schedule()};
ui.start.onchange=()=>{pause();low=Number(ui.start.value);if(low>high){high=low;ui.end.value=String(high)}if(index<low||index>high)void show(low)};
ui.end.onchange=()=>{pause();high=Number(ui.end.value);if(high<low){low=high;ui.start.value=String(low)}if(index<low||index>high)void show(low)};
ui.speed.onchange=()=>{if(playing)schedule()};ui.zoomin.onclick=()=>changeZoom(zoom+.5);ui.zoomout.onclick=()=>changeZoom(zoom-.5);ui.resetzoom.onclick=()=>changeZoom(1);
document.addEventListener("keydown",e=>{if(!series||/INPUT|SELECT|BUTTON|TEXTAREA/.test(e.target?.tagName||""))return;if(e.key==="ArrowLeft"){e.preventDefault();manual(index-1)}if(e.key==="ArrowRight"){e.preventDefault();manual(index+1)}if(e.code==="Space"){e.preventDefault();ui.play.click()}});
(async()=>{try{const r=await fetch("./data/catalog.json",{cache:"no-store",redirect:"error"});if(!r.ok)throw Error("Archive catalog not available (HTTP "+r.status+")");const text=await r.text();if(text.length>200000)throw Error("Archive catalog exceeds size limit");catalog=parseCatalog(JSON.parse(text));options(ui.model,uniq(catalog.series.map(s=>s.model)).map(m=>[m,m]),"HRRR");options(ui.sector,[[catalog.sector.id,catalog.sector.label]],catalog.sector.id);for(const id of ["first","prev","play","next","last","scrub","start","end","speed","loop","zoomin","zoomout","resetzoom","model","product","run","sector"])ui[id].disabled=false;selectSeries("temperature",null)}catch(e){ui.field.textContent="Archive unavailable";notice(e.message)}})();
