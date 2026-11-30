# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: sql window functions vs app-side aggregation for cohort retention": """Cohort retention is a window over events per user. Doing it in SQL keeps data local to the truth; doing it in app code ships more bytes and risks logic forks.

### SQL window functions
- **Mechanics:** `LAG`, `ROW_NUMBER`, and cohort bucketing in one query with partitions on `user_id` ordered by event time. Database optimizes spools when indexes match.
- **Tradeoffs:** Complex SQL harder to test; ORMs fight expressive windows; wrong `DISTINCT` silently skews cohorts.
- **Fit:** Analysts and backend sharing one warehouse or Postgres with stable schemas.

### App-side aggregation
- **Mechanics:** Stream events per user in application memory or Spark workers, building cohort maps with custom data structures.
- **Tradeoffs:** Higher data movement; memory ceilings on large histories; duplicated business rules between batch and online paths.
- **Fit:** Highly customized cohort definitions changing weekly with product-led iteration outside SQL release cadence.

### Correctness checks
- **Lead:** Golden tests on tiny fixtures with hand-counted cohorts before trusting either path.
- **Lead:** Watch for timezone boundaries; midnight UTC vs local shifts D1 retention.
- **Lead:** Index driving keys: `(user_id, event_time)` or partitioned event tables.

Start SQL until product churn forces a DSL. Move slices to app/stream only when definitions outgrow maintainable queries.""",
    "v4 additions: idempotency keys vs saga vs outbox for double-charge prevention": """Double charges are duplicate side effects, not mysterious ghosts. Pick the guard at the boundary where money leaves.

### Idempotency keys
- **Mechanics:** Clients send unique keys; server stores outcome keyed by hash and returns same response on retry. Works at HTTP edge before deeper workflow.
- **Tradeoffs:** Key TTL and storage growth; cross-service calls need key propagation; does not orchestrate multi-step refunds alone.
- **Fit:** Single payment capture endpoint with straightforward retry semantics.

### Saga with compensations
- **Mechanics:** Choreography or orchestration across services with defined undo steps when later stage fails. Business-aware refunds and voids replace distributed locks.
- **Tradeoffs:** Hard to reason about partial completion; compensations must be idempotent; visibility tooling required.
- **Fit:** Multi-step checkout touching inventory, tax, and ledger with human approvals.

### Transactional outbox
- **Mechanics:** Write business row and outbox event in one DB transaction; relay publishes reliably to bus. Consumers stay at-least-once with idempotent handlers.
- **Tradeoffs:** Relay ops and ordering semantics; not a substitute for compensations across foreign data stores.
- **Fit:** Need guaranteed publish without dual-write races from monolith or single bounded context DB.

### Layered defense
- **Lead:** Idempotency keys at charge API, outbox inside owning service, saga only where multiple databases must coordinate.
- **Lead:** Reconcile ledger nightly; automation plus accounting catches drift keys miss.
- **Lead:** Test duplicate webhook delivery explicitly.

Combine keys plus outbox for most teams before full saga choreography.""",
    "v4 additions: websocket vs sse vs long poll for live notification feed": """Live feeds differ by directionality, proxy friendliness, and battery cost on mobile.

### WebSocket
- **Mechanics:** Full-duplex channel for push and client acks; one connection after upgrade. Great for interactive or high-frequency updates.
- **Tradeoffs:** Stateful servers, sticky routing or pub/sub backplanes, corporate proxies that hate upgrades.
- **Fit:** Chat-grade latency and bi-directional messages.

### Server-Sent Events
- **Mechanics:** One-way HTTP stream from server; automatic browser reconnect with last-event-id. Simpler than WebSockets for notification fanout.
- **Tradeoffs:** Text-oriented; some proxies buffer unless configured; limited IE-era baggage gone but mobile background still tricky.
- **Fit:** Dashboard notifications and activity feeds mostly server push.

### Long polling
- **Mechanics:** Client holds request until events or timeout, then immediately opens next. Works through oldest proxies.
- **Tradeoffs:** Higher latency and connection churn; expensive at scale without coalescing; ugly for thousands of tabs.
- **Fit:** Fallback path and legacy corporate networks.

### Feed choice
- **Lead:** SSE for one-way alerts behind standard HTTP load balancers with idle timeouts tuned.
- **Lead:** Add WebSockets only when client-to-server chatter is frequent.
- **Lead:** Always support backoff and cursor resume so reconnect storms do not DOS you.

