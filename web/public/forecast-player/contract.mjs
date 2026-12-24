const models=["HRRR","RRFS","REFS"];
const expected={temperature:["K","deterministic"],reflectivity:["dBZ","deterministic"],refc40:["%","neighborhood_probability"],uh75:["%","neighborhood_probability"]};
const hash=/^[0-9a-f]{64}$/;
const safe=/^assets\/[a-z0-9_]+_preview\.png$/;
const allowed=(m,p)=>m==="REFS"?["refc40","uh75"].includes(p):["temperature","reflectivity"].includes(p);
const time=v=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().replace(".000Z","Z")===v;
export function parseCatalog(x){
 if(!x||x.schema!=="stormchase-forecast-player/1"||x.mode!=="archived_research"||!time(x.generatedAt)||x.sector?.crs!=="EPSG:4326"||x.sector.id!=="southeast"||JSON.stringify(x.sector.bounds)!=="[-87,28,-78,34.4]"||!Array.isArray(x.series)||!x.series.length||x.series.length>30)throw Error("Unsupported archive catalog");
 const keys=new Set();
 for(const s of x.series){
  if(!models.includes(s.model)||!allowed(s.model,s.product)||!time(s.runAt)||s.sector!==x.sector.id||typeof s.label!=="string"||!s.label||s.label.length>150||s.units!==expected[s.product][0]||s.statistic!==expected[s.product][1]||s.displayUnits!==(s.product==="temperature"?"°F":s.units)||!Array.isArray(s.frames)||!s.frames.length||s.frames.length>100)throw Error("Invalid model series");
  const k=[s.model,s.product,s.runAt,s.sector].join("|");if(keys.has(k))throw Error("Duplicate model series");keys.add(k);
  let last=-1;
  for(const f of s.frames){
   if(!Number.isInteger(f.lead)||f.lead<0||f.lead>84||f.lead<=last||!time(f.validAt)||Date.parse(f.validAt)!==Date.parse(s.runAt)+f.lead*3600000)throw Error("Forecast hour or time mismatch");
   last=f.lead;
   if(!["ready","unavailable"].includes(f.status))throw Error("Unknown frame status");
   if(f.status==="ready"){
    if(typeof f.image!=="string"||!safe.test(f.image)||!hash.test(f.imageSHA256)||!hash.test(f.sourceSHA256)||typeof f.source!=="string"||!/^https:\/\/noaa-(?:hrrr-bdp-pds|rrfs-ops-pds)\.s3\.amazonaws\.com\//.test(f.source)||!Number.isFinite(f.coverage)||f.coverage<0.97||f.coverage>1||!Number.isFinite(f.nativeResolutionKm)||f.nativeResolutionKm<=0||!Number.isInteger(f.sourceBytes)||f.sourceBytes<=0||f.sourceBytes>8388608)throw Error("Unqualified image frame");
    const expectedImage="assets/"+s.model.toLowerCase()+"_"+s.product+"_f"+String(f.lead).padStart(3,"0")+"_preview.png";
    if(f.image!==expectedImage)throw Error("Frame identity mismatch");
    if(s.product==="uh75"&&(!time(f.intervalStartAt)||Date.parse(f.validAt)-Date.parse(f.intervalStartAt)!==3600000))throw Error("UH interval mismatch");
   }else if(f.image||typeof f.error!=="string")throw Error("Invalid unavailable frame");
  }
 }
 return x;
}
export function nextIndex(index,low,high,loop){
 if(!Number.isInteger(index)||!Number.isInteger(low)||!Number.isInteger(high)||low<0||high<low||index<low||index>high)throw Error("Bad playback bounds");
 return index<high?index+1:loop?low:null;
}
