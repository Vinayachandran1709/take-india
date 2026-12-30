# typein Release 3: fixes, demo stores, help button, billing safety, owner alerts

Work through this whole file in one run. Write to the founder in simple English.

---

## 1. Permissions and limits

**The founder approves, by sending this file:** a new branch and worktree, local commits, pushing the new branch, Docker test runs with new disposable databases, staging deployments, and synthetic staging data.

**Not approved:** any change in production. Production needs a chat message with **GO LIVE** and the exact commit.

**Never:**
- push to `codex/stage-2`, `codex/stage-1` or `main`. Production follows `codex/stage-2`.
- change GoDaddy, DNS, the waitlist service, the landing project or Razorpay settings
- change anything in Meta: app, webhook, templates, numbers or App Review. The founder has an App Review request open there
- change, lock or delete the live business "Meta Review Salon", if it exists. Meta's reviewer signs in to it
- delete branches, snapshots, backups or Docker data, or run `scripts/deploy-vercel.ps1`
- open `.env` files, or print, ask for or store passwords, PINs, keys or tokens
- send a WhatsApp message to any number except the founder's owner number that is already verified on staging. Use it only for the owner alert tests
- message real people, or use real customer data in tests

**How to work**
1. Create the worktree `C:\Users\vinayachandran\Documents\Codex\typein-release-3` on the new branch `claude/release-3`, from the current local head of `codex/stage-2` (`4793866`, the live code plus notes). Do all work there. Leave the other worktrees as they are.
2. Save this file as `docs/RELEASE_3_PROMPT.md`. Save your draft `CLAUDE.md` in the new branch.
3. Make `docs/RELEASE_3_CHECKLIST.md` with one line for each numbered point below. Commit after each point and tick it with the test name.
4. Do not send partial reports. If one point is blocked, write it down and continue with the next. After an interruption, continue from the first open point.
5. Use one additive migration, `10ac00000009`, for everything in this file. Rehearse the upgrade and the downgrade locally.
6. **The Neon connection stays read-only.** Do not ask for write access and do not look for another way to write. The founder takes the snapshot and runs the SQL in the Neon SQL Editor. Prepare two files for each migration, one for staging and one for production. Each runs in one transaction and stops without any change when the schema version is wrong or it is the wrong database: the staging file needs the business with the link name `stage-one-test`, and the production file refuses to run if that business exists. Test both guards locally. Then give the founder the exact clicks, wait for "done", check the result with a read-only query, and deploy directly after that.
7. Every fix needs a test that fails before and passes after. Use real PostgreSQL for money, seats, locks and message queues.

The only planned stop is the founder's Neon step. While you wait, continue with work that does not need it.

**Not part of this work:** automatic WhatsApp messages to customers and connecting an owner's own number. They come later, after Meta's approval. Customer messages stay as they are: typein prepares the text and the owner sends it with one tap. typein's own number only alerts owners.

If you already built something for automatic customer messages, keep it in the separate local branch `claude/later-customer-whatsapp` and make sure nothing of it is in `claude/release-3`. Do not delete it.

---

## 2. Fix these first

You reported them. Fix them in this order:

1. **Service edits lose data.** `PATCH /services/{id}` resets `repeat_after_days` and `before_visit_note` when only the price is sent. A partial save must change only the fields that were sent. Test every service field.
2. **Double subscription.** Reload the business row after the lock (`populate_existing`). Two Subscribe requests at the same time must return the same subscription.
3. **Deleting a business** cancels its Razorpay subscription first. If that fails, stop and say so.
4. **Plan payment amount.** When the owner enters an amount, save that amount. Show the requested amount as the starting value.
5. **Ending a plan** with a payment waiting is refused: "Check the payment first."
6. **"Entered by mistake"** never makes an ended or declined plan active again.
7. **Declining a plan request** while its 15-minute payment time is open: the customer can still report the payment, and the owner sees it under "Needs you".
8. **Quick add → Add another** starts empty. Only the day stays.
9. **Removing a staff member** with future bookings: show the number and a link to them. Refuse until they are moved or cancelled.
10. **Class change preview:** if seats or bookings changed since the preview, ask for a new preview. Never cancel something the preview said would stay.
11. **Offer permission:** a public booking cannot turn offers on again after someone stopped them. Only a reply from that phone number or the owner's record can.
12. **Plan booking** gets a request id, so a retry creates one booking.
13. **Short server errors** never close the dashboard or an open form.
14. **Test safety:** database tests run only against a local disposable database.
15. **`scripts/deploy-vercel.ps1`** refuses to run and points to the release steps.
16. **Job errors** reach Sentry without private data, and a run with failed alerts does not count as successful.
17. **Trial reminders** that failed are tried again, also when the job runs a little later. Never send one twice.
18. **Login limits** also count per account, not only per internet address, and survive a deploy. A stranger must not be able to lock an owner out for long.
19. **Password reset** ends every session, also one that started at the same moment.
20. **Push safety, read only:** find out whether a push to `codex/stage-2` deploys to production by itself. Report the answer and the safest setting. Do not change it.

