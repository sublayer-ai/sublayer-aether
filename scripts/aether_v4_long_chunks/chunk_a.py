# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: event billing - postgres+citus vs dynamodb single-table for invoices and replay": """Invoice replay is a correctness problem before it is a storage mascot contest. You need idempotent ingestion, auditable ledger lines, and rebuild paths when a projection drifts.

### Postgres + Citus
- **Mechanics:** Keep canonical rows relational with constraints; shard large tenants on Citus so OLTP stays local. Drive replay from an append-only table or logical decoding into rebuild jobs that can be re-run per window.
- **Tradeoffs:** Cross-shard refunds and reporting need explicit choreography. Coordinator failure and rebalance events become skills your on-call must own, not a vendor ticket.
- **Fit:** Teams already on Postgres, finance still asks ad hoc SQL, and you can staff migration tooling for shard keys.

### DynamoDB single-table
- **Mechanics:** Model invoices, events, and idempotency in composite PK/SK patterns; streams feed compensating writers. Conditional updates guard balances when webhook retries stack up.
- **Tradeoffs:** Hot partitions on whale tenants, tricky joins when audits ask questions you did not denormalize, and debugging that wants SQL habits.
- **Fit:** Stable access graphs per tenant class, high write velocity, and engineers who enjoy IaC-heavy item design.

### How to decide
- **Lead:** Pilot one tenant class on each side with induced duplicate delivery and measure reconciliation time, not demo latency.
- **Lead:** Require finance-readable audit exports before cutover; if only engineers can query it, month-close will hurt.
- **Lead:** Pick the store whose failure modes your least senior on-call can explain without opening three wikis.

Run chaos on replay before you debate warehouse logos. Roll back on one boundary, not the whole billing plane.""",
    "v4 additions: sidekiq+redis vs solid_queue for 2M rails jobs/day - what breaks first on each": """At two million jobs a day, Redis memory, connection count, and retry behavior hurt before Ruby CPU does. The question is which failure makes a Tuesday expensive.

### Sidekiq + Redis
- **Mechanics:** Redis lists hold ready work; Sidekiq processes BRPOP with concurrency per process. Retry middleware schedules backoffs in the same Redis, so poison jobs loop visibly in the Web UI.
- **Tradeoffs:** Memory caps when queues balloon during outages; big payloads bloat RAM; single Redis primary becomes the whole company's circulatory system unless you replicate and isolate queues.
- **Fit:** Mature Rails shop, existing Redis on-call, and willingness to split critical queues onto isolated instances.

### Solid Queue
- **Mechanics:** Jobs live in Postgres tables with indexes for scheduled and claimed work, using `FOR UPDATE SKIP LOCKED` semantics. Fewer moving parts if the DB is already HA.
- **Tradeoffs:** Write amplification on hot tables; vacuum and index bloat if claim churn is messy; DB outages stall workers and OLTP together unless pools are segregated.
- **Fit:** Teams allergic to another datastore tier and able to tune statement timeouts, partial indexes, and dedicated DB roles for workers.

### What breaks first
- **Lead:** On Sidekiq, Redis memory or connection saturation during a retry storm; on Solid Queue, lock contention and autovacuum drag on the jobs table.
- **Lead:** Both punish unbounded retries and huge JSON args; fix job design before swapping gems.
- **Lead:** Measure p95 queue latency and DB/Redis CPU during simulated downstream failure, not happy-path throughput alone.

Instrument claim latency and retry depth per queue. Split billing and mail onto different infrastructure before you need heroics.""",
    "v4 additions: kafka vs nats jetstream for internal domain events (not a public firehose)": """Internal domain events want ordered boundaries, schema discipline, and consumers your teams actually operate. Neither broker removes the need for idempotent handlers.

### Kafka
- **Mechanics:** Durable partitions with configurable retention; consumer groups coordinate partition assignment. Log compaction suits changelog topics when keys are stable.
- **Tradeoffs:** Broker footprint, ZooKeeper/KRaft upgrades, and rebalance storms when consumers flap. Exactly-once is expensive; most teams settle for at-least-once plus idempotency.
- **Fit:** Many teams already on Kafka, heavy throughput, and mature schema registry culture.

