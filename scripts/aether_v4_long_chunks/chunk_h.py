# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: api versioning via url vs header vs content negotiation - blunt take for public api": """Public API versioning is a compatibility promise customers script against. Pick a default discoverable in docs and curl examples.

### URL path versioning (`/v1/`)
- **Mechanics:** Explicit in every request; easy caching and routing at gateway; customers see version in access logs instantly.
- **Tradeoffs:** Feels crufty when many resources duplicate; merging versions in one service needs careful routing layers.
- **Fit:** Public developer APIs where clarity beats purity and SDKs wrap paths anyway.

### Header versioning (`Accept-Version`)
- **Mechanics:** Clean URLs with version token in headers; same path serves multiple contracts behind negotiation.
- **Tradeoffs:** Invisible in naive logs and support screenshots; CDNs and proxies may strip custom headers unless documented.
- **Fit:** Mobile or partner clients you control fully via generated SDKs.

### Content negotiation (`Accept: application/vnd...`)
- **Mechanics:** Hypermedia purist approach tying version to media type; granular evolution per resource.
- **Tradeoffs:** Highest client and gateway confusion tax; debugging requires inspecting headers always.
- **Fit:** Hypermedia-heavy APIs with sophisticated client teams, rare in 2025 SaaS.

### Blunt public API take
- **Lead:** Path version plus deprecation timeline in changelog beats clever negotiation for external developers.
- **Lead:** Sunset policy with telemetry on old version traffic before hard cut.
- **Lead:** Never break JSON field types silently; add fields, deprecate with docs.

Ship `/v1` in URL, header optional for experiments. Negotiation media types only if you enjoy support tickets.""",
    "v4 additions: shuffle-heavy spark job vs pre-aggregated rollups for daily metrics": """Daily metrics at scale either shuffle raw events every night or read skinny rollups maintained incrementally.

### Shuffle-heavy Spark job
- **Mechanics:** Nightly scan of raw events with wide aggregations and joins; resilient to late data with partition reprocess.
- **Tradeoffs:** Expensive compute and wall time; small file or skewed keys cause straggler tasks; ops tune executors constantly.
- **Fit:** Early stage analytics before stable dimensions or frequent schema churn.

### Pre-aggregated rollups
- **Mechanics:** Streaming or micro-batch jobs maintain keyed counters; daily job reads compact tables for reporting.
- **Tradeoffs:** Schema for rollups must evolve carefully; correcting historical mistakes needs rebuild pipelines.
- **Fit:** Mature event schemas and predictable KPI definitions under data governance.

### Daily pipeline
- **Lead:** Measure dollars and runtime per terabyte before optimizing architecture religion.
- **Lead:** Idempotent daily partitions so reruns do not double-count.
- **Lead:** Align late-arrival window with business meaning of completed day.

Move to rollups when shuffle job exceeds budget three months running; keep recompute path for audits.""",
    "v4 additions: break down linux oom killer vs cgroup limit vs jvm heap for java ooms": """Java OOM logs lie when killers sit outside the heap. Separate who decided to die: kernel, cgroup, or JVM.

### Linux OOM killer
- **Mechanics:** Host-level memory pressure picks processes by score; container may die without Java throwing `OutOfMemoryError`.
- **Tradeoffs:** Host sharing means noisy neighbor pods affect scores; logs in dmesg not application log.
- **Fit:** Bare metal or mixed workloads without tight cgroup caps.

### cgroup memory limit
- **Mechanics:** Kubernetes `memory.limit` triggers OOM kill inside cgroup when RSS exceeds cap including off-heap.
- **Tradeoffs:** JVM heap `-Xmx` smaller than limit still dies from metaspace, threads, direct buffers; looks like mystery OOMKilled.
- **Fit:** Containerized Java everywhere in modern deploys.

### JVM heap limit
- **Mechanics:** `OutOfMemoryError: Java heap space` when GC cannot free; JVM exits or handles per flags.
- **Tradeoffs:** Tuning G1/ZGC changes pause vs throughput; heap dumps needed for leaks.
- **Fit:** Pure heap leaks diagnosable with MAT.

### Debug order
- **Lead:** Check pod exit reason OOMKilled versus JVM error in same timestamp window.
- **Lead:** Compare `MaxRSS` cgroup metrics to `-Xmx` plus native overhead budget.
- **Lead:** Capture heap dump only when cgroup allows writable volume with space.

