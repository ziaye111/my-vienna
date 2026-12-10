# Local security design

My Vienna is a localhost development pilot, not a public-ready deployment or a claim of ASVS compliance.

- Visitor pages: browse the approved catalog, read profiles and manage a device-local shortlist. The shortlist is shared by browsers using this local server, not a multi-user account feature.
- Operator pages: group quote administration, referral issuance/reconciliation, search history and reloading past searches require a local signed-in operator. Set the password by double-clicking Set Operator Password.cmd, which prompts privately. With no password, those routes are locked.
- The password verifier uses scrypt (N=2^17, r=8, p=1) and a random salt in the already protected local application data directory. No password is written or logged. Sign-in is throttled and bounded; resetting the password invalidates existing sessions.
- Sessions are high-entropy server-side references with a 30-minute idle timeout and 8-hour maximum, rotated on sign-in and invalidated on sign-out. Cookies use HttpOnly and SameSite=Strict. This local HTTP pilot deliberately does not claim secure-cookie/TLS protection for public use.
- State-changing calls keep form-token validation and same-origin checks. Responses do not cache private data, disable framing, and restrict resource origins. Venue images are served only from a listed local set.
- Search history keeps only criteria and outcome, not Google response data or identity. Referral signatures prove issuance, not an actual purchase. PostgreSQL and HTTP are localhost-only.

Before exposing any network listener, migrate to a production server and HTTPS, use Secure cookies, configure scoped account and tenant access and per-session CSRF tokens, split migration/runtime database roles, configure secrets/backups/logging and rate limiting, review privacy/retention, and obtain an independent review using OWASP ASVS: https://owasp.org/projects/asvs.

Business accounts use a separate HttpOnly SameSite cookie and separate server session from the operator. PostgreSQL queries scope private draft reads and writes to the authenticated owner. Registration/sessions on localhost are not equivalent to verified identity. See ACCOUNTS.md.

### Business photo drafts

Photo previews are owner-scoped. The review endpoint serves only submitted
photos to the platform owner or intake reviewer. Uploads require a session-bound
form token and use strict size and slot limits (at most three 640 px
square raw-pixel inputs per business, with per-slot replacement). The app encodes
the PNG itself without filenames, EXIF, or embedded instructions supplied by the
visitor. This design is local-only; add rate and storage quotas and production
media review before enabling public use.