### NATS JetStream
- **Mechanics:** Streams with interest-based retention and lighter ops footprint; good for command-like fanout and work queues with simpler mental models than full log compaction theater.
- **Tradeoffs:** Ecosystem depth for connect-style ETL is thinner; very large retained logs need disk planning; cross-region story differs from Kafka's war-tested multi-DC patterns.
- **Fit:** Small platform group, modest retention, wanting quick cluster bring-up without a dedicated four-person broker guild.

### How to choose internally
- **Lead:** List every consumer and its required ordering scope (per user, per tenant, global).
- **Lead:** Test duplicate delivery and partial consumer outage; lag alerts must page a human who can pause publishers safely.
- **Lead:** Prefer the stack your org already pays on-call for unless Kafka's ecosystem is load-bearing.

Start with one bounded context and one poison-message playbook. Expand streams after consumers prove idempotent.""",
    "v4 additions: graphql vs dedicated bff rest for a mobile client on bad LTE": """Bad LTE punishes chatty TLS handshakes and oversized payloads more than query language debates. Mobile needs predictable shapes, retry-safe reads, and tight error semantics.

### GraphQL at the edge
- **Mechanics:** One HTTP round trip can bundle fields if resolvers batch backend calls with DataLoader-style patterns. Clients request only fields they render, trimming JSON bytes on slow links.
- **Tradeoffs:** Naive resolvers N+1 the database; persisted queries and complexity limits take work. Caching at CDN layers is harder than cacheable REST resources unless you engineer keys carefully.
- **Fit:** Rapidly evolving screens and a backend team willing to own resolver performance as a product concern.

### Dedicated BFF REST
- **Mechanics:** Coarse endpoints tuned per screen (`GET /home-feed`) collapse internal fan-out server-side. HTTP caching headers, ETags, and CDN rules stay familiar to ops.
- **Tradeoffs:** More endpoints to version; product needs can sprawl into BFF logic unless you enforce boundaries. Duplication across iOS/Android if BFF is not the single mobile contract.
- **Fit:** Stable release trains, clear screen ownership, and platform engineers who like boring HTTP.

### On flaky networks
- **Lead:** Prefer idempotent GETs and pagination cursors that survive partial failure; avoid mega responses that timeout mid-download.
- **Lead:** Pin TLS session resumption and HTTP keep-alive; handshake cost dominates on high-latency links.
- **Lead:** Instrument client-side TTFB and bytes per screen; optimize that before schema aesthetics.

Ship one critical offline-friendly screen both ways in a spike, measuring bytes and failure recovery. Keep the winner on a short rollback leash.""",
    "v4 additions: build in-house feature flags vs launchdarkly for 15 engineers": """Fifteen engineers can build flags quickly and regret operating them for years. Compare build cost to on-call surface and audit expectations.

### In-house flags
- **Mechanics:** Store variants in Postgres or Redis, evaluate in app middleware, expose an admin UI with auth. Audit trails and kill switches live in your deploy pipeline.
- **Tradeoffs:** Targeting rules grow messy; mobile clients need versioning; incidents happen when flag cache TTLs lie. Every framework repo forks slightly different SDKs without discipline.
- **Fit:** Simple boolean toggles, strong internal auth, and platform engineers with time to harden evaluation paths.

### LaunchDarkly (managed)
- **Mechanics:** SDKs stream rule updates; targeting by attributes, segments, and experiments is the product. Offloads UI and experimentation workflow from your sprint capacity.
- **Tradeoffs:** Per-seat and MAU pricing; outages become third-party dependency; regulated environments need contract review on data residency.
- **Fit:** Product wants gradual rollouts and experiment metrics without building a growth engineering platform.

### For a team your size
- **Lead:** Count non-boolean needs up front: percentage rollouts, user segments, audit who flipped what.
- **Lead:** If only release toggles, Git-based config plus deploy may beat a service tax.
- **Lead:** Require a documented kill switch drill quarterly; flashy UI without runbooks is theater.