Set container limit above heap plus native headroom; teach on-call to read cgroup events before heap tuning roulette.""",
    "v4 additions: compare fp-ts style vs plain code for a medium typescript codebase": """fp-ts brings explicit `Either` and composition; plain TypeScript leans on exceptions and readability for most product code.

### fp-ts style
- **Mechanics:** Railway-oriented error handling, `pipe` composition, and lawful types for parsing boundaries like payment amounts.
- **Tradeoffs:** Hiring and review friction; stack traces harder for juniors; verbosity on simple CRUD paths.
- **Fit:** Domains with rich validation graphs and team enthusiasm for FP discipline.

### Plain TypeScript
- **Mechanics:** `try/catch`, discriminated unions without higher-kinded gymnastics; zod/io-ts at boundaries only.
- **Tradeoffs:** Errors thrown deep in stack unless conventions enforce Result types at module edges.
- **Fit:** Product velocity, mixed seniority, and typical REST services.

### Medium codebase guidance
- **Lead:** Use finite state types and parsers at money boundaries; skip Functor lectures in every PR.
- **Lead:** If fp-ts adoption is partial, failure modes become dual-style confusion.
- **Lead:** Lint custom error types for public SDK surfaces only.

Plain TS plus strict parsers at domain edges; fp-ts in isolated modules if subset of team champions it.""",
    "v4 additions: regional active-active vs active-passive dr for payment read apis": """Payment **read** APIs during DR still need truthful balances; active-active multiplies write conflict work active-passive avoids.

### Active-active regions
- **Mechanics:** Both regions serve reads and writes with replication lag bounded by design; traffic steering via DNS or anycast.
- **Tradeoffs:** Conflict resolution on wallet balances; clock skew tests; double maintenance during normal times.
- **Fit:** Strict uptime contracts and budget for distributed data expertise.

### Active-passive
- **Mechanics:** Passive region warmed with replicated data; failover promotes secondary after health checks and runbook steps.
- **Tradeoffs:** Failover minutes not seconds; DR drills must be real; idle capacity cost.
- **Fit:** Regulatory acceptance of brief read-only windows and simpler correctness story.

### Read API specifics
- **Lead:** During failover, prefer read-only mode with clear banner over wrong balance.
- **Lead:** Reconciliation jobs compare regions before declaring active-active safe for money reads.
- **Lead:** Practice DNS TTL cutover quarterly.

Active-passive for ledger truth until conflict-free active-active is proven in game days.""",
    "v4 additions: compare push vs pull metrics collection for ephemeral k8s pods": """Pods die faster than annual Prometheus scrape planning; collection model affects gapless series and cardinality.

### Pull (Prometheus scrape)
- **Mechanics:** Prometheus discovers targets via k8s SD and pulls `/metrics` on interval; honor labels from service discovery.
- **Tradeoffs:** Missed scrapes during very short jobs; needs consistent port names and network paths; cardinality from pod UIDs if relabel sloppy.
- **Fit:** Long-lived services and standard k8s observability stacks.

### Push (Pushgateway or agent remote write)
- **Mechanics:** Short jobs push metrics before exit; agents batch remote_write to TSDB for serverless bursts.
- **Tradeoffs:** Pushgateway misuse persists series forever if misused; another component to secure; duplicate timestamp hazards.
- **Fit:** CronJobs, batch workloads, and proprietary autoscaled workers with sub-minute lifetime.

### Ephemeral pods
- **Lead:** Relabel drop high-cardinality pod UIDs unless truly needed.
- **Lead:** Use `ServiceMonitor` or PodMonitor consistently; annotation chaos breaks pull.
- **Lead:** For jobs under minute, push or tradefed metrics via sidecar.

Pull for services; push patterns for batch with strict TTL hygiene on gateways.""",
    "v4 additions: sticky sessions vs stateless jwt for horizontally scaled websocket chat": """WebSocket chat needs connection locality or shared backplane; sticky sessions are quick, stateless tokens need pub/sub fanout.

### Sticky sessions
- **Mechanics:** Load balancer affinity routes client to same pod hosting connection; in-memory room state possible.
- **Tradeoffs:** Uneven load; pod death drops rooms unless graceful drain long; complicates autoscaling math.
- **Fit:** Early chat MVP with few rooms and tolerant reconnect UX.

