// Research-beta fallback dispatcher. No inbound HTTP route, no NOAA requests.
// Dry-run unless explicitly enabled. GitHub's existing workflow concurrency
// serializes publisher runs; REST listing is not an atomic distributed lock.
const endpoint = "https://api.github.com/repos/JacZerin24/stormchase-os/actions/workflows/hrrr-live-publish.yml";
const HOUR = 3600000;
const OFFSET = 48 * 60000;
const MINUTE = 60000;
const TIMEOUT_MS = 8000;
const dispatchMinute = ms => new Date(ms).getUTCMinutes() === 58;
const slotAt = ms => Math.floor((ms - OFFSET) / HOUR) * HOUR + OFFSET;
const stamp = ms => new Date(ms).toISOString();
const events = new Set(["schedule", "workflow_dispatch", "push"]);

// Never log raw response bodies, request headers, URLs, or token values.
// Error bodies can contain arbitrary text; classify only a bounded known message.
const ERROR_BODY_LIMIT = 2048;
function numericHeader(headers, name) {
  const value = headers.get(name);
  return value && /^\d{1,15}$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : null;
}
function readMetadata(response, authenticated) {
  const h = response.headers;
  const id = h.get("x-github-request-id");
  const resource = h.get("x-ratelimit-resource");
  return {
    httpStatus: response.status, authenticated,
    limit: numericHeader(h, "x-ratelimit-limit"),
    remaining: numericHeader(h, "x-ratelimit-remaining"),
    resetUnix: numericHeader(h, "x-ratelimit-reset"),
    retryAfterSeconds: numericHeader(h, "retry-after"),
    resource: ["core", "search", "graphql", "integration_manifest", "code_search", "dependency_snapshots", "code_scanning_upload", "actions_runner_registration"].includes(resource) ? resource : null,
    requestId: id && /^[0-9A-Fa-f:]{8,80}$/.test(id) ? id : null
  };
}
async function knownErrorMessage(response) {
  // No unbounded text()/json() on arbitrary error responses.
  const reader = response.body?.getReader();
  if (!reader) return "";
  const buf = new Uint8Array(ERROR_BODY_LIMIT);
  let size = 0;
  try {
    let complete = false;
    for (let chunks = 0; chunks < 16; chunks++) {
      const {done,value} = await reader.read();
      if (done) { complete = true; break; }
      if (size + value.byteLength > ERROR_BODY_LIMIT) return "";
      buf.set(value,size);
      size += value.byteLength;
    }
    if (!complete) return "";
    const parsed = JSON.parse(new TextDecoder().decode(buf.subarray(0,size)));
    return typeof parsed.message === "string" ? parsed.message.toLowerCase() : "";
  } catch {
    return "";
  } finally {
    // Cancel a capped or failed response stream without retrying the request.
    try { void reader.cancel().catch(() => {}); } catch {}
  }
}
async function githubHttpError(response, operation, authenticated, evidence) {
  const meta = readMetadata(response, authenticated);
  const message = [401,403,429].includes(response.status) ? await knownErrorMessage(response) : "";
  let category = "http_error";
  if (response.status === 401) category = "authentication";
  else if ([403,429].includes(response.status)) {
    if (meta.remaining === 0) category = "primary_rate_limit";
    else if (message.includes("secondary rate limit")) category = "secondary_rate_limit";
    else if (message.includes("resource not accessible by integration") ||
             message.includes("resource not accessible by personal access token")) category = "insufficient_permissions";
    else if (response.status === 429 || meta.retryAfterSeconds !== null) category = "rate_limited_unclassified";
    else category = "forbidden_unclassified";
  }
  const error = Error("GitHub "+operation+" HTTP "+response.status+" ("+category+")");
  error.githubDiagnostic = {schema:1, operation, category, slot:evidence.slot, scheduledAt:evidence.scheduledAt, checkedAt:evidence.checkedAt, action:"github_api_error", ...meta};
  return error;
}

