# typein Stage 2: finish everything that is open

The release candidate `e2ed6a1f54a5d7d6e164d5d81222c4dd72d94327` was reviewed against `docs/STAGE_2_PROMPT.md`. Most of it is right. This document lists what must change or be proven before production.

**The founder approves by sending this:** all local work, pushing `codex/stage-2`, a new staging deployment, and test data in the staging business `Stage One Test Studio`. **Production is not approved.** It still needs the message **GO LIVE** after the new staging report.

---

## 1. How to run this

1. Same worktree, same branch `codex/stage-2`, same chat. Save this file as `docs/STAGE_2_CLOSEOUT_PROMPT.md` and commit it.
2. Work in one run: section 2, 3, 4, 5, 6. Commit after each numbered item, tick `docs/STAGE_2_CHECKLIST.md`, continue. No partial reports. After an interruption, continue from the first unticked item.
3. All rules from sections A4, C and F of `docs/STAGE_2_PROMPT.md` still apply. Where this file differs, this file wins.
4. **No database migration.** Everything here fits schema `10ac00000008`. The SQL file with SHA-256 `157c68654e0892227ee6f5ebdadd82fe5d8e224721eb2d74f10c5a82445e4bec` must stay unchanged, because production will use it.
5. Every fix in section 2 needs a test that fails before the fix and passes after it. Use real PostgreSQL where money, seats or locks are involved.
6. Do not reset, prune or move Docker, and do not delete `D:\typein-backup`.

---

## 2. Bugs to fix

### 2.1 A monthly payment can cover almost two months

`month_end` always uses the day number of `starts_on`. An imported student gets `starts_on = today`, which has nothing to do with the paid-till date. Example: imported on 28 December, paid till 31 December, pays one month. Today's result is paid till **27 February**. It must be **31 January**.

New rule: let `first` be the first unpaid day. If `first.day` equals `min(starts_on.day, last day of that month)`, keep the day number of `starts_on`. Otherwise use `first.day`. Then calculate as today.

Tests, always one month unless said otherwise:

| Starts on | Paid till | New paid till |
|---|---|---|
| 28 Dec 2026 | 31 Dec 2026 | 31 Jan 2027 |
| 28 Dec 2026 | 5 Jan 2027 | 5 Feb 2027 |
| 5 Dec 2026 | 5 Dec 2026 | 5 Jan 2027 |
| 31 Jan 2027 | none | 27 Feb 2027, then 30 Mar 2027, then 29 Apr 2027 |

Also test 3, 6 and 12 months, a leap year, the year end, a "Covers till" date changed by the owner followed by another payment, and a voided payment.

### 2.2 A customer who did not pay in time is blocked

After the 15-minute hold ends, the plan stays `REQUESTED`, so joining again gives "This person already has an open request".

- A request made with a UPI payment is **open** only while its payment is waiting inside the 15 minutes or is claimed.
- When the same person joins the same offer again and the old request is not open, set the old one to `DECLINED` and its due to `EXPIRED`, and create the new one, in one transaction.
- Such a dead request does not appear in "Needs you" and is not counted.
- A request without a UPI payment stays open until the owner decides.

### 2.3 Seats can be oversold through a plan request

- `/plans/{token}/renew` for a `REQUESTED` plan holds the seats again without checking them. Check every chosen batch first. If one is full: "This class is full now. Please choose another class." No payment is opened.
- When the owner accepts or records a payment for a request whose hold has ended, check the seats. If full, return `BATCH_FULL` with the numbers. The dashboard asks "This class is full (12 of 12). Add anyway?" and sends `over_capacity: true`. A payment that was already claimed keeps its seat, so it is never blocked.

### 2.4 Marking attendance frees seats

Present or absent can be marked from 30 minutes before the start, but finished bookings are not counted as used seats. Until the class starts, the store can sell those seats again. After the start, a walk-in does not get the "class is full" question.

`class_seat_counts` must count `COMPLETED` and `NO_SHOW` bookings of that class and date in every use. Appointments keep today's rule, because a finished visit frees the time.

### 2.5 Adding a monthly student checks only the first class

`add_batches` looks at one date.

