# Accounts and business onboarding

Open /account/register. Choose a test email and a unique passphrase. The local account is not proof of mailbox ownership and sends no email. Signed-in accounts can create a private business draft with name, city, type, HTTPS website, description and several categories. Submitting a draft puts it in the local operator review queue. There is deliberately no publish button or real partner verification yet.

Separate roles: visitor, member (own drafts only), operator (review queue and private operations). The local shortlist is per server, not owned by an account yet. This build must not be exposed outside localhost.

## Social sign-in for a future public version

Google sign-in requires OAuth client credentials, an authorized callback, and verified identity tokens. A Places API key cannot authenticate members. Use a maintained OpenID Connect integration rather than writing JWT verification manually. Require protection against replay and login CSRF, validate issuer, audience, expiry and nonce, and link accounts by provider plus stable subject, not a matching unverified email. Obtain explicit verification before merging accounts. Official setup: https://developers.google.com/identity/openid-connect/openid-connect

Before public use add email verification and reset, production TLS and Secure cookies, per-session form tokens, strengthened rate limiting, MFA for operators, scoped venue ownership and staff roles, backups, audit events, deletion/retention, and an independent security review. See SECURITY.md.

## Platform owner and staff

1. On the host PC, open `Set Owner Password.cmd` and choose a unique passphrase privately.
   The older `Set Operator Password.cmd` works too. This proves local host access; a visitor
   cannot become owner by registering. Changing the passphrase invalidates owner sessions.
2. Open http://127.0.0.1:8765/pilot, sign in, and open **Team access**.
3. Have each member create a separate local account. Verify who controls that account
   directly with the intended person, since local emails are not verified yet. Create an
   invitation and share the displayed code privately. Do not send the owner passphrase.
   The staff member signs in and opens http://127.0.0.1:8765/staff to accept it.

| Role | Access |
| --- | --- |
| Platform owner | Owner console, team access and history, applications, venue setup, requests and final quote selection, referral ledger, search history |
| Booking coordinator | Read booking requests, create a group request and record quotes. Cannot select the offer or edit cities/venues |
| Business intake reviewer | Read the submitted application queue; no changes or publishing |
| Member / business applicant | Only their own business drafts; can submit them for private review |

Invitations are bound to an existing account, stored as digests, and valid for 24 hours.
Revocation takes effect for subsequent privileged requests without waiting for the staff
member to sign out. To change roles, revoke the existing grant then issue a new invitation.
Don’t expose this process publicly. Before launch: supported production server/framework,
verified accounts, MFA for privileged users, durable security monitoring, and independent review.

## Add a business profile

Create an account, save a business as a draft, then open **Edit details and
photos**. Add the address, business phone and opening hours. Use the three
photo slots for JPEG, PNG or WebP images you have permission to share.
A photo can be replaced or removed while the draft is editable.

The browser resizes each photo and sends pixels only; the server writes a new
PNG without the original metadata. Draft photos can be viewed only by the
account that owns the draft. After submission, the owner and intake reviewers
can see the profile in the private review queue. Submission locks edits.
Nothing is sent to Google or published in the directory.
