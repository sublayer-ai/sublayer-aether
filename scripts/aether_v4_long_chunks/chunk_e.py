# ruff: noqa: E501
CHUNK: dict[str, str] = {
    "v4 additions: break down where memory leaks hide in long-running asyncio workers": """Asyncio workers look idle while RSS climbs because retention hides behind awaits and C extensions.

### Reference cycles and closures
- **Lead:** Callbacks on event loops capture large request contexts until loops reset; weak refs or scoped cleanup after `await` chains matter.
- **Lead:** Module-level caches keyed by request id without TTL grow forever on long processes.
- **Lead:** ORM identity maps or session scopes accidentally global across tasks duplicate rows in RAM.

### Native and library leaks
- **Lead:** C extensions allocating outside Python heap bypass `tracemalloc` until OOM kill surprises cgroup limits.
- **Lead:** Unclosed aiohttp sessions and SSL contexts leak connectors slowly under error paths.
- **Lead:** Buffers in batch aggregators retained after exceptions skip `finally` cleanup.

### Concurrency traps
- **Lead:** `create_task` fire-and-forget without tracking piles up when producers outpace slow consumers.
- **Lead:** Periodic loops scheduled on each reload duplicate timers in dev patterns copied to prod.
- **Lead:** Global semaphores never released after timeout paths stall backlog while memory holds pending payloads.

Correlate `tracemalloc` snapshots with OS RSS weekly. Fix top retained path before tweaking event loop policy.""",
    "v4 additions: compare optimistic vs pessimistic locking for seat reservation": """Seat reservations fight oversell under concurrency; optimism assumes conflicts are rare, pessimism pays lock cost up front.

### Optimistic locking
- **Mechanics:** Read version column; update with `WHERE version = ?` incrementing on success; abort and retry on conflict.
- **Tradeoffs:** Retry storms on hot shows; UX must handle failure gracefully; database still churns on contested rows.
- **Fit:** Low collision domains or abundant seats where retries are cheap.

### Pessimistic locking
- **Mechanics:** `SELECT ... FOR UPDATE` holds row lock until transaction completes; guarantees exclusive hold during checkout timer.
- **Tradeoffs:** Deadlocks if lock order inconsistent; connections held longer; pool exhaustion when holds stretch during slow payment gateways.
- **Fit:** Scarce inventory with predictable short hold windows and strict no-oversell policy.

### Reservation UX
- **Lead:** Short TTL holds with visible countdown reduce lock duration.
- **Lead:** Idempotent payment callbacks so releasing lock after charge retry does not double-sell.
- **Lead:** Load-test hot rows, not average events.

Use pessimistic locks on final seat row during payment; optimistic elsewhere if inventory is wide.""",
    "v4 additions: nginx ingress vs traefik vs aws alb for grpc and websocket": """GRPC needs HTTP/2 end to end; WebSockets need upgrade headers preserved. Ingress choice determines idle timeouts and TLS termination quirks.

### NGINX Ingress
- **Mechanics:** Mature annotations for timeouts, body size, and cert-manager integration. gRPC via appropriate backend protocol annotations on supported versions.
- **Tradeoffs:** Annotation sprawl; config reload semantics; WebSocket upgrades need careful proxy settings and buffer tuning.
- **Fit:** Teams standardized on NGINX with existing Helm charts and L7 familiarity.

### Traefik
- **Mechanics:** Dynamic config from k8s CRDs; automatic cert renewal; native gRPC and WebSocket routes in many setups.
- **Tradeoffs:** Debugging middleware chains; different metric story; community examples vary by version.
- **Fit:** Shops wanting ingress-as-code with frequent route churn and Let's Encrypt automation.

### AWS ALB
- **Mechanics:** Managed L7 with target groups per service; gRPC support on ALB; integrates with WAF and Cognito at edge.
- **Tradeoffs:** AWS lock-in; cost per LCU; k8s integration via controller adds another moving part.
- **Fit:** EKS-centric deployments already paying for ALB and IAM-bound auth at edge.

### Long-lived connections
- **Lead:** Align idle timeouts client, ingress, and upstream; mismatches cause silent half-open streams.
- **Lead:** Health checks should not kill WebSockets; use dedicated readiness for GRPC services.
- **Lead:** Test upgrades during active GRPC streams before production switch.

Pick controller your platform can upgrade quarterly without customer-visible TLS regressions.""",
    "v4 additions: partition kafka by user vs by tenant for noisy neighbor isolation": """Partition keys define ordering and blast radius. Users give fine ordering; tenants isolate billing-heavy neighbors.

### Partition by user
- **Mechanics:** All events for one user land in order on a partition; consumers scale with partition count.
- **Tradeoffs:** Hot users create hot partitions; cross-user analytics need separate topics or streams.
- **Fit:** Product features needing strict per-user ordering like activity timelines.

### Partition by tenant
- **Mechanics:** Large customers colocate on dedicated partitions or topic prefixes; throttle per tenant at producers.
- **Tradeoffs:** Uneven partition sizes; small tenants share partitions still possibly noisy; rebalancing tenants is manual craft.
- **Fit:** B2B SaaS with whale tenants and contractual isolation requirements.

### Isolation tactics
- **Lead:** Measure per-partition byte rate; alert before consumer lag becomes SLA breach.
- **Lead:** Quota noisy tenants at publish API, not only downstream consumers.
- **Lead:** Keep poison messages from stalling entire tenant partition via DLQ per domain.

Start tenant keys for B2B; user subkeys inside consumer processing if ordering allows loosening.""",
    "v4 additions: managed grafana vs datadog vs self-hosted victoria stack for metrics": """Metrics stacks differ by dollar curve, cardinality guardrails, and who gets paged when scrapes fail.

### Managed Grafana Cloud
- **Mechanics:** Hosted Mimir/Prometheus/Loki stacks with usage billing; integrates with OSS agents teams already run.
- **Tradeoffs:** Costs rise with cardinality; some enterprises want data residency commitments in contract.
- **Fit:** Teams liking Prometheus semantics without running durable TSDB themselves.

### Datadog
- **Mechanics:** Rich APM, RUM, and vendor integrations with polished UI and anomaly detection defaults.
- **Tradeoffs:** Per-host and custom metric pricing hurts when tags sprawl; egress from on-prem needs agents and spend discipline.
- **Fit:** Org prioritizing fast time-to-insight and willing to pay for integrated platform.

### VictoriaMetrics / self-hosted
- **Mechanics:** Efficient storage for Prometheus remote write; you operate retention, HA, and upgrades on your metal or cloud.
- **Tradeoffs:** Headcount for on-call; backup and query performance tuning becomes yours.
- **Fit:** High series volume with SRE team that already runs stateful platforms.

### Cardinality discipline
- **Lead:** Drop high-cardinality labels at ingestion regardless of vendor.
- **Lead:** SLO dashboards first; exotic APM later.
- **Lead:** Prove total cost of ownership for three years, not free-tier month.

Choose stack matching existing traces/logs alignment to reduce silo hopping during incidents.""",
    "v4 additions: explain cap tradeoffs for a shopping cart during partition drills": """Shopping carts touch inventory, pricing, and session state. During partitions, pick whether users see errors or stale carts consciously.

### CP-ish behavior
- **Mechanics:** Fail closed on cart writes when quorum lost; users see errors but avoid merging conflicting quantities silently.
- **Tradeoffs:** Revenue dip during partition; requires clear UX copy and retry guidance.
- **Fit:** High-value carts where oversell or wrong price is unacceptable.

### AP-ish behavior
- **Mechanics:** Continue serving cached cart locally or on regional replica; reconcile merges when partition heals with conflict rules.
- **Tradeoffs:** Users may checkout against stale inventory; support load rises; compensations after merge hurt trust.
- **Fit:** Low-stakes browsing carts or regions where brief inconsistency beats hard outage.

### Partition drill practice
- **Lead:** Simulate network drop between app and inventory service while checkout button is hot.
- **Lead:** Measure duplicate order rate with idempotent checkout keys during healing.
- **Lead:** Document customer messaging before drill, not during.

Default carts toward available reads with explicit stale badges; fail checkout closed when inventory cannot be confirmed.""",
    "v4 additions: jwt access-only vs access+refresh rotation for spa + mobile": """Short access tokens limit breach window; refresh tokens enable silent reauth but become high-value theft targets.

### Access-only (longer lived)
- **Mechanics:** Single token in memory with shorter SPA lifetime enforced client-side; fewer moving parts on auth server.
- **Tradeoffs:** Stolen token valid longer; revocation requires deny lists or short TTL anyway; mobile background refresh harder.
- **Fit:** Low-risk read-heavy apps with aggressive global TTL and minimal scopes.

### Access + refresh rotation
- **Mechanics:** Short access JWT with rotating refresh stored HttpOnly for web or secure enclave on mobile; refresh endpoint detects reuse attacks.
- **Tradeoffs:** Implementation complexity; refresh storms during outages; secure storage differences across platforms.
- **Fit:** Mixed SPA and mobile clients needing seamless sessions without wide bearer exposure.

### Client storage
- **Lead:** Never refresh in localStorage on web; HttpOnly cookies with CSRF defenses beat XSS-exposed bearer tokens.
- **Lead:** Bind tokens to device key on mobile where OS supports it.
- **Lead:** Log refresh failures with correlation id, not token bodies.

Rotate refresh tokens with reuse detection for production SPAs; keep access under ten minutes.""",
    "v4 additions: incremental materialized views vs streaming flink for near-real-time kpi": """Near-real-time KPIs can refresh in-database incrementally or flow through a stream processor. Complexity and correctness differ.

### Incremental materialized views
- **Mechanics:** Postgres or warehouse MVs refresh changed partitions only; schedules or triggers kick recompute.
- **Tradeoffs:** Lag minutes typical; complex MV definitions hard to test; heavy refresh still contends with OLTP without isolation.
- **Fit:** Dashboards tolerating few-minute delay with team strong in SQL.

### Streaming Flink
- **Mechanics:** Event-time windows, watermarks, and stateful operators compute KPIs continuously from Kafka sources.
- **Tradeoffs:** Ops for checkpoints, state backend, and schema upgrades; exactly-once wiring to sinks needs care.
- **Fit:** Sub-minute SLAs, complex sessionization, and platform team for stream processing.

### KPI correctness
- **Lead:** Define event-time vs processing-time; late events change funnels.
- **Lead:** Backfill path must match streaming logic or executives see two truths.
- **Lead:** Start with SQL MV until lag complaints are measured, not imagined.

MV first; Flink when lag SLO breaks and SQL refresh cost is proven high.""",
    "v4 additions: hexagonal ports/adapters vs clean architecture for a payment domain": """Payment domains need testable cores without frameworks leaking in. Both patterns push domain logic inward; naming differs more than benefits.

### Hexagonal (ports/adapters)
- **Mechanics:** Domain defines ports; adapters implement HTTP, DB, and gateway clients. Swap fakes in tests without containers.
- **Tradeoffs:** Boilerplate mapping DTOs; risk of anemic domain if ports mirror database one-to-one.
- **Fit:** Teams describing integrations as plug-in sides around a stable core.

### Clean architecture layers
- **Mechanics:** Entities, use cases, interface adapters, frameworks; dependency rule points inward.
- **Tradeoffs:** Folder ceremony; juniors may cargo-cult layers without isolating business rules.
- **Fit:** Orgs documenting architecture decisions with layer diagrams auditors recognize.

### Payment focus
- **Lead:** Test use cases with in-memory fakes of ledger and processor ports before talking about folders.
- **Lead:** Keep idempotency and money types in entities, not controllers.
- **Lead:** Adapters handle retries; core records intent and state transitions only.

Pick whichever name your team will enforce in code review; ports/adapters is often less religious.""",
    "v4 additions: compare git merge vs rebase policy for a team that ships daily": """Daily shipping needs readable history without rewrite battles on shared branches.

### Merge commits
- **Mechanics:** Preserve branch topology with explicit merge nodes; good for tracing feature integration and concurrent work.
- **Tradeoffs:** Noisy logs if everyone merges everything; bisect can traverse merges with care.
- **Fit:** Teams valuing audit trail of when features entered main and multi-release branches.

### Rebase + fast-forward
- **Mechanics:** Linear history by replaying commits atop main before push; cleaner `git log` for bisect.
- **Tradeoffs:** Rewriting shared commits hurts collaborators; force-push risk on protected branches if policy weak.
- **Fit:** Small teams with strong branch hygiene and private feature branches only.

### Daily ship policy
- **Lead:** Protect main with CI; squash optional if tickets map one-to-one.
- **Lead:** Never rebase commits others pulled; education beats tooling bans.
- **Lead:** Automate changelog from ticket ids regardless of graph shape.

Squash merge to main with branch merges allowed locally. Prioritize readable main over graph aesthetics.""",
}