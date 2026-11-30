# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: pick observability stack for new k8s saas - compare vendor vs oss honestly": """Greenfield k8s SaaS needs traces, metrics, and logs without hiring a telemetry company inside your company. Vendor vs OSS is headcount math disguised as tooling taste.

### Managed vendor (Datadog / Grafana Cloud class)
- **Mechanics:** Agents or OTel exporters ship to hosted backends; curated dashboards and alert templates accelerate week one.
- **Tradeoffs:** Bills scale with hosts, custom metrics, and ingested bytes; egress and data residency clauses matter for enterprise sales.
- **Fit:** Small platform team shipping product features who can tolerate usage-based cost with guardrails.

### OSS self-hosted (Prometheus + Loki + Tempo / Victoria stack)
- **Mechanics:** Standard k8s patterns with helm charts you operate; full control of retention and cardinality policies.
- **Tradeoffs:** On-call for TSDB, compactor, and ingester failures becomes your charter; upgrades are quarterly projects.
- **Fit:** SRE bench already exists and finance prefers cap-ex metal or reserved instances over SaaS creep.

### Honest hybrid
- **Lead:** Managed metrics and traces, logs sampled aggressively until product proves search needs.
- **Lead:** OpenTelemetry everywhere so switch vendors does not rewrite instrumentation.
- **Lead:** SLO-based alerts only; skip mirroring every pod metric to pagerduty.

Start managed with strict cardinality lint; revisit self-host when telemetry bill exceeds one engineer salary annually.""",
    "v4 additions: monolith sliding toward 12 services - how do you stop the bleed": """Twelve services without boundaries creates distributed mud. Stopping bleed means governance and extraction criteria, not another workshop.

### Freeze boundaries temporarily
- **Mechanics:** Moratorium on new repos until each existing service has owner, SLO, and on-call runbook.
- **Tradeoffs:** Product pressure resists freeze; politically sell as speed recovery not denial.
- **Fit:** When deploy time rising faster than feature velocity.

### Enforce in-monolith modules
- **Mechanics:** Package boundaries, forbidden imports, and architectural tests keep domains separated inside one deployable.
- **Tradeoffs:** Requires discipline in code review; does not solve independent scaling until extraction justified.
- **Fit:** Eight to fifteen engineers still shipping weekly.

### Extract only with evidence
- **Mechanics:** Pick slices with clear data ownership and painful deploy coupling proven by incidents or metrics.
- **Tradeoffs:** Extraction projects pause features; dual-write periods need reconciliation dashboards.
- **Fit:** One domain overwhelms release risk or scaling for rest of monolith.

### Bleed stoppage
- **Lead:** Cancel services that duplicate data stores without migration plan.
- **Lead:** Shared library versioning policy to avoid twelve forks of auth middleware.
- **Lead:** Measure lead time and incident rate monthly; split only when numbers demand.

Stabilize monolith modules first; extract one bounded context next quarter with executive air cover.""",
    "v4 additions: postgres replica lag causing support tickets - triage steps": """Users see stale dashboards and angry tickets when replicas lag. Triage separates replication health from app routing mistakes.

### Confirm lag signal
- **Lead:** Check `pg_stat_replication` lag bytes and seconds on primary; correlate with support ticket timestamps.
- **Lead:** Verify app connection pool actually targets replicas versus accidentally hammering primary with read traffic.
- **Lead:** Inspect long transactions or vacuum blocking replay on replica.

### Mitigate read path
- **Lead:** Route session-sensitive reads to primary temporarily with documented staleness banner on analytics.
- **Lead:** Kill runaway BI queries saturating replication network.
- **Lead:** Scale read replica CPU or disk IO if catch-up chronically behind during normal load.

### Root fix track
- **Lead:** Add replication slot monitoring if logical consumers stall WAL.
- **Lead:** Review ORM patterns that open read transactions across requests.
- **Lead:** Schedule heavy reports off peak or to warehouse.

