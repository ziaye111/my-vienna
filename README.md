# My Vienna

My Vienna is a local guide for finding places in Vienna and planning a visit or group event. Try searching for **Mirage Prater**, **jazz in the 1st district**, or **dinner in Neubau**. You can compare places, save a shortlist, and open the venue’s own ticket or contact page.

This is a local pilot, not a live booking platform. The quote workflow records offers inside the app; it does not reserve a table, sell a ticket, or charge money. Live Google ratings require a separate Places API key. Business accounts are local and their emails are not verified yet.

## Run it on Windows

1. Install Python 3.12 and PostgreSQL 18, including the PostgreSQL command-line tools. Make sure `python` is on your PATH.
2. Run `Start My Vienna.cmd` from the project directory.
3. Open [My Vienna](http://127.0.0.1:8765/). The launcher runs a separate local PostgreSQL instance; it does not use a shared database.
4. To try the owner tools, run `Set Owner Password.cmd` and set your passphrase locally. Then open [Owner console](http://127.0.0.1:8765/pilot).

`Configure Google Places.cmd` is optional. It stores a key locally, not in this project. The guide and automated tests do not need a Google account or an API key.

## How the code fits together

- `myvienna/guide` and `myvienna/discovery`: collections, comparison, search, recommendations and language-aware visitor pages.
- `myvienna/catalog`: venue information, credited photos and referral records.
- `myvienna/accounts` and `myvienna/booking`: business intake, owner/staff permissions and the quote workflow.
- `myvienna/web` connects the routes; `myvienna/infra` talks to PostgreSQL.

See [Architecture](ARCHITECTURE.md) for what is built and what has to change before launch. The catalog photo credits and licenses are listed on the relevant pages; see [photo credits](PHOTO-CREDITS.md).

## Change something and test it

```powershell
python -m unittest discover -s tests -v
python scripts/run_checks.py
```

The first command tests the core rules without a database. The second runs browser-style HTTP checks against the local test listeners and an available PostgreSQL instance. It adds and cleans up test accounts and requests; use it on a development database, never on a production database. With the local app running, `python test_language_http.py` checks all five visitor language options.

Open a pull request for a change. GitHub Actions repeats the checks in a fresh PostgreSQL database. A passing push to `main` also produces a source ZIP and SHA-256 checksum. **It does not deploy the site.** See [DEVOPS.md](DEVOPS.md) for the workflow and release checklist.

## Reviewing this project

Start with the [engineering notes](docs/engineering-notes.md) for what the app does, why these design decisions were made, and which tests verify them. The [GitHub Actions runs](https://github.com/ziaye111/my-vienna/actions) show the build and test results. A public source repository is not a public deployment: this app still runs locally.
