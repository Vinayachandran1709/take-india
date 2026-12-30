# typein

Booking stores and an owner dashboard for small Indian businesses. Customers book and pay the
business directly by UPI. typein never holds that money.

| Folder | What it is | Runs at |
| --- | --- | --- |
| `backend/` | FastAPI and PostgreSQL 18, owner alerts and reminder jobs | Railway, `api.typein.co` |
| `dashboard/` | Owner app, React and Vite | Vercel, `app.typein.co` |
| `storefront/` | Customer stores and public site, Next.js | Vercel, `typein.co` |
| `e2e/` | Browser tests and database rehearsals | your computer |
| `landing/` | Old waitlist page, do not change | separate project |
| `docs/` | Plans and evidence. Files marked "Old, do not use" are history | |

Rules, commands and the release steps are in [CLAUDE.md](CLAUDE.md).

- Production follows `codex/stage-2`. Nothing goes live before the founder writes GO LIVE for one commit.
- Browser tests: [e2e/README.md](e2e/README.md).
- Razorpay: [docs/RAZORPAY_STATUS.md](docs/RAZORPAY_STATUS.md).
- Release 3: [checklist](docs/RELEASE_3_CHECKLIST.md).
- Demo stores and their pictures: [docs/DEMO_IMAGES.md](docs/DEMO_IMAGES.md).

## Commands run by hand

Run these where the settings are, for example in the Railway API service. The first two only check
unless `--apply` is added. Production use needs the founder's approval each time.

```
python -m app.jobs.demo_stores
python -m app.jobs.manual_access --business LINK-NAME --until 2027-01-31 --reason "Paid by bank transfer" --by "Founder"
python -m app.jobs.check_razorpay
```