Communicate externally with honest lag window; fix routing before buying more replicas.""",
    "v4 additions: compare sync rest vs event-driven for order checkout rewrite": """Checkout rewrite is where customers feel latency and finance feels duplicate charges. Sync versus events is coupling versus resilience trade.

### Sync REST orchestration
- **Mechanics:** Single request fans out to inventory, tax, and payment services sequentially or in limited parallel with one timeout budget.
- **Tradeoffs:** Cascading failures when dependency slow; harder partial progress visibility; scaling peak on single path.
- **Fit:** Small team needing debuggable flows and transactional database still owns order row.

### Event-driven checkout
- **Mechanics:** Create order intent, emit events, sagas complete steps with compensations; clients poll or subscribe for status.
- **Tradeoffs:** UX complexity for pending states; requires idempotent consumers and observability into pipeline lag.
- **Fit:** Extreme peak shaping and many downstream integrations tolerating async completion.

### Rewrite guidance
- **Lead:** Keep payment authorization synchronous to customer; async only post-ack steps.
- **Lead:** Feature flag old and new paths with reconciliation job comparing order states.
- **Lead:** Load test dependency outage scenarios on both designs before choosing religion.

Default sync path with outbox for side effects; events when measured peak breaks synchronous fan-out.""",
    "v4 additions: explain why our k8s pods restart loop during deploys": """Restart loops during deploys usually mean probes lie about readiness, OOM during warm-up, or config races between generations.

### Probe and lifecycle
- **Lead:** Readiness passes before server binds port or migrations finish, so traffic hits crashing handlers and kube restarts.
- **Lead:** Liveness too aggressive kills slow-start JVM or Node processes still warming caches.
- **Lead:** Missing PreStop causes in-flight requests to fail while endpoints already removed inconsistently.

### Resources and config
- **Lead:** Memory limit below heap plus native overhead triggers OOMKill on new pods while old generation survived with luck.
- **Lead:** ConfigMap hash change mid-rollout makes half pods read stale env while sharing service selector.
- **Lead:** Init containers failing on new image tag leave Deployment progressing forever.

### Rollout settings
- **Lead:** maxUnavailable zero with strict probes may stall; conversely too aggressive surge amplifies broken pods.
- **Lead:** Check Events for `BackOff`, `Unhealthy`, and `FailedPostStartHook` sequentially.

Fix readiness to include dependency checks you truly need; lengthen initialDelaySeconds using measured startup histogram.""",
    "v4 additions: jwt in cookies vs authorization header for spa": """Browser SPAs leak bearer tokens in JS-accessible storage; HttpOnly cookies reduce XSS blast radius but need CSRF defenses.

### JWT in HttpOnly cookies
- **Mechanics:** Access or session token cookies marked Secure and SameSite; browser attaches automatically on same-site requests.
- **Tradeoffs:** CSRF protection required on state-changing routes; cross-subdomain setups need careful domain attribute.
- **Fit:** First-party SPA on same site as API with modern CSRF token or double-submit pattern.

### Authorization header bearer
- **Mechanics:** SPA stores token in memory or localStorage and sets `Authorization` per fetch call.
- **Tradeoffs:** XSS exfiltrates token; extensions can read storage; mobile web shares same risk.
- **Fit:** Pure API clients non-browser or SPAs with extremely tight CSP and short TTL accepting risk.

### SPA security
- **Lead:** Prefer refresh in HttpOnly cookie with access in memory rotated frequently.
- **Lead:** Never log tokens; correlate auth failures with session id hash only.
- **Lead:** Test logout clears cookies server-side, not only client state.

Cookies for session on web; headers for native mobile apps using secure enclave storage.""",
    "v4 additions: caching product catalog - redis vs cdn vs in-process": """Catalog reads are repetitive with periodic price updates. Cache tier choice depends on geography and personalization depth.

### In-process LRU
- **Mechanics:** Each API pod caches hot SKUs in memory with short TTL; zero network hop on hit.
- **Tradeoffs:** Cold pods after deploy miss together; inconsistent across pods until TTL aligns; memory per pod multiplied by replica count.
- **Fit:** Small catalogs and low personalization where eventual consistency for minutes is fine.

