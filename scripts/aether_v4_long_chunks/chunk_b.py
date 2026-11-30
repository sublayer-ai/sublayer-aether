# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: s3+athena vs snowflake for ad hoc analytics on parquet logs": """Ad hoc analytics over parquet favors cheap storage and pay-per-scan engines until finance asks for always-on dashboards and role-based entitlements.

### S3 + Athena
- **Mechanics:** Logs land as partitioned parquet in S3; Athena runs Presto-style SQL per query with partition pruning on date and service keys.
- **Tradeoffs:** Small files and wide scans get expensive fast; no persistent warehouse semantics; workgroup limits need guardrails against runaway analysts.
- **Fit:** Spiky internal questions, cold historical archives, and teams comfortable modeling tables as Glue or Hive metastore layouts.

### Snowflake
- **Mechanics:** Managed warehouse with caching, clustering keys, and mature sharing. Semi-structured ingest via stages still wants thoughtful file sizing.
- **Tradeoffs:** Credit burn when warehouses stay large; egress if data lives multi-cloud; licensing and RBAC workflows for regulated reads.
- **Fit:** Many concurrent analysts, SLA dashboards, and need for row access policies without DIY auth glue.

### Cost and governance
- **Lead:** Enforce partition standards in the logging pipeline; bad layout taxes both options.
- **Lead:** Set per-team scan budgets and default time windows; ad hoc without limits becomes a surprise invoice.
- **Lead:** Keep PII out of parquet buckets analysts browse; retrofitting redaction is miserable.

Start with Athena on well-partitioned logs; graduate queries that survive the month to Snowflake marts.""",
    "v4 additions: istio vs linkerd vs no mesh for ~40 microservices and one platform team": """A mesh trades tail latency and cert rotation for uniform mTLS and traffic policy. With one platform team, operability beats feature checklists.

### Istio
- **Mechanics:** Envoy sidecars with rich L7 policies, gateways, and telemetry hooks. Powerful fault injection and traffic splitting when charts are standardized.
- **Tradeoffs:** Resource overhead per pod, complex upgrades, and debugging paths through multiple filters. Easy to misconfigure retries that amplify outages.
- **Fit:** Platform team ready to own a control plane guild and enforce mesh-wide conventions.

### Linkerd
- **Mechanics:** Lightweight Rust micro-proxy focused on mTLS, golden metrics, and simpler CRDs. Less L7 kitchen sink, faster cold paths on many clusters.
- **Tradeoffs:** Smaller policy surface; advanced traffic shaping may still need ingress or gateway layer. Community size differs from Istio.
- **Fit:** Teams wanting mesh benefits without operating a second distributed system inside the distributed system.

### No mesh
- **Mechanics:** mTLS at ingress or identity-aware proxies; libraries handle retries with clear ownership per service. Fewer moving parts in the data plane.
- **Tradeoffs:** Policy drift per repo; east-west TLS gaps if discipline slips; observability must be intentional per SDK.
- **Fit:** Forty services only if golden gRPC/HTTP client libraries and certs are automated already.

### Reality with one platform team
- **Lead:** Measure sidecar CPU/memory at p95 before mandates; margins matter on small nodes.
- **Lead:** Pick the smallest thing that fixes east-west auth gaps you can audit today.
- **Lead:** Delay mesh if ingress plus service accounts plus library retries meet SLOs.

Pilot mTLS on two noisy services. Expand only if incidents drop measurably.""",
    "v4 additions: pgbouncer transaction mode vs session mode under prisma": """Prisma opens short transactions for many queries; PgBouncer mode choice determines whether prepared statements and advisory locks survive.

### Transaction mode
- **Mechanics:** Connections return to the pool after each transaction; multiplexing many app clients onto fewer server backends. Great for stateless request workers.
- **Tradeoffs:** Breaks session-scoped features: prepared statements, `LISTEN`, some `SET` persistence. Prisma may churn prepares unless `pgbouncer=true` and compatible settings.
- **Fit:** High concurrency web tier with quick queries and disciplined migration of session features out of hot paths.

### Session mode
- **Mechanics:** One server connection pinned for client lifetime; behaves like direct Postgres for session semantics.
- **Tradeoffs:** Pooling benefits shrink toward connection cap math; pod scale-out can still exhaust `max_connections` without discipline.
- **Fit:** Apps needing temp tables, advisory locks per session, or ORM patterns that assume sticky connections.

### With Prisma specifically
- **Lead:** Use transaction mode with Prisma docs settings for PgBouncer; verify migrate and introspection run on direct URLs, not pooled.
- **Lead:** Watch for idle-in-transaction leaks from long requests holding pool slots hostage.
- **Lead:** Load-test pool wait time, not just query latency; saturation shows as mysterious timeouts.

Split direct admin connections from pooled app traffic. Alert on pool client wait histograms.""",
    "v4 additions: redpanda vs kafka for on-prem event bus with strict change control": """On-prem with strict change control favors brokers that upgrade like appliances and expose Kafka APIs without zookeeper nostalgia.

