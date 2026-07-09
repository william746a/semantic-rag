---
date: 2024-04-25
---

# INC-2024-04: Logging cluster disk exhaustion

## Impact

Log ingestion halted for two hours; no user-facing impact, but debugging
visibility was reduced during the window.

## Root Cause

A new debug flag shipped enabled, multiplying log volume tenfold and filling
the elasticsearch disk.

## Remediation

Index lifecycle policies now cap retention by size, and log volume per service
is alerted against a budget.
