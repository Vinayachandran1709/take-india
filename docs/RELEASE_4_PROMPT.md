# Release 4: customer WhatsApp messages and Instagram comment to DM

Read `CLAUDE.md` first. Write to the founder in simple English. Save this file as `docs/RELEASE_4_PROMPT.md`.

## 0. Goal and limits

Build two things. Keep them simple. Do not add anything that is not in this file.

1. **Customer WhatsApp messages:** after a booking, the customer gets a WhatsApp message automatically from the **owner's own number**.
2. **Instagram comment to DM:** somebody comments a word such as "BOOK" on the owner's post or Reel. The person gets a DM automatically with the booking link.

**Limits**

- Release 3 is finished at `39c9185996dde85e3a4898d29516a0812a64bd20` and goes live separately. Do not change it. Do not commit to or push `claude/release-3`, `codex/stage-2`, `codex/stage-1` or `main`.
- Create branch `claude/release-4` from exactly that commit, in a new worktree `typein-release-4`.
- Local work, commits on this branch and tests need no more questions. Ask once before you push the branch, and once before you change staging. **Do not touch staging until the founder says that Release 3 is live.**
- Production only after **GO LIVE** with the exact commit. The two features have their own switches (section 4).
- You change nothing in Meta. You give the founder exact clicks. Never ask for, read or print a secret. The founder types secrets into Railway himself.
- typein's own number still only alerts owners. It never messages customers.
- Not in this release: Razorpay, partner tracking, chatbot, AI replies, story replies, marketing messages, inbox, follow checks.
- Read the present Meta pages before coding: Embedded Signup, "Onboard WhatsApp Business app users", Instagram API with Instagram Login (business login, private replies, comment moderation, webhooks), App Review. If Meta differs from this file, follow Meta and say so.

Update the rule in `CLAUDE.md`: customer messages are sent automatically only from the owner's own connected number. Otherwise they stay drafts.

---

## 1. Customer WhatsApp messages

### 1.1 What is sent

Five templates. Category Utility, language English, one button with the private link. They are general, so the same five serve all 11 business types, free trials, classes, plans and memberships.

| Template | When | Text |
|---|---|---|
| `customer_confirmed_v1` | Booking confirmed, or the owner taps Received, or a plan becomes active | Hi {{1}}, your {{2}} at {{3}} is confirmed. {{4}} Tap the button below to view or change it. |
| `customer_received_v1` | Customer taps "I've paid", or sends a plan request | Hi {{1}}, {{3}} has received your request for {{2}}. {{4}} You will get a message when it is confirmed. |
| `customer_not_confirmed_v1` | Owner taps Not received | Hi {{1}}, {{3}} could not find your payment for {{2}}, so it is not confirmed. {{4}} If you paid, please send them a screenshot. |
| `customer_moved_v1` | Moved by the customer or the owner | Hi {{1}}, your {{2}} at {{3}} has moved. {{4}} Tap the button below to view or change it. |
| `customer_cancelled_v1` | Cancelled by the customer or the owner | Hi {{1}}, your {{2}} at {{3}} is cancelled. {{4}} You can book again with the button below. |

- {{4}} holds the details: date and time, money paid or left, refund text, paid-till date or sessions left. Reuse the present texts in `customer_messages.py`. One line, never empty.
- Number the variables in the order Meta needs.
- Button: confirmed, received and moved open the private booking or plan page. Not confirmed and cancelled open the store. Create the private link only when sending. Save only its hash.
- Clinics: only "visit" or "plan", never a service name.
- An unpaid held booking sends nothing. A series sends one message.
- This must work for every way a booking or plan is made or changed: store, private page, owner app, quick add, class cancelled, plan pages. Today, a customer's own store booking creates no customer message. Add it.

### 1.2 Rules

