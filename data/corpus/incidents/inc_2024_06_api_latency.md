---
date: 2024-06-30
---

# INC-2024-06: Brownout mode exercised during traffic surge

## Impact

Non-critical checkout features (recommendations, saved-cart sync) were shed for
20 minutes. Core checkout latency stayed within budget; no failed checkouts.

## Timeline

- 2024-06-30: traffic surged to 3x baseline within five minutes.
- 2024-06-30: load shedding activated automatically; recovery was automatic.

## Root Cause

Marketing campaign drove an unplanned surge. The load-shedding path introduced
after INC-2023-09 activated as designed - this report exists to record the
successful exercise.

## Remediation

None required. Brownout mode and p99-based autoscaling are now standard for all
customer-facing APIs.
