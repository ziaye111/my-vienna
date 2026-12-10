# Venue referrals and revenue

The verified venue catalog stores first-party restaurant website URLs in PostgreSQL. It does not import Google reviews or ratings. The directory uses these records for Vienna group dining.

Create referral code on a venue card records a My Vienna referral and returns a code with a 90-day expiry and a server-held HMAC-SHA256 authenticator. The code names no customer, does not redirect anyone, and is not attached to the restaurant URL. Key: protected Windows Local AppData, not source. Rotating it invalidates previously issued codes unless we add a key rollover scheme.

The local Referrals screen can link a manually supplied order reference to a valid referral once. This is labelled operator-reported, not independently verified. An issued code, a website click, or a manually entered reference earns nothing by itself. There is no ticket checkout, provider integration, partner agreement, payout or revenue. The device is a local development environment.

For a real pilot, agree with a venue or ticket provider how to carry the referral ID into its booking record. Trust a verified provider confirmation or an authenticated provider webhook, not browser redirects; validate the provider account and event, reconcile unique order IDs, and account for cancellations/refunds. Consider a flat venue-paid fee for a completed group booking rather than a click fee. Agree on terms first, confirm local obligations and collect no customer payment just to test attribution. Later calculate conversion rate, revenue per completed referral and time spent per order.