### Stateless JWT with shared backplane
- **Mechanics:** Any pod accepts connection after token verify; Redis or NATS channels broadcast messages across pods.
- **Tradeoffs:** Infra for pub/sub; serialization format discipline; slightly higher baseline complexity than sticky hack.
- **Fit:** Horizontal scale target and multi-region growth planned upfront.

### Chat reliability
- **Lead:** Heartbeats and reconnect with last message id cursor.
- **Lead:** Rate limit joins per IP and per user against bot swarms.
- **Lead:** Load test pod kill during active rooms.

Start sticky with drain runbook; migrate to backplane before second region.""",
    "v4 additions: rank docker multi-stage build strategies when image size and ci time both hurt": """Multi-stage builds trade CI graph complexity for smaller prod images and warmer dependency caches.

### Separate deps stage (best default)
- **Lead:** Copy lockfiles first, install, then copy source so dependency layer caches across commits.
- **Lead:** Distroless or slim runtime stage without package managers reduces attack surface and bytes shipped.
- **Lead:** Use `buildkit cache mounts` for npm/pip/go mod when CI supports it.

### Parallel compile and test stage
- **Lead:** Compile or test in builder with full toolchain; copy only artifacts to runtime avoiding compiler in prod.
- **Tradeoffs:** Extra stage maintenance; must verify copied binaries are truly static enough for runtime libc.

### Monolithic fat stage (avoid)
- **Lead:** Single stage images drag compilers and devDependencies into prod, bloating pulls on every deploy.
- **Lead:** Slower rollouts when registry and nodes pull hundreds of MB unnecessarily.

### When both size and CI hurt
- **Lead:** Profile which layer invalidates; optimize that step before adding more stages blindly.
- **Lead:** Pin base image digests for supply chain without busting cache daily.

Rank: cache-friendly deps stage, artifact-only runtime, then optional distroless; never ship dev toolchain.""",
    "v4 additions: when does batching api writes help vs hurt - compare batch sizes and failure recovery": """Batching amortizes round trips until one failure poisons the batch and retries duplicate partial work.

### Small batches (10-50 items)
- **Mechanics:** Sweet spot for many REST bulk endpoints; failures retry cheaply; memory stable on gateways.
- **Tradeoffs:** Still more requests than megabatch at extreme ingest rates.
- **Fit:** Mobile clients on poor networks and server handlers with per-row validation.

### Large batches (500+ items)
- **Mechanics:** Fewer HTTP calls for high-throughput integrators; database copy protocols shine behind the API.
- **Tradeoffs:** Timeouts mid-batch leave ambiguous partial success; client must track offsets; server memory spikes parsing JSON arrays.
- **Fit:** Trusted internal pipelines with idempotent row keys and chunked responses documenting success ranges.

### Failure recovery
- **Lead:** Return per-item statuses with stable error codes, not only HTTP 500 on one bad row.
- **Lead:** Idempotency keys per item or batch hash so retries do not double-apply.
- **Lead:** Document maximum batch size and payload bytes at gateway WAF.

Expose adaptive batching client-side starting small; raise when error rate and latency flat.""",
    "v4 additions: saga compensating transactions vs transactional outbox for checkout refunds": """Refunds touch payment gateway, ledger, and inventory; choreography must not double-credit on retries.

### Saga with compensations
- **Mechanics:** Each step publishes events; failure triggers compensating refund void or restock with defined semantics.
- **Tradeoffs:** Visible partial states; requires idempotent compensations and UX for in-progress refund.
- **Fit:** Refund spans multiple services with human approval or variable timing.

### Transactional outbox
- **Mechanics:** Refund intent recorded in owning service DB and outbox event atomically; relay triggers gateway call and downstream updates.
- **Tradeoffs:** Does not alone coordinate foreign services without consumers; ordering still matters.
- **Fit:** Refund authority lives primarily in one bounded context database.

### Checkout refunds
- **Lead:** Store gateway refund idempotency key in same row as internal refund state.
- **Lead:** Nightly reconcile gateway settlement file against ledger rows.
- **Lead:** Test webhook retry storm after partial outage.

Outbox inside payments service plus saga only for cross-domain compensations you cannot SQL-wrap.""",
}