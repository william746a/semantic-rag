---
date: 2023-07-19
---

# INC-2023-07: Expired TLS certificate on the partner gateway

## Impact

Partner API requests failed TLS handshakes for 55 minutes.

## Root Cause

The partner gateway certificate was excluded from the automated renewal list,
so it expired silently.

## Remediation

Certificate inventory is now generated from live scans rather than a manual
list, with expiry alerts at 30, 14, and 7 days.
