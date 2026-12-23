import test from "node:test";
import assert from "node:assert/strict";
import worker,{decide,tick} from "./worker.mjs";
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

const errorFixture = async ({status=403, headers={}, message="", authenticated=false, operation="run-list", body=null}) => {
  let calls=0;
  const env=authenticated ? {GITHUB_TOKEN:"SECRET-fixture",ENABLE_DISPATCH:operation==="dispatch"?"true":"false"} : {};
  let captured;
  try{
    await tick({scheduledTime:now,clock:()=>now,env,request:async(_url,opt)=>{
      calls++;
      if (operation==="dispatch" && opt.method!=="POST") return new Response(JSON.stringify({total_count:0,workflow_runs:[]}));
      return new Response(body ?? JSON.stringify({message}),{status,headers});
    }});
    assert.fail("Expected error");
  }catch(e){captured=e;}
  assert.equal(calls,operation==="dispatch"?2:1);
  assert.ok(captured.githubDiagnostic);
  assert.doesNotMatch(JSON.stringify(captured.githubDiagnostic),/SECRET-fixture|untrusted-payload/);
  return captured.githubDiagnostic;
};
test("403 primary limit diagnostics capture only safe headers and never POST",async()=>{
  const d=await errorFixture({headers:{"x-ratelimit-remaining":"0","x-ratelimit-limit":"60","x-ratelimit-reset":"1797429600","x-ratelimit-resource":"core","x-github-request-id":"ABCD:1234:5678"}});
  assert.equal(d.category,"primary_rate_limit");assert.equal(d.limit,60);assert.equal(d.remaining,0);
  assert.equal(d.resetUnix,1797429600);assert.equal(d.resource,"core");assert.equal(d.requestId,"ABCD:1234:5678");
  assert.equal(d.authenticated,false);assert.equal(d.action,"github_api_error");assert.equal(d.operation,"run-list");
  assert.equal(d.scheduledAt,new Date(now).toISOString());
});
test("secondary rate limit is distinct and retry-after is recorded",async()=>{
  const d=await errorFixture({headers:{"retry-after":"60","x-ratelimit-remaining":"9"},message:"You have exceeded a secondary rate limit. untrusted-payload"});
  assert.equal(d.category,"secondary_rate_limit");assert.equal(d.retryAfterSeconds,60);
});
test("permission error is distinguished without echoing body or token",async()=>{
  const d=await errorFixture({authenticated:true,message:"Resource not accessible by personal access token: untrusted-payload"});
  assert.equal(d.category,"insufficient_permissions");assert.equal(d.authenticated,true);
});
test("unclassified 403 does not infer a cause from status alone",async()=>{
  const d=await errorFixture({headers:{"x-github-request-id":"untrusted-payload","x-ratelimit-resource":"untrusted-payload","x-ratelimit-reset":"untrusted-payload"},message:"untrusted-payload"});
  assert.equal(d.category,"forbidden_unclassified");assert.equal(d.requestId,null);assert.equal(d.resource,null);assert.equal(d.resetUnix,null);
});
test("429 and primary remaining zero classify correctly",async()=>{
  const d=await errorFixture({status:429,headers:{"retry-after":"5"}});
  assert.equal(d.category,"rate_limited_unclassified");assert.equal(d.retryAfterSeconds,5);
  const p=await errorFixture({status:429,headers:{"x-ratelimit-remaining":"0"}});
  assert.equal(p.category,"primary_rate_limit");
});
test("401 and malformed or oversized error bodies never leak content",async()=>{
  const a=await errorFixture({status:401,body:"untrusted-payload"});
  assert.equal(a.category,"authentication");
  const b=await errorFixture({body:JSON.stringify({message:"secondary rate limit"+"untrusted-payload".repeat(500)})});
  assert.equal(b.category,"forbidden_unclassified");
});
test("dispatch rejection keeps failure action and never retries POST",async()=>{
  const d=await errorFixture({authenticated:true,operation:"dispatch",message:"Resource not accessible by integration"});
  assert.equal(d.category,"insufficient_permissions");assert.equal(d.operation,"dispatch");
  assert.equal(d.action,"github_api_error");
});
test("successful read returns safe rate limit context",async()=>{
  const r=await tick({scheduledTime:now,clock:()=>now,env:{},request:async()=>new Response(JSON.stringify({total_count:0,workflow_runs:[]}),{headers:{"x-ratelimit-remaining":"11","x-ratelimit-limit":"60","x-ratelimit-resource":"core"}})});
  assert.equal(r.githubRead.remaining,11);assert.equal(r.githubRead.limit,60);
  assert.equal(r.githubRead.authenticated,false);assert.equal(r.action,"dry_run_would_dispatch");
});

test("scheduled entry point emits safe structured evidence and still fails",async()=>{
  const oldFetch=globalThis.fetch, oldClock=Date.now, oldError=console.error;
  let messages=[],calls=0;
  try{
    Date.now=()=>now;
    globalThis.fetch=async()=>{calls++;return new Response(JSON.stringify({message:"untrusted-payload"}),{status:403});};
    console.error=(s)=>messages.push(s);
    await assert.rejects(worker.scheduled({scheduledTime:now},{GITHUB_TOKEN:"SECRET-fixture",ENABLE_DISPATCH:"false"}),/HTTP 403/);
    assert.equal(calls,1);assert.equal(messages.length,1);
    const d=JSON.parse(messages[0]);assert.equal(d.action,"github_api_error");assert.equal(d.category,"forbidden_unclassified");
    assert.doesNotMatch(messages[0],/SECRET-fixture|untrusted-payload/);
  }finally{globalThis.fetch=oldFetch;Date.now=oldClock;console.error=oldError;}
});
