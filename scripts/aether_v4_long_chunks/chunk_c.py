# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: aurora serverless v2 vs provisioned rds for spiky saas workload": """Spiky SaaS wants storage that scales with connections without cold-start surprises, but billing and connection semantics still bite.

### Aurora Serverless v2
- **Mechanics:** Capacity units scale within min/max bounds on shared Aurora storage; readers can track writer with familiar failover story.
- **Tradeoffs:** Minimum ACU still costs while quiet; sudden spikes need headroom above floor; some parameter and extension limits differ from plain RDS.
- **Fit:** Tenants with unpredictable daily curves and ops wanting autoscale without resizing instance classes by hand.

### Provisioned Aurora/RDS
- **Mechanics:** Fixed instance classes with known CPU/RAM; predictable bills and performance profiles teams can load-test once.
- **Tradeoffs:** Over-provisioned idle capacity; manual resize windows; spike handling needs app throttling or read offloading unless you pre-warm.
- **Fit:** Stable baseload, finance prefers flat costs, and spikes are rare after rate limits exist.

### Spiky workload tactics
- **Lead:** Cap connection storms with poolers; serverless does not forgive thousand new Lambdas opening raw connections.
- **Lead:** Watch `ServerlessDatabaseCapacity` and query latency during marketing pushes, not monthly averages.
- **Lead:** Keep failover drills on readers; scaling does not replace backup and restore practice.

Model worst-case spike with load test on both configs. Pick the curve you can explain on an invoice slide.""",
    "v4 additions: httpx async vs requests+thread pool for fan-out internal calls": """Internal fan-out is waiting on neighbors; async shines when I/O overlap is real, threads win when libraries block and team skill favors simplicity.

### httpx async
- **Mechanics:** Single event loop schedules many concurrent HTTP calls with timeouts and limits via semaphores; backpressure is explicit in code.
- **Tradeoffs:** Blocking SDKs cannot join without `to_thread`; debugging requires async literacy; one long CPU task stalls the loop.
- **Fit:** I/O-bound orchestration services already on asyncio with structured cancellation.

### requests + thread pool
- **Mechanics:** Familiar blocking calls across worker threads; easy integration with legacy code and synchronous metrics hooks.
- **Tradeoffs:** Thread count caps throughput; context switching overhead; harder graceful shutdown if pools are unbounded.
- **Fit:** Small fan-out counts, team velocity on sync code, and workloads dominated by few slow dependencies.

### Fan-out discipline
- **Lead:** Set global concurrency caps per dependency; async without limits still DOS partners.
- **Lead:** Propagate deadlines so tail calls abort instead of piling up.
- **Lead:** Compare p99 under synthetic slow neighbor; the winner is stability, not hello-world benchmarks.

Pick async if median fan-out exceeds a handful and you enforce limits. Otherwise threads plus strict pool size are fine.""",
    "v4 additions: protobuf vs json vs msgpack on internal grpc services": """On the wire inside the mesh, bytes and CPU matter at millions of RPS, but developer ergonomics and schema evolution decide whether teams actually comply.

### Protobuf
- **Mechanics:** Compact binary on gRPC with strong codegen and field numbers for backward-compatible evolution. Reflection and unknown field handling are built for versioning.
- **Tradeoffs:** Human debugging needs tooling; schema registry discipline required; dynamic languages pay compile steps in CI.
- **Fit:** Stable service contracts, multi-language clients, and performance-sensitive east-west RPC.

### JSON
- **Mechanics:** Ubiquitous debuggability and browser-friendly tooling; grpc-gateway or REST bridges reuse same structs if mapped carefully.
- **Tradeoffs:** Larger payloads and parse cost; numbers and enums bite naively; schema enforcement weaker without OpenAPI glue.
- **Fit:** Rapid iteration, mostly dynamic languages, and traffic volumes modest enough that CPUs are not the bottleneck.

### MessagePack
- **Mechanics:** Binary JSON-like encoding without full protobuf schemas; smaller than JSON with similar schemaless flexibility in some stacks.
- **Tradeoffs:** Weaker ecosystem on some runtimes; lacks protobuf's field-id evolution story; fewer generated docs for newcomers.
- **Fit:** Internal services wanting compression without adopting full proto pipelines yet.

### Evolution rules
- **Lead:** Never break field numbers; add optional fields and deprecate with metrics on old clients.
- **Lead:** Measure encode/decode plus compression on realistic payloads, not toy structs.
- **Lead:** Keep human-readable escape hatch for incident tcpdump sessions.

Default new gRPC to protobuf; allow JSON at the edge where humans grep logs daily.""",
    "v4 additions: aws secrets manager vs vault vs ssm for db creds rotation": """Database credential rotation must not restart the world at 3am. Compare who holds lease logic, audit, and application reload hooks.

### AWS Secrets Manager
- **Mechanics:** Managed rotation Lambdas for RDS with IAM-scoped access from tasks. Integrates cleanly with ECS/EKS sidecar fetch patterns.
- **Tradeoffs:** AWS lock-in; per-secret cost; custom DBs need you to author rotation Lambdas carefully.
- **Fit:** Mostly AWS data stores and platform team comfortable with Lambda rotation templates.