Ship SSE first with pagination for history; upgrade subset to WebSockets if product demands.""",
    "v4 additions: sqlite vs postgres for local-first sync prototype": """Local-first prototypes want offline writes with later merge; SQLite is the default pocket database, Postgres is the shared truth server.

### SQLite on device
- **Mechanics:** Embedded file DB with ACID on handset or desktop; conflict resolution lives in app sync layer with vector clocks or version columns.
- **Tradeoffs:** Concurrent writers limited; migration tooling per platform; backup and encryption are app responsibilities.
- **Fit:** Rapid UX iteration, single-user or small shared device data before cloud sync exists.

### Postgres as sync hub
- **Mechanics:** Central server with logical replication or custom merge endpoints; row-level version columns detect conflicts.
- **Tradeoffs:** Not embedded; network required for convergence; you still need client SQLite for true offline unless PWA caches cleverly.
- **Fit:** Multi-user truth store once sync protocol is proven.

### Prototype path
- **Lead:** Define conflict policy upfront: LWW, manual merge, or field-level rules.
- **Lead:** Test airplane mode cycles; prototypes fail on happy-path Wi-Fi only demos.
- **Lead:** Instrument sync lag and conflict counts before scaling schema.

Prototype on SQLite client with thin Postgres API; graduate to hardened sync service when conflicts appear in real edits.""",
    "v4 additions: zstd vs lz4 vs snappy for kafka payload compression tradeoffs": """Broker compression trades CPU on producers and consumers for disk and network bandwidth. Pick algorithm matching payload entropy and latency budget.

### zstd
- **Mechanics:** Strong ratio on JSON and text at moderate CPU; levels tunable for producer threads.
- **Tradeoffs:** Higher CPU than lz4/snappy; decompression cost on hot consumers; level mis-set can stall producer batches.
- **Fit:** Large text events, bandwidth-sensitive cross-AZ replication.

### lz4
- **Mechanics:** Very fast compress/decompress with modest ratio; friendly to low-latency pipelines.
- **Tradeoffs:** Less savings on highly repetitive JSON than zstd; still beats none on chunky messages.
- **Fit:** Mixed microsecond-sensitive services and moderate payload sizes.

### Snappy
- **Mechanics:** Older Google default balancing speed and ratio; ubiquitous in JVM ecosystems.
- **Tradeoffs:** Weaker compression than zstd on text logs; fine for small protobuf records already compact.
- **Fit:** Legacy stacks already benchmarked on snappy with known CPU envelopes.

### Pick with numbers
- **Lead:** Measure end-to-end p95 with compression on consumer hot path, not producer benchmark alone.
- **Lead:** Watch batch linger settings interacting with compression delay.
- **Lead:** Avoid double compression (app gzip plus kafka codec) without realizing.

Try lz4 default; move hot topics to zstd if egress billing hurts.""",
    "v4 additions: mTLS everywhere vs identity-aware proxy for service-to-service auth": """East-west trust can be cryptographic on every hop or centralized at proxies that assert identity headers. Both fail if bypass paths exist.

### mTLS everywhere
- **Mechanics:** Each service presents client cert validated against mesh CA; SPIFFE-style IDs bind to workloads. No implicit trust on plain HTTP inside VPC.
- **Tradeoffs:** Cert rotation, library integration, and debugging TLS handshakes at 2am. Every language must participate.
- **Fit:** Zero-trust mandates and platform team running CA lifecycle.

### Identity-aware proxy
- **Mechanics:** Sidecar or gateway terminates TLS, injects signed identity headers downstream apps validate. Reduces cert sprawl in app code.
- **Tradeoffs:** Apps must reject unsigned headers; proxy compromise is blast-radius event; hop-by-hop trust chain must be tight.
- **Fit:** Incremental adoption where not every binary can load client certs yet.

### Service auth
- **Lead:** Close plaintext east-west paths in security groups; policy without enforcement rots.
- **Lead:** Log authentication failures without leaking cert serials in customer logs.
- **Lead:** Automate short-lived certs; year-long cert folklore breaks deploys.

Start with proxy on critical payment paths; expand mTLS as libraries catch up.""",
    "v4 additions: etcd vs consul for runtime config and leader election": """Small coordination stores win when APIs are boring and failover is automatic, not a ceremony.

### etcd
- **Mechanics:** Raft consensus backing Kubernetes and many operators; watches push config changes; strong consistency for leader keys with leases.
- **Tradeoffs:** Tuned for relatively small values; large config blobs abuse it; operating etcd for non-k8s needs HA discipline.
- **Fit:** Already running etcd for control plane and needing same tooling for app elections.

