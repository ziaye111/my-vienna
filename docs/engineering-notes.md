# Engineering notes

My Vienna starts with a simple question: where could I go in Vienna if I know the mood, venue name, or district but haven’t picked a place? The app lets visitors compare options and keep a shortlist. A separate local workspace models group-event requests and gives businesses a private place to prepare listings.

## Three decisions worth reviewing

- **PostgreSQL is the source of truth.** Search events, business drafts, staff permissions and requests survive a refresh. The service runs as a non-superuser. Tests exercise HTTP routes against a real test database, so they check both the page and the stored result.
- **Drafts and published places are separate.** A business owner can edit their own draft and attach photos. Submitting locks it for review. Intake staff can see submitted material, but they cannot publish it or change platform roles. Tests include a second account to check that its session cannot read the first account’s photo.
- **Personalization doesn’t need external AI.** Phrase matching runs locally. The recommendation view uses recent category searches only after a visitor opts in. A Google Places integration is separate and is not required for directory search or tests.

## A quick code review

1. Start with `myvienna/web/app.py` for the HTTP routes and authorization checks.
2. Follow the private business journey into `myvienna/accounts/profiles.py`; then read the corresponding tests in `test_members_http.py`.
3. Compare the guest search in `myvienna/discovery/intent_search.py` with `myvienna/discovery/recommendations.py`. Intent search helps with this visit; the recommendations use prior searches when the visitor allows it.
4. Open [the workflow runs](https://github.com/ziaye111/my-vienna/actions) to see how a fresh PostgreSQL service, integration checks and the source bundle fit together.

## What this proves, and what it doesn’t

It proves that the visitor, draft-review and pilot quote flows work locally with persisted data. It does not prove that the app is ready to host public accounts or process reservations. Before a live pilot, the biggest changes are verified identities, separate venue ownership, a production HTTPS deployment and a real venue-to-customer workflow. See [the architecture roadmap](../ARCHITECTURE.md).
