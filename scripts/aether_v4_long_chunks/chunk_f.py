# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: rate limit with redis token bucket vs envoy local vs api gateway": """Rate limits protect shared dependencies from friendly fire. Where you enforce changes fairness, burst behavior, and operability.

### Redis token bucket
- **Mechanics:** Centralized counters with TTL or Lua scripts implementing refill rates; shared across many app instances.
- **Tradeoffs:** Redis outage becomes policy outage unless fail-open vs fail-closed is chosen explicitly; hot keys on global limits.
- **Fit:** App-aware limits keyed by user or tenant with custom business rules.

### Envoy local rate limit
- **Mechanics:** Per-proxy token buckets without cross-instance coordination; extremely fast for edge protection.
- **Tradeoffs:** Uneven enforcement when clients hit different pods; global quotas need another layer.
- **Fit:** Protecting individual instances from overload and simple IP throttles.

### API gateway limits
- **Mechanics:** Kong, AWS API GW, or similar policies with keys, quotas, and WAF adjacency.
- **Tradeoffs:** Another hop and config surface; coarse keys unless integrated with auth; cost per request on cloud gateways.
- **Fit:** Public APIs needing partner keys, plan tiers, and centralized audit.

### Layer together
- **Lead:** Edge coarse limits, Redis fine per-tenant budgets, app last-resort circuit breakers.
- **Lead:** Return 429 with Retry-After; jitter client backoff to avoid retry DDoS.
- **Lead:** Test limit behavior during Redis failover drills.

Never rely on local-only limits for revenue-critical tenant fairness.""",
    "v4 additions: tail sampling vs head sampling in otel for error-rich traces": """Trace volume can bankrupt collectors; sampling decides which stories survive for debugging tails.

### Head sampling
- **Mechanics:** Decision at trace start by probability or deterministic hash; cheap and predictable volume.
- **Tradeoffs:** Rare errors often discarded just when you need them; bias toward happy paths in dashboards.
- **Fit:** Baseline volume control with known sampling rate for capacity planning.

### Tail sampling
- **Mechanics:** Buffer spans until trace completes; keep traces matching rules like errors, high latency, or specific users.
- **Tradeoffs:** Memory buffering cost and delay before export; collector complexity and tail sampling policies must be tested.
- **Fit:** Error-budget-driven observability where every failed checkout trace matters.

### Error-rich focus
- **Lead:** Always keep traces with `status=error` and latency above SLO threshold.
- **Lead:** Correlate sampling with logs via trace id even when not sampled.
- **Lead:** Document effective sampling rate monthly so incident queries set expectations.

Run tail sampling on payment paths; head sampling on health checks and static assets.""",
    "v4 additions: multi-tenant row level security vs schema-per-tenant in postgres": """Tenant isolation in Postgres can be row policies or physical separation. Compliance and noisy neighbor trade differently.

### Row level security
- **Mechanics:** Policies filter rows per session variable set at connection time; one schema simpler to migrate.
- **Tradeoffs:** One bug in policy or session setup leaks data; shared index bloat from whales; harder per-tenant restore.
- **Fit:** Many small tenants, shared schema agility, and strong test culture around policy.

### Schema per tenant
- **Mechanics:** Separate namespace per customer with migrations replicated via tooling; clearer blast radius for drop/truncate mistakes if scoped.
- **Tradeoffs:** Migration fleet operations explode; connection pooling complicated; thousands of schemas stress catalog.
- **Fit:** Few large regulated tenants demanding hard separation and custom extensions occasionally.

### Ops reality
- **Lead:** Automate policy tests on every migration; RLS silence is dangerous.
- **Lead:** Measure catalog bloat before schema-per-tenant at hundreds of tenants.
- **Lead:** Backup/restore drills per tenant requirement drive the choice more than ORM ergonomics.

Default RLS with rigorous tests; schema-per-tenant for whales contractually requiring it.""",
    "v4 additions: spark structured streaming vs kafka streams for dedupe pipeline": """Dedup pipelines need stable keys, state store sizing, and semantics under at-least-once delivery.

### Spark Structured Streaming
- **Mechanics:** Micro-batches with watermarking on event time; state in RocksDB on executors; sinks to warehouses familiar to data teams.
- **Tradeoffs:** Latency floor of micro-batch; operational weight of Spark clusters; tuning shuffle for stateful operators.
- **Fit:** Existing Spark estate and minute-level latency acceptable.