### Redis shared cache
- **Mechanics:** Centralized keys with TTL and pub/sub invalidation on price changes; all pods see same snapshot after refresh.
- **Tradeoffs:** Another failure domain; memory planning; serialization cost for large listing payloads.
- **Fit:** Medium catalogs with moderate update rate and need coherent invalidation.

### CDN edge cache
- **Mechanics:** Cache anonymous product pages and JSON at PoPs; purge API on marketing events.
- **Tradeoffs:** Purge delay; vary rules for geo pricing; dynamic fragments need edge includes or client hydration.
- **Fit:** Global shoppers and mostly static product marketing HTML.

### Layered catalog
- **Lead:** CDN for public HTML, Redis for API aggregates, in-process only for request-scoped micro memoization.
- **Lead:** Stampede protect hot keys on sale start.
- **Lead:** Monitor stale price rate as KPI.

Combine CDN plus Redis before bespoke in-process islands.""",
    "v4 additions: debug intermittent 502 between gateway and upstream": """Intermittent 502 means something reset TCP, timed out, or returned invalid responses sporadically. Correlation beats guessing.

### Gateway and upstream timing
- **Lead:** Compare gateway upstream connect time vs TTFB histograms; spikes in connect implicate pool or DNS, spikes in TTFB implicate app stalls.
- **Lead:** Check idle timeout mismatch: gateway closes while upstream still thinks connection open.
- **Lead:** TLS renegotiation or cert expiry on subset of pods causes fraction of failures.

### Capacity and routing
- **Lead:** Uneven load balancing leaves hot upstream instances timing out while others idle.
- **Lead:** Pod readiness flapping removes backends mid-request.
- **Lead:** Rate limits upstream returning 503 translated poorly to 502 at gateway misconfig.

### Instrument first
- **Lead:** Propagate `x-request-id` end to end and log at gateway and app with status and upstream addr.
- **Lead:** Capture tcpdump or service mesh access logs on sampled failures only.

Align timeouts upstream greater than gateway client timeout; fix connect retry policy with jitter.""",
    "v4 additions: sharding rumors because one tenant hogs rows - options ranked": """One whale tenant skewing rows does not always mean immediate sharding. Rank cheaper isolation before distributed SQL heroics.

### Throttle and isolate in place (first)
- **Lead:** Per-tenant rate limits and queue quotas at API; finance talks before infra rearchitecture.
- **Lead:** Archive cold history rows for hog tenant; partial indexes on active status slice.
- **Lead:** Move hog to dedicated schema or database before global shard migration.

### Read scaling and caching (second)
- **Lead:** Read replicas or CQRS projection for hog tenant dashboards without sharding writes yet.
- **Lead:** Materialized aggregates for their heaviest reports.

### Shard migration (last)
- **Lead:** Vitess/Citus/cell-based partition when write ceiling proven on single primary after tuning.
- **Lead:** Plan dual-write reconciliation and backfill with tenant-scoped flags.

Document row and QPS share per tenant monthly so sharding debates use numbers not rumors.""",
    "v4 additions: async python worker eating cpu at idle - where do you look": """Idle CPU in asyncio workers means something is spinning, polling, or leaking busy loops without awaiting I/O.

### Event loop discipline
- **Lead:** Search for `while True` without `await`, tight `asyncio.sleep(0)` spinners, or blocking calls on loop thread.
- **Lead:** CPU profilers (`py-spy`) on process at idle reveal hot functions immediately.
- **Lead:** Multiple busy tasks scheduled per tick when queue empty without blocking wait.

### Library misuse
- **Lead:** Sync HTTP or DB SDK used inside async def starves loop and burns CPU retrying.
- **Lead:** Logging storms on empty poll intervals flooding JSON serialization.

### Process hygiene
- **Lead:** Orphaned child tasks after exceptions without cancellation pile up timers.
- **Lead:** Metrics exporter or health server scraping too frequently per worker.

Fix highest frame in profile before scaling replicas; more pods multiply spin waste.""",
}