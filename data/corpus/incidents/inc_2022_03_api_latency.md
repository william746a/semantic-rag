---
date: 2022-03-09
---

# INC-2022-03: Checkout API p99 latency spike

## Impact

Checkout API p99 latency rose from 300ms to 4 seconds for two hours; cart
abandonment increased noticeably during the window.

## Timeline

- 2022-03-09: latency alert fired for the checkout api.
- 2022-03-09: hotfix deployed after profiling.

## Root Cause

A new feature issued an N+1 query pattern against the orders table, multiplying
database load per request.

## Remediation

The query was batched into a single join. We added a p99 latency budget check
to code review for checkout endpoints.