Pick the path whose outage you can survive during payment week. Start with server-side flags only; mobile streaming rules can wait.""",
    "v4 additions: opensearch vs postgres fts for product search with filters": """Product search with filters wants fast faceting, typo tolerance, and relevance tuning without corrupting transactional invariants.

### OpenSearch
- **Mechanics:** Inverted indexes back text relevance, analyzers, and aggregations for filters. Index pipelines denormalize catalog fields; aliases swap for zero-downtime reindex.
- **Tradeoffs:** Cluster sizing, shard skew, and mapping migrations when PMs rename facets. Data drift if sync from OLTP lags or fails silently.
- **Fit:** Heavy query load, fuzzy matching, and relevance experimentation as a first-class product feature.

### Postgres FTS
- **Mechanics:** `tsvector` columns with GIN indexes plus SQL for filters; materialized views or join tables for facets. Keeps search inside the transactional boundary for small catalogs.
- **Tradeoffs:** Ranking tuning is clunkier; large catalogs hit vacuum and index size limits; complex facets may fight the planner without careful denormalization.
- **Fit:** Moderate catalog size, team strong in SQL, and latency budgets that tolerate milliseconds not sub-10ms at huge QPS.

### Operational truth
- **Lead:** Define sync contract: outbox, CDC, or nightly rebuild; measure staleness SLO customers feel.
- **Lead:** Load-test filtered queries with realistic cardinality; hot facets dominate RAM on either stack.
- **Lead:** Version analyzer changes; relevance regressions are product bugs, not "search team mysteries."

Prototype top ten customer queries on both paths with real skewed data. Pick the one your on-call can reindex under pressure.""",
    "v4 additions: temporal vs celery for long-running human-in-the-loop workflows": """Human-in-the-loop work spans days, not milliseconds. You need durable timers, visible stuck states, and activities that survive worker restarts without double-charging.

### Temporal
- **Mechanics:** Workflow code is deterministic history replay; activities perform side effects with retry policies. Signals and queries expose approval steps to UIs without polling hacks.
- **Tradeoffs:** Operational learning curve, worker versioning during deploys, and cluster care if self-hosted. Good SDK ergonomics still require idempotent activities.
- **Fit:** Many long flows, strict audit of state transitions, and budget for managed cloud or a small platform team.

### Celery
- **Mechanics:** Tasks chained or chorded with result backends; beat schedules periodic polls for human input. Simpler when flows fit minutes and you already run workers.
- **Tradeoffs:** Durable state in Redis or the DB becomes bespoke; long sleeps are fragile; human approval often devolves into status tables plus cron unless you build hard.
- **Fit:** Shorter tasks, existing Celery muscle, and tolerance for custom state machines in SQL.

### Pick for humans in the loop
- **Lead:** Map each wait state to a timeout and escalation path; stuck approvals must page someone.
- **Lead:** Simulate worker crash mid-activity; recovery must not duplicate external side effects.
- **Lead:** Prefer Temporal when history replay is cheaper than writing your own saga tables.

Pilot one refund or onboarding flow end to end. Measure time-to-diagnose stuck workflows before standardizing.""",
    "v4 additions: minikube vs kind vs docker desktop k8s for onboarding new hires": """Onboarding clusters should boot in minutes, mirror prod enough to teach probes and manifests, and not melt laptops.

### minikube
- **Mechanics:** VM or container driver with addons for ingress and storage; `minikube tunnel` helps reach LoadBalancer types locally.
- **Tradeoffs:** Heavier than kind on some hosts; driver quirks on Windows and Apple Silicon; upgrades lag prod versions if neglected.
- **Fit:** Workshops needing persistent volumes and a closer feel to small prod clusters.

### kind
- **Mechanics:** Kubernetes nodes as Docker containers; fast multi-node tests via `kind create cluster`. Great in CI and for chart dry runs.
- **Tradeoffs:** No painless LoadBalancer story without port maps; storage addons need extra config; new hires must understand Docker-in-Docker limits.
- **Fit:** Teams that want fast reset, teach kubectl fundamentals, and align with CI kind clusters.

