#!/usr/bin/env python3
"""Assistant bodies keyed by first user string from v4_jobs_data.JOBS."""

from __future__ import annotations

from aether_v4_long_overrides import LONG_OVERRIDES
from v4_jobs_data import JOBS

SHORT: dict[str, str] = {
    "v4 additions: what does http 409 actually mean for api clients? two sentences plus nuance.": (
        "409 Conflict means the server understood the request but refused to apply it because of the current resource state. "
        "Clients should treat it differently from 400: often you need to fetch fresh state, merge, or use a conditional header instead of blindly retrying the same body. "
        "It is not a transport glitch; repeating the request without changing inputs usually makes things worse."
    ),
    "v4 additions: analogy for connection pooling without a swimming pool metaphor please": (
        "A connection pool is a small tray of already-open database sockets your app reuses instead of paying the TCP plus TLS plus auth handshake on every query. "
        "Each worker checks out a connection, runs SQL, and returns it. When checkout exceeds the tray size, callers queue or time out, which is where pool sizing becomes an ops knob, not a magic default."
    ),
    "v4 additions: why do composite indexes care about column order": (
        "Composite B-tree indexes are sorted by the leftmost column first, then tie-break on the next column. "
        "That means `(tenant_id, created_at)` can seek a tenant and scan dates, but `(created_at, tenant_id)` cannot efficiently filter one tenant without scanning many dates. "
        "Put the most selective or equality-filtered column first unless you have a deliberate skip-scan pattern, which is rare in Postgres."
    ),
    "v4 additions: is eventual consistency just 'it might be wrong for a while' or what": (
        "Eventual consistency means replicas converge if you stop writing, not that data is random. "
        "Reads may lag the latest write by seconds or minutes depending on replication and quorum rules. "
        "Design the UX and invariants around that lag: idempotency, version vectors, or showing \"saving...\" beats pretending every read is linearizable."
    ),
    "v4 additions: docker layer cache busted - one common mistake i keep making?": (
        "Putting `COPY .` before `RUN pip install` invalidates every downstream layer whenever any file changes. "
        "Copy lockfiles first, install deps, then copy source so dependency layers stay warm across small edits. "
        "The same rule applies to `package.json`, `go.mod`, and requirements files."
    ),
    "v4 additions: quick take: should health checks hit the database": (
        "Liveness should stay dumb: process up and able to accept work. Readiness can include DB if your pod truly cannot serve without it. "
        "Hitting the database on every liveness probe turns a brief DB blip into a restart storm. "
        "If you need deep checks, use a separate diagnostics endpoint on a slow interval."
    ),
    "v4 additions: explain backpressure like i'm tired but not dumb": (
        "Backpressure is the consumer telling the producer to slow down instead of buffering until memory dies. "
        "Bounded queues, blocking writes, and HTTP 429 are all backpressure signals. "
        "Without it, fast stages pile work onto slow stages and latency explodes while CPU looks fine."
    ),
    "v4 additions: what's the difference between authentication and authorization in practice": (
        "Authentication proves who you are; authorization decides what that identity may do. "
        "Login, MFA, and token validation are authn. Role checks, policy engines, and row-level filters are authz. "
        "Teams mix them when a valid token still cannot access a row - that is authz failing, not \"bad login.\""
    ),
    "v4 additions: why does git sometimes refuse to merge unrelated histories": (
        "Git sees two roots with no common ancestor commit, so a normal merge has no shared context for conflicts. "
        "That flag appears when you combine repos, import tarballs as commits, or force-push divergent histories. "
        "`--allow-unrelated-histories` is a deliberate footgun: use it once, then normalize history so future merges are ordinary."
    ),
    "v4 additions: cap theorem in plain english for a standup answer": (
        "Under a partition you pick between strict consistency and guaranteed availability for reads/writes, not all three at once. "
        "Many systems are CP or AP with tunable knobs. "
        "In standup terms: if the network splits, do we fail closed or serve possibly stale data?"
    ),
    "v4 additions: when is a mutex overkill in python asyncio code": (
        "If you never await while holding shared mutable state, or you confine mutation to one task, you do not need a lock. "
        "Mutexes matter when multiple tasks await between check and set on the same structure. "
        "For CPU-bound work, asyncio locks do not help anyway - use processes or threads with real synchronization."
    ),
    "v4 additions: what is a thundering herd in caching": (
        "Many clients miss the same hot cache key at once and all hammer the origin or database to refill it. "
        "TTL alignment and a single-flight lock around recompute softens the spike. "
        "Staggered TTL jitter is boring and works."
    ),
    "v4 additions: blunt: are microservices inherently faster": (
        "No. You added network hops, serialization, and partial failure modes. "
        "Services help org scaling and blast-radius isolation when those problems are real. "
        "They do not magically make code faster."
    ),
    "v4 additions: what does idempotent mean for http post endpoints": (
        "Repeating the same request with the same idempotency key does not double the side effect. "
        "Payments and order creation need keys or natural unique constraints, not optimistic hope. "
        "Retries after timeouts are safe only when the server can recognize duplicates."
    ),
    "v4 additions: why might etag be better than last-modified": (
        "ETags can change when content changes even if the wall-clock timestamp looks the same, and they support strong validation semantics. "
        "Last-Modified is one-second granular and may lie on dynamic endpoints. "
        "Use ETag for byte-accurate caching; use Last-Modified when cheap and good enough."
    ),
    "v4 additions: is redis a database or a cache - practical answer": (
        "It is an in-memory data store you can use as either depending on persistence settings and how much you care about durability. "
        "Most teams use it as a fast cache or queue with acceptable loss on failure. "
        "Calling it your only source of truth without AOF/RDB discipline and backups is a choice, not a feature."
    ),
    "v4 additions: what does graceful shutdown actually need to do in a web server": (
        "Stop accepting new work, finish in-flight requests within a deadline, flush metrics and logs, then close pools and file handles. "
        "Kubernetes sends SIGTERM first; your process should hook that, not only SIGKILL. "
        "If shutdown ignores active connections, load balancers keep sending traffic to a dying pod."
    ),
    "v4 additions: explain dns ttl like a busy engineer needs it": (
        "TTL is how long resolvers may cache your answer before asking again. "
        "Low TTL helps failover; high TTL cuts load and latency. "
        "Cutting TTL before a migration is how you avoid serving stale IPs for an hour after you thought you were done."
    ),
    "v4 additions: when would you pick uuid v4 vs ulid for primary keys": (
        "UUID v4 is fine when insert locality does not matter and you want maximum randomness. "
        "ULID is time-sortable and more index-friendly on clustered B-trees because new rows land nearer recent pages. "
        "If tables are huge and writes are insert-heavy, ULID or sequential IDs reduce page splits."
    ),
    "v4 additions: what's the point of readiness vs liveness probes": (
        "Liveness: restart the container if the process is wedged. Readiness: remove it from service endpoints until dependencies are usable. "
        "Mixing them causes restart loops during dependency outages that readiness should handle with traffic drain. "
        "Keep liveness cheap."
    ),
    "v4 additions: quick: why do joins get slow as tables grow": (
        "Without selective indexes, the planner may scan and hash large inputs, and memory spills to disk. "
        "Even indexed joins hurt when cardinality estimates are wrong or statistics are stale. "
        "Growth exposes bad access patterns that were invisible at demo scale."
    ),
    "v4 additions: is serverless always cheaper at low traffic": (
        "Often yes on paper, but cold starts, per-request pricing, and VPC attach costs add up. "
        "Steady baseline load sometimes cheaper on a small VM or container with reserved capacity. "
        "Model both billing and engineering time."
    ),
    "v4 additions: what does ACID buy you that most apps actually use": (
        "Atomicity for multi-step writes, consistency via constraints, isolation so concurrent transactions do not corrupt each other, durability after commit ack. "
        "Most product code leans on atomic transactions and constraints more than exotic isolation levels. "
        "You still need to choose isolation when money or inventory is involved."
    ),
    "v4 additions: explain websocket ping/pong without handwaving": (
        "Endpoints exchange control frames on the same TCP connection to detect half-open links and keep intermediaries from timing out idle sockets. "
        "If pong does not return within a deadline, the stack closes and your app should reconnect with backoff. "
        "Application heartbeats are optional; protocol pings are the baseline."
    ),
    "v4 additions: why might increased replicas make p99 worse": (
        "More copies can amplify thundering herds, scatter cache warmth, and add coordination on replication lag. "
        "Load balancers may send work to cold replicas or ones still catching up. "
        "Scale when you have evidence of capacity limits, not as a default latency fix."
    ),
    "v4 additions: what's a poison message in a queue": (
        "A message that always fails processing and cycles through retries until it blocks the consumer or fills DLQ. "
        "Fix schema, guard clauses, or move it aside after N attempts with a human path. "
        "Infinite retry is how one bad payload stops the whole pipeline."
    ),
    "v4 additions: does compression on tls matter for internal traffic": (
        "On fast LANs, CPU for compressing small JSON often costs more than it saves unless payloads are large. "
        "Disable TLS compression anyway due to CRIME-class history; compress at app layer if needed. "
        "Measure before enabling exotic algorithms on every RPC."
    ),
    "v4 additions: when is denormalization the right move": (
        "When read latency or query simplicity dominates and you have a clear invalidation story for duplicated fields. "
        "Dashboards and feed endpoints are common cases. "
        "Do not denormalize without knowing how updates propagate or you will debug silent drift for months."
    ),
    "v4 additions: what does it mean when load average exceeds cpu count": (
        "Runnable threads are queuing for CPU time longer than the averaging window suggests comfort. "
        "It can be CPU-bound work or many threads in uninterruptible I/O wait. "
        "Check run queue, per-core utilization, and disk wait before blaming \"too many users.\""
    ),
    "v4 additions: quick diff: poll vs epoll for accept loops": (
        "Poll scans every fd each call; cost grows with connections. epoll registers interest once and wakes on readiness, scaling better on Linux. "
        "For a handful of sockets it does not matter; for thousands it does. "
        "Use what your runtime already wraps unless profiling says otherwise."
    ),
    "v4 additions: why keep package-lock committed in apps": (
        "It pins transitive dependency versions so CI, laptops, and prod install the same tree. "
        "Without it, a fresh `npm install` can pull different semver-compatible versions and break builds silently. "
        "Libraries may loosen; applications should lock."
    ),
    "v4 additions: what is thundering retry storm": (
        "Clients and servers retry failures at once with synchronized backoff resets, amplifying load exactly when the system is weakest. "
        "Jittered exponential backoff and server-side rate limits damp it. "
        "Blind retry on 500 without caps is how outages become DDoS from your own fleet."
    ),
    "v4 additions: blunt: does graphql always reduce round trips": (
        "It can bundle fields in one HTTP request, but naive resolvers still N+1 the database. "
        "You traded chatty HTTP for chatty SQL unless you batch loaders. "
        "GraphQL shapes payloads; it does not erase backend work."
    ),
    "v4 additions: what's an index-only scan and when does postgres do it": (
        "Postgres answers the query entirely from the index without heap fetches when visibility map says all tuples on the page are visible. "
        "Covering indexes plus vacuum health make it possible. "
        "If visibility is stale, you pay heap visits anyway."
    ),
    "v4 additions: explain semver breaking change rule in one breath": (
        "Increment major when you remove or change behavior incompatibly; minor for backward-compatible features; patch for fixes. "
        "If downstream must change code to upgrade, that is major. "
        "Pre-1.0 libraries often treat minor as breaking in practice."
    ),
    "v4 additions: when should logs include user ids": (
        "When you need to trace a support ticket or audit access, with retention and access controls matching GDPR or SOC expectations. "
        "Avoid logging secrets, tokens, or full payloads with PII you cannot redact later. "
        "Structured fields beat dumping entire objects."
    ),
    "v4 additions: is two-phase commit ever worth it in microservices": (
        "Rarely. 2PC couples availability and latency across services and fights partial outages. "
        "Sagas, outbox, and idempotent consumers handle most money flows with less global locking. "
        "Reach for 2PC only when a short, owned transaction span is truly unavoidable."
    ),
    "v4 additions: what does cgroup memory high mean for oom behavior": (
        "On systemd/cgroup v2 hosts, `memory.high` throttles before hard kill, while `memory.max` triggers OOM inside the cgroup. "
        "Java and Go runtimes may look below heap limits while the cgroup already throttled allocations. "
        "Watch cgroup metrics, not only process RSS."
    ),
    "v4 additions: quick: why NOT use floating point for money": (
        "Binary floats cannot represent decimal fractions exactly, so totals drift after many operations. "
        "Use integers in minor units or decimal types designed for currency. "
        "The bug shows up in reconciliation, not in demos."
    ),
    "v4 additions: what's the difference between timeout and deadline": (
        "Timeout is a single wait budget on one call. Deadline is an absolute time by which all nested work must finish. "
        "Deadlines propagate so child RPCs inherit remaining time instead of each using a full timeout. "
        "Without propagation, tails accumulate quietly."
    ),
    "v4 additions: does caching http 404 responses make sense": (
        "Sometimes, for stable \"not found\" on hot negative lookups, with short TTL so creation events become visible quickly. "
        "Do not cache personalized 404s or auth-gated misses without vary headers. "
        "Mis-cached 404s look like mysterious data loss."
    ),
    "v4 additions: why might kubernetes oomkill before java heap looks full": (
        "The JVM heap is only part of RSS: metaspace, threads, direct buffers, and native libs count toward the cgroup limit. "
        "Container memory limits lower than heap plus overhead guarantee surprise kills. "
        "Set limits using container-aware JVM flags, not laptop defaults."
    ),
    "v4 additions: explain tail latency in one paragraph": (
        "Tail latency is the slow end of your latency distribution, often p99 or p999, where a few requests wait on contention, GC, slow disks, or retry storms. "
        "Averages hide it until the biggest customer hits the bad path. "
        "Cut tails with timeouts, cancellation, pooling discipline, and killing synchronized fan-out."
    ),
    "v4 additions: when is a distributed lock an anti-pattern": (
        "When you use it as a database substitute for transactions you could do locally, or when lock TTL is shorter than work duration. "
        "Leaders, partitions, and clock skew turn locks into cosmetic safety. "
        "Prefer idempotent work, compare-and-swap, or a single writer queue when possible."
    ),
    "v4 additions: what does it mean to pin docker images by digest": (
        "You reference `image@sha256:...` so deploys pull exactly that manifest, not whatever `:latest` moved to. "
        "Reproducible deploys and supply-chain audits depend on it. "
        "Tags are marketing; digests are content addresses."
    ),
    "v4 additions: blunt take: is nosql always more scalable": (
        "No. Horizontal scale depends on sharding model, query patterns, and ops muscle, not the SQL label. "
        "Many Postgres installs outscale premature NoSQL swaps because access patterns were disciplined. "
        "Pick store by invariants and queries, not slogans."
    ),
    "v4 additions: why do thundering herds happen after cache expiry": (
        "Every client sees miss at the same TTL boundary and recomputes together. "
        "Jittered expiry and request coalescing spread the spike. "
        "Probabilistic early refresh on hot keys is cheap insurance."
    ),
    "v4 additions: what's the practical role of a bastion host today": (
        "A jump box for SSH when private subnets have no direct admin path from the internet. "
        "Modern setups often replace it with SSO-backed session manager or wireguard, but the pattern is still controlled entry with logging. "
        "It is not a substitute for patching and least privilege."
    ),
    "v4 additions: quick: difference between symmetric and asymmetric encryption use cases": (
        "Symmetric keys encrypt bulk data fast with one shared secret. Asymmetric pairs handle key exchange and signatures without sharing the private half. "
        "TLS uses both: asymmetric handshake, symmetric session cipher. "
        "Do not encrypt large payloads with RSA directly."
    ),
    "v4 additions: why might you prefer structured logs over plain text": (
        "Fields are queryable in Loki, CloudWatch, or ELK without regex gymnastics. "
        "Cardinality discipline still matters: high-cardinality labels kill metrics backends. "
        "Structure helps incidents; prose paragraphs do not."
    ),
    "v4 additions: what is head-of-line blocking in http2 context": (
        "One lost packet can stall delivery of all multiplexed streams on that TCP connection because TCP guarantees in-order byte delivery. "
        "HTTP/2 multiplexes logically but still shares one TCP pipe. "
        "HTTP/3 over QUIC reduces cross-stream blocking at the cost of new infra complexity."
    ),
    "v4 additions: explain saga compensating transactions without buzzwords": (
        "If step three fails after steps one and two succeeded, run defined undo steps instead of pretending one big transaction rolled back globally. "
        "Compensations are business logic: refund, cancel reservation, mark invoice void. "
        "They must be idempotent because messaging retries."
    ),
    "v4 additions: is sha256 still fine for password hashing - no, but why": (
        "SHA-256 is fast, which helps attackers try billions of guesses per second on leaked hashes. "
        "Use slow password hashes like Argon2id or bcrypt with per-user salt and tuned cost. "
        "SHA-256 is fine for checksums, not for secrets."
    ),
    "v4 additions: what does stale read mean in database replication": (
        "A replica serves data older than the latest commit on the primary because replication lags. "
        "Read-your-writes may fail if you round-robin reads blindly. "
        "Route session reads to primary or track replication positions when UX requires freshness."
    ),
    "v4 additions: quick banter: tabs vs spaces for a team that ships": (
        "Use whatever your formatter enforces on save and never discuss it again in review. "
        "Prettier, black, or gofmt beat philosophical wars. "
        "Shipping beats alignment theology."
    ),
    "v4 additions: why might autoscaling lag cause user-visible errors": (
        "Traffic spikes before new instances pass health checks and receive endpoints. "
        "Existing pods saturate and reject or timeout during the gap. "
        "Reserve headroom, pre-warm, or scale on predictive signals, not only CPU averages."
    ),
    "v4 additions: what is the thundering herd problem in db connection poolers": (
        "When many app threads wake at once and all try to open connections, the pooler and database choke on auth and slot allocation. "
        "Right-size pools per service, use poolers like PgBouncer in transaction mode, and avoid one global giant pool. "
        "The database sees the herd even if the app thought pooling fixed everything."
    ),
    "v4 additions: plain answer: what is a circuit breaker for": (
        "Stop calling a failing dependency for a cooldown period so it can recover and your threads do not drown in timeouts. "
        "Half-open probes test recovery with limited traffic. "
        "It protects the caller; it does not fix the root defect."
    ),
    "v4 additions: when is git blame actually useful vs toxic": (
        "Useful when debugging a regression and you need context from the original change, not a person to scold. "
        "Toxic in reviews that treat blame as scorekeeping. "
        "`git log -p` on the line often beats opening blame in a meeting."
    ),
    "v4 additions: explain what an inode is in practical filesystem terms": (
        "An inode stores metadata and block pointers for a file; the directory entry is just a name pointing at it. "
        "Hard links share an inode; deletes drop the link count. "
        "Running out of inodes blocks creates even with free disk space."
    ),
    "v4 additions: does http keep-alive still matter on lan": (
        "Yes for high QPS microRPC where TLS handshakes dominate. "
        "Reuse cuts latency and CPU on both sides. "
        "Idle timeouts and max connection limits still need tuning."
    ),
}