### Redpanda
- **Mechanics:** Kafka protocol compatible in a C++ binary without JVM broker heap tuning; raft quorum baked in for simpler topology on racks you own.
- **Tradeoffs:** Smaller operational lore than decade-old Kafka; verify client quirks on exactly-once or idempotent producer settings you rely on.
- **Fit:** Teams wanting on-prem with fewer JVM broker fires and willingness to validate workloads on newer implementations.

### Apache Kafka
- **Mechanics:** Battle-tested tooling for connect, mirror-maker, cruise control, and hiring pool. KRaft reduces ZK burden but upgrades remain a project.
- **Tradeoffs:** JVM GC pauses, partition leadership churn during brokers maintenance, and change windows that security teams scrutinize.
- **Fit:** Org already standardized on Kafka toolchain and has runbooks for broker replacement.

### Change-control lens
- **Lead:** Favor the stack your CAB has approved images for; novelty becomes calendar risk.
- **Lead:** Run dual consumer soak tests on poison messages and rebalancing before production cutover.
- **Lead:** Document rollback: topic export, downstream pause switches, and maximum tolerable lag.

Bake failover drills into quarterly maintenance. Pick broker your on-call can rebuild from artifacts in the runbook.""",
    "v4 additions: clickhouse vs bigquery for funnel queries over 500M rows/day": """Half-billion-row funnels need columnar scans with tight partition keys and honest cost caps when marketing runs wild experiments.

### ClickHouse
- **Mechanics:** MergeTree tables with sorting keys and materialized views pre-aggregate steps. On-prem or self-managed cloud keeps data close to ingestion pipes.
- **Tradeoffs:** You operate merges, parts, and replicas; bad sorting keys make filters miserable; schema migrations need planning.
- **Fit:** Engineers who want sub-second dashboards at scale and can own cluster tuning.

### BigQuery
- **Mechanics:** Serverless slots or on-demand billing over columnar storage in GCP; nested/repeated fields model events cleanly. IAM ties into enterprise identity.
- **Tradeoffs:** Egress and slot contention; costs spike on full table scans without partition filters; less control over hardware hints.
- **Fit:** Teams already on GCP billing with analysts fluent in SQL and tolerant of per-query accounting.

### Funnel specifics
- **Lead:** Model event time partitions and user keys up front; funnel SQL replays expensive if keys are wrong.
- **Lead:** Precompute step counts for top dashboards; raw scans for everything do not survive launch day.
- **Lead:** Load-test concurrent marketing segments; cardinality explodes cohort joins.

