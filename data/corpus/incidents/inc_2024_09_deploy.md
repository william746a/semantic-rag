---
date: 2024-09-12
---

# INC-2024-09: Progressive delivery rollback in five minutes

## Impact

A memory leak in a new release triggered automated rollback at the 25% rollout
stage. Five minutes of mildly elevated latency for a quarter of users.

## Timeline

- 2024-09-12: progressive rollout reached 25% and memory alerts fired.
- 2024-09-12: automated rollback restored the previous version in five minutes.

## Root Cause

Connection objects were retained in a request cache. Caught by the staged
rollout before full exposure.

## Remediation

Progressive delivery with automated rollback is now the standard deploy path
for every service, completing the evolution from the manual deploys of 2022.
