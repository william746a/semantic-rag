---
date: 2023-05-22
---

# INC-2023-05: Automated failover split-brain

## Impact

Two database primaries accepted writes for 6 minutes, requiring a 3-hour
reconciliation of conflicting rows. No user-facing downtime.

## Timeline

- 2023-05-22: Patroni initiated automated failover during a network partition.
- 2023-05-22: the old primary kept accepting writes; split-brain detected.

## Root Cause

Automated failover had been introduced with Patroni in early 2023, but fencing
was not configured, so a network partition produced two writable primaries.

## Remediation

We added STONITH fencing and a quorum requirement (three-node etcd) before any
automated promotion. Failover drills were scheduled quarterly.
