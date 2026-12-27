# typein Stage 2: the owner's phone dashboard and repeat customers

**Goal.** After Stage 2:

- An owner runs a full day from a phone with one hand.
- A booking from a call, chat or walk-in is added in about 10 seconds.
- Customers come back, through next visits, plans and fee reminders.
- A yoga, dance, music or fitness business stops using Excel for students, attendance and fees.

This document covers the build, the tests, staging and production. It is based on a review of the code at `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5`.

**Contents**

- A. How to run this
- B. What the code review found
- C. Rules that apply everywhere
- D. Database
- E. What to build (E1 to E20)
- F. Tests and proof
- G. Staging
- H. Production, only after the founder writes GO LIVE
- I. Reports
- J. Not part of Stage 2

---

## A. How to run this

### A1. Start

1. Work in the worktree `C:\Users\vinayachandran\Documents\Codex\typein-stage-1`. Do not edit `C:\Github_folder\take-india` or any other worktree.
2. Create a **new branch `codex/stage-2`** from `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5`. If release notes from the go-live are uncommitted, carry them over and commit them first.
3. **Never push to `codex/stage-1` again.** The production Railway services follow that branch, so a push could start a production deployment.
4. Save this file as `docs/STAGE_2_PROMPT.md`. Create `docs/STAGE_2_CHECKLIST.md` with one line for every numbered requirement in sections D to H. Commit both.
5. Confirm that Docker runs and that there is one Alembic head, `10ac00000007`.

### A2. One continuous job

- Do everything from section B to the end of section G in one run. Do not stop between parts, do not ask whether to continue, and do not send partial reports.
- Build in the order E1 to E20. After each part: run its tests, commit (`stage-2(E5): title`), tick the checklist, continue.
- If your context is compacted or restarted, read this file, the checklist and `git log`, then continue at the first unticked line.
- If one part is blocked, write it down, finish the other parts and return to it.
- **There is one planned stop:** after staging (section G). Send the staging report and wait for the founder.
- A real blocker is only: data would be lost, security would be weakened, a secret is needed, or a tool stays unavailable after three separate attempts. A failing test or a large change is not a blocker.

### A3. What the founder approves by sending this

- All local work, including disposable test containers.
- Pushing `codex/stage-2`.
- On **staging only**: a snapshot, the reviewed migration, deployments, job settings and test data in the business `Stage One Test Studio`.
- Creating the two Meta templates in E15 with exactly the text given there.

**Production is not approved yet.** Section H needs the founder's message **GO LIVE**.

### A4. Never

- Never read, print, copy or ask for a secret, password or PIN.
- Never change GoDaddy, Razorpay or DNS. Never touch the waitlist service, the landing project, `main`, or `creatorreel-staging-media`. Never turn on public signup.
- Never delete a branch, snapshot, bucket, service or deployment.
- Never send a WhatsApp message, a payment or an early-access form by hand.
- Never weaken, skip or delete a test to make it pass. When a screen changes on purpose, update its test to check the new behaviour.
- The release check rejects the number 30 written directly before the word "day" or "days" in source or docs.

---

## B. What the code review found

These are the facts Stage 2 builds on. Fix each one in the part shown.

| Nr | Today | Fixed in |
|---|---|---|
| 1 | The phone menu has 8 links in three rows and fills a quarter of the screen | E1 |
| 2 | The browser tab says "dashboard" and shows a purple default icon. It cannot be installed on a phone | E1 |
| 3 | A booking disappears from the agenda after it is marked attended | E2 |
| 4 | A booking card can show ten or more buttons of equal weight | E3 |
| 5 | An owner cannot add a walk-in now, a time outside the slot grid, or someone who has already arrived | E4 |
| 6 | `upsert_customer` overwrites the saved name on every booking. A mother who books for her child, or a stranger who types her number, renames the client | E5 |
| 7 | One booking is always one seat, and a free trial is limited to one per phone number, so a parent cannot bring two children | E5 |
| 8 | Attendance is hidden under Schedules, needs a date first, and shows only online bookings. Monthly students do not exist | E9 |
| 9 | Only a full day can be closed. A few hours cannot | E11 |
| 10 | Two staff members can be booked at the same time even when there is one room or chair | E11 |
| 11 | Every customer message belongs to a booking. There is no message for a next visit or a fee | E7, E10 |
| 12 | The alert code always expects a booking (`booking_url`, `LABELS`), and it deletes the message content before the email fallback. A morning summary needs both to work | E15 |
| 13 | Meta moved `owner_booking_changed_v2` to Marketing | E15 |
| 14 | The owner's sign-in ends a fixed time after login, even when the app is used every day | E1 |
| 15 | Anyone with the shared login can change the UPI ID | E14 |

---

## C. Rules that apply everywhere

### C1. Code

1. No creative decisions. Use the text, fields and rules in this file. Where something is missing, choose the smallest change that gives the described behaviour and list it under Deviations.
2. Every owner query filters by `merchant.id`. Every new table has `merchant_id`, and every link to another table uses the same tenant foreign key pattern as `bookings`.
3. Lock order: merchant, batch schedule, plan, booking, customer. Never hold a lock during a network call.
4. New owner routes go through `require_billing_access`, except stopping messages and reading the owner's own data on the billing page.
5. All dates and "today" use the business timezone. All money uses `Decimal`.
6. Every owner action that creates something takes a `request_id` (UUID made by the browser when the form opens). Sending the same `request_id` twice returns the first result and never creates a second record.
7. No list may run one query per row. Lists of more than 50 rows use pages.
8. Private responses use `Cache-Control: no-store`. Private links are stored only as SHA-256 hashes, with the same pattern as `BookingManagementLink`.
9. **A public page never reveals what is saved.** Typing a phone number on the store must not show a name, a plan, a balance or whether that person is a client.
10. No new UI library. Allowed new backend packages: `openpyxl` and `defusedxml`, with fixed versions.

### C2. Look

Use what exists. Colours: dark green `#123c2d`, green `#176848`, amber `#f2a92f`, page `#f4f7f5`, border `#dce4df`, warning box `#fff8e9` with text `#614819`. Same font and icons (`lucide-react`).

1. **Phone first.** Design for 360 px, then 390 px, then laptop from 1024 px.
2. Body text is at least 16 px on phones, and small text at least 13 px. Inputs are at least 16 px, so that iPhones do not zoom.
3. Every button is at least 44 px high. The main button of a screen is full width on phones.
4. One card shows **one main button and at most one second button**. Everything else is behind "More".
5. Sheets open from the bottom on phones and as a centred box on laptops. One shared `Sheet` component, built on `<dialog>` like `MessageSheet`: title, close button, scroll inside, safe-area space at the bottom, focus returns to the button that opened it.
6. Use a sheet or a confirm text on screen instead of `window.confirm` and `window.prompt`, everywhere in the dashboard.
7. After saving, a short message appears above the bottom menu, with `role="status"`. Errors use `role="alert"` and stay until fixed.
8. A button shows "Saving…" and is disabled until the server answers. **Nothing is shown as saved before the server confirms it.**
9. Status is never shown by colour alone. Tags always have a word.

### C3. Words

Plain English. No technical words, no code values such as `BATCH` or `NO_SHOW`. Use the word list from E13 for clients, students and members.

---

## D. Database

One migration, `10ac00000008`, after `10ac00000007`. **Add only.** Do not drop columns. Look up the real names of existing constraints in a migrated disposable database before replacing one. Every check and index must exist both in SQLAlchemy and in the migration.

### D1. Changed tables

**merchants**

