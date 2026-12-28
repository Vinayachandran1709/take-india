# typein Stage 2: production release

**This file is not an approval by itself.** Production is approved only when the founder's own chat message contains the words **GO LIVE**. That approval covers exactly this release:

| | |
|---|---|
| Release commit (RC2) | `19683ac28e4ea5f36eac4c6d811a542b331d38ff` on `codex/stage-2` |
| Production now | commit `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5`, schema `10ac00000007` |
| Production after | RC2, schema `10ac00000008` |
| SQL file | SHA-256 `157c68654e0892227ee6f5ebdadd82fe5d8e224721eb2d74f10c5a82445e4bec` |

Work in the same worktree and the same Stage 2 chat. Save this file as `docs/STAGE_2_GO_LIVE_PROMPT.md`. Section H of `docs/STAGE_2_PROMPT.md` and all safety rules of the earlier prompts apply. Where this file differs, this file wins. Do parts A to D in one run, without partial reports.

**Never:** read, print or ask for a secret, password or PIN; change GoDaddy, DNS, Razorpay or Meta settings; touch the waitlist service, the landing project or `main`; change the public signup flag; delete a branch, snapshot, service, bucket or deployment; send a WhatsApp message by hand; prune Docker or delete its backup.

---

## Part A. Close the two open review entries (notes only)

1. **Keyboard.** The founder tested with a real phone keyboard. Record this as founder evidence, only if the founder's message says the phone test passed.
2. **Sections D and E.** Go through every line once. Each needs a file and a test, or a named staging result. Complete the lines that have only general words. Repair the broken text in line `E7.rule.4`. Do this in one pass.
3. If a line shows a **real defect** (wrong money, wrong date, oversold seat or room, data of another business visible, a broken main action), **stop before part B** and report it. Write down smaller points for a later update and continue.
4. Commit the notes locally. **RC2 stays the release commit.** No source change and no push.

## Part B. Checks before the release. Stop if one fails

1. Staging runs RC2 on the API, both jobs, the dashboard and the store, without errors.
2. Production matches the table above. Railway has no waiting changes in the production environment.
3. The production API still uses Neon branch `br-noisy-rice-ax5wgylc`. Use the founder's confirmation of 27 December 2026 and check that the database settings have not changed since then. Do not print them.
4. Record the current deployment ids of the API, both jobs, the dashboard and the store. Record the counts of merchants, customers, bookings, money records and message records.
5. The SQL file has the SHA-256 above.
6. Build the dashboard and the store for production first, **without** giving them the live addresses. Both must be READY, on commit RC2, and use only `https://api.typein.co/api/v1`. If Vercel cannot do this without switching the addresses, write that down and create them right after the API is ready.
7. Prepare the Railway changes before touching the database, so that the live site is interrupted only for a short time.

## Part C. Release

1. **Backup.** Create a new snapshot of the production Neon branch and confirm that it exists. Write down its id.
2. **Database.** Run the SQL file once, in one transaction. Check: only revision `10ac00000008`, unchanged counts of merchants, customers and bookings, and the D3 results. Continue at once, because the old API is not ready on the new schema.
3. **API** `546c1a05-8d81-41ca-9ae5-c0cdea80f68a`: branch `codex/stage-2`, pinned to RC2. Change only `APP_REVISION`, and `OWNER_DAY_WHATSAPP_ENABLED=false`. Wait until `https://api.typein.co/ready` shows RC2 and `10ac00000008`.
4. **Dashboard and store** to production on RC2: `https://app.typein.co` and `https://typein.co`. Do not merge to `main`.
5. **Jobs** `17dead1c-9de3-4a78-a2c1-b5825f1df66d` and `daa27425-503a-43e6-8c5f-2013ef93df8a` to RC2, with their current commands and schedules. First a dry run without sending, then confirm the next normal run.
6. **Templates stay on `v1`,** even if Meta has approved the new ones. This replaces step 6 of section H. The new set was not yet tested on staging. Only read and report the status.

**If something fails:** before step 2, restore the earlier deployments. After step 2, fix forward. Use the rehearsed downgrade only if a forward fix is not possible and nothing new was saved. Never change the revision by hand. If the live site is down for more than 10 minutes, tell the founder at once in one short message.

## Part D. Check the live site, read only

1. `/health` and `/ready`, CORS from both live addresses, refusal of a foreign address.
2. `typein.co`, `/pricing`, `/terms`, `/privacy`, `/refund-policy`, `/contact`, `app.typein.co/login`, `/signup`, the manifest, the icons and the offline page.
3. One existing store: services, a free time and the plans area, at 390 px, without a sideways scroll. Do not submit a form.
4. Owner pages without sign-in show the sign-in page and no data.
5. Logs from the release until now: no application errors, no names, phone numbers, tokens or private links.
6. Unchanged: waitlist, landing, `main`, signup flag, GoDaddy, Razorpay, Meta.
7. From now on, production follows `codex/stage-2`. **Do not push to it again without a new approval.** Later work uses a new branch. Write this into `docs/MVP_PROGRESS.md`.

Do **not** claim that the live phone walkthrough passed. The founder does it after your report.

## Report

```
STAGE 2 GO-LIVE REPORT
Part A: D and E lines complete yes/no, defects found, smaller points for later
Backup: snapshot id, confirmed
Database: revision, counts before and after, D3 results
API, dashboard, store, both jobs: commit and status
Live interruption: start, end, minutes
Live checks: each with PASS or FAIL
Jobs: result of the dry run and of the first normal run
Templates: status, still v1
Unchanged: waitlist, landing, main, signup, GoDaddy, Razorpay, Meta
Checklist: done / total
Problems and what was done:
Not tested:
FOUNDER MUST DO: numbered
```
