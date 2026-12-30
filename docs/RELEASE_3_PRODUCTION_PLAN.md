# Release 3: production plan

Nothing here starts before the founder writes **GO LIVE** with the exact commit.

## Order

1. Check that production still runs `19683ac` and schema `10ac00000008`.
2. The founder takes a Neon snapshot of the **production** branch and sees it in the snapshot list.
3. The founder runs `docs/migrations/release_3_production.sql` in the Neon SQL Editor. Claude checks it
   read-only. From now until step 4 is done, the old API is not ready, so stores and the app are
   interrupted.
4. In **one** Railway deployment, for the API and both jobs:
   - the new commit and `APP_REVISION`;
   - `BILLING_TRIAL_DAYS=7` on every service that has this setting;
   - the newer owner alerts: `OWNER_ALERT_TEMPLATE_SET=v2` and `OWNER_DAY_WHATSAPP_ENABLED=true`.
5. Deploy the dashboard and the store at the same commit.
6. Create the nine demo stores: `python -m app.jobs.demo_stores --apply`.
7. Check `/ready`, the public pages, both jobs and the logs. Report.

## The free trial: 14 to 7 days

- The API compares `BILLING_TRIAL_DAYS` with the code. In production it does not start if they differ.
- **Never change the setting before the new code goes live.** The old code needs 14 and the new code
  needs 7. Put both in the same staged deployment, look at the staged changes, then deploy once.
- Going back to `19683ac` needs `BILLING_TRIAL_DAYS=14` in the same deployment as the old code.
- A trial that has already started keeps its end date. Only a business that finishes its setup after
  the release gets 7 days.
- Emails still go out 3 days before, 1 day before and at the end.

## Partner tracking

It stays off until the founder writes **AFFILIATE TRACKING ON**.