- If that first date is closed or cancelled, it says "no seat available". It must use the next date on which the class takes place.
- Check every date with at least one booking, from the start date to the end of the booking window. If any is full, the store refuses. The owner sees the first full date, "Mon, 11 Jan is full (12 of 12). Add anyway?", and can continue.
- Read these dates in a fixed number of queries.

### 2.6 A booking made with a plan is silent

`book_with_plan` sends no owner alert and prepares no confirmation. Queue the normal new-booking alert with the payment text "Uses plan: {plan name}", and prepare the `CONFIRMED` message when the client allows booking messages. Quick add with a plan prepares the message too.

### 2.7 Monthly students see an empty history

The plan page lists only bookings. Add the student's own class marks, "Came" or "Didn't come", newest first, 10 in total together with bookings. Show the same on the client page under past visits.

### 2.8 A sessions plan can go below zero

`plan_capacity` ignores a confirmed visit in the past that nobody marked. Count **every** confirmed booking of the plan without a use as reserved, whatever its date. Voiding a renewal whose sessions are already used is refused: "Some of these sessions are already used." `POST /plans/{id}/sessions` takes a `request_id`, and a double tap changes the balance once. Store the request in a way that needs no new column, for example as the row id with `uuid5`.

### 2.9 Import

1. **Limit of people.** At most 10 active people per phone number, everywhere: store, plans, Quick add, client page and import. Use one shared function. In the import preview, extra rows are shown as a problem: "Row 14: this phone number already has 10 people."
2. **Client name.** Siblings often share a parent's phone. Importing must not rename an existing client. For a new phone number, the first row gives the client's name.
3. **Batch.** Today only one weekday can be matched. Accept the group label shown in the app, "Beginner yoga · Mon, Wed, Fri · 6:00 PM", and also simple forms such as "Beginner yoga 6 PM" when only one batch fits. It enrols the student in all days of that batch. If more than one fits: "Row 14: more than one batch matches. Use the full batch name."
4. A full class names the row instead of stopping with a general error.
5. No technical text in problems, for example for "abc" in Sessions left: "Row 9: sessions left must be a number."
6. The example file contains two example rows with made-up names and the phone numbers `9000000001` and `9000000002`.

### 2.10 PIN

Creating a one-day class sets a service and a price, so `POST /merchants/me/classes/workshops` belongs to the protected routes.

### 2.11 Dates and words on screen

- Never show `2027-01-27`. Use "27 Jan", and add the year when it is not this year. This applies to plan pages, plan history, the class page, follow up, clients, payments, share texts, the group update and the customer's plan page. Input fields and CSV files keep their format.
- Show "Active", "Waiting", "Ended" and "Declined", not lower-case code words. Show "Cash", "UPI", "Card", "Other".
- Amounts always use the shared rupee format, also on the class page.
- Replace the remaining technical texts on the timetable page:
  - "Define recurring weekly sessions. Times are merchant-local." → "Your weekly classes."
  - "Historical bookings are retained…" → "Past bookings stay as they are. If people have already booked, use Change or Cancel for one date below."
  - "One-off schedule exceptions" and the texts under it → "Change one date", "Existing bookings are shown before you save."
- Search dashboard and store for other such words and fix them in the same way.

---

## 3. Unfinished parts to complete

1. **After "Received" for a plan,** open the prepared `PLAN_READY` message at once when the client allows booking messages. If not: "Plan is active. No permission for WhatsApp messages yet."
2. **Batches on the store.** The join form shows a group as one choice, "Mon, Wed, Fri · 6:00 PM · 4 seats left" (the lowest number of its days), with days that can be unticked, and at least one must stay. When an offer covers classes and one is available, choosing a batch is required, except for `GYM_FITNESS`.
3. **Timetable** shows one row for each batch group with days, time, teacher, seats and students. Editing a group changes all its days. One day can still be edited alone.
4. **Move a student** shows groups as well, and says when the new batch is full.
5. **Group update.** Ready texts with real data:
   - Changed: "Beginner yoga on Sat, 9 Jan moves from 6:00 PM to 7:00 PM."
   - Cancelled: "Beginner yoga on Sat, 9 Jan, 6:00 PM is cancelled."
   - Closed: "{business} is closed on Sat, 9 Jan." or "… from 2:00 PM to 4:00 PM."
   After saving a change or cancellation, show **Copy update for your group**.