---

## 3. Demo stores

Nine public stores that a business owner can try in 2 minutes.

| Address | Name | Shows |
|---|---|---|
| `/demo-salon` | Demo Salon | Services, stylist choice, variants, add-ons, one service with advance |
| `/demo-nails` | Demo Nail Studio | Gel and extensions, removal and nail art add-ons, ₹200 advance |
| `/demo-yoga` | Demo Yoga Studio | Batches, free trial seats, monthly plan, 10-class plan |
| `/demo-dance` | Demo Dance Studio | Weekly batches, trial, monthly plan |
| `/demo-gym` | Demo Fitness Studio | Memberships, group class, personal training |
| `/demo-beauty-clinic` | Demo Skin Clinic | Consultation with a person, neutral session names, session pack |
| `/demo-wellness` | Demo Wellness Clinic | First visit, follow-up, online visit, 10-visit pack |
| `/demo-bridal` | Demo Bridal Studio | Consultation, trial with advance, party makeup |
| `/demo-workshop` | Demo Dance Workshops | One-day workshops, several seats, full payment |

**`typein.co/demo`** lists all nine as cards: "See how your store can look." Main button: **Start free trial**. Add `/demo` to the public pages that have the present marketing tag, so visits can be counted. Do not add the tag to the nine stores.

**Rules**
1. New column `is_demo_store`. Names starting with `demo` are reserved, so nobody can register them.
2. Every demo page has a slim bar: "Demo store. Bookings here are not real." with **Start free trial**. Demo pages are not indexed by search engines.
3. A demo store never locks, has no trial or billing, and is left out of alerts, reports, reminders, emails, job counts and business counts. It never sends WhatsApp or email.
4. **No real payment.** Never show a UPI ID, QR code or UPI button. The payment step shows: "In a real store your customer pays your UPI ID here. This is a demo, do not pay." and **I've paid (demo)**.
5. The booking form is filled with "Demo Customer" and a reserved test number. The visitor cannot enter another number. Phone limits do not apply, but a limit for each visitor address does.
6. After booking, show two small previews: "The WhatsApp message you can send with one tap" and "What you see in typein". Label them as previews. Do not say that customer messages go out automatically. In the demo, a claimed payment is accepted by itself after a few seconds, so the visitor sees both states.
7. A daily step removes demo bookings older than 24 hours, keeps workshops 7 to 21 days ahead, and restores free seats. Demo data can never touch another business.
8. Use invented names, no real business, no reviews, ratings or customer quotes, no before-and-after pictures, and no health or result claims. Use original illustrations or photos whose licence allows this use, without recognisable people. Record the source of each in `docs/DEMO_IMAGES.md`. Give each store its own calm colour and a good first screen on a phone.
9. Create the stores with one command that can run again without duplicates. It refuses to touch a business that is not a demo store.

**Test each store automatically** at 390 px and 1280 px: page opens, picture loads, main booking, second booking type (trial, plan, advance or several seats), both previews, no real contact or payment data anywhere, no sideways scrolling.

---

## 4. Help button

- A small **Help** button with a WhatsApp icon. Phone: right side of the top bar. Desktop: at the bottom of the side menu. It is not a floating bubble and never covers the bottom menu, a sheet or a main button.
- Also on: sign-in, sign-up, all setup steps, Billing, the locked-account page and the error page.
- It opens `https://wa.me/918610958827` with: "Hi, I need help with typein. Business: {business name}. Page: {page name}." Without a business name when signed out. Never add customer data, links or ids.
- At least 44 px to tap, with a label for screen readers. Not shown to customers on stores.

