---
date: 2022-08-03
---

# INC-2022-08: Database failover with replication lag

## Impact

Payments were degraded for 22 minutes. A replication lag window of about 90
seconds of writes was lost and had to be reconciled manually.

## Timeline

- 2022-08-03: primary database disk failed.
- 2022-08-03: replica promoted using the runbook in 22 minutes.

## Root Cause

The runbook worked, but the promoted replica was asynchronous and lagged the
primary by around 90 seconds, so the failover lost the most recent writes.

## Remediation

We introduced a synchronous replica for the payments schema and added pgbouncer
health checks so connections drain before promotion. Failover remains manual.
