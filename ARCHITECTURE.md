# My Vienna: application architecture

## Current build

One local process and one PostgreSQL database, organized by capability. Use
`Start My Vienna.cmd` as before. `app.py` and `operator_auth.py` at the root are
Windows entry points; application code lives in `myvienna/`.

| Package | Responsibility |
| --- | --- |
| `web` | HTTP entry point, route authorization, rendering, locale selection |
| `catalog` | Verified directory, venue detail and links, referral records |
| `discovery` | Category and intent search, optional Google Places, private ranking |
| `guide` | Visitor homepage, editorial collections, shortlist, comparison |
| `accounts` | Local members, business submissions, platform owner, staff roles |
| `booking` | Markets, pilot venues, requests, quotes and owner selection |
| `infra` | PostgreSQL command adapter, parameter binding and TLS |

Current package boundaries are in-process, not separately deployed services.
The Windows database, credentials, and runtime configuration stay in place.
No API keys or secrets are part of the packages. Web assets remain in the
project data directory. No venue can claim ownership or sell tickets through
this build; the MIRAGE page links to the venue's own service.

## Next production slice: verified venue claims and quote requests

1. **Identity and ownership.** Email verification, secure identity provider and
   MFA for staff. Assign each approved venue to its own organization; test
   that owners and staff can never access another organization's records.
   Platform owner retains review, suspension, audit and role controls.
2. **Customer-to-venue request.** Visitors send a structured request with date,
   group size, budget and consent. The platform records the request, venue
   responds, and customer accepts one offer. Separate acceptance, actual
   confirmation, cancellation and completion. No "booked" state without a
   verifiable confirmation. Replace the shared local shortlist with isolated
   per-account or per-browser lists before launching.
3. **Attribution.** Formalize `request.sent`, `quote.accepted`, and
   `booking.completed` events. Use a transaction-backed outbox for notifications
   and deduplicate callbacks by provider and order identifier. Credit a
   referral fee only after a partner-confirmed booking under signed terms.
4. **Operations and launch.** Managed production HTTP and PostgreSQL, HTTPS
   sessions, migration and restore drills, rate limits, privacy controls,
   full language QA, and an independent security review. Verify live ratings
   with a Maps key and follow regional terms before launch.

Keep these modules in one deployable application until a clear operational
reason warrants extracting a service. Search and partner notifications are
the first candidates because their dependencies and failure modes differ.