- Only with the customer's WhatsApp permission. Change the consent text to: "By confirming, you agree that {business} can message you on WhatsApp about this booking." Raise the text version.
- Save the message in the same transaction as the event, with a unique key. A double tap or retry never sends twice. Send right after the commit. The present alert job retries.
- Check again just before sending: permission, booking status, start time, connection. Never send an old status after a newer one.
- "STOP" from the customer stops automatic messages from that business.
- Save sent, delivered, read or failed. Show one small line on the booking page.
- **If the owner is not connected, or sending fails, the present one-tap draft stays exactly as it is today.** When a message was accepted by Meta, its draft closes. No duplicate.
- A failed customer message never causes an owner alert email and never fails the alert job.
- Demo stores never send anything.

### 1.3 Connecting the owner's number

- **Settings → Connect your WhatsApp**, and one card on Today until connected or dismissed. Before the button, three lines: "Use WhatsApp Business app on your phone", "Log in with Facebook", "Scan the code". Then one button: **Connect my WhatsApp**.
- Use Embedded Signup for people who already use the WhatsApp Business app (coexistence). The owner keeps the app, number and chats. Do not call the register endpoint. Do not ask for old chats or contacts, and never store them. Do not use Meta's beta login without Facebook.
- Exchange the code on the server. Save account id, phone number id, status and the token encrypted with the existing `CREDENTIAL_ENCRYPTION_KEY` method. Never log or return the token.
- After connecting, typein does the rest: subscribe the webhook, create the five templates in the owner's account, follow their approval, send one test message to the owner's alert phone. Show only **Connecting → Almost ready → Ready**.
- The owner pays Meta directly. If a payment method is missing, show one simple line and a button to the right Meta page. Until it is ready, use drafts.
- Handle disconnect in typein and disconnect from the WhatsApp Business app: go back to drafts and tell the owner once.
- Route webhooks by phone number id. The owner's normal chats are ignored and never stored. typein never auto-replies to them, except once to confirm STOP.
- Every error has one simple sentence and the Help button.

---

## 2. Instagram comment to DM

### 2.1 What the owner sees

**More → Instagram auto DM.** One page.

1. **Connect Instagram** (official Instagram login, professional account needed). If the account is personal, show in two lines how to change it to a professional account for free.
2. **New auto DM.** One short form, already filled in so the owner can save it in under a minute:
   - **Where:** "All posts and Reels" (default), or choose one from the last 24 with its picture.
   - **Word:** "BOOK" (default). Up to 5 words, or "Any comment".
   - **Link:** the store (default) or one service.
   - **DM text:** "Hi! Thanks for your comment. You can see our times and book here: {link}". Editable, link always included.
   - **Also reply under the comment:** on by default, "Sent you a DM 😊". Editable.
   - **On / Off.**
3. A list of the owner's auto DMs with On/Off, edit, delete, and "DMs sent: 12". A choice for one post wins over "All posts". Not more than 20.

Page states: not connected, connected, needs reconnecting. One test line: "Comment BOOK on your post from another account to test".

### 2.2 How it works

- Instagram API with **Instagram Login**. Only these permissions: `instagram_business_basic`, `instagram_business_manage_comments`, `instagram_business_manage_messages`. No Facebook Page.
- Login with a signed, single-use state. Exchange the code on the server, take the 60-day token, encrypt it, refresh it by job before it ends. If it stops working, turn sending off and tell the owner once.
- New webhook endpoint for Instagram: signature check, duplicate check, quick answer, then work.
- **Backup check:** the present 10-minute job also reads new comments on connected accounts, only for posts with an active auto DM and only recent posts. Reason: Meta sends comment webhooks only after Advanced Access. Before that, this check makes testing and the App Review video possible. After that, it catches missed webhooks. Webhook and backup check use the same function and the same unique key.
- Matching: whole word, ignore capitals, spaces, punctuation and emoji. "book pls" matches BOOK. "facebook" does not. It must also work with Malayalam, Tamil, Kannada, Telugu and Hindi words.
- Send **one** private reply per comment, as text with the link. Meta allows only one, and only within 7 days.
- Do not answer: the owner's own comments, replies under comments, comments older than the auto DM, the same person for the same auto DM within 24 hours, live videos.
- The DM goes first. The public reply only after the DM was accepted. If the DM fails, no public reply.
- Respect Meta's limits (now 750 private replies per hour for one account). Wait and retry temporary errors. Never send twice, also when the answer from Meta is lost.
- Never store comment text or the username. Store the comment id, a hash of the person id, the status and the time. Delete them after 30 days.
- Disconnect removes the token. Support Meta's deauthorize and data deletion callbacks.
- Locked businesses and demo stores send nothing.