| Column | Type | Meaning |
|---|---|---|
| `business_vertical` check | add `EDUCATION`, `GYM_FITNESS`, `PET_GROOMING`, `REPAIRS`, `PROFESSIONAL` | E13 |
| `settings_pin_hash` | varchar(255), null | E14 |
| `settings_pin_failures` | integer, default 0 | E14 |
| `settings_pin_locked_until` | timestamptz, null | E14 |
| `station_limit` | integer, null, 1 to 50 | E11 |
| `public_booking_limit` | integer, default 5, one of 3, 5, 10 | E5 |
| `morning_message_hour` | integer, null, default 8, 6 to 11 | E15. Null means off |
| `monthly_report_email` | boolean, default true | E16 |
| `review_url` | varchar(2048), null | E7 |
| `setup_marks` | jsonb, default `{}` | E18 |
| `setup_hidden_at` | timestamptz, null | E18 |

**auth_sessions:** `settings_unlocked_until` timestamptz, null.

**services:** `repeat_after_days` integer null (1 to 730), `before_visit_note` varchar(300) null.

**customers:** `messages_ok_at` timestamptz null, `messages_ok_version` varchar(16) null, `messages_stopped_at` timestamptz null.

**bookings**

| Column | Type | Meaning |
|---|---|---|
| `person_id` | uuid, null | Who comes |
| `seats` | integer, default 1, 1 to 6 | Class seats |
| `source` | varchar(8), default `STORE` | `STORE`, `OWNER`, `PLAN` |
| `request_id` | uuid, null, unique with `merchant_id` | No double saving |
| `series_id` | uuid, null, indexed | Repeat visits |
| `client_plan_id` | uuid, null | Paid with a plan |
| `original_total` | numeric(12,2), null | Price before the owner changed the final amount |

**schedule_exceptions:** kind check adds `BLOCK_HOURS`.

**Free trial index:** replace `uq_booking_demo_customer` with a unique index on `merchant_id`, `customer_id` and `coalesce(person_id, '00000000-0000-0000-0000-000000000000')`, with the same condition as today.

### D2. New tables

| Table | Fields besides `id`, `merchant_id`, `created_at` |
|---|---|
| `people` | `customer_id`, `name` varchar(160), `notes` varchar(500) null, `is_active` default true. Unique `customer_id` + lower(`name`) where active |
| `booking_guests` | `booking_id`, `person_id` null, `name` varchar(160), `sort_order`, `attendance` null or `PRESENT` / `ABSENT` |
| `money_entries` | `booking_id` null, `client_plan_id` null (exactly one is set), `amount` numeric(12,2) not zero, `method` `UPI` / `CASH` / `CARD` / `OTHER`, `kind` `ADVANCE` / `VISIT` / `PLAN` / `REFUND`, `received_on` date, `note` varchar(200) null, `before` jsonb null, `voided_at` null |
| `plan_offers` | `name` varchar(120), `kind` `MONTHLY` / `SESSIONS`, `price` above 0, `months` null (1, 3, 6, 12), `sessions` null (1 to 200), `valid_days` null (1 to 730), `no_show_counts` default false, `show_on_store` default true, `is_active` default true, `sort_order`. Checks: MONTHLY needs `months`; SESSIONS needs `sessions` and `valid_days` |
| `plan_offer_services` | `plan_offer_id`, `service_id` |
| `client_plans` | `customer_id`, `person_id`, `plan_offer_id` null, copies of `name`, `kind`, `price`, `months`, `sessions`, `valid_days`, `no_show_counts`; `sessions_total` default 0, `status` `REQUESTED` / `ACTIVE` / `ENDED` / `DECLINED`, `starts_on`, `paid_till` null, `ends_on` null, `source` `STORE` / `OWNER` / `IMPORT`, `ended_at` null, `request_id` null |
| `client_plan_services` | `client_plan_id`, `service_id` |
| `plan_batches` | `client_plan_id`, `batch_schedule_id`, `from_date`, `to_date` null |
| `plan_dues` | `client_plan_id`, `amount`, `status` `AWAITING` / `CLAIMED` / `RECEIVED` / `NOT_RECEIVED` / `EXPIRED`, `reference` varchar(32) unique, `expires_at`, `claimed_at`, `closed_at`, `txn_ref` varchar(120) null, `upi_id`, `payee_name` |
| `class_marks` | `client_plan_id`, `batch_schedule_id`, `class_date`, `status` `PRESENT` / `ABSENT`, `marked_at`. Unique on the first three |
| `plan_uses` | `client_plan_id`, `booking_id` null unique, `class_mark_id` null unique, `sessions` not zero (plus = used, minus = given back), `used_on`, `note` varchar(120) null |
| `plan_links` | `token_hash` as key, `client_plan_id` |
| `next_visits` | `customer_id`, `person_id`, `service_id`, `staff_member_id` null, `due_on`, `status` `WAITING` / `BOOKED` / `CLOSED`, `from_booking_id` null, `booked_booking_id` null, `closed_at` null. Unique `person_id` + `service_id` where `WAITING` |
| `client_messages` | `customer_id`, `kind`, `ref_id` uuid, `opened_at`. A log of drafts the owner opened, without the text |
| `import_runs` | `request_id` unique with `merchant_id`, `kind`, `rows_created`, `rows_updated` |

Deleting a booking, a plan or a customer must follow the same rules as today: business records use RESTRICT, helper records (guests, uses, marks, links) use CASCADE.

### D3. Existing data

In the same migration:

1. Create one person for each customer, with the customer's name. For bookings with a different `customer_display_name`, create that person too. Compare names without case and outer spaces. Fill `bookings.person_id`.
2. `source`: `STORE` when `captcha_token_hash` is present, otherwise `OWNER`.
3. `messages_ok_at`: the newest `whatsapp_consent_at` of that customer's bookings. Version `stage-1-a`.
4. `money_entries`: one entry for each booking with `amount_paid` above 0. Kind `ADVANCE` when `amount_to_pay` is above 0, otherwise `VISIT`. Method `UPI` for an advance, `OTHER` for the rest. Date from `payment_received_at`, or the booking date.

### D4. Everything that knows the revision

Update `EXPECTED_SCHEMA_REVISION`, `e2e/local-target.cjs`, `e2e/standing-local.cjs` (revision and `FULL_SCHEMA_HASH` only), their tests, and the release gate. Add `e2e/stage-2-schema-rehearsal.cjs` in the pattern of the Stage 1 file: wrong head refused, upgrade with old rows, D3 results checked, old-style insert still works, downgrade refused when Stage 2 data exists, downgrade and upgrade again on clean data.

Extend `jobs/data_deletion.py` to every new table, for one customer and for a full business. For one customer: people's names and notes are replaced, plans and amounts stay without a name, links, messages and next visits are deleted.

---

## E. What to build

## E1. App frame, bottom menu, install on the phone

1. **Bottom menu on phones and tablets below 1024 px.** Fixed at the bottom, white, top border, safe-area space. Five places:

| Place | Icon | Opens |
|---|---|---|
| Today | `CalendarCheck` | `/dashboard` |
| Bookings (word from E13) | `CalendarDays` | `/dashboard/bookings` |
| **+** | `Plus`, round, 56 px, green | Quick add sheet (E4) on top of the current page |
| Clients (word from E13) | `Users` | `/dashboard/clients` |
| More | `Menu` | `/dashboard/more` |

   Each place has an icon and a word. The active one is green and bold, with `aria-current="page"`. The + has the label "Quick add".
