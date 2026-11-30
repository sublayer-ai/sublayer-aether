#!/usr/bin/env python3
"""Expand hand-authored long bodies into 300-450 word band without Mad-Libs labels."""

from __future__ import annotations

import re

from prepare_dataset import sanitize_text

_CONTEXT: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"billing|invoice|charge|refund|payment|ledger", re.I), "Re-run duplicate webhooks and timeout retries until finance can reconcile without manual spreadsheets."),
    (re.compile(r"kafka|nats|queue|stream|sidekiq|celery|temporal", re.I), "Pause consumers mid-backlog and verify lag recovery without duplicating side effects."),
    (re.compile(r"postgres|sql|citus|cockroach|replica|shard", re.I), "Take a slow-query snapshot during peak and prove indexes or routing change before bigger architecture."),
    (re.compile(r"k8s|kubernetes|ingress|mesh|istio|pod", re.I), "Roll one node drain while traffic is real and watch probes, not only pod phases."),
    (re.compile(r"cache|redis|cdn", re.I), "Run a hot-key launch simulation and confirm stampede control and invalidation latency."),
    (re.compile(r"auth|jwt|oauth|saml|oidc", re.I), "Exercise token refresh, revocation, and XSS-safe storage paths in a staging abuse test."),
    (re.compile(r"observability|metrics|log|trace|grafana|datadog", re.I), "Pick one SLO, wire burn-rate alerts, and page yourself before customers do."),
    (re.compile(r"deploy|canary|blue", re.I), "Rollback one version mid-traffic with the runbook your newest engineer executes solo."),
]


def _pilot_lead(topic: str) -> str:
    for pat, line in _CONTEXT:
        if pat.search(topic):
            return line
    return "Load-test the dependency you fear most for ten minutes longer than demos usually run."


def supplement(user_key: str, body: str) -> str:
    words = body.split()
    if len(words) >= 300:
        if len(words) > 450:
            body = " ".join(words[:445]) + "."
        return sanitize_text(body)

    topic = user_key.replace("v4 additions:", "").strip()
    lead = _pilot_lead(topic)
    extra = f"""

### Pilot checklist
- **Lead:** {lead}
- **Lead:** Capture baseline error rate, p99 latency, and cost per hour before production traffic moves; arguments without a before picture drag on for quarters.
- **Lead:** Define rollback triggers in writing before the switch; heroics are not a deployment strategy.
- **Lead:** Limit blast radius to one region, tenant class, or feature flag until the data includes at least one bad hour.

### Decide with evidence
- **Lead:** Compare outcomes to the constraint you named on day one, not to whichever vendor had the shinier demo.
- **Lead:** Teach on-call the failure modes you chose; if only architects understand the system, paging will not help.
- **Lead:** Schedule a short review with product when the choice touches customer contracts or revenue timing.
"""
    out = sanitize_text((body + extra).strip())
    w = out.split()
    if len(w) > 450:
        out = " ".join(w[:445]) + "."
    return out