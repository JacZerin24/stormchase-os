import test from "node:test";
import assert from "node:assert/strict";
import {decide,tick} from "./worker.mjs";
const at = s => Date.parse("2026-12-16T"+s+"Z");
const run=(t,status="completed",conclusion="success",event="schedule")=>({id:1,head_branch:"main",event,created_at:new Date(t).toISOString(),status,conclusion});
const now=at("13:58:00");
test("no recent run means candidate",()=>assert.equal(decide([run(at("12:48:00"))],now,now).action,"dispatch_candidate"));
test("same slot native success suppresses fallback",()=>assert.equal(decide([run(at("13:49:00"))],now,now).action,"skip_success"));
test("active older job blocks fallback",()=>assert.equal(decide([run(at("12:48:00"),"queued",null)],now,now).action,"skip_active"));
test("second checkpoint belongs to preceding slot",()=>assert.equal(decide([run(at("13:59:00"))],at("14:18:00"),at("14:18:00")).action,"skip_success"));
test("already dispatched failure does not retrigger",()=>assert.equal(decide([run(at("13:59:00"),"completed","failure","workflow_dispatch")],at("14:18:00"),at("14:18:00")).action,"skip_already_dispatched"));
test("native failure permits fallback",()=>assert.equal(decide([run(at("13:49:00"),"completed","failure")],now,now).action,"dispatch_candidate"));
test("late delivery skips expired slot",()=>assert.equal(decide([],now,at("14:49:00")).action,"skip_expired_trigger"));
test("non-main run cannot suppress main slot",()=>assert.equal(decide([{...run(now),head_branch:"feature"}],now,now).action,"dispatch_candidate"));
test("dry-run cannot POST",async()=>{
  let calls=0;
  const request=async(_url,opt)=>{calls++;assert.equal(opt.method,undefined);return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));};
  const r=await tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture"},request});
  assert.equal(r.action,"dry_run_would_dispatch");assert.equal(calls,1);
});
test("enabled mode dispatches fixed main workflow once",async()=>{
  const calls=[];
  const request=async(url,opt)=>{calls.push([url,opt]);return opt.method==="POST"?new Response(null,{status:204}):new Response(JSON.stringify({total_count:0,workflow_runs:[]}));};
  const r=await tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},request});
  assert.equal(r.action,"dispatch_accepted");assert.equal(calls.length,2);
  assert.deepEqual(JSON.parse(calls[1][1].body),{ref:"main"});
  assert.match(calls[1][0],/hrrr-live-publish.yml\/dispatches$/);
});
test("API error fails closed without POST",async()=>{
  let calls=0;
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},request:async()=>{calls++;return new Response(null,{status:403});}}),/403/);
  assert.equal(calls,1);
});
test("ambiguous POST failure is not blindly retried",async()=>{
  let calls=0;
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},request:async(_u,o)=>{calls++;if(o.method==="POST")throw Error("timeout");return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));}}),/timeout/);
  assert.equal(calls,2);
});
test("truncated current slot fails closed",async()=>{
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture"},request:async()=>new Response(JSON.stringify({total_count:21,workflow_runs:Array.from({length:20},()=>run(now))}))}),/truncated/);
});

test("second trigger is read only even when dispatch explicitly enabled",async()=>{
  const late=at("14:18:00");
  const r=await tick({scheduledTime:late,clock:()=>late,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},
    request:async(_u,o)=>{assert.equal(o.method,undefined);return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));}});
  assert.equal(r.action,"observation_only");
});
test("expired trigger does not contact GitHub",async()=>{
  const r=await tick({scheduledTime:now,clock:()=>at("14:49:00"),env:{},
    request:async()=>assert.fail("Expired trigger issued a request")});
  assert.equal(r.action,"skip_expired_trigger");
});
test("same-slot GET crossing the dispatch deadline cannot POST",async()=>{
  let time=now;
  const r=await tick({scheduledTime:now,clock:()=>time,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},
    request:async(_u,o)=>{assert.equal(o.method,undefined);assert.ok(o.signal);time+=60000;return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));}});
  assert.equal(r.action,"skip_dispatch_deadline");
});
test("GET crossing into next slot cannot POST",async()=>{
  let time=now;
  const r=await tick({scheduledTime:now,clock:()=>time,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},
    request:async(_u,o)=>{assert.equal(o.method,undefined);time=at("14:48:00");return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));}});
  assert.equal(r.action,"skip_expired_trigger");
});
test("impossible total count fails closed",async()=>{
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture"},
    request:async()=>new Response(JSON.stringify({total_count:0,workflow_runs:[run(now)]}))}),/Invalid GitHub run-list/);
});

test("public dry-run works with no credentials and no POST",async()=>{
  const r=await tick({scheduledTime:now,clock:()=>now,env:{},request:async(_u,o)=>{
    assert.equal(o.method,undefined);assert.equal(o.headers.Authorization,undefined);
    return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));
  }});
  assert.equal(r.action,"dry_run_would_dispatch");
});
test("enabled mode without token makes no API call",async()=>{
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{ENABLE_DISPATCH:"true"},
    request:async()=>assert.fail("Unexpected request")}),/Missing repository-scoped/);
});
test("dry-run reports expired dispatch deadline accurately",async()=>{
  const late=now+60000;
  const r=await tick({scheduledTime:now,clock:()=>late,env:{},request:async(_u,o)=>{
    assert.equal(o.method,undefined);return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));
  }});
  assert.equal(r.action,"skip_dispatch_deadline");
});
test("2026 API receipt records run ID",async()=>{
  const r=await tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},
    request:async(_u,o)=>o.method==="POST"?new Response(JSON.stringify({workflow_run_id:123}),{status:200}):
      new Response(JSON.stringify({total_count:0,workflow_runs:[]}))});
  assert.equal(r.action,"dispatch_accepted");assert.equal(r.runId,123);
});
test("malformed 200 dispatch receipt fails without retry",async()=>{
  let calls=0;
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},
    request:async(_u,o)=>{calls++;return o.method==="POST"?new Response(JSON.stringify({}),{status:200}):
      new Response(JSON.stringify({total_count:0,workflow_runs:[]}));}}),/ambiguous/);
  assert.equal(calls,2);
});

test("GET redirects are not followed and cannot trigger POST",async()=>{
  let calls=0;
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},request:async(_u,o)=>{
    calls++;assert.equal(o.redirect,"manual");assert.equal(o.method,undefined);
    return new Response(null,{status:302,headers:{Location:"https://example.com"}});
  }}),/run-list HTTP 302/);
  assert.equal(calls,1);
});
test("POST redirect fails without forwarding credentials or retry",async()=>{
  let calls=0;
  await assert.rejects(tick({scheduledTime:now,clock:()=>now,env:{GITHUB_TOKEN:"fixture",ENABLE_DISPATCH:"true"},request:async(_u,o)=>{
    calls++;assert.equal(o.redirect,"manual");
    return o.method==="POST"?new Response(null,{status:307,headers:{Location:"https://example.com"}}):new Response(JSON.stringify({total_count:0,workflow_runs:[]}));
  }}),/dispatch HTTP 307/);
  assert.equal(calls,2);
});