2. **Header on phones:** one dark green row, 56 px, with the page title and, on Today, the business name and date below it. No links in it. A page opened from a list has a back arrow.
3. **Laptop from 1024 px:** keep the left bar with: Today, Bookings, Clients, Follow up, Plans, Store, Money, Settings, Billing, and a "Quick add" button on top.
4. **More page:** a list with icons, in this order: Follow up, Plans, Services and staff, Class timetable (only with a class service), Block time, Share, Questions, Photos, Money, Settings, Billing, Add to home screen, Sign out.
5. Old addresses keep working. `/dashboard/customers` goes to `/dashboard/clients`. `/dashboard/bookings/{id}` never changes, because WhatsApp alerts use it.
6. **Install.** Page title `typein`. Add `manifest.webmanifest`: name `typein`, start address `/dashboard`, display `standalone`, both colours `#123c2d`, icons 192, 512 and maskable 512, plus a 180 px Apple icon. Icon: the store's own mark, a white "t" with an amber dot on dark green. Replace the purple `favicon.svg`. Remove unused starter files from `public`. Add `viewport-fit=cover`, theme colour and Apple tags.
7. **Service worker, as small as possible.** For page loads only: try the network, and if it fails show a saved `offline.html` with "You are offline. Check your internet and try again." and a Try again button. **It never stores API answers or client data.** `vercel.json` sends `Cache-Control: no-cache` for `sw.js` and the manifest.
8. **Add to home screen card** on Today until it is installed or closed. Android: use the browser's install prompt. iPhone in Safari: "Tap Share, then Add to Home Screen." Inside Instagram or WhatsApp: "Open this page in Chrome or Safari first."
9. **Slow or no internet.** Keep the last list on the screen and show "No internet. Showing the list from 10:42 AM." Buttons that save are disabled while the browser is offline. When the connection returns, reload. Do not store client data on the phone.
10. **Stay signed in.** On each refresh, extend `refresh_expires_at` to the full session length from now. An unused session still ends as today. Add "Sign out other phones" in Settings, which revokes every other session.
11. **Speed.** Load Today and Quick add first and load other pages when opened. First-load JavaScript at most 200 KB gzip. If a page file is missing after a new release, reload once.

## E2. Today

New `GET /merchants/me/today?date=` and page `/dashboard`. Date defaults to today and allows tomorrow. The old `/agenda` route stays, so that a rollback works.

**Order on the screen**

1. **Today / Tomorrow** switch, with the number of visits.
2. **Needs you** (amber border). Only shown when not empty. At most three cards, then "See all".
   - Payment to check: name, amount, service, time, UPI reference. Buttons **Received** and **Not received**. Bookings and plan payments together, oldest first. Above the buttons: "Check your bank or UPI app first."
   - New plan request (E8). Button **Open**.
   - Money to return. Button **Open**.
3. **The day in time order.** Visits and classes in one list.
   - Visit card: time, name, service, staff name if there is more than one, and one tag: `Paid`, `Advance paid`, `Checking`, `Pay at visit ₹800`, `Plan`, `Free trial`, `Done`, `Didn't come`, `Cancelled`.
   - Main button **Done** and second button **Didn't come**, only after the start time. Before that: **Call** and **Chat**.
   - Class card: time, class, teacher, "8 of 12 seats", and "5 to mark" after the start. Opens the class page (E9).
   - Finished visits stay in the list and look lighter. Cancelled bookings are not in the list; one line below says "2 cancelled today", which opens them.
   - A closed day or closed hours show as a grey row, "Closed 2:00 PM to 4:00 PM".
4. **Follow up.** One row for each list with a number above 0: "Messages to send 2", "Reminders for tomorrow 4", "Next visits due 3", "Fees due 5", "Trials to follow up 1", "Not seen for 7 days 2". Each opens E10.
5. **Setup card** (E18) until finished.

If there is nothing: "No visits today." with **Quick add** and **Share free times** (E12).

Reload when the page gets focus and every 60 seconds while it is visible. The whole page uses a fixed number of queries, whatever the number of bookings.

## E3. Bookings page and booking card

1. **Day view first.** A week strip with 7 days, each with a number, arrows, and a button that opens a month. The month shows a number per day; closed days are marked. Tap a day to see the same list as Today. New `GET /merchants/me/calendar?from=&to=` for at most 42 days, with counts and closed days in one query each.
2. **Search** at the top right opens today's search and filters (dates, status, needs checking, money to return), with pages.
3. From 1024 px the month and the day list are side by side.
4. **Booking page** `/dashboard/bookings/{id}`, in this order:
   - Name, tag, day and time, service with options, staff, "Booked from your store" or "Added by you".
   - If someone else comes: "For Riya. Booked by Priya."
   - Round buttons with words: **Call**, **Chat**, **Move**, **More**.
   - The main action for the state: check payment, Done, or nothing.
   - Money: total, received, left to pay, and each entry with date and method.
   - Note, answers, plan, next visit, other bookings in the series.
   - **More** sheet: Send reminder, Send message again, Send payment link, Copy private link, Make a new link, Book again, Change who comes, Customer does not want messages, Cancel booking.
5. **Every Stage 1 action must still work**, with the same rules and the same API: receipt and rejection, late receipt, refund, keep under the accepted rule, balance, correction, move, cancel with a reason, private links, messages. Write a table in the checklist: old button, new place, test.
6. **Chat** opens `https://wa.me/{number}` without text. It is always available, because the owner may answer a customer herself. Prepared texts still need permission.

## E4. Quick add

A sheet that opens from + on any page. It replaces `ManualBooking`. **Goal: a returning client in 10 seconds.**

**Fields on the first screen**

1. **Phone or name.** One field, number keyboard first, with a small switch "Type a name". From 3 characters, `GET /merchants/me/clients/suggest?q=` returns at most 5 people: name, last 4 digits, last visit, last service, active plan. Choosing one fills everything. A new number shows the Name field.
2. **Who comes?** Only when that phone has more than one person: chips with names and "+ Someone else".
3. **Service.** Chips: the person's last service first, then the most used, at most 6, then "All services".
4. **Time.** Chips from `GET /merchants/me/next-free`: **Now** (appointments, during today), then the next 5 free times such as "Today 5:00 PM" and "Tomorrow 10:00 AM". Then "Pick a day", which shows that day's free times, and "Other time". For classes: the next 6 classes with seats left, including today's class that has already started.
5. **Staff.** Only if more than one can do it. Default "Anyone free".
6. **Add booking.**

**More options** (closed): service options and combined services, note, answers, seats (classes), plan, payment, repeat, trial seat.

**Rules**

- `next-free` looks from now for at most 14 days and stops at 6 results. It uses the same calculation as the store, but without the store's notice time and booking window.
- **Now** means the current time rounded down to 5 minutes.
- **Other time** (`any_time: true`) allows a time outside the slot grid and outside opening hours, and an earlier time today. It never allows an earlier date, a time across midnight, a staff member who is already busy, or a full room (E11). On a closed day it asks "You are closed on this day. Add anyway?".
- A full class asks "This class is full (12 of 12). Add anyway?" and then sends `over_capacity: true`. Only the owner route accepts these two fields.
- The owner is never forced to answer the store's required questions.
- **Payment.** "Pay at visit", "Send payment link" (holds the time for 30 minutes, as today) or "Already received" with amount and method. Default: for Now, Pay at visit. Otherwise, the service's own setting.
- **Plan.** If the person has an active plan that covers the service, it is chosen by default: "Use plan: 10 classes, 4 left".
- **Permission.** If `messages_ok_at` is set and not stopped, show "Agreed to WhatsApp messages". Otherwise the checkbox "The customer agreed to WhatsApp messages about their bookings".
- **Repeat.** Choose weekdays and "how many visits" (2 to 24). First show all dates with a tick or a problem ("Tue, 9 Feb: not free"). The owner can change the time of one date or leave it out. Then save all chosen dates in one transaction with one `series_id`. Payment for a series is Pay at visit or Plan.
- After saving: "Booked. Priya, Sat 9 Jan, 4:00 PM." with **Send on WhatsApp**, **Add another** and **Open booking**. "Add another" keeps the day, for adding old bookings from a diary.

