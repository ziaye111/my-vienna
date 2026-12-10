# My Vienna: launch roadmap

## Built locally
- Separate fictional demo and PostgreSQL operator pilot.
- Configure markets by city, country, currency, decimal places and time zone ID.
- Add a venue, enter an inquiry, record eligible quotes and select an available offer.
- Show group pricing, unpriced drinks, required charges and credited deposits separately.
- A local selection is not a reservation. The project sends no messages and takes no payments.

## Next: one Vienna pilot with real partners
- Decide the public name. Confirm with one venue that its listing may be used, that it will respond to a group inquiry, and how availability is confirmed.
- Add operator and venue sign-in, offer revision and expiry, consent and data retention, and audit history. Route test messages to a sandbox until explicitly approved.
- Prove one real request end to end. Record time spent, quote response time, outcome and any agreed fee. A completed dinner and a venue agreement are different events from a local quote selection.

## Before any public rollout
- Move the application to a production web framework/server, put secrets in managed configuration, and add role separation, authorization checks and abuse protection.
- Use managed PostgreSQL with tested backups and restore, deployment environments, monitoring and accessibility testing.
- Add localized content, proper time-zone handling (including DST), and pricing and tax display by market. Quote in the venue's currency; do not silently convert prices.
- Review business registration, privacy and referral terms before handling real bookers' personal data or charging fees. Add payments only if the pilot shows the need.
