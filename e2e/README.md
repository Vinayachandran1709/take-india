# Browser tests

The commands are in [CLAUDE.md](../CLAUDE.md). Run them one after another, because they share ports
3300, 3517, 3998 and 3999.

| Command | What it does | Needs |
| --- | --- | --- |
| `node e2e/prepare.cjs` | Checks and builds both front ends | Chrome, installed packages |
| `node e2e/run.cjs mocked` | Screens with a made-up API, no database | a fresh build |
| `node e2e/verified-local.cjs backend` | All database tests | Docker, clean commit |
| `node e2e/verified-local.cjs full` | Real API, database and browser journeys | Docker, clean commit |
| `node e2e/verified-local.cjs acceptance` | Speed, navigation and access | Docker, clean commit |
| `node e2e/*-schema-rehearsal.cjs` | Upgrade and downgrade of the database | Docker, clean commit |

- Each database run makes a new local PostgreSQL 18 container and removes only that one.
- Outside services are replaced: no message, email or payment leaves the computer.
- The full run uses a fixed clock in the year 2030.
- Results are in `work/`. They hold no links, cookies or customer data.
- A phone size in Chrome is not a real phone. Real UPI apps and WhatsApp are checked by hand.
