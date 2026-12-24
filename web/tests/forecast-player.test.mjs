import {test} from "node:test";
import assert from "node:assert/strict";
import {parseCatalog,nextIndex} from "../public/forecast-player/contract.mjs";
const ready={lead:3,validAt:"2026-12-24T03:00:00Z",status:"ready",image:"assets/hrrr_temperature_f003_preview.png",imageSHA256:"a".repeat(64),sourceSHA256:"b".repeat(64),source:"https://noaa-hrrr-bdp-pds.s3.amazonaws.com/field",sourceBytes:100,coverage:1,nativeResolutionKm:3};
const c=()=>({schema:"stormchase-forecast-player/1",mode:"archived_research",generatedAt:"2026-12-24T07:00:00Z",sector:{id:"southeast",crs:"EPSG:4326",bounds:[-87,28,-78,34.4]},series:[{model:"HRRR",product:"temperature",label:"Temperature",units:"K",displayUnits:"°F",statistic:"deterministic",runAt:"2026-12-24T00:00:00Z",sector:"southeast",frames:[{...ready},{lead:4,validAt:"2026-12-24T04:00:00Z",status:"unavailable",error:"missing"}]}]});
test("real-ready and explicitly unavailable frame contract",()=>assert.equal(parseCatalog(c()).series[0].frames.length,2));
test("reject wrong times and wrong image identity",()=>{for(const patch of [{validAt:"2026-12-24T05:00:00Z"},{image:"assets/rrfs_temperature_f003_preview.png"},{image:"../x.png"},{imageSHA256:"x"}]){const v=c();Object.assign(v.series[0].frames[0],patch);assert.throws(()=>parseCatalog(v))}});
test("reject duplicate hours and image in unavailable frame",()=>{const v=c();v.series[0].frames[1]={...ready};assert.throws(()=>parseCatalog(v));const w=c();w.series[0].frames[1].image=ready.image;assert.throws(()=>parseCatalog(w))});
test("range and loop",()=>{assert.equal(nextIndex(1,1,2,true),2);assert.equal(nextIndex(2,1,2,true),1);assert.equal(nextIndex(2,1,2,false),null);assert.throws(()=>nextIndex(0,1,2,true))});
