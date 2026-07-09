---
date: 2022-01-14
---

# INC-2022-01: Database primary failover timeout

## Impact

Checkout and account services returned errors for 45 minutes while the primary
Postgres instance was unavailable. Roughly 18,000 users were affected.

## Timeline

- 2022-01-14: primary database became unresponsive after a kernel panic.
- 2022-01-14: on-call engineer promoted a replica manually after 45 minutes.

## Root Cause

The failover was fully manual. No runbook existed for replica promotion, so the
on-call engineer had to reconstruct the procedure from memory during the outage.

## Remediation

We wrote a step-by-step replica promotion runbook and added a monthly review of
failover procedures. Automation was discussed but deferred.