### Kafka Streams
- **Mechanics:** Embedded library in JVM services; changelog topics back state stores; low latency per partition pipeline.
- **Tradeoffs:** Couples scaling to service lifecycle; operational expertise per app team; rebalance sensitivity.
- **Fit:** Teams wanting stream processing colocated with Kafka consumers already.

### Dedupe design
- **Lead:** Choose idempotent key and TTL of state; infinite state kills either engine.
- **Lead:** Handle late arrivals with watermarks explicitly in tests.
- **Lead:** Monitor state store lag and restore time after deploy.

Pick Kafka Streams for sub-minute dedupe near bus; Spark when output is warehouse-first.""",
    "v4 additions: choose between cron on vm, k8s cronjob, and step functions for nightly etl": """Nightly ETL wants dependable schedules, retries, and observability without waking the wrong on-call.

### Cron on VM
- **Mechanics:** Single crontab or systemd timer invoking scripts; logs to local files or syslog.
- **Tradeoffs:** Snowflake servers; DST and clock skew surprises; scaling out means more crons to babysit.
- **Fit:** Tiny legacy jobs and teams phasing out pets.

### Kubernetes CronJob
- **Mechanics:** Scheduled pods with history limits and concurrency policies; integrates with cluster secrets and metrics.
- **Tradeoffs:** Missed schedules during cluster upgrades if not watched; noisy if job images are huge cold starts.
- **Fit:** Cloud-native teams already operating k8s and containerized ETL binaries.

### AWS Step Functions
- **Mechanics:** Visual/state-machine orchestration with retries, catch paths, and integration to Lambda or ECS tasks.
- **Tradeoffs:** Cost per transition; vendor lock; complex SQL-heavy ETL awkward unless wrapped in tasks.
- **Fit:** AWS-native workflows needing explicit branching, human approval, or cross-service choreography.

### Nightly reliability
- **Lead:** Idempotent jobs keyed by business date; reruns must not double-load.
- **Lead:** Alert on missed schedule, not only failure exit codes.
- **Lead:** Keep business logic out of exclusively serverless wrappers for testability.

Move VMs to CronJobs when images exist; Step Functions when dependencies branch wildly.""",
    "v4 additions: sre error budget policy vs velocity - how to argue with product without theater": """Error budgets translate reliability into negotiable currency instead of moral debates. Without numbers, either side can virtue signal.

### Error budget policy
- **Mechanics:** Define SLO and allowed monthly unreliability; burning budget slows launches or mandates reliability work.
- **Tradeoffs:** Requires honest SLI measurement; gaming metrics undermines trust; budgets feel abstract to PMs without translation to user stories.
- **Fit:** Mature observability and leadership willing to delay features with data.

### Velocity framing alone
- **Mechanics:** Roadmap pressure without quantitative risk; teams ship until incidents force retro-only changes.
- **Tradeoffs:** Boom-bust reliability; on-call burnout; product learns from outages instead of plans.
- **Fit:** Early startups before SLO signal exists, briefly.

### Product conversation
- **Lead:** Bring one chart: budget remaining versus launch dates, not postmortem poetry.
- **Lead:** Offer feature flags and phased rollout so velocity continues inside guarded blast radius.
- **Lead:** Tie budget spend to customer-visible incidents product already tracks in support tickets.

Adopt lightweight SLO for payment path first; expand policy when arguing from anecdotes fails.""",
    "v4 additions: compare hot/warm/cold cache tiers for product catalog bursts": """Catalog bursts during launches need tiered caching so origin databases survive celebrity SKUs without selling stale lawlessly.

### Hot tier
- **Mechanics:** In-process or edge CDN cache for ultra-hot SKUs and list shells with seconds TTL.
- **Tradeoffs:** Coherency across pods; personalization breaks pure CDN; memory caps need eviction policy.
- **Fit:** Read-heavy hero products with identical payloads for most users.

### Warm tier
- **Mechanics:** Shared Redis for medium TTL aggregates and session-scoped carts interacting with catalog metadata.
- **Tradeoffs:** Invalidation fanout on price changes; memory planning; serialization CPU.
- **Fit:** Semi-dynamic pricing or inventory counts needing faster invalidation than CDN alone.