### Docker Desktop Kubernetes
- **Mechanics:** Single-node control plane integrated with Docker networking; one toggle for many designers and full-stack hires.
- **Tradeoffs:** Version tied to Docker Desktop releases; resource defaults starve pods; differs from prod CNI and ingress classes.
- **Fit:** Fastest path for app engineers who already run Docker and only need basic apply/debug cycles.

### Onboarding pick
- **Lead:** Match local to CI tutorial cluster to reduce "works on my machine" for Helm charts.
- **Lead:** Document CPU/RAM guardrails; starving kubelet causes mystifying probe failures on day one.
- **Lead:** Teach one ingress path and one observability stub; not every addon at once.

Standardize one golden `dev up` script. Switch tools later if CI demands multi-node tests.""",
    "v4 additions: vitess vs cockroach vs vanilla postgres when sharding rumors start": """Sharding rumors usually mean one tenant or table outgrew disciplined indexing, not that SQL died. Escape options differ in ops tax and query honesty.

### Vitess
- **Mechanics:** MySQL-compatible sharding with VTGate routing; familiar SQL for many teams migrating from monolithic MySQL/Maria habits, though Postgres shops sometimes pivot whole stacks.
- **Tradeoffs:** Topology complexity, resharding projects, and application awareness for some vindexes. Excellent at YouTube-scale patterns, heavy on platform headcount.
- **Fit:** Massive horizontal write scale with compatible ORM patterns and appetite for Vitess specialists.

### CockroachDB
- **Mechanics:** Distributed SQL with serializable default isolation; range replication spanners-style. Survives node loss without manual failover scripts.
- **Tradeoffs:** Latency on cross-region writes, tuning for ORMs, and storage costs. Some Postgres extensions and exact compatibility gaps matter for niche SQL.
- **Fit:** Global clusters needing survivable nodes with SQL semantics and budget for licensing or managed service.

### Vanilla Postgres (still)
- **Mechanics:** Partitioning, read replicas, connection poolers, and ruthless indexing often buy years. Citus or native partition pruning before betting the company on migration.
- **Tradeoffs:** Single-primary ceilings remain; manual shard planning if you outgrow vertical scale.
- **Fit:** Team knows Postgres, workloads still partitionable, and one noisy tenant can be throttled without reshaping everything.

### Before you shard
- **Lead:** Prove a hot tenant problem with query and row stats; throttle and archive first.
- **Lead:** Model cross-shard transactions you cannot avoid; they dominate cost on every option.
- **Lead:** Staff on-call for the destination for two quarters, not demo week.

Run a capacity plan with six-month growth. Shard only when bounded pilots fail on a single well-tuned primary.""",
    "v4 additions: wasm at edge vs plain lambda for auth token normalization": """Token normalization at the edge trims origin load and tightens latency, but security boundaries and debuggability change when code runs on someone else's POP.

### Wasm at the edge
- **Mechanics:** Lightweight modules rewrite headers, strip claims, or enforce audience checks before requests hit origin. Cold starts are smaller than full language runtimes on many CDNs.
- **Tradeoffs:** Limited syscalls and crypto libraries; key rotation must be pushable globally; logs are thinner than central Lambda. Supply-chain signing for modules matters.
- **Fit:** High QPS auth adjacency, strict latency SLOs at many PoPs, and platform team comfortable with edge deploy pipelines.

### Plain Lambda (regional)
- **Mechanics:** Familiar runtimes, VPC if needed, KMS for secrets, and rich observability with X-Ray or OTel. Authorizers integrate cleanly with API Gateway patterns teams know.
- **Tradeoffs:** Extra hop unless API Gateway caches; regional latency for distant users; concurrency limits during auth storms unless provisioned.
- **Fit:** Moderate traffic, heavy custom logic, or dependencies Wasm cannot carry yet.

### Security and ops
- **Lead:** Never log raw tokens; edge and central both need redaction rules tested.
- **Lead:** Practice global key revocation within minutes; stale JWKS at edge bricks logins.
- **Lead:** Load-test cold starts after deploy; auth spikes coincide with product launches.

Prototype with your top three client geographies. Measure p95 auth latency and error budgets before moving signing keys to the edge.""",
}