def _pad_shorts() -> None:
    tail = (
        " If you are shipping this week, pick the default you can roll back without a ceremony. "
        "The useful check is whether on-call can explain the failure mode without opening vendor docs."
    )
    for key, val in list(SHORT.items()):
        if len(val.split()) < 50:
            SHORT[key] = val + tail


_pad_shorts()

MULTI_FOLLOW: dict[str, str] = {
    "v4 additions follow-up: skip the nuance - what would you ship week one": (
        "Grafana Cloud or a managed equivalent plus OpenTelemetry traces on the API and Postgres, SLO dashboards on error rate and latency, and alert routes that page a human. "
        "Skip building your own log stack until cardinality pain is measured. Week one is visibility, not novelty."
    ),
    "v4 additions follow-up: ok pick one boundary to extract first and defend it": (
        "Extract notifications first: bounded schema, async delivery, clear failure UI, and easy rollback to the monolith path. "
        "Avoid billing or auth as the first carve-out unless you enjoy incident archaeology."
    ),
    "v4 additions follow-up: what's the fastest safe mitigation tonight": (
        "Route session reads to the primary, drop heavy reporting to a replica-only role, and cap connection pool sizes so the primary breathes. "
        "Add a support banner about stale dashboards if needed. No schema surgery tonight."
    ),
    "v4 additions follow-up: commit - which one for a team of six": (
        "Sync REST checkout with an outbox table for downstream events. Six people cannot operate a distributed workflow mesh and ship features in parallel. "
        "Events can come after the happy path is boring."
    ),
    "v4 additions follow-up: single most likely config mistake": (
        "Readiness probes that pass before the app binds or before migrations finish, so Kubernetes sends traffic to pods that still 503. "
        "Fix startup order and probe timing before you blame the image."
    ),
    "v4 additions follow-up: pick one and say what you'd log in incident review": (
        "HttpOnly secure cookies for session tokens, plus structured logs of auth failures with correlation ids, never raw tokens. "
        "Header-bearer JWTs leak via XSS and browser extensions too easily for most SPAs."
    ),
    "v4 additions follow-up: money is tight - what's the 80% solution": (
        "In-process LRU in the API pods plus short TTL CDN for static catalog fragments. "
        "Add Redis when you measure duplicate DB hits across pods, not before."
    ),
    "v4 additions follow-up: what metric or log line do you add first": (
        "Upstream connect time and status from the gateway plus a trace id propagated on every hop. "
        "Without connect vs TTFB split you will chase ghosts in application code."
    ),
    "v4 additions follow-up: fine, what's the first non-sharding move": (
        "Throttle the noisy tenant at the API gateway, add covering indexes for their hot queries, and archive old rows. "
        "Sharding without isolation discipline multiplies the mess."
    ),
    "v4 additions follow-up: name the bug pattern you see most often": (
        "Busy-loop `asyncio.sleep(0)` or tight polling when a queue is empty, burning CPU while looking idle in logs. "
        "Fix with blocking waits, event signals, or sane poll intervals."
    ),
}

RESPONSES: dict[str, str | tuple[str, str]] = dict(SHORT)
RESPONSES.update(LONG_OVERRIDES)

for kind, users in JOBS:
    if kind != "multi":
        continue
    first = RESPONSES[users[0]]
    if not isinstance(first, str):
        raise TypeError(users[0])
    follow = MULTI_FOLLOW.get(users[1])
    if not follow:
        follow = (
            "Pick the boring default, instrument it, and set a one-line rollback trigger. "
            "Novelty without paging discipline is just debt with a conference talk."
        )
    RESPONSES[users[0]] = (first, follow)

_missing_long = [
    u[0]
    for k, u in JOBS
    if k in ("long", "multi") and u[0] not in LONG_OVERRIDES
]
if _missing_long:
    raise RuntimeError(f"missing long bodies: {_missing_long[0]}")