### Cold tier
- **Mechanics:** Origin database with read replicas and precomputed listing tables; authoritative when upper tiers miss.
- **Tradeoffs:** Slowest path; must rate limit miss storms; schema must support pagination without OFFSET death.
- **Fit:** Long tail SKUs and admin-only accuracy requirements.

### Burst playbook
- **Lead:** Pre-warm known SKUs before events; do not rely on organic cache fill at zero second.
- **Lead:** Stampede protection with single-flight on hot keys in warm tier.
- **Lead:** Monitor stale price incidence as product KPI, not only hit ratio.

Layer tiers with explicit invalidation on price updates; rehearse launch twice in staging.""",
    "v4 additions: debug high cardinality prometheus metrics without nuking the cluster": """Cardinality explosions silently grow TSDB RAM until queries timeout cluster-wide. Debug with labels, not rage-quit scraping.

### Find the culprits
- **Lead:** `prometheus_tsdb_symbol_table_size` and head stats show label growth; scrape `/api/v1/status/tsdb` for top series offenders.
- **Lead:** Inspect recent deploys adding `user_id` or `request_id` labels to histograms.
- **Lead:** Compare `scrape_series_added` per job after canary deploy.

### Mitigate safely
- **Lead:** Drop labels at relabel or in exporters via allowlists; fix instrumentation rather than raising retention blindly.
- **Lead:** Recording rules aggregate before dashboards multiply cardinal splits.
- **Lead:** Use exemplars or traces for high-cardinality debugging instead of metrics.

### Prevent recurrence
- **Lead:** CI lint on metric registration in apps; reject new label keys without review.
- **Lead:** Quotas on per-team custom metrics in federated setups.

Fix instrumentation, then restart queriers if needed. Deleting data without stopping source just replays grief.""",
    "v4 additions: arm graviton vs x86 for java spring boot on ecs": """Graviton shifts price-performance but JVM builds and native dependencies need verification, not slide assumptions.

### ARM Graviton
- **Mechanics:** AWS Nitro-backed ARM cores with lower cost per vCPU for many workloads; AL2/AL2023 images and multi-arch containers ease adoption.
- **Tradeoffs:** JNI libraries, profiling tools, or agents without arm builds block migration; rare float edge cases in native code.
- **Fit:** Stateless Spring services without exotic native deps and CI producing multi-arch images.

### x86 (Intel/AMD on ECS)
- **Mechanics:** Broadest compatibility for legacy agents and vendor binaries; predictable behavior for older JDBC drivers with native bits.
- **Tradeoffs:** Higher cost per unit at same performance for many web workloads; may still win if arm testing burden exceeds savings.
- **Fit:** Heavy dependency on x86-only binaries or short timeline forbidding arch qualification.

### Java specifics
- **Lead:** Use supported JDK builds with arm tuning; verify GC logs and metaspace under realistic load.
- **Lead:** Benchmark JFR and APM agents on arm before cutover.
- **Lead:** Run dual tasks in canary with error budget guard.

Pilot one service with multi-arch pipeline; migrate fleet when p99 within noise and bill drops measurably.""",
    "v4 additions: vector clock vs version column vs last-write-wins for offline edits": """Offline sync picks conflict resolution upfront; users notice wrong merges more than average latency.

### Vector clocks
- **Mechanics:** Track causal history per replica; detect concurrent edits and surface merge UI or automatic rules.
- **Tradeoffs:** Metadata size; client complexity; overkill for text fields with simple semantics.
- **Fit:** Collaborative docs or structured fields where true concurrency is common.

### Version column
- **Mechanics:** Monotonic per-row version checked on write; loser retries or merges explicitly.
- **Tradeoffs:** Requires server authority eventually; offline clients queue intents that may fail on sync.
- **Fit:** CRUD entities with modest conflict rate and clear server truth.

### Last-write-wins
- **Mechanics:** Timestamp or server receive time picks winner silently.
- **Tradeoffs:** Silent data loss when clocks skew or two editors work offline; support tickets follow.
- **Fit:** Low-value toggles where loss acceptable and UX warns minimally.

### Offline product
- **Lead:** Show conflict UI for user-visible fields; never LWW profile text.
- **Lead:** Test clock skew and multi-device edits in QA scripts.
- **Lead:** Log conflicts aggregated for product insight.

Version columns plus targeted vector metadata for hot fields beats pure LWW for serious offline editors.""",
}