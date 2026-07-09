---
date: 2024-02-11
---

# INC-2024-02: Database failover completed automatically

## Impact

Read-only mode for 90 seconds during automated promotion. No data loss, no
manual intervention required.

## Timeline

- 2024-02-11: primary instance was terminated by the cloud provider.
- 2024-02-11: Patroni promoted the synchronous replica in 90 seconds.

## Root Cause

Routine hardware retirement by the provider; the failover itself worked as
designed thanks to fencing, quorum, and the synchronous replica.

## Remediation

None required. The quarterly failover drills introduced after INC-2023-05 are
credited with keeping the automation healthy; drills remain standard practice.
