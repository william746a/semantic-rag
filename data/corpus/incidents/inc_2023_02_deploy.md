---
date: 2023-02-15
---

# INC-2023-02: Blue-green cutover bug

## Impact

Around 2% of requests failed for 12 minutes after a cutover: sticky sessions
pinned some users to the drained environment.

## Timeline

- 2023-02-15: blue-green cutover switched traffic to the new environment.
- 2023-02-15: session-pinned users hit the old environment mid-drain.

## Root Cause

The blue-green switch introduced after INC-2022-05 moved traffic instantly, but
session affinity was not cutover-aware, leaving some users stranded.

## Remediation

We added canary analysis: new versions receive 5% of traffic first, with
automated metric comparison before full cutover, and sessions drain gracefully.