Replay yesterday's launch traffic on both candidates with spend alarms armed. Keep the winner on rollbackable dbt or SQL artifacts.""",
    "v4 additions: oauth device flow vs auth code+pkce for cli and tv apps": """CLIs and TVs cannot safely embed client secrets or host a loopback browser reliably. Pick flows that resist phishing and device typing pain.

### Device authorization flow
- **Mechanics:** User enters short code on a phone or laptop while the device polls token endpoint until authorized. Designed for input-constrained UIs.
- **Tradeoffs:** Slower UX and polling load; users can be tricked into approving wrong codes if UI copy is sloppy. Requires crisp branding on consent screens.
- **Fit:** TVs, printers, and headless appliances without secure browser redirect surfaces.

### Auth code + PKCE
- **Mechanics:** Public native or CLI client uses code challenge instead of secret; user completes login on a capable device and returns code to the CLI via loopback or paste.
- **Tradeoffs:** Loopback ports clash on shared machines; copy-paste flows annoy power users; still better than implicit grants.
- **Fit:** Developer CLIs, desktop apps, and mobile with system browser.

### Threat model
- **Lead:** Bind codes to client instance and rotate short-lived verification URLs; log consent client_id without secrets.
- **Lead:** Rate-limit device code attempts; brute forcing short codes is a real classroom attack.
- **Lead:** Prefer system browser, not embedded WebViews, on platforms that allow it.

Ship TV on device flow and CLI on PKCE first; do not reuse SPA confidential patterns on public clients.""",
    "v4 additions: renovate vs dependabot vs manual bumps in a regulated environment": """Regulated bumps need attestations, predictable PR volume, and humans who can explain a CVE closure to auditors.

### Renovate
- **Mechanics:** Highly configurable grouping, schedules, and version pinning across ecosystems. Self-hosted bot possible for repos that cannot phone home freely.
- **Tradeoffs:** YAML policy complexity; mis-grouping can merge unrelated major bumps; requires tuning so CI is not perpetually red.
- **Fit:** Polyglot monorepos wanting grouped minor patches nightly and controlled major windows.

### Dependabot
- **Mechanics:** Native GitHub integration with security advisories and simple schedules. Low setup for teams already on GH with standard workflows.
- **Tradeoffs:** Less flexible grouping; noisy on monorepos; air-gapped or non-GH hosts need another path.
- **Fit:** GitHub-centric shops with moderate repos and security dashboard culture.

### Manual with policy
- **Mechanics:** Humans bump on cadence with signed change records tying CVE to ticket, test evidence, and deploy window.
- **Tradeoffs:** Drift and heroics; engineers forget transitive deps until scans scream.
- **Fit:** Ultra-strict environments where every dependency change needs CAB paper trail and bot PRs are politically blocked.

### Regulated hygiene
- **Lead:** Automate minors; gate majors behind integration suites and SBOM archive.
- **Lead:** Prove reproducible builds after bumps; auditors ask about checksums, not bot logos.
- **Lead:** Separate prod images from dev dependency churn so Renovate noise does not block releases.

Pick bot plus mandatory human approval on production tracks. Manual alone rarely survives two years.""",
    "v4 additions: celery beat vs airflow for scheduled data pulls and retries": """Scheduled pulls want idempotent tasks, visible failure history, and backoff that does not DOS your own partners.

### Celery beat
- **Mechanics:** Beat scheduler enqueues tasks to workers you already run; results and retries reuse Celery configuration. Good for hourly sync jobs colocated with app workers.
- **Tradeoffs:** DAG visibility is DIY; long chains sprawl across modules; timezone mistakes duplicate or skip windows quietly.
- **Fit:** Small number of periodic jobs tied to the same Python codebase and Redis/Rabbit ops you know.

### Airflow
- **Mechanics:** DAGs define dependencies, SLAs, and backfill; UI shows run history for operators. Executors push work to k8s or celery underneath.
- **Tradeoffs:** Airflow itself is a service to patch; overkill for three cron scripts; testing DAGs needs discipline.
- **Fit:** Many interdependent ETL steps, clear ownership by data platform, and need to reprocess date partitions safely.

### Retries and partners
- **Lead:** Cap retries and jitter calls to external APIs; partners will ban you during their outage plus yours.
- **Lead:** Persist watermark cursors in the database, not only in task memory, so duplicate schedules do not double-pull.
- **Lead:** Alert on missed SLAs, not only task failure; silent skip is worse than red task.

Start Celery beat until graphs appear; migrate slices to Airflow when backfill stories multiply.""",
    "v4 additions: tcp keepalive tuning vs application heartbeats for stale connection bugs": """Half-open TCP connections fool load balancers and clients until someone notices hung requests. Combine kernel hints with app-level liveness both sides understand.

### TCP keepalive tuning
- **Mechanics:** OS probes idle connections after `tcp_keepalive_time` with interval and probe counts before drop. LB idle timeouts must align or one side thinks the socket is fine.
- **Tradeoffs:** Platform-wide sysctl changes affect all apps; too aggressive kills slow legitimate streams; mobile NATs vary wildly.
- **Fit:** Long-lived internal RPC meshes where you control both endpoint sysctl and LB idle settings.

### Application heartbeats
- **Mechanics:** Periodic ping frames or lightweight RPCs detect wedged peers even when TCP still looks ESTABLISHED. gRPC keepalive and WebSocket pings are examples.
- **Tradeoffs:** Extra traffic and clock sensitivity; mis-tuned intervals cause false positives; must propagate through proxies that buffer or terminate differently.
- **Fit:** Public internet clients, WebSockets, and any path through intermediaries that swallow TCP keepalive semantics.

### Debugging stale bugs
- **Lead:** Log who closed first and with what code; asymmetry diagnoses middleboxes.
- **Lead:** Set client, server, and LB idle timeouts in documented order, not three mystery defaults.
- **Lead:** Test sleep/resume on laptops and LTE handoff; mobile exposes half-open pairs desktops hide.

Layer app heartbeats on customer paths; use TCP tuning on east-west links you own end to end.""",
    "v4 additions: ebs gp3 vs io2 for postgres data volume on aws": """Postgres latency is WAL fsync and checkpoint shaped; EBS type sets baseline IOPS and latency variance under burst.

### gp3
- **Mechanics:** Baseline IOPS and throughput configurable independent of size; cheaper default for moderate OLTP with predictable daily peaks.
- **Tradeoffs:** Burst credits still matter on undersized provisioning; noisy neighbor effects lower than io2 but not zero; tune `iops`/`throughput` explicitly instead of defaults.
- **Fit:** Cost-sensitive SaaS with monitored p95 query latency and headroom on autovacuum IO.

### io2 Block Express
- **Mechanics:** Higher sustained IOPS per volume with lower latency variance; multi-attach options for rare clustered patterns most Postgres avoids on single primary.
- **Tradeoffs:** Price climbs quickly; over-provisioning wastes budget; still not a substitute for bad queries or missing indexes.
- **Fit:** Hard latency SLOs, large working sets, or IO saturation proven on gp3 after query tuning.

### Postgres on EBS
- **Lead:** Separate WAL and data volumes if checkpoints contend; measure `checkpoint_write_time`.
- **Lead:** Size for autovacuum and index builds concurrently, not only steady OLTP.
- **Lead:** Alarm on `VolumeQueueLength` and `BurstBalance`; credits hide problems until launch day.

Prove IO wait in `pg_stat_io` before jumping to io2. gp3 with honest IOPS targets wins often.""",
}