### Consul
- **Mechanics:** KV with sessions for locks, health checks, and optional service mesh integration. DNS interface familiar to app devs.
- **Tradeoffs:** Another cluster to secure; split-brain stories if gossip misunderstood; watch semantics differ from etcd.
- **Fit:** Service discovery plus config plus health in one product teams can adopt without k8s.

### Elections and config
- **Lead:** Keep values small; store object storage URLs not whole JSON trees in coordination stores.
- **Lead:** TTL leases on leader keys so zombies fail fast.
- **Lead:** Test partition behavior; two leaders duplicate billing unless handlers are idempotent.

Use what your platform already operates. Novel second consensus cluster is rarely worth it.""",
    "v4 additions: rust vs go vs java for a new high-fanout ingestion service": """Ingestion is parse, validate, fan-out, and backpressure management at millions of small messages.

### Rust
- **Mechanics:** Predictable latency without GC pauses; serde and tokio ecosystem for async I/O; memory safety reduces certain crash classes.
- **Tradeoffs:** Compile times and hiring curve; faster iteration for teams new to ownership rules.
- **Fit:** Hard tail latency SLOs and engineers comfortable investing in type-heavy codebases.

### Go
- **Mechanics:** Simple deploy static binaries; goroutines cheap for fan-out; great stdlib for HTTP and GRPC.
- **Tradeoffs:** GC pauses at large heaps; per-request allocations visible at extreme QPS; less granular memory control than Rust.
- **Fit:** Balanced velocity and performance with straightforward ops story.

### Java
- **Mechanics:** Mature streaming libraries, virtual threads improving blocking I/O ergonomics, excellent observability tooling.
- **Tradeoffs:** JVM footprint and warmup; cgroup-aware tuning required in containers; build complexity if not already JVM shop.
- **Fit:** Org standardized on JVM and needs integration with existing Kafka/Spring stacks.

Profile prototypes on real payload distributions. Pick runtime your on-call can tune under fire.""",
    "v4 additions: tikv vs cockroach for globally distributed inventory counts": """Inventory counts need consistent decrements across regions without overselling when partitions heal.

### TiKV (with TiDB)
- **Mechanics:** Row storage on Raft regions; SQL via TiDB layer for familiar queries. Placement driver controls replica locality.
- **Tradeoffs:** Operational learning curve; cross-region write latency; ecosystem smaller than Cockroach in some Western enterprise circles.
- **Fit:** Teams already adopting PingCAP stack and needing horizontal scale with MySQL protocol habits.

### CockroachDB
- **Mechanics:** Serializable SQL by default with multi-active regions; survival goals per table/region configurable.
- **Tradeoffs:** Write latency across oceans; storage cost; some ORM patterns need tuning for contention on hot SKUs.
- **Fit:** Global active-active read/write with Postgres-flavored SQL and budget for managed CRDB.

### Inventory specifics
- **Lead:** Model reservations with short TTL holds before decrementing on hand stock.
- **Lead:** Test split-brain drills: partitions must not double-sell when carts reconcile.
- **Lead:** Keep fulfillment truth near region when regulations demand data locality.

Simulate Black Friday on one hot SKU in both prototypes. Measure oversell rate, not demo SELECT speed.""",
    "v4 additions: columnar parquet in lake vs operational postgres for ml features": """ML features want history and freshness; lakes store cheap history while OLTP holds ground truth for online serving.

### Parquet in the lake
- **Mechanics:** Columnar files partitioned by date and entity keys; Spark or DuckDB batch jobs compute aggregates offline. Reproducible training snapshots by path.
- **Tradeoffs:** Feature staleness tied to pipeline schedule; schema evolution across folders needs governance; small file problems if ingest is noisy.
- **Fit:** Training, backtests, and batch scoring where minutes of lag are acceptable.

### Operational Postgres
- **Mechanics:** Materialized feature rows colocated with transactional data; fresher for online inference via simple queries or cache.
- **Tradeoffs:** Heavy analytics contention on primary without replicas; wide feature tables bloat indexes; not cheap long-term archive.
- **Fit:** Online serving with millisecond reads and moderate feature dimensionality.

### Feature platform
- **Lead:** Define freshness SLO per feature; marketing models differ from fraud models.
- **Lead:** Store point-in-time snapshots for training to avoid leakage from future data.
- **Lead:** Monitor pipeline lag as product metric, not only data team backlog.

Lake for history, Postgres or Redis for online projection populated by governed pipelines.""",
}