---

## 5. Subscription safety

1. **Paid access by hand.** If Razorpay is not ready, the founder must be able to keep a paying business open. Add `manual_access_until` and a small record with date, reason and who did it. Add a command: business link name, end date, reason, dry run first. It never changes Razorpay data. The access check allows a business while this date is in the future. Production use needs the founder's approval each time.
2. **Billing page:** if checkout cannot open, show "Online payment is not available now. Message us and we will help." with the Help button. Never a technical error.
3. **Read-only check** command for the founder: are the live key, the plan and the webhook secret set (yes or no only), does the plan exist with ₹1,999 monthly, is Subscriptions available. Never print a value. The live webhook address is `https://api.typein.co/api/v1/webhooks/razorpay`. List the events the code needs, so the founder can compare them in Razorpay. Read the open note about the failed monthly test debit and say in simple English what is known, what Razorpay must answer and whether live charges are at risk.
4. Test on the Razorpay test account, if staging has it: subscribe, webhook, active, failed payment, 3 grace days, cancel. Do not change live Razorpay data.

---

## 6. Small improvements

1. **Pricing page and header:** "Start free trial" to `https://app.typein.co/signup`, as on the home page. Remove "Join early access" from typein.co. The founder approves this change of the signup links.
2. **More → Staff hours** for every business with staff, also without classes.
3. **Clients:** a button **Add client** (name, phone, people, permission) without a booking.
4. **Client page → Plans:** a button **Give a plan**.
5. Payment names everywhere: UPI, Cash, Card, Other.
6. Update old documents you listed, or mark them "Old, do not use".
7. **Plans page:** show all plans, not only the latest 50, with loading in parts and a search.

---

## 7. Owner alerts

All five newer owner templates are approved. On staging, set `OWNER_ALERT_TEMPLATE_SET=v2` and `OWNER_DAY_WHATSAPP_ENABLED=true` and test each alert with the founder's number: new booking, changed booking, payment to check, payment reminder, morning message. If a message cannot be sent, email must still work. In production this changes only with GO LIVE, together with this release. Say in the report how to go back to the old set.

---

## 8. Checks

1. All existing checks from `CLAUDE.md` on one clean commit. Use new disposable Docker databases only, and remove only the containers and volumes that this run created.
2. New automatic tests for every fix in section 2, all nine demo stores, the Help button on each page, manual access, every small improvement and all owner alerts.
3. One full automatic journey for each of the nine business types: book as a customer, see it as the owner, use the prepared customer message, change it, cancel it. Where the type has it, also test a free trial, an advance, a plan or membership, and several seats.
4. Look at every new or changed screen at 360, 390 and 1280 px, with long names and an open keyboard.
5. Read the whole diff once more as a stranger: business separation, money, seats, permissions, private data in logs.
6. Staging: founder's snapshot and migration (section 1, point 6), API, both jobs, dashboard, store. Then repeat the main journeys there, all nine demo stores, Help, Billing and all owner alerts. Restore changed settings afterwards, except the newer owner alerts.

---

## 9. Report

```
RELEASE 3 STAGING REPORT
Commit:
Checklist: done / total, open lines with reason
Section 2 fixes: each with test name
Demo stores: nine staging links, PASS or FAIL
Help button, billing safety, small improvements: PASS or FAIL
Owner alerts: five types, PASS or FAIL
Nine business journeys: PASS or FAIL
Razorpay: what is ready, what is missing, the open ticket in simple English
Checks: each command with result
Staging: commit on API, jobs, dashboard, store; schema; snapshot
Fresh review: found and fixed
Migration for production: file, SHA-256, expected interruption
Not tested, and why
FOUNDER MUST DO: numbered, simple
Waiting for: GO LIVE with commit ...
```

After **GO LIVE** with the exact commit: check that production is unchanged since `19683ac`, ask the founder to take the Neon snapshot and run the production SQL file, check it read-only, deploy the API, dashboard, store and both jobs, switch on the newer owner alerts, create the nine demo stores with the command, run read-only checks, and report `typein.co/demo` and the nine live links.
