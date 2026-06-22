# HTTP Caching

## Definition

HTTP caching stores copies of responses so that repeated requests can be served
without contacting the origin server again.

## How to configure it

- First, set Cache-Control headers to declare how long a response stays fresh.
- Then, use ETags so clients can revalidate without re-downloading unchanged data.
- Finally, place a CDN in front of static assets to serve them near users.

## Caveats

- Caution: do not cache personalized or authenticated responses publicly.
- Avoid long max-age values on assets that change without a new URL.

## Evidence

- Measured results show edge caching cuts median latency for static content
  dramatically by serving from points of presence close to the user.
