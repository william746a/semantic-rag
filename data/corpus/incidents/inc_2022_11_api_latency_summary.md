---
date: 2022-11-24
---

# Executive summary: November checkout latency incident

## Summary

During the November flash sale, checkout API p99 latency exceeded 8 seconds for
35 minutes and about 5% of checkout requests timed out.

## Root Cause

Pricing cache entries shared a single TTL and expired simultaneously, so every
request recomputed the same values at once - a cache stampede.

## Remediation

Request coalescing and jittered TTLs were introduced for the pricing cache, and
a monthly load test now replays the flash-sale traffic pattern.
