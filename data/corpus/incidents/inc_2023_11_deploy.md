---
date: 2023-11-08
---

# INC-2023-11: Canary caught a checkout regression

## Impact

The 5% canary cohort saw elevated checkout errors for 8 minutes. Full rollout
was blocked automatically; 95% of users were never exposed.

## Timeline

- 2023-11-08: canary analysis flagged an error-rate delta and halted rollout.
- 2023-11-08: deploy rolled back automatically to the stable version.

## Root Cause

A serialization change broke a legacy client. The canary stage introduced after
INC-2023-02 detected it exactly as designed.

## Remediation

Contract tests were added for legacy client payloads. Canary thresholds were
kept unchanged - the system worked.