### 2.3 App Review package

Meta must approve the three Instagram permissions before typein can serve other businesses. Prepare everything so that the founder only records and clicks:

- `docs/INSTAGRAM_APP_REVIEW.md`: exact clicks for adding Instagram to the **existing** typein app, redirect and webhook addresses, setting names for Railway, the test account role, one text for each permission, reviewer instructions, and a shot list for one video of less than 3 minutes.
- If adding Instagram to the existing app could change or remove the approved WhatsApp permissions, stop and tell the founder first.
- Update the privacy page in short, clear words: what typein reads from Instagram and WhatsApp, why, how long, how to delete.

---

## 3. Database

One new migration `10ac00000010` after `10ac00000009`. Only new tables, new columns that may be empty, and changed checks. Prepare production, staging and rollback SQL in the same style and with the same guards as Release 3. Test them on disposable PostgreSQL. The founder runs SQL in Neon.

## 4. Switches

All off by default. Production is safe with all of them off.

| Setting | Meaning |
|---|---|
| `CUSTOMER_MESSAGES_ENABLED` | On in production only after the founder writes **CUSTOMER MESSAGES ON** |
| `CUSTOMER_MESSAGES_TEST_MERCHANTS` | Only these businesses can use it while it is off |
| `INSTAGRAM_DM_ENABLED` | On in production only after Meta approved and the founder writes **INSTAGRAM DM ON** |
| `INSTAGRAM_DM_TEST_MERCHANTS` | Only these businesses can use it while it is off |

If a business may not use a feature, its page and cards are hidden.

---

## 5. Tests: you do all of them

Do every test yourself. Do not give the founder a list of manual tests.

1. **Fake Meta server** for WhatsApp and Instagram. No test may call the real Meta.
2. **WhatsApp:** every row in 1.1 for a salon, a class business, a clinic, a trial and a plan; not connected; double tap; lost answer; retry; STOP; template rejected; no payment method; disconnect from both sides; delivery status; business A can never send as or read business B.
3. **Instagram:** connect, cancel, personal account, expired token, refresh, disconnect; word match in all languages above; all "do not answer" cases; webhook and backup check together send once; DM refused so no public reply; limit reached; one post wins over all posts; clinic; locked business; demo store; two businesses kept apart.
4. **Browser tests** at 360, 390 and 1280 px for both pages, the Today card and the booking line.
5. **All existing checks** from `CLAUDE.md` on one clean commit, then a second careful reading of the whole diff. Fix what you find.
6. **Staging,** after Release 3 is live and the founder said yes: release, then run the full journey in the founder's signed-in browser, only in staging tabs. Clean up your own test data.
7. **Real test.** Only these steps need the founder: scan the WhatsApp code, log in to the Instagram test account, write one comment from another account, look at his phone. Prepare everything first, ask for all of them at one time, and check the result yourself in the database and the logs.

Meta may not let typein's own business connect its own number. So prefer a WhatsApp Business number and an Instagram professional account that belong to another small business that agreed to help.

## 6. Order and report

1. Read the code and Meta's pages. Write the checklist `docs/RELEASE_4_CHECKLIST.md`.
2. Build Instagram comment to DM and its review package **first**, because Meta's approval takes time.
3. Build the customer WhatsApp messages.
4. Tests, then ask to push and to use staging.
5. Report in one short table: done, passed, failed, not checked, and what the founder must do next with exact clicks.

Do not stop between these steps, unless a rule above says that you must ask.