6. **Not seen** also covers people with a Sessions plan who came to classes before: no visit marked Present for more than 7 days, and at least one class of a covered service took place in that time.
7. **Plan offers:** a hidden or switched-off offer opened by an old link says "This plan is not available now." with a link to the store.

---

## 4. Prove what is built but not tested

The review found the code for these. Add the missing tests and tick the lines:

- E4 rule 4: full class question, and refusal of `any_time` and `over_capacity` from public routes.
- E7 table 3 to 8: exact text of every message, for a client alone, for another person, for one session, late fees, and clinics.
- E8 rule 3, points 3 and 8, store 4.2, 5.2 and 6.2, plan link after 60 days.
- E9 rules 4 and 5, points 6 and 9. A cancelled class uses no session and cannot be marked.
- E10 rows 3 to 6, including "one person once" and "Opened on".
- E11 point 6, E12 points 2 and 4, E13 point 1 for all 11 types, E17 points 3 and 6.
- **F1.2 seats:** one class with 1 seat, 3 seats, monthly students, a trial, a held payment, a plan request, a move in, a move out and a changed capacity.
- **F1.3 rooms:** bookings one after another, gap time, no staff, staff plus limit, series, moving a booking to a time that overlaps itself.
- **F1.4 dates:** see 2.1.
- **F1.5 money:** run at least 200 random orders of receive, balance, change amount, finish, undo, void and refund. After every step, `amount_paid` equals the sum of valid entries and is never below zero or above the total.

---

## 5. Final review

1. **Screens (F3).** Look at every new or changed screen in each state at 390 px, and at Today, Quick add, class page, booking page and Clients also at 360 px and 1280 px. Include long names, ₹1,00,000, an open keyboard and 200% text. Fix what you find.
2. **Fresh review (F4).** Read the whole diff from `0bd7767` again, then compare every line of sections D and E of the Stage 2 prompt with the product. For every checklist line, write the file and the test. **Only the eight production lines may stay open.**
3. Run all checks of F5 on the final clean commit, plus the Stage 1 and Stage 2 journeys and both schema rehearsals. Call the commit **RC2**.

---

## 6. Staging

1. Confirm again that no production service follows `codex/stage-2`. Push only that branch.
2. The staging schema is already `10ac00000008`. **No SQL.** Deploy RC2 to the API, both jobs, the dashboard and the store, and point the two existing staging addresses to it. Keep `v1` templates and `OWNER_DAY_WHATSAPP_ENABLED=false`.
3. **Finish the salon advance test.** Both approved test numbers reached the limit of 5 bookings in 24 hours. Use Settings, Booking rules, "Online bookings per phone in 24 hours", choose 10, and run the test. Afterwards set it back to 5. Settings are behind the PIN: ask the founder once to unlock Settings in the browser, and continue with other checks meanwhile. Never ask for the PIN itself.
4. Then check on staging: a monthly renewal for an imported student with a paid-till date, joining a plan again after an expired hold, a plan booking with its owner alert in the log, an import with 11 people on one number, and one batch with three weekdays.
5. The import test left more than 10 people on one test number. Switch off the extra test people.
6. Check the logs. Read the status of the Meta templates without changing them.
7. Leave the test class, both offers and two future bookings for the founder. Send the report and **stop**.

---

## 7. Report

```
STAGE 2 CLOSEOUT REPORT
RC2 commit:
Checklist: done / total. Open lines must be only the eight production lines
Section 2, bugs 2.1 to 2.11: fixed, test name
Section 3, parts 1 to 7: done, test name
Section 4: tests added
Checks: each command with result
Fresh review: found and fixed
Screens looked at: number
Staging: commit on API, jobs, dashboard, store; schema
Staging journeys: salon advance and the five checks in 6.4, PASS or FAIL
Meta templates: status and category
SQL file for production: SHA-256 unchanged yes/no
Deviations:
Not tested: what and why
FOUNDER MUST DO: numbered
Waiting for: GO LIVE
```

When the founder writes **GO LIVE**, follow section H of `docs/STAGE_2_PROMPT.md` with RC2 as the release commit.
