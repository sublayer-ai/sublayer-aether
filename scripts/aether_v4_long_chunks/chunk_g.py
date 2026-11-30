# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: compare nginx caching vs varnish vs cdn for semi-personalized html": """Semi-personalized HTML has shared shells with small per-user deltas. Cache at the right layer or you fragment hit ratio.

### NGINX caching
- **Mechanics:** `proxy_cache` with keys combining URL and selective cookies or headers; microcaching short TTL for anonymous shells.
- **Tradeoffs:** Config complexity for vary headers; cache stampede without locks; not global without many edges.
- **Fit:** Single-region deployments controlling origin tightly.

### Varnish
- **Mechanics:** VCL programs hash requests with granular vary rules and edge side includes for fragments.
- **Tradeoffs:** Another skillset; mis-VCL causes subtle privacy leaks if vary keys wrong.
- **Fit:** High-traffic HTML with mature ops team loving programmable cache.

### CDN
- **Mechanics:** PoP distribution with cache keys managed via headers; signed URLs for semi-private segments.
- **Tradeoffs:** Purge latency; cost; debugging which PoP served stale needs good request ids.
- **Fit:** Global users and static-ish shells with API-filled client hydration alternative.

### Personalization
- **Lead:** Cache anonymous shell aggressively; hydrate personal bits via async JS or edge includes.
- **Lead:** Never cache pages with auth tokens in URL or sensitive Set-Cookie combinations.
- **Lead:** Measure bytes saved versus privacy incident risk.

Prefer CDN for static shell plus client fetch for profile chips unless SEO demands server HTML personalization.""",
    "v4 additions: rank observability signals to add when you only have logs and uptime checks": """With only logs and pings, add signals in order of incident time saved, not vendor feature checklists.

### First wave
- **Lead:** RED metrics on primary APIs: rate, errors, duration histograms with low-cardinality route labels.
- **Lead:** Synthetic checks on login and checkout from outside the cluster, not only in-cluster healthz.
- **Lead:** Structured logs with trace ids propagated; enables pivot during first real outage.

### Second wave
- **Lead:** Database golden signals: connections, slow queries, replication lag.
- **Lead:** Queue depth and consumer lag for async paths tied to revenue.
- **Lead:** Deploy markers as events overlaying graphs so rollbacks correlate visually.

### Third wave
- **Lead:** Tracing with tail sampling on errors for payment and auth paths.
- **Lead:** SLO recording rules and burn-rate alerts with runbooks linked in alert payload.
- **Lead:** User journey metrics bridging support tickets to technical signals.

Do not buy full APM before histograms exist; depth without basics hides outages in pretty UIs.""",
    "v4 additions: k8s pod disruption budgets vs manual drain runbooks during node upgrades": """Node upgrades evict pods; PDBs constrain how many disappear at once while cluster autoscaler and deploys still run.

### Pod Disruption Budgets
- **Mechanics:** `minAvailable` or `maxUnavailable` guard voluntary evictions during drains; kube respects them unless forced.
- **Tradeoffs:** Misconfigured PDBs block node drains forever; too loose and payments disappear in bulk during maintenance.
- **Fit:** Services with quorum needs and automated cluster upgrades.

### Manual drain runbooks
- **Mechanics:** Human cordons nodes, drains with timeout, verifies workloads shifted, documents exceptions.
- **Tradeoffs:** Human error; slow at scale; diverges from automation during holidays.
- **Fit:** Small clusters or legacy tiers without PDB discipline yet.

### Upgrade harmony
- **Lead:** PDB must match replica count realistically; single-replica PDB is fiction.
- **Lead:** Test cluster upgrade in staging with same PDB and HPA settings.
- **Lead:** Coordinate with deploy freeze windows so two eviction sources do not stack.

Automate drains with PDBs for payment tiers; keep runbook for override when PDB blocks CVE patch deadline.""",
    "v4 additions: event-driven vs request-driven when billing needs strong invariants": """Billing wants ledger invariants; events scale fanout but tempt dual-write fantasies. Hybrid is common, not cowardice.

