---
date: 2023-09-05
---

# INC-2023-09: Autoscaling thrash under bursty load

## Impact

Checkout API latency oscillated between normal and 3 seconds for 50 minutes as
pods were repeatedly created and terminated.

## Timeline

- 2023-09-05: bursty traffic caused rapid scale-up and scale-down cycles.
- 2023-09-05: manual pod floor applied to stabilize the fleet.

## Root Cause

The autoscaler keyed on average CPU, which whipsawed under bursty load; new
pods arrived cold and made latency worse before they helped.

## Remediation

We moved the checkout api autoscaler to a p99-latency signal with a minimum pod
floor, and introduced load shedding for non-critical requests during bursts.
