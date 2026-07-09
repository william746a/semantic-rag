---
date: 2022-08-10
---

# Retrospective: August 2022 database failover

## Summary

Retrospective review of INC-2022-08. The disk failure on the primary database
forced a replica promotion using the runbook, completed in 22 minutes.

## Root Cause

The promoted replica was asynchronous and lagged the primary by roughly 90
seconds, so the failover lost the most recent writes, which had to be
reconciled manually. Payments were degraded during the window.

## Remediation

Agreed to introduce a synchronous replica for the payments schema and pgbouncer
health checks to drain connections before promotion.