### Request-driven core
- **Mechanics:** Synchronous API validates and writes authoritative invoice rows in one transactional boundary clients understand.
- **Tradeoffs:** Harder to fan out side effects without blocking; scaling peaks need careful sharding.
- **Fit:** Charging, tax, and adjustments where users need immediate success or failure clarity.

### Event-driven projection
- **Mechanics:** Outbox publishes invoice facts; downstream analytics, email, and dunning react asynchronously.
- **Tradeoffs:** Lag visibility required; consumers must be idempotent; debugging spans more systems.
- **Fit:** Side effects and integrations that tolerate seconds of delay.

### Invariants
- **Lead:** Never charge based solely on eventually consistent read models.
- **Lead:** Use outbox from the transactional core, not ad hoc publish after commit hope.
- **Lead:** Reconciliation jobs compare ledger to projections nightly.

Keep billing write path request-driven transactional; events for everything else.""",
    "v4 additions: postgres logical replication vs debezium for downstream search index": """Search indexes want near-current catalog data without hammering primary with polling.

### Logical replication slot
- **Mechanics:** Native WAL stream to subscriber or `pgoutput` consumer applying changes; lower moving parts inside Postgres ecosystem.
- **Tradeoffs:** Slot lag risks WAL bloat on primary if consumer dies; limited transformation in flight; schema migrations need choreography.
- **Fit:** Downstream also Postgres or simple pipe with ops comfortable managing slots.

### Debezium
- **Mechanics:** Kafka Connect source emits change events with schemas; ksql or consumers map to OpenSearch documents.
- **Tradeoffs:** Kafka dependency; schema registry operations; snapshot plus streaming setup complexity.
- **Fit:** Multiple consumers need same changelog and team already runs Kafka.

### Search sync
- **Lead:** Monitor replication lag and DLQ for poison documents breaking indexing.
- **Lead:** Version mappings before destructive reindex.
- **Lead:** Backfill path must match streaming transforms.

Choose Debezium when bus already exists; logical replication for single disciplined consumer.""",
    "v4 additions: choose between saml okta, oidc auth0, and cognito for b2b saas": """B2B SaaS enterprise login is federation agreements, JIT provisioning, and support burden when IdP metadata rotates.

### SAML via Okta
- **Mechanics:** Mature enterprise SSO; attribute mapping to roles; SCIM often paired for lifecycle.
- **Tradeoffs:** XML heavyweight; SP cert rotation pain; debugging flows harder for developers used to OAuth.
- **Fit:** Customers demanding SAML and existing Okta relationship.

### OIDC via Auth0
- **Mechanics:** Modern OIDC for SPAs and mobile plus enterprise connections bridging SAML behind scenes in many setups.
- **Tradeoffs:** Pricing per MAU; rules engines tempting complexity; data residency contracts needed for EU logos.
- **Fit:** Product-led growth plus enterprise IdPs with developer-friendly integration.

### Cognito
- **Mechanics:** AWS-native pools with hosted UI; integrates with API Gateway and IAM patterns shops on AWS know.
- **Tradeoffs:** UX customization limits; support reputation mixed; multi-region quirks.
- **Fit:** AWS-centric SaaS wanting fewer vendors and acceptable hosted login branding.

### B2B operations
- **Lead:** Test metadata refresh failures quarterly with largest customer IdP sandbox.
- **Lead:** SCIM for seat billing accuracy; SSO without provisioning rots access.
- **Lead:** Document clock skew tolerance on assertions.

Auth0 or Okta for premium UX and enterprise features; Cognito when AWS all-in and requirements modest.""",
    "v4 additions: compare akka, vert.x, and virtual-thread servlet for 20k concurrent sse clients": """Twenty thousand concurrent SSE clients are mostly idle sockets with occasional writes and careful backpressure on broadcast.

### Akka
- **Mechanics:** Actor model per connection or shard with mailboxes; streams for fanout; supervision strategies on failures.
- **Tradeoffs:** Steep model; cluster ops if sharded; tuning mailbox overflow matters.
- **Fit:** Teams already on Akka with patterns for persistent connections.

### Vert.x
- **Mechanics:** Event loop verticles with non-blocking I/O; bridges to Kafka and metrics; deploy many instances on few cores.
- **Tradeoffs:** Blocking code on event loop is footgun; ecosystem smaller than Spring in some orgs.
- **Fit:** JVM shops wanting lightweight IO without servlet thread per connection.