### HashiCorp Vault
- **Mechanics:** Dynamic database credentials with TTL leases and rich audit devices. PKI and transit encryption ride along when adopted broadly.
- **Tradeoffs:** Vault HA operations, unseal/HSM stories, and client libraries in every service. Misconfigured policies become org-wide outages.
- **Fit:** Multi-cloud, strict lease semantics, and existing Vault operators on payroll.

### SSM Parameter Store (SecureString)
- **Mechanics:** Cheaper secure parameters with KMS; rotation more DIY. Fine for slowly changing secrets with external orchestration.
- **Tradeoffs:** No native DB dynamic creds; easy to accidentally bake long-lived secrets into AMIs; audit trails depend on CloudTrail wiring.
- **Fit:** Low churn secrets and small teams pairing SSM with controlled deploy pipelines to push new URLs.

### Rotation reality
- **Lead:** Apps must hot-reload pools on secret change; rotation without pool flush causes auth storms.
- **Lead:** Test dual-credential window before revoking old password globally.
- **Lead:** Log access without printing secret values; auditors want who, not what.

Match tool to where databases live. Optimize for lease duration your connection pools tolerate.""",
    "v4 additions: loki vs elk vs cloudwatch for k8s app logs with cardinality pain": """Kubernetes logs amplify cardinality when labels duplicate pod names across high churn. Pick backends whose cost model matches label discipline.

### Loki
- **Mechanics:** Indexes labels, not full text, keeping chunks in object storage; LogQL queries push filtering to queriers. Fits Prometheus label mental model.
- **Tradeoffs:** Expensive queries if apps log unstructured novels; ingest limits need tuning; retention and compaction ops remain.
- **Fit:** Teams already on Grafana stack and willing to enforce log label budgets.

### ELK (Elasticsearch/OpenSearch logging)
- **Mechanics:** Full-text inverted indexes with rich search and aggregations on log fields. Beats and Fluent Bit ship events into indices daily rolled.
- **Tradeoffs:** Index size explodes with high-cardinality fields like `user_id` on every line; cluster costs dominate without aggressive drop rules.
- **Fit:** Heavy investigative search needs and staff who can ILM hot-warm-cold indices.

### CloudWatch Logs
- **Mechanics:** Native on AWS with subscription filters to Lambda or Firehose; IAM integration is straightforward for ECS/EKS.
- **Tradeoffs:** Query ergonomics and costs at scale; cross-account visibility needs organization plumbing; vendor lock comfort varies.
- **Fit:** AWS-centric fleets wanting managed path with modest query complexity.

### Cardinality hygiene
- **Lead:** Ban high-cardinality labels at ingest; sample debug logs in prod.
- **Lead:** Structured JSON with stable keys beats printf surprises in Loki and ELK alike.
- **Lead:** Measure dollars per GB ingested monthly; finance feels this before SRE names it.

Start with strict label policy, then choose backend matching your existing dashboards.""",
    "v4 additions: canary deploy vs blue/green vs feature flags for payment api": """Payment APIs need rollback faster than marketing can tweet. Deploy strategy separates traffic shift risk from code path risk.

### Canary deploy
- **Mechanics:** Gradually shift small traffic percentage to new version while watching error rate and latency SLOs. Automated rollback hooks on burn alerts.
- **Tradeoffs:** Requires good metrics and compatible schema between versions during window; sticky sessions or idempotency must survive mixed versions.
- **Fit:** Teams with automated analysis and appetite for partial exposure.

### Blue/green
- **Mechanics:** Stand full idle stack, switch load balancer atomically after smoke tests. Fast rollback is flipping back.
- **Tradeoffs:** Double resource cost; schema migrations must be backward compatible across both colors; long-lived greens become snowflakes.
- **Fit:** Hard SLO contracts and infra budget for duplicated capacity during deploy window.

### Feature flags
- **Mechanics:** Decouple release from exposure; dark launch new logic behind flag targeting internal tenants first.
- **Tradeoffs:** Flag debt and inconsistent state if data migrations lag; not a substitute for bad deploy hygiene.
- **Fit:** Gradual business logic rollout when binary deploy is all-or-nothing too harsh.

### Payment specifics
- **Lead:** Pair any strategy with idempotent charge keys and reconciliation dashboards.
- **Lead:** Never run irreversible schema change without expand-contract across at least two deploys.
- **Lead:** Practice rollback in business hours; midnight muscle memory is fiction.

Use canary with automated burn rollback for payment paths; flags for logic toggles inside compatible schema.""",
    "v4 additions: read replicas vs caching layer for dashboard heavy read path": """Dashboards hammer predictable aggregates; replicas extend read capacity while caches trim repeated work. Wrong pick shows up as stale tiles or melting primaries.