**API.** Extend `POST /bookings/manual` with an owner-only request type: `request_id`, `person_id` or `person_name`, `seats`, `guest_names`, `any_time`, `over_capacity`, `client_plan_id`, `payment`. Add `POST /bookings/series/preview` and `POST /bookings/series`. A public request that contains any of these owner-only fields is refused.

On a booking of a series, Cancel also offers "This and all later visits". One transaction. One prepared message lists all cancelled dates.

## E5. People, families and seats

**Meaning.** A **client** is a phone number and the name of the person who uses it. **People** are who comes: the client herself, a child, a friend, or a pet.

1. **Never overwrite a saved name.** `upsert_customer` keeps the saved name when the phone already exists. The typed name is stored on the booking. Only the owner can rename a client.
2. Each booking gets a `person_id`: the chosen person, or a person with the typed name, created if new. At most 10 active people per phone.
3. **Store form.** Under the name: "Who is this booking for?" with **Me** and **Someone else**. Someone else shows "Their name". Word for pet grooming: "Pet's name", always shown and required.
4. **Seats for classes.** Replace the text about one seat per booking with "How many people?" from 1 to 6, limited by the seats left. For 2 or more, ask each name; the first is filled in. Price and advance are multiplied by the number of people. Save `booking_guests` for 2 or more.
5. **Seats are counted in one shared function**, used by the store, class timetable, owner pages, moves, exceptions and Quick add: sum of `seats` of occupying bookings + monthly students in that batch on that date (E9). Replace every place that counts booking rows. Two people booking the last seat at the same time: one succeeds.
6. **One booking stays one booking** for payment, moving and cancelling. All seats move or cancel together, and the page says so.
7. **Free trial:** once per person, at most 4 per phone number at a business. One seat per trial booking. Update the store text to "one free trial per person".
8. **Booking limit.** Replace the constant 3 with `public_booking_limit` (Settings: 3, 5 or 10 online bookings per phone number in 24 hours, default 5). At most 2 payments per phone number can wait for a check at the same time. Still one unpaid hold at a time.
9. **Messages** greet the client, and add "for Riya" after the service when someone else comes. The words for clinics do not change.

## E6. Finish a visit

**Done** opens a sheet. Everything has a sensible default, so that Done and Save are two taps.

1. **Amount.** "Left to pay ₹800". Buttons **Received ₹800** (default when above 0), **Another amount**, **Not paid yet**. Method: UPI, Cash, Card. Remember the last method on this phone.
2. "Change final amount", for extra work done today. Not lower than what was already received or asked for in advance. Save the old total once in `original_total`.
3. **Plan.** For a plan booking: "1 session will be used. 3 left after this." No amount.
4. **Next visit.** Chips: None, 2, 3, 4, 6, 8 weeks, Pick a date. The service's `repeat_after_days` is chosen by default. Below: "Book the time now", which opens Quick add with the same person, service and staff for that day.
5. If the client has not agreed to come-back messages: checkbox "The customer agreed to get a reminder on WhatsApp". It saves `offers_opt_in_at`, version `stage-2-owner`.
6. **Save** calls `POST /merchants/me/bookings/{id}/finish` with everything in one transaction.

**Didn't come** opens a small sheet: "Priya didn't come?" with **Yes, save** and, for plans with `no_show_counts`, "1 session will be used". Then offer **Book again**.

**Undo.** Within 24 hours a visit can go back to "Not marked": `POST …/attendance/undo` gives back the plan session and closes the next visit made from it. Money stays; it has its own correction. The Stage 1 correction between came and didn't come stays.

**Money entries.** Every receipt, balance, refund, visit payment and plan payment writes one `money_entries` row in the same transaction, including the existing Stage 1 routes. "Entered by mistake" within 24 hours voids a `VISIT` or `PLAN` entry and restores the earlier values from `before`. An advance keeps the Stage 1 rules. `amount_paid` must always equal the sum of its valid entries; test this after every action.

## E7. Next visits and come-back messages

1. A next visit is `WAITING` until it is booked or closed. When the same person gets a new booking for the same service, from the store or from the owner, set it to `BOOKED` and link it. Cancelling that booking sets it back to `WAITING` if the due date is not more than 14 days ago.
2. **Service setting:** "Usually comes back after" with weeks or days, and "Note before the visit" (at most 300 characters).
3. **Book again link:** `/{slug}/services/{service_id}?again=1&staff=…&variant=…&addon=…`. The store page reads these, ignores anything no longer available, and never contains a name or number. If the service is gone, open the store page with "This service has changed. Please choose again."
4. The **note before the visit** is added to the confirmation and reminder drafts and shown on the customer's manage page. For clinics the setting says: "Do not name a treatment. This note is sent on WhatsApp."
5. **Review link** in Settings. After a finished visit, the booking page offers "Ask for a review".

