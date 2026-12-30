# Release 3: production plan

Nothing here starts before the founder writes **GO LIVE** with the exact commit.
Choose a quiet hour, for example early morning.

## Going live

**Before the interruption**

1. Claude checks, read-only, that production still runs `19683ac` with schema `10ac00000008`.
2. The founder takes a Neon snapshot of the **production** branch. Both see it in the snapshot list.
   Without a visible snapshot, stop here.
3. Claude writes down the present production settings that will change: the commit of the API and both
   jobs, and the dashboard and store deployments in use. These are needed for the way back.
4. Claude prepares **one** Railway deployment and does not release it yet. For the API and both jobs:
   - the exact new commit and `APP_REVISION`;
   - `BILLING_TRIAL_DAYS=7`;
   - `OWNER_ALERT_TEMPLATE_SET=v2` on the API and the alert job;
   - `OWNER_DAY_WHATSAPP_ENABLED=true` on the alert job.

   Railway builds the newest commit of the branch a service follows, not always the commit that was
   set. So that branch must end exactly at the GO LIVE commit, and nobody pushes to it until the
   release is finished. If the branch must be changed or pushed for this, the founder approves it first.

   Claude reads the prepared changes back. The waitlist service must not be in the list.
5. Claude builds the dashboard and the store at the same commit, without making them live.

**The interruption: expected 2 to 5 minutes**

6. The founder runs `docs/migrations/release_3_production.sql` in the Neon SQL Editor and writes
   "done". From this moment the old API is not ready.
7. Claude checks the schema read-only and releases the prepared Railway deployment at once.
8. The interruption ends when `https://api.typein.co/ready` shows the new commit and `10ac00000009`.
   The commit shown there is only a setting. Claude also checks that Railway names the GO LIVE commit
   on the deployment of the API and both jobs.
9. Claude makes the new dashboard and store live.

**Health checks, before any demo store exists**

10. `/health` and `/ready`; the home, pricing, terms and sign-up pages; one live store read-only; the
    owner app sign-in page; one run of each job; the logs.
11. If a check fails and cannot be fixed quickly, use the way back below.

**After the health checks pass**

12. Create the nine demo stores: `python -m app.jobs.demo_stores --apply`. **This closes the way back.**
13. Check `typein.co/demo` and the nine stores. Report.

## The free trial: 14 to 7 days

- The API compares `BILLING_TRIAL_DAYS` with the code. In production it does not start if they differ.
- **Never change the setting alone.** The old code needs 14 and the new code needs 7.
- A trial that has already started keeps its end date. Only a business that finishes its setup after
  the release gets 7 days.
- Emails still go out 3 days before, 1 day before and at the end.

## The way back

### When to use it

Use it only when all of these are true:

- the new version does not work in production and a small fix would take too long;
- the demo stores have **not** been created;
- no other Release 3 data exists.

The SQL file checks the data itself. It stops and changes nothing if it finds any of these:

| What it names | What it means |
|---|---|
| demo stores | step 12 has been done |
| manual access | somebody got paid access by hand |
| partner codes | a business signed up with a partner code |
| new plan bookings | a customer booked a visit from a plan page |
| new trial emails | a trial email went out from the new version |
| failed sign-ins | somebody typed a wrong password in the new version |

If it stops, do not delete data to make it run. Fix the problem with a new version instead.
Normal bookings, customers and payments made in the meantime do not block the way back. They stay.

### Who does what

1. Claude reports what is wrong and asks. The founder decides and writes **GO BACK**.
2. **Claude** prepares one Railway deployment and does not release it yet. For the API and both jobs:
   - the old commit `19683ac` and its full `APP_REVISION`;
   - `BILLING_TRIAL_DAYS=14`, **in the same deployment as the old commit**;
   - `OWNER_ALERT_TEMPLATE_SET` and `OWNER_DAY_WHATSAPP_ENABLED` as written down in step 3.

   First choice: Railway's own **Rollback** of the old deployment of each of the three services.
   Railway's documents say it restores the old build and the old settings together, so `19683ac` and
   14 days come back in one step. This has not been tried yet. If Rollback is not offered, the
   services must follow a branch that ends exactly at `19683ac`; `codex/stage-2` does today.
3. **The founder** takes one more Neon snapshot of the production branch.
4. **The founder** opens the production branch in the Neon SQL Editor and runs the whole file
   `docs/migrations/release_3_production_rollback.sql`.
   - No error: write "done".
   - An error: nothing was changed. Send Claude the message. Do not run it again.
5. **Claude** checks, read-only, that the schema is `10ac00000008`, and releases the prepared deployment.
   Railway must name `19683ac` on the deployment of all three services.
6. **Claude** makes the earlier dashboard and store deployments live again.
7. **Claude** checks `/ready` (old commit, `10ac00000008`), the public pages, one run of each job and the
   logs, and reports.

Always the SQL first and the old code second: the old code is not ready on the new schema.
Expect the same short interruption as when going live.

A business that finished its setup on the new version keeps its 7-day trial.

Restoring a snapshot is the last choice. It loses every booking made after the snapshot.

## Only the alerts go back

If only the newer owner alerts are a problem, no SQL is needed. Set `OWNER_ALERT_TEMPLATE_SET=v1` on
the API and the alert job, and `OWNER_DAY_WHATSAPP_ENABLED=false` on the alert job.

## Partner tracking

It stays off until the founder writes **AFFILIATE TRACKING ON**.
