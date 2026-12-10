# Discovery and privacy

Open http://127.0.0.1:8765/discover. Search the verified directory for Vienna group dining to see three real venues. Directory entries come from venue websites, not Google data; they do not have live ratings or confirmed availability.

Search history intentionally keeps only time, market, category, source and outcome, even when a valid search has no results. It does not store raw Google responses, ratings, names, addresses, API keys, or visitor identifiers. An older search can be loaded without contacting Google; submitting it runs a new search.

## Enable live Google ratings for local testing

For an eligible personal Google account, request a no-cost Maps Demo Key at https://developers.google.com/maps/demo-key. Check Google terms, regional permitted uses, quota and limitations. A standard Places key may be billed. Do not send the key in chat, paste it into source, or put it in a frontend setting.

Double-click Configure Google Places.cmd and enter the key in the local hidden-input prompt. The launcher stores it outside the repository, encrypted for this Windows account via Windows DPAPI. Then stop the current local app and restart with Start My Vienna.cmd. Choose Live Google Places in Discover. The app uses Google's official Places API (New), displays Google Maps attribution and sorts returned places by rating then number of ratings. It fetches no review text.

## Security scope

The local web service and its database listen only on loopback. The app uses a dedicated PostgreSQL role, server-side input validation, bound cross-site request tokens, same-origin checks, untrusted output escaping and browser restrictions. Live Places calls use a fixed HTTPS endpoint, no redirects and local request-rate caps. Search history can be viewed via a read-only PostgreSQL session in show-search-history.ps1. This is a local development build, not a production security audit. For network access, replace the dev server and add role separation, authentication, deployment monitoring and independent security review first.

Use **Check venue website live** to make a bounded, certificate-verified HTTPS request from this PC to an allowlisted official venue URL. The page title and HTTP status are shown only for that check. Referrals attach to separately saved first-party venue records.

## Place categories and photos
The verified directory has venue profiles and overlapping category tags. Photo credits link to each Wikimedia Commons file and licence. Some images are displayed as resized thumbnails or cropped by layout; archive and nearby area photos are labelled. Live Google results do not reuse these unrelated photos.

## Personalization

**For you** is opt-in. The app records at most one successful search per day per city
and category for the signed-in member when enabled. The last 30 days are considered.
Scores halve every seven days; the strongest matching tag leads each explanation, and
the opening cards cover distinct strongest interests when possible. Clear resets the
signals and Turn off deletes them. Similar-place cards use the overlap of published
first-party directory tags, so they also work while signed out. The separate operator
search history is not used as a personal profile and still records city, category,
source and outcome without the member identity.

Google Maps data is separate from the recommendation model. Google mode displays
the rating, rating count, attribution and the provided review or Maps link when
available. No Google place results are persisted. Configure a restricted Places key
locally using `Configure Google Places.cmd`. Verify the key and live results before
launch. Review the current Google Places policies for the billing region before
publishing or adding maps.
