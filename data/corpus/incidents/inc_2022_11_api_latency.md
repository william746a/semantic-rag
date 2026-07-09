---
date: 2022-11-17
---

# INC-2022-11: Cache stampede on product pricing

## Impact

Checkout API p99 latency exceeded 8 seconds for 35 minutes during a flash sale;
about 5% of checkout requests timed out.

## Timeline

- 2022-11-17: pricing cache keys expired simultaneously at sale start.
- 2022-11-17: thundering herd of recomputation overwhelmed the pricing service.

## Root Cause

All pricing cache entries shared one TTL, so they expired together and every
request tried to recompute the same values - a classic cache stampede.

## Remediation

We introduced request coalescing (single-flight) and jittered TTLs for the
pricing cache. A load test now replays the flash-sale traffic pattern monthly.