### Read replicas
- **Mechanics:** Route reporting queries to replicas with routing middleware; async replication means reads can lag primaries.
- **Tradeoffs:** Replica catch-up during write spikes; more copies to backup and monitor; ORMs may accidentally hit primary without guards.
- **Fit:** SQL-shaped dashboards needing fresh-enough data within seconds of replication lag you accept.

### Caching layer
- **Mechanics:** Redis or in-process LRU for hot aggregate keys with TTL and explicit invalidation on writes. Collapses duplicate heavy queries during refresh storms.
- **Tradeoffs:** Invalidation bugs look like product lies; memory limits; cold cache after deploy causes thundering herd unless single-flight protects.
- **Fit:** Highly repetitive queries, tolerate minute-level staleness, and keys map cleanly to entities.

### Dashboard path
- **Lead:** Measure which queries repeat per page load; cache those before buying replicas.
- **Lead:** Show replication lag on internal dashboards finance trusts; hide lag and tickets follow.
- **Lead:** Precompute nightly rollups if intraday precision is theater.

Combine rollups plus short TTL cache; add replicas when CPU on serving queries stays high after caching wins.""",
    "v4 additions: why does p99 spike when you add more pods without touching code - rank causes": """Extra pods should help until coordination, pools, and load balancing make tails worse. Rank suspects by how often they appear after scale events.

### Most likely first
- **Lead:** Traffic to not-ready replicas while readiness flaps or warm-up is incomplete; means look fine while tails suffer on young pods.
- **Lead:** Connection pool multiplication saturates database auth and `max_connections` without query load rising proportionally.
- **Lead:** Cache coldness after deploy spreads duplicate expensive reads across more clients simultaneously.

### Next suspects
- **Lead:** Service mesh or LB imbalance sends disproportionate traffic to a subset of instances missing subset load balancing config.
- **Lead:** JVM/Node warm-up and JIT on new pods answer slowly for minutes unless readiness waits for warmup traffic.
- **Lead:** Retry storms amplify when new pods briefly error during secret mount or config race.

### Prove it quickly
- **Lead:** Plot latency versus pod age since start; if p99 tracks youth, fix probes and warm-up.
- **Lead:** Graph DB connections per pod sum; if it scales linearly with pod count, cap pools.
- **Lead:** Compare cache hit rate and origin QPS during rollout windows.

Fix pool sizing and readiness before buying more hardware. Scale connections with math, not hope.""",
    "v4 additions: incident triage order when api 500s, db cpu 95%, and queue lag growing": """When three alarms fire together, customers still need a story. Order work to restore safe partial service before perfect root cause.

### Stabilize customer path (minutes 0-10)
- **Lead:** Assign one incident commander; stop drive-by config changes without notes.
- **Lead:** Shed nonessential traffic, disable heavy crons, and pause marketing pushes if they load the failing path.
- **Lead:** Communicate externally only facts you can verify: scope, workaround, next update time.

### Database at 95% CPU
- **Lead:** Inspect top sessions and locks; kill runaway reporting or add temporary rate limits on expensive endpoints.
- **Lead:** Check replication lag and pool wait; scaling replicas helps only if primary is not melting on writes.
- **Lead:** Avoid schema fixes during fire unless clearly related; prefer toggles and routing.

### API 500s with queue lag
- **Lead:** Correlate 500 timestamps with deploys and dependency latency; roll back latest change if boundary fits.
- **Lead:** Drain or skip poison queue messages blocking consumer progress; lag growth often blocks recovery even after DB eases.
- **Lead:** Raise consumer concurrency only after downstream can handle it.

### After breathing room
- **Lead:** Capture timeline with UTC stamps for postmortem; support tickets cluster around missing narrative.
- **Lead:** Split parallel tracks: customer mitigation owner and root-cause investigator.

Restore partial service first, then chase root cause with evidence retained.""",
    "v4 additions: module monolith vs 6 services for 8-person team shipping weekly": """Eight engineers shipping weekly cannot operate six services with distinct on-call maps without features slowing. Modular monoliths exist for this trade.

### Module monolith
- **Mechanics:** Clear internal module boundaries, enforced imports, and separate schemas inside one deployable. Refactors stay synchronous without network failure modes.
- **Tradeoffs:** Discipline required so modules do not become balls of mud; scaling limits hit when one process cannot vertical scale further.
- **Fit:** Small team, shared release train, and need to move fast with one observability baseline.

### Six services
- **Mechanics:** Independent deploys and scaling per bounded context; failures can isolate if boundaries are real.
- **Tradeoffs:** Distributed tracing, contract tests, version skew, and platform tax consume the same engineers who build features.
- **Fit:** Proven organizational pain in one domain that benefits from isolation, not slide-deck cosplay.

### Weekly ship test
- **Lead:** Count on-call rotations; six services need six runbooks someone trusts.
- **Lead:** Extract only after a module boundary has stable interfaces and painful deploy coupling, not before.
- **Lead:** Prefer monolith plus asynchronous events over synchronous mesh for cross-module work initially.

Stay monolith with modules until one boundary has measurable incident isolation value. Extract that one slice first.""",
}