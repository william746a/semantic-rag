---
date: 2022-05-20
---

# INC-2022-05: Bad deploy took production down

## Impact

All API traffic returned 500s for 40 minutes after a broken build reached
production. Full outage for every user.

## Timeline

- 2022-05-20: deploy shipped a migration that dropped a required column.
- 2022-05-20: no rollback path existed; a manual redeploy took 40 minutes.

## Root Cause

Deploys went straight to the full fleet with no rollback mechanism, so a bad
build meant rebuilding and redeploying from scratch under pressure.

## Remediation

We introduced blue-green deployment so traffic can be switched back to the
previous environment immediately, and made destructive migrations two-phase.