export function decide(runs, scheduledTime, now) {
  if (!Number.isFinite(scheduledTime) || !Number.isFinite(now)) throw Error("Invalid clock");
  const slot = slotAt(scheduledTime);
  const evidence = {slot: stamp(slot), scheduledAt: stamp(scheduledTime), checkedAt: stamp(now)};
  if (scheduledTime > now + 60000 || slotAt(now) !== slot) return {...evidence, action:"skip_expired_trigger"};
  if (!Array.isArray(runs)) throw Error("Invalid run list");
  const main = runs.filter(r => r.head_branch === "main" && events.has(r.event));
  for (const r of main) {
    if (!Number.isFinite(Date.parse(r.created_at)) || typeof r.status !== "string") throw Error("Malformed run evidence");
  }
  const active = main.find(r => r.status !== "completed");
  if (active) return {...evidence, action:"skip_active", runId:active.id};
  const current = main.filter(r => Date.parse(r.created_at) >= slot && Date.parse(r.created_at) < slot + HOUR);
  const done = current.find(r => r.conclusion === "success");
  if (done) return {...evidence, action:"skip_success", runId:done.id};
  // A failed dispatch is not retried automatically within this slot.
  // A native scheduled failure can receive one fallback dispatch.
  const dispatched = current.find(r => r.event === "workflow_dispatch");
  if (dispatched) return {...evidence, action:"skip_already_dispatched", runId:dispatched.id};
  return {...evidence, action:"dispatch_candidate"};
}

export async function tick({scheduledTime, clock=Date.now, env, request=fetch}) {
  // An expired or malformed trigger must not consume an API call.
  const preliminary = decide([], scheduledTime, clock());
  if (preliminary.action !== "dispatch_candidate") return preliminary;
  // The public repo supports anonymous read-only inspection. Never require
  // an Actions-write credential merely to evaluate the dry-run candidate.
  const enabled = env.ENABLE_DISPATCH === "true";
  if (enabled && !env.GITHUB_TOKEN) throw Error("Missing repository-scoped GitHub token for enabled dispatch");
  const headers = {"Accept":"application/vnd.github+json",
                   "X-GitHub-Api-Version":"2026-03-10","User-Agent":"StormChaseOS-scheduler"};
  if (env.GITHUB_TOKEN) headers.Authorization = "Bearer "+env.GITHUB_TOKEN;
  const response = await request(endpoint+"/runs?branch=main&per_page=20", {headers, redirect:"manual", signal:AbortSignal.timeout(TIMEOUT_MS)});
  if (!response.ok) throw await githubHttpError(response,"run-list",Boolean(env.GITHUB_TOKEN),preliminary);
  const body = await response.json();
  if (!Array.isArray(body.workflow_runs) || body.workflow_runs.length > 20 ||
      !Number.isSafeInteger(body.total_count) || body.total_count < body.workflow_runs.length) throw Error("Invalid GitHub run-list response");
  // Twenty newest runs suffice only when we have crossed the slot boundary.
  // If the page is saturated with current runs, fail closed.
  if (body.total_count > body.workflow_runs.length &&
      !body.workflow_runs.some(r => Date.parse(r.created_at) < slotAt(scheduledTime))) {
    throw Error("Run listing truncated within target window");
  }
  const decision = {...decide(body.workflow_runs, scheduledTime, clock()), githubRead: readMetadata(response,Boolean(env.GITHUB_TOKEN))};
  if (decision.action !== "dispatch_candidate") return decision;
  // :18 is observation only. This prevents the two configured triggers
  // from submitting twice when an earlier POST outcome is unknown.
  if (!dispatchMinute(scheduledTime)) return {...decision, action:"observation_only"};
  // No blind POST retry: a timeout can occur after GitHub accepted the request.
  // Re-read the clock immediately before POST: GET must not stretch the
  // active dispatch checkpoint. :58 gets at most one minute of start slack.
  const submitAt = clock();
  if (submitAt < scheduledTime || submitAt >= scheduledTime + MINUTE)
    return {...decision, action:"skip_dispatch_deadline"};
  if (!enabled) return {...decision, action:"dry_run_would_dispatch"};
  const result = await request(endpoint+"/dispatches", {method:"POST",
    headers:{...headers,"Content-Type":"application/json"},redirect:"manual",signal:AbortSignal.timeout(TIMEOUT_MS),
    body:JSON.stringify({ref:"main"})});
  if (result.status !== 204 && result.status !== 200) throw await githubHttpError(result,"dispatch",true,decision);
  if (result.status === 200) {
    // The 2026-03-10 API returns the run ID. If parsing fails, the POST
    // may still have succeeded; do not retry or claim an identified run.
    const receipt = await result.json();
    if (!Number.isSafeInteger(receipt.workflow_run_id) || receipt.workflow_run_id <= 0)
      throw Error("Dispatch accepted with invalid run receipt; outcome ambiguous");
    return {...decision, action:"dispatch_accepted", httpStatus:200, runId:receipt.workflow_run_id};
  }
  return {...decision, action:"dispatch_accepted", httpStatus:204};
}
export default {
  async scheduled(controller, env) {
    try {
      const result = await tick({scheduledTime:controller.scheduledTime,env});
      console.log(JSON.stringify(result));
    } catch (error) {
      if (error?.githubDiagnostic) console.error(JSON.stringify(error.githubDiagnostic));
      throw error;
    }
  }
};