### Virtual-thread servlet
- **Mechanics:** Spring or servlet containers mapping each SSE to cheap virtual thread; blocking style code with massive concurrency.
- **Tradeoffs:** Pinning virtual threads on synchronized/native blocks; newer toolchain; proxy timeout tuning still required.
- **Fit:** Spring shops upgrading JDK with minimal architecture rewrite.

### SSE at scale
- **Lead:** Shared broadcast bus so one publish fans to many connections efficiently.
- **Lead:** Idle timeouts through proxies aligned end to end.
- **Lead:** Memory per connection budget tested at 20k in soak test.

Virtual threads plus servlet may be fastest path for Spring teams; Vert.x if greenfield IO service.""",
    "v4 additions: how would you tear down a flaky test suite - priorities and tradeoffs": """Flaky suites train teams to ignore red CI. Triage ruthlessly before rewriting everything.

### Stop the bleeding
- **Lead:** Quarantine flakes with ticket, owner, and expiry; never silent skip without accountability.
- **Lead:** Fail CI on new tests lacking determinism helpers like frozen clocks or testcontainers boundaries.
- **Lead:** Track flake rate metric weekly in engineering review.

### Classify and fix
- **Lead:** Time-based tests get injected clocks; async tests await predicates not `sleep(5000)`.
- **Lead:** Shared environment tests isolated with per-class databases or namespaces.
- **Lead:** Delete tests asserting implementation details that churn every refactor without catching user bugs.

### Invest where ROI is high
- **Lead:** Contract tests on module boundaries replace giant e2e for many classes of bugs.
- **Lead:** Record-replay HTTP for integrators instead of live third-party dependence in unit pipeline.

Smaller trusted suite beats large noisy one. Ship quarantine policy before heroic rewrites.""",
    "v4 additions: durable execution vs handwritten retry loops in typescript workers": """TypeScript workers retrying ad hoc tend to duplicate side effects; durable execution stores progress in a server timeline.

### Durable execution (Temporal or similar)
- **Mechanics:** Workflow state persisted; activities retry with policies; worker crash resumes replay without re-running succeeded steps if coded correctly.
- **Tradeoffs:** Infra or cloud cost; determinism rules in workflow code; versioning workflows during deploy.
- **Fit:** Multi-step payouts, onboarding, or integrations spanning hours.

### Handwritten retry loops
- **Mechanics:** `for` loops with exponential backoff in consumer; idempotency keys manually sprinkled.
- **Tradeoffs:** State in memory lost on crash; nested retries compound; observability scattered in logs.
- **Fit:** Short-lived tasks with single external call and clear idempotent API.

### TypeScript ergonomics
- **Lead:** Type safe activity interfaces catch replay mistakes early.
- **Lead:** Centralize retry budgets per dependency; do not nest conflicting policies.
- **Lead:** Integration test crash mid-workflow in CI.

Adopt durable execution when workflows exceed one retry block or share state across days.""",
    "v4 additions: compare sparse vs dense indexes for uuid primary keys at 300M rows": """Random UUID PKs fragment B-trees; partial/sparse indexes trim size when queries always filter predicates.

### Dense index on UUID PK
- **Mechanics:** Every row entry in PK B-tree regardless of query patterns; inserts land random pages causing splits.
- **Tradeoffs:** Large index RAM; autovacuum and bloat pressure; sequential scans rare but PK lookups common.
- **Fit:** ORM-default schemas where every lookup is by id and storage budget exists.

### Sparse or partial indexes
- **Mechanics:** Index only rows matching predicate, e.g., `WHERE status = 'open'`, shrinking tree for hot subsets.
- **Tradeoffs:** Planner must match predicate; multiple partial indexes to maintain; wrong predicate misses perf win.
- **Fit:** Queries always filter status or tenant subsets far smaller than full table.

### At 300M rows
- **Lead:** Consider time-ordered IDs (ULID) for insert locality if greenfield.
- **Lead:** Partition by time or tenant before exotic index games.
- **Lead:** Measure index bloat and cache hit, not only explain plans on empty clones.

Partial indexes for hot paths plus partition strategy beats naive UUID PK index pride.""",
}