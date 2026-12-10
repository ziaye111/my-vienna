# DevOps for My Vienna

## The everyday loop

1. Create a branch for one change, such as `feature/venue-claim`.
2. Run the core tests and the local HTTP checks. For a UI change, also open the page and finish the real task in the browser.
3. Open a pull request. Read the diff and the CI log together; fix the failing check before merging.
4. When main passes, take the ZIP and checksum from the Actions run. They identify the exact tested source.

**CI** checks and combines changes. **Continuous delivery** produces a verified artifact that is ready to promote. **Continuous deployment** would send every passing change to a live environment. This project intentionally stops at a release candidate.

## What Actions verifies

- Pure Python rules: owner/staff permissions, multilingual intent, recommendation defaults and rating normalization.
- A clean PostgreSQL 18 service with a separate non-superuser application account.
- HTTP integration: real directory results, MIRAGE, comparisons, account isolation, role grants and revocation, persistence, search and five-language navigation.
- A protected source-only build artifact. Runtime files and Git credentials are not part of it.

The workflow uses least-privilege GitHub permissions, pinned action commits, short timeouts, and a disposable runner. It does not use Google keys, owner credentials, or the Windows database. The PostgreSQL bootstrap credentials exist only inside the CI job. The database is discarded when the job ends.

## Before the first public release

Set up a separate staging environment on a supported production server with HTTPS. Use managed secrets, migration checks, backup-and-restore testing, verified accounts, and an independent security review. Add a manual staging promotion step with a smoke test and a clear rollback to the previous artifact. Decide on production hosting only after the staging flow works. Never expose the local development listener to the internet.