**New messages** (added to the Stage 1 draft system: same sheet, same `wa_link`, opens the owner's own WhatsApp, never sent by typein):

| Kind | Needs | Text |
|---|---|---|
| `NEXT_VISIT` | come-back permission | Hi {first}, it is time for your next {service} at {business}. ¶ Choose a time: {again link} ¶ Reply STOP if you do not want these reminders. |
| `NEXT_VISIT`, clinics | come-back permission | Hi {first}, your follow-up visit at {business} is due around {date}. ¶ Choose a time: {store link} ¶ Reply STOP if you do not want these reminders. |
| `FEE_DUE` | booking messages | Hi {first}, the fee for {plan}{ for person} at {business} is due on {date}: {amount}. ¶ See and pay: {plan link} |
| `FEE_DUE`, late | booking messages | Hi {first}, the fee for {plan}{ for person} at {business} was due on {date}: {amount}. ¶ See and pay: {plan link} |
| `PLAN_READY` | booking messages | Hi {first}, {plan}{ for person} at {business} is active. {Paid till 4 Feb. / 10 sessions, use them by 4 Apr.} ¶ See your plan: {plan link} |
| `SESSIONS_LEFT` | booking messages | Hi {first}, {n} sessions are left in {plan}{ for person} at {business}. ¶ Renew: {plan link} |
| `TRIAL_FOLLOW_UP` | come-back permission | Hi {first}, thank you for coming to the trial at {business}. ¶ See plans and join: {store link}#plans ¶ Reply STOP if you do not want these messages. |
| `REVIEW` | come-back permission | Hi {first}, thank you for visiting {business}. Would you share a quick Google review? ¶ {review link} |

¶ is an empty line. Use "1 session is left" for one.

- **Booking messages** permission = `messages_ok_at` set and later than `messages_stopped_at`. A booking consent also sets it. **Come-back** permission = `offers_opt_in_at` set and not opted out.
- Without permission, do not offer the prepared text. Show "No permission for this message yet" and **Chat** and **Call**.
- "Customer does not want messages" and the customer's own stop button set both stops, for the whole client at this business. A later booking with a new consent allows booking messages again, not come-back messages.
- Opening a draft writes `client_messages`. The list then shows "Opened on 3 Jan" and the row leaves the Today count for 7 days.

## E8. Plans

**Owner: Plans page** (`/dashboard/plans`). A list of what the business sells, with **Add plan**:

- Name, type **Monthly** (price for 1, 3, 6 or 12 months) or **Sessions** (number of sessions, use within so many days), price, services it covers, "Show on my store", and for Sessions "Count the session if they don't come".
- Examples shown as text only: "Beginner yoga, monthly", "10 classes", "6 laser sessions".
- Changing an offer never changes plans already sold. Switching off hides it from the store.

**Give a plan to a person** (from the client page, the class page and Quick add): offer, start date (default today), batches for classes (E9), "Payment received" with amount and method, or "Not paid yet". It becomes `ACTIVE` at once.

**Rules, in one service file `services/plans.py`**

1. Monthly: paying for `months` moves `paid_till`. Next period starts the day after `paid_till`, or on `starts_on` for the first payment. Its last day is the day before the same day number, `months` later; if that month is shorter, use its last day as the day number. Keep the day number of `starts_on`. Example: start 31 Jan, paid till 27 Feb, then 30 Mar.
2. The payment form shows "Covers till" with this date, and the owner can change it.
3. Sessions: the first payment, or activation without payment, gives `sessions` and `ends_on = starts_on + valid_days`. Renewing adds the sessions and moves `ends_on` to the later of today + `valid_days` and the old date.
4. Sessions left = total − sum of uses. **Free to book** = sessions left − upcoming confirmed bookings with this plan. Lock the plan when booking.
5. A plan booking costs ₹0, is confirmed at once and has `client_plan_id`. A session is used when the visit is done, or on no-show when `no_show_counts` is true. Cancelling uses nothing.
6. "Add or take back a session" needs a short reason and writes a use.
7. A plan is not ended automatically when a fee is late. It keeps the seat until the owner taps **End plan**. A Sessions plan after `ends_on` or with 0 left cannot be used for new bookings.
8. End plan: choose the last day. Later enrolments stop. Upcoming bookings with the plan are listed first, with keep or cancel for each.

**Store**

1. The store page has a section `#plans`, "Plans", when offers are shown: name, price, what it covers, "Join". A service page shows the plans that cover it.
2. `/{slug}/plans/{id}`: name, phone, who it is for, batch choice for classes with seats left, start date (today to 14 days ahead), permission text as in the booking form, the Turnstile check.
3. With a saved UPI ID: create the plan as `REQUESTED` and a `plan_dues` row that holds the seats for 15 minutes. Use the existing `PaymentPanel` and the same payment texts, reference prefix `TP-`. "I've paid" sets `CLAIMED` and alerts the owner. The seat stays held.
4. The owner taps Received: the plan becomes `ACTIVE`, money is recorded, `PLAN_READY` is prepared. Not received: `DECLINED`, and the seat is free.
5. Without a UPI ID: "Request sent. {business} will contact you about the payment." The owner accepts with a payment, accepts without one, or declines.
6. Limits: the existing public limiter, one open request per person and offer, and at most 2 open plan payments per phone number.

**Customer's plan page** `/plan/{token}`, private like the manage page (not indexed, no-store, no-referrer):

- Business, plan, person, paid till or sessions left, the next 5 classes or visits, the last 10 visits with date and came or didn't come.
- **Pay ₹1,500** for the next period, or **Renew**. It creates a `plan_dues` row with the same payment panel. It does not hold a seat, since the student already has one. A late payment is fine.
- **Book with my plan** lists the covered services. `/plan/{token}/book/{service_id}` uses the booking form with name and phone filled and locked, and sends the token in the request body to a plan route. No Turnstile is needed for a valid token, but the public limiter applies. A Monthly plan that is not paid up to that date cannot book: "Please pay your fee first."
- The link works while the plan is `REQUESTED` or `ACTIVE` and 60 days after it ended.

## E9. Classes: students, attendance and fees

1. **Batches for people.** The code stores one row for each weekday. Show rows of one service with the same time and teacher as one batch: "Beginner yoga · Mon, Wed, Fri · 6:00 PM". Choosing it chooses all its days; the owner can untick days. Store one `plan_batches` row for each weekday.
2. A student is in a class on a date when the plan is `ACTIVE` (or `REQUESTED` with an open or claimed payment), the row covers the date, and the class takes place. Each student uses one seat, whether present or not.
3. **Class page** `/dashboard/classes/{schedule_id}/{date}`, opened from Today, Bookings and the timetable:
   - Title, day, time, teacher, "10 of 12 seats". Then "8 present · 1 absent · 3 to mark".
   - One list, sorted by name: monthly students, session plans, one-time bookings, each guest and trials. A small line for each: "Monthly, paid till 31 Jan", "Fee due since 5 Jan" (amber), "10 classes, 4 left", "One class, ₹300 paid", "Free trial".
   - Buttons **Present** and **Absent**. One tap saves, and a second tap on the other one corrects it. "Mark the rest present" at the bottom, after a confirm.
   - Marking is open from 30 minutes before the start until 7 days after the class.
   - **Add walk-in student:** Quick add for this class, also after it started. If the class is today and has started, the person is marked present.
   - Tapping a name opens the client.
4. `GET /merchants/me/classes/{schedule_id}/{date}` and `POST …/marks` with a list of changes in one transaction. Bookings keep `COMPLETED` / `NO_SHOW`. A booking with guests is `COMPLETED` when at least one came, and `NO_SHOW` when everyone is marked absent. Stage 1's 24-hour limit stays for appointments.
5. **After everyone is marked:** "9 of 12 came. 2 fees are due." with **See fees** and **Copy list**.
6. **Timetable** (`/dashboard/schedules`, new title "Class timetable"): week list with batches, seats and number of students. Add and edit in a sheet. Changing time or teacher of a batch with students asks: "6 students are in this batch. They will move with it." Removing it, or fewer seats than students, is refused: "6 students are in this batch. Move them to another batch first."
7. **Move a student** to another batch from a date. End the old rows the day before and add new ones.
8. **One-day workshop.** "Add a one-day class" on the timetable page: name, date, time, seats, price, payment. It creates the class service and one `EXTRA_SESSION`. A class service whose last date has passed is hidden from the store and stays in the dashboard.
9. **Cancelled or changed class.** The preview also shows "9 students in this class". After saving, offer the group update (E12). A cancelled class is not marked and uses no session.
10. **Not seen for 7 days:** students with an active plan and at least one class in the last 7 days that took place and was marked, whose last Present is more than 7 days ago. For a new student, count from the start date.

## E10. Follow up

Page `/dashboard/follow-up` with tabs. Each tab has a number and a short empty text.

| Tab | Who is in it | Buttons |
|---|---|---|
| Messages | Stage 1 "Messages to send" | Send, Not needed |
| Reminders | Tomorrow's confirmed visits and class bookings, not yet opened | Send |
| Next visits | `WAITING` and due within 3 days or late | Send, Book now, Change date, Close |
| Fees | Monthly plans due within 3 days or late; session plans with 2 or fewer left, or ending within 7 days | Send, Payment received, Open |
| Trials | Came to a free trial in the last 14 days and has no plan and no later paid booking | Send, Give a plan, Not interested |
| Not seen | E9 point 10 | Chat, Call, Open |

"Send" opens the message sheet. After WhatsApp opens and the owner comes back, the next row is ready, so that ten reminders take ten taps. Monthly students do not get a class reminder. A person appears once in a tab.

## E11. Closed hours and rooms

1. **Block time** page: "Close a few hours", "Close a day", "Time off for one person". Date (Today, Tomorrow, pick), from, to, reason (only for the owner).
2. New kind `BLOCK_HOURS` with start and end. It closes **appointment** times for everyone. **Existing bookings stay**, and the screen lists them with Move and Cancel: "These 2 visits are still booked." Classes and requests continue, and the page says: "Classes in these hours continue. To stop a class, cancel that class." It can exist beside other exceptions; only another `BLOCK_HOURS` that overlaps is refused.
3. Closing a day and time off for one person keep the Stage 1 preview and rules.
4. List upcoming closed times with Remove.
5. **Rooms, chairs or stations.** Setting: "How many appointments can happen at the same time?" with "No limit" or a number. Count the highest number of overlapping appointments at any moment inside the wanted time, including the gap time, not simply the number of bookings that touch it. Apply it to every availability list, booking, move, series and Quick add.
6. A business without staff today can take one appointment at a time. With a number set, it can take that many. Without a number, it stays one.
7. Text when full: "All {n} places are taken at this time."

## E12. Share

Page **Share** in More:

1. Store link: Copy, Share (uses the phone's share menu when available), QR code.
2. Links to one service or plan, for an Instagram story or DM.
3. **Free times.** Choose a service and Today, Tomorrow or a date. Text: "Free today for Haircut: 4:00 PM, 5:30 PM, 7:00 PM. Book here: {link}". At most 8 times. If none: "No free times on this day."
4. **Update for your WhatsApp group.** Ready texts: tomorrow's timetable, class time changed, class cancelled, studio closed. Filled from real data, editable before copying. Note: "typein cannot post in groups. Copy the text and paste it."
5. **Bio text** for Instagram: "Book online: {link}".

## E13. Business types and words

One list in `backend/app/core/verticals.py` and one in the dashboard, with a test that both have the same keys. Update every place that lists the six types, including the store label, the page description and Questions.

| Type | Label | Bookings | Clients | Starts as |
|---|---|---|---|---|
| `SALON` | Salon | Bookings | Clients | Appointment |
| `NAIL_STUDIO` | Nail studio | Bookings | Clients | Appointment |
| `BRIDAL_STUDIO` | Bridal studio | Bookings | Clients | Appointment |
| `BEAUTY_CLINIC` | Beauty clinic | Visits | Clients | Appointment |
| `HEALTH_WELLNESS` | Health and wellness clinic | Visits | Clients | Appointment |
| `YOGA_DANCE` | Yoga or dance studio | Classes | Students | Class |
| `EDUCATION` (new) | Tuition or music classes | Classes | Students | Class |
| `GYM_FITNESS` (new) | Gym or fitness trainer | Bookings | Members | Class |
| `PET_GROOMING` (new) | Pet grooming | Bookings | Clients | Appointment |
| `REPAIRS` (new) | Repair service | Bookings | Clients | Appointment |
| `PROFESSIONAL` (new) | Consultant or professional | Appointments | Clients | Appointment |

`business_type` for the new ones: ACADEMY, FITNESS, SALON, SALON, SALON.

1. The menu, page titles, empty texts and buttons use these words. A mixed business keeps its own words and still sees both kinds of service.
2. Clinic rules (`service_words`, payment texts, no client notes, no service name in messages) keep applying to the two clinic types. Put them in one function, `is_clinic(merchant)`.
3. For `EDUCATION`, the store label for the phone is "Parent's or student's mobile number", and "Who is this booking for?" is always shown.
4. New suggested questions:
   - EDUCATION: Which age groups can join? · Can I try one class first? · What happens if a class is missed? · Do I need my own instrument or books?
   - GYM_FITNESS: Can I try one session first? · Is there a joining fee? · Do you offer personal training? · What are your timings?
   - PET_GROOMING: Which pets do you groom? · Is the price different by size? · What if my pet is nervous? · Do you need vaccination details?
   - REPAIRS: How long does a repair take? · Do you give a warranty? · Is there a checking fee? · Do you come home?
   - PROFESSIONAL: Is the meeting online or in person? · What should I prepare? · Is the first call free?

## E14. PIN for Settings

One login can be used on several phones. A PIN protects what only the owner should change.

1. Optional. Settings has "Owner PIN": set, change or remove a 4-digit PIN. Setting or changing it needs the account password. Refuse `0000`, `1111` and so on, `1234` and `4321`.
2. Store it with the existing password hashing. Never log it. Compare on the server only.
3. `POST /auth/pin/unlock` opens the protected part for this session for 15 minutes; each protected call extends it. "Lock now" ends it.
4. After 5 wrong tries, locked for 15 minutes for the whole business. "Forgot PIN" uses the account password. A password reset removes the PIN lock but not the PIN.
5. **Protected on the server**, with code `PIN_REQUIRED` (403): business profile, UPI, rules, contact checks, PIN, sign out other phones, services, prices, staff, opening hours, weekly timetable, plan offers, questions, photos, billing changes, import, export, client delete, Money and reports.
6. **Not protected:** Today, bookings, Quick add, classes and attendance, clients, follow up, receipts, plans for a person, block time, share.
7. A session without a session record cannot unlock and gets `PIN_REQUIRED` when a PIN exists.
8. The dashboard shows the PIN sheet when it receives `PIN_REQUIRED`, then repeats the call once.

## E15. Morning message and alerts

1. The existing alert job creates one `OWNER_DAY` alert for each business when: the local time is between `morning_message_hour` and 2 hours later, the account is not locked, setup is complete, there is something to say (a visit, a class, or a payment to check), and it does not exist yet. Key: `day:{merchant_id}:{date}`.
2. Settings: "Morning message" with Off, 6, 7, 8, 9, 10 or 11 AM.
3. Email text: "Good morning. Today at {business}: {6 visits}, {2 classes}, {1 payment to check}. First: {10:00 AM}. Open Today: {address}". Leave out zero parts. No customer names.
4. New alert kinds `PLAN_REQUEST` ("New plan request") and `PLAN_CHECK` ("Plan payment to check"), sent right away with the address of the plan. Until they have their own template, they go by email.
5. **Generalise the alert code.** An alert has a path and a label and may have no booking. Keep the content needed for the email fallback until the email is accepted or 24 hours have passed. A failed or unapproved WhatsApp template must always lead to one email, never to none and never to two.
6. New setting `OWNER_DAY_WHATSAPP_ENABLED`, default false. False means that `OWNER_DAY` goes by email.
7. **Two new Meta templates** in the messaging account `3127769814093517`, category Utility, language `en`. If a Meta connection is available, create exactly these. If not, add them to FOUNDER MUST DO. Do not change or delete other templates.

`owner_booking_changed_v3`, button "Open booking" → `https://app.typein.co/dashboard/bookings/{{1}}`

```
A customer changed a booking at your business.

Booking: {{1}}
Customer: {{2}}
Service: {{3}}
Update: {{4}}

Open the booking to see the details.
```
Examples: `TI-20270109-ABCDE12345`, `Priya`, `Haircut`, `Moved to Sat, 9 Jan, 4:00 PM`.

`owner_day_summary_v1`, button "Open today" → `https://app.typein.co/dashboard` (fixed address)

```
Your schedule for {{1}}.

Booked: {{2}}
Payments to check: {{3}}
First start: {{4}}

You can change the time of this summary in typein settings.
```
Examples: `Sat, 9 Jan`, `6 visits, 2 classes`, `1`, `10:00 AM`.

8. The default changed-booking template of set `v2` becomes `owner_booking_changed_v3` with these four values. Update the release gate's list. **Keep `OWNER_ALERT_TEMPLATE_SET=v1` in every environment.** It changes only in H6.

## E16. Money and the monthly report

Page **Money** (protected by the PIN).

1. **Day:** choose a date. Received by method, then "By person": each staff member with visits done and amount. Without staff: one total. Source: valid `money_entries` with that date.
2. **Month:** received in total, from bookings and from plans, refunds, fees due now, bookings from the store, bookings added by you, clients who came back (a finished visit this month and an earlier one), next visits booked, visits where nobody came. Compare with the month before in words: "34, last month 28".
3. Download the month as CSV, using the existing safe cell function: date, client, service or plan, amount, method, kind.
4. On the first day of the month, the job emails the last month's report once, if there was any booking or plan. Setting: "Monthly report by email".
5. Under the numbers: "This is a record of what you entered. It is not an accounting or tax report."

## E17. Clients

1. List with search by name, person or phone. Filters: All, With a plan, Fees due, Not seen for 7 days (classes). Each row: name, people, last visit, next booking, plan. The total uses pages.
2. **Client page** `/dashboard/clients/{id}`: name, phone, Call, Chat, **Book**, people, plans, next visit, upcoming, past visits (pages of 20), money, permissions with dates and "Customer does not want messages".
3. Edit name and phone. If the phone belongs to another client: "This number is already saved for Priya." with **Open Priya**. No merging in Stage 2.
4. People: add, rename, switch off. A note for each person, at most 500 characters, for example "Nervous with dryer". **For the two clinic types there is no note field**, in the page and in the API.
5. **Import from Excel**, best on a laptop, `/dashboard/clients/import`:
   - Files `.xlsx` or `.csv`, at most 2 MB and 2,000 rows, first sheet only. Refuse macro files, files with more than 20 MB unpacked, and formulas (use the saved value). Read it in memory and never store it.
   - Columns by title, in any order: Name, Phone, Person, Plan, Batch, Fee, Paid till, Sessions left, Last visit, Note. Accept common titles such as Student, Mobile, Contact, Paid upto, Due date. A step shows which column was used for what, and the owner can change it.
   - Offer an example file.
   - Preview: rows that are ready, and rows with a problem in words ("Row 14: phone number has 9 digits"). Dates such as 5/2/2027 mean day/month/year, and the preview writes them in words.
   - Nothing is saved before **Import 42 students**. All ready rows are saved in one transaction with a `request_id`. Importing the same file twice updates and never doubles.
   - Plan must match an existing plan offer; otherwise offer to create it. Batch must match a batch.
   - Checkbox, unticked: "These people agreed to WhatsApp messages from my business about their bookings and fees." It sets `messages_ok_at`, version `import-1`. It never sets come-back permission.
   - Clinics: the Note column is ignored, and the page says so.
6. Export contains people, plan, paid till and sessions left as well. Same safe cells.

## E18. Setup in eight steps

Keep the working account creation. Add the rest as a list that shows real progress, so that an owner can stop and continue.

| Step | Done when |
|---|---|
| 1. Business type | saved |
| 2. Your details | name, city, WhatsApp number, link |
| 3. Services or classes | at least one active |
| 4. Timings, staff, limits | opening hours saved |
| 5. Payment | UPI saved, or "I don't take advance payment" chosen |
| 6. Common questions | at least 3 answers |
| 7. Clients and existing bookings | import or first owner booking, or "I'm starting new" |
| 8. Go live | test booking made, link copied, WhatsApp alerts confirmed, typein added to the phone |

1. The first screens stay: account, business (type first), first service or class, change rules. New types and words from E13. For Monthly classes, also ask the monthly fee and create the plan offer.
2. `/dashboard/setup` shows the eight steps with ticks and opens the right page. Today shows "Finish setting up: 5 of 8" until all are done or hidden. It can be opened again from Settings.
3. **Add several services** (step 3 and the Services page): a small table with Name, Price, Minutes; paste from Excel or WhatsApp text such as "Haircut 500 45"; preview; save all in one transaction, at most 50.
4. **Test booking:** opens the store in a new tab, then finds the newest store booking and offers "Cancel this test booking".
5. The sign-in page text "Pilot onboarding is assisted…" becomes "New here? Create an account." with a link to `/signup`.

## E19. Store and customer pages

1. Store page: Plans section, one-day classes with their date, "Next free: Today 5:00 PM" on each service. Load it after the page is shown, in one request for all services, and leave it out if it is slow.
2. Class timetable: show today by default, with a 7-day strip instead of an empty date field.
3. Manage page: person, seats and names, plan, note before the visit, "Book again".
4. Booking result: "Add to calendar" and the business's WhatsApp stay as they are.
5. **Privacy page** additions. Under Information collected: "A business may also save who a booking is for, such as a child or a pet, visits, plans, fees and short notes. Some businesses bring in their own client list." Under Who controls: "If you book for a child, you confirm that you are the parent or have the parent's permission." Under Messages: "Businesses may also message you about a plan or a fee you have with them." Update the date.
6. **Terms** additions. Under Accounts: "A business may share its login with its staff and is responsible for what they do." Under Accounts as well: "A business that brings in a client list confirms that it may use these details. It must not store medical information, ID numbers or card numbers in typein." Under Customer payments: "Plan fees are also paid directly to the business." Update the date.
7. Add the same parent sentence below the name field when someone else is chosen for `EDUCATION` and `YOGA_DANCE`.

## E20. Documents

Update the README, `docs/api.md`, the pilot onboarding guide, the progress and audit files. Write `docs/stage-2-founder-guide.md` in simple English: a page each for salon, class business and clinic, on how to run one day with typein.

---

## F. Tests and proof

### F1. Automatic tests

For every part: success, wrong input, another business's data (must be 404), locked account, and double sending. Also:

1. Two people take the last seat, the last room and the last plan session at the same time, on real PostgreSQL. Exactly one succeeds.
2. Seats: bookings of 1 and 3, monthly students, trials, held payments, moves and changed capacity in one class.
3. Rooms: bookings that follow each other do not count as two; gap times; no staff; staff plus limit; series; move to an own overlapping time.
4. Plan dates: 28, 29 and 31, leap year, year end, 1, 3, 6 and 12 months, late payment, voided payment.
5. Money: `amount_paid` equals the valid entries after every order of receive, balance, change of amount, finish, void and refund.
6. Names: a store booking with a known phone and another name never changes the client. A public response for a known phone is identical to one for an unknown phone.
7. Permissions: no prepared text without the right permission; stop works everywhere; no route or job can message a customer.
8. PIN: every route in E14 point 5 refuses without unlock. Build this test from the app's route list, so that a new owner route fails the test until it is placed in "protected" or "open".
9. Alerts: morning message once, right hour in the business timezone, nothing to say, WhatsApp failure gives exactly one email, late job run.
10. Import: wrong file, huge file, zip bomb, formulas, 2,000 rows, same file twice, dates, phone formats, half-bad file.
11. Old Stage 1 private links, bookings, payments and alerts still work after the migration.
12. Query counts: Today and the class page use the same number of queries with 5 and with 100 bookings.

### F2. Complete journeys in the browser, with the real API and database

At 390 px, and the ones with * also at 1280 px:

1. **Salon day:** morning list, check a payment, walk-in with Now, Done with cash and next visit in 4 weeks, didn't come, Money by person.
2. Returning client by Quick add. Count the taps: at most 5 after opening.
3. **Yoga month*:** import 20 students, class page with students, a one-time booking and a trial, mark all, fee due, pay by plan link, check, paid till moved.
4. Parent books 3 children in a workshop with full payment, pays, owner receives, two come.
5. Sessions plan of 10: join on the store, pay, book with the plan page, done, 9 left, take one back.
6. Clinic: follow-up visit, messages without a service name, no notes anywhere.
7. Repeat visits Tue and Fri for 10 visits with one conflict; later "this and all later visits" cancelled.
8. Close 2 to 4 PM with one existing booking; store shows no time there; booking still exists.
9. One room, two staff members: the second booking at the same time is refused in the store and in Quick add.
10. PIN: staff phone runs a full day but cannot open UPI, Money or export.
11. New business from sign-up to 8 of 8.
12. Offline: list stays, saving is disabled, returns after reconnecting. Double tap on a slow connection creates one booking.
13. Install files: manifest, icons and service worker pass the browser's install check, and no API answer is in any browser storage.
14. **Every Stage 1 journey** still passes.

### F3. Look at every screen

Take 390 px pictures of every new or changed screen in each state, and 360 px and 1280 px pictures of Today, Quick add, class page, booking page and Clients. Save them in `work/stage-2-screens`. **Open and look at each one.** Fix cut text, overlap, sideways scrolling, a main button below the keyboard, and more than two buttons on a card. Check with very long names, ₹1,00,000 amounts and 200% text size.

### F4. Fresh review

When everything passes, review the whole diff from `0bd7767` once more as if someone else wrote it: tenant filters, locks, money, seats, permissions, private data in logs, PIN list, unused code. Fix what you find and run the tests again. Then compare the product with sections D and E line by line and complete the checklist with file and test for each line.

### F5. Final checks

Run the full list from section E of `docs/STAGE_1_FINAL_PROMPT.md` on the final clean commit, plus `node e2e/stage-2-schema-rehearsal.cjs`. No unexpected skip. If a tool is down, restart it and try again. Call the final commit **RC**.

---

## G. Staging

Railway project `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7`, environment `f995342c-d25e-4167-b926-18a59712c17e`, API service `04aa0697-24aa-4a9f-a6f2-16aff7916a42`. Neon project `lingering-pond-95020638`, branch `br-old-recipe-ax2f0gli`.

1. **Before pushing,** confirm that no production service or production Vercel deployment follows `codex/stage-2`. Then push only that branch.
2. Read the current staging deployments, schema `10ac00000007` and counts of merchants, customers and bookings. Take a fresh Neon snapshot of the staging branch.
3. Create the offline SQL for `10ac00000007:10ac00000008` with the existing guarded method. Save its SHA-256. It must contain only additions, the constraint and index replacements from D1 and the D3 updates. Apply it once in one transaction. Check the revision, unchanged counts and the D3 results.
4. Deploy RC to the staging API and both staging jobs, and set them to follow `codex/stage-2`. `/health` shows RC and `/ready` shows `10ac00000008`.
5. Create Preview deployments of dashboard and store from RC with the same Preview settings as `codex/stage-1`, including the approved shared waitlist address. Point the two existing staging addresses to them, so that sign-in, CORS and Turnstile keep working:
   - dashboard `https://take-india-dashboard-git-43e1ca-imvinayachandran-1720s-projects.vercel.app`
   - store `https://take-india-storefron-git-206747-imvinayachandran-1720s-projects.vercel.app`
6. Keep `OWNER_DAY_WHATSAPP_ENABLED=false` and templates on `v1`. Run the alert job's `--check-config` and dry run, then one automatic run.
7. **Test on staging** with the business `stage-one-test` in the browser that is already signed in. If it is signed out, ask the founder once to sign in, and continue with other checks meanwhile. Use made-up names and only phone numbers the founder already used there. Add a class service, a monthly plan and a 10-session plan. Run the journeys 1, 2, 3, 4, 5, 7, 8 and 10 from F2. The free trial of this business ends around 10 January 2027. If it has ended, ask the founder for another staging business and do not change billing data. Do not open WhatsApp and do not send. A payment is simulated with "I've paid" only.
8. Check logs for errors and for names, phone numbers, PINs or private links. Leave the test plan, class and two future bookings for the founder. Cancel the other test bookings.
9. Send the staging report (I1) and **stop**.

If the founder reports a problem: fix it, run the affected tests and F5 again, deploy to staging, and send a short updated report.

---

## H. Production, only after the founder writes GO LIVE

`GO LIVE` approves this section for the exact commit in the last staging report. Without these words, do nothing in production.

Railway environment `a6c41c6a-c254-430f-8a66-e1397afe3c6d`, API service `546c1a05-8d81-41ca-9ae5-c0cdea80f68a`, reminder job `17dead1c-9de3-4a78-a2c1-b5825f1df66d`, job `typein-v1-owner-alerts`. Neon branch `br-noisy-rice-ax5wgylc`. Expected now: commit `0bd7767…`, schema `10ac00000007`.

1. **Check. Stop if one fails.** Staging runs RC without errors. Production matches the values above. Railway has no unrelated waiting changes, and its database settings were not changed since the founder confirmed the database host on 27 December 2026. Write down current deployment ids and the counts of merchants, customers, bookings and message records. Real data may exist now, so the counts need not be zero.
2. **Backup:** a fresh Neon snapshot. Confirm that it exists.
3. **Database:** the same SQL file as staging, with the same SHA-256, once, in one transaction. Check the revision, unchanged counts and D3 results. Continue at once.
4. **API** to `codex/stage-2` at RC, with only `APP_REVISION` and `OWNER_DAY_WHATSAPP_ENABLED=false` changed. Then **dashboard and store** as production deployments of RC, in the same way as Stage 1, without merging to `main`. Then **both jobs** to RC.
5. **Check, read only:** health, readiness, all public pages, sign-in page, manifest and icons, the CORS rules, one existing store, no new errors, no private data in logs. Waitlist, landing, `main`, signup, GoDaddy and Razorpay unchanged.
6. **Templates, read status only.** If `owner_new_booking_v2`, `owner_payment_check_v1`, `owner_payment_reminder_v1` and `owner_booking_changed_v3` are all Approved **and** Utility, set `OWNER_ALERT_TEMPLATE_SET=v2` on the API and the alert job. If `owner_day_summary_v1` is Approved and Utility, set `OWNER_DAY_WHATSAPP_ENABLED=true` on the job. Otherwise change nothing and report the status.
7. **If it fails.** Before the database change: restore the earlier deployments. After it: the old API is not ready on the new schema, so fix forward on `codex/stage-2`. If that is not possible and nothing new was saved, use the rehearsed downgrade. Never change the revision by hand. Tell the founder at once if the live site is down.
8. Send the go-live report (I2).

---

## I. Reports

### I1. Staging report

```
STAGE 2 STAGING REPORT
RC commit:
Checklist: done / total
Checks: each command with result
Fresh review: found and fixed
Screens looked at: number, folder
First-load size of the dashboard:
Quick add: taps and seconds for a returning client
Database: snapshot, SQL SHA-256, before, after, D3 results
Staging: API, dashboard, store, jobs
Staging journeys: PASS or FAIL for each
Meta templates: created or not, status, category
Deviations: what and why
Not tested: what and why
FOUNDER MUST DO: numbered, with links
Waiting for: GO LIVE
```

### I2. Go-live report

```
STAGE 2 GO-LIVE REPORT
RC commit:
Backup: name and time
Database: before, after, SHA-256 matched, counts
API, dashboard, store, jobs: commit and state
Live checks: PASS or FAIL for each
Templates: status, category, set in use
Problems and how they were fixed:
Unchanged: main, waitlist, landing, signup, GoDaddy, Razorpay
FOUNDER MUST DO: numbered
```

Write PASS only for what you saw working. Write "not tested" for the rest.

---

## J. Not part of Stage 2

Do not build these, and do not add buttons for them: quotes, enquiries and event dates; automatic WhatsApp messages from the owner's number; comment-to-DM; automatic answers; automatic payment confirmation; product orders, tables, trips and stays; separate staff logins; phone notifications; merging clients; part payments for a plan; pausing a plan; commission, invoices or GST; storing medical details.
