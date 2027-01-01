# Release 4 checklist

Source: `docs/RELEASE_4_PROMPT.md`. Branch `claude/release-4`, from
`39c9185996dde85e3a4898d29516a0812a64bd20`. Meta's pages were read on 31 December 2026.

## Where Meta differs from the file

| Subject | What Meta says | What typein does |
|---|---|---|
| Order of `{{1}}`, `{{2}}` … | They must follow the order of the text. | "Received" and "not confirmed" use the business as `{{2}}` and the service as `{{3}}`. The sentences stay the same. |
| Link button | One fixed address with one changing end, for each template. | One short address on the store, `/m/<code>`. It opens the private booking page, the private plan page or the store. |
| Old chats and contacts | Meta writes that they must be synced within 24 hours, "otherwise they must be offboarded". In another place it writes that the sync is optional. | Changed by the founder on 1 January 2027: typein asks for the sync, accepts the events and throws the content away unread. The owner sees one line about it, and the privacy page says it. The real test must show that the connection still works after 24 hours. |
| Version of the login window | v2 and v3 ended on 15 October 2026. Without a version Meta uses v4, which has no end date. v5 is the newest. | typein uses v4. The reader of Meta's answer also understands the v5 names. |
| A number that is too new | Errors 3441045 and 3441077, with no number of days. Meta shows them in its own window and does not promise to tell the website. | A clear message when Meta tells us. When the owner closes the window at the number step, the message says that the number may be too new. |
| Payment problem | Often comes later, as a failed delivery (131042), not at the moment of sending. | The message is marked failed, its draft opens again and drafts are used until Meta reports that the account can send. |
| Webhook signature for Instagram | The App secret under App settings > Basic. | `INSTAGRAM_APP_SECRET` holds it. The secret of the WhatsApp app is refused. |
| Login for a new Instagram app (1 January 2027) | Meta: "Newly created apps can't set up the Instagram API with Instagram Login." New apps use Unified login: www.facebook.com, a configuration ID, graph.facebook.com and an access of typein's own. | typein uses only Unified login. No database change. The access is checked once a week instead of renewed. |
| Not documented by Meta, to be seen in the staging test | If removing typein sends the deauthorize call for this login, and if the public reply and the list of posts need one more permission. | A removed access is also noticed by the 10-minute and weekly checks. A refused public reply never stops the DM. |
| Private replies | A person who does not follow the business gets the DM in "Requests". | Nothing can change this. The test line on the page says so. |
| Adding Instagram to the existing app | The pages do not say that the approved WhatsApp permissions change, and do not promise that they stay. A use case cannot be removed later. | The founder chose a separate Instagram app on 31 December 2026. The WhatsApp app stays as it is. See `docs/INSTAGRAM_APP_REVIEW.md`. |
| Own business portfolio | An account that belongs to the app's own business portfolio cannot be connected (error 3441128). | The real test needs a number of another small business. |

The file says that a customer's own store booking creates no customer message today. It does create the
draft (`confirmed_bookings.py`). What was missing: a move, a cancellation or "I've paid" by the customer,
and plan requests. These now create the automatic message.

## Decisions

- Both features are hidden when their switch is off, the business is not in the test list, a setting is
  missing, or the business is a demo store. The test lists take store addresses (slugs) or business ids.
- A locked business sends no automatic customer message. Its drafts stay.
- A message is queued only when the connection is **Ready**. Nothing old is sent later.
- An owner who declines a plan request sends "cancelled", because the "not confirmed" text speaks about a payment.
- The Instagram backup check reads posts of the last month and comments of the last 2 days.
- `scripts/verify_release_gates.py` looks for an old trial length. It now skips lines about comments,
  because Release 4 deletes the comment log after a month.
- `e2e/standing-local.cjs` now takes its approval for disposable databases from the Release 4 file.
- A plan request and a later "I've paid" are two events, so each sends "received".
- A message that Meta may have taken (lost answer) is never sent again. Its draft stays open until Meta reports.
- After Quick add and after Received on a plan, no draft is offered when the message goes automatically.
  If that plan message fails, the draft is under **Send plan details** on the plan page.
- A refused sync request is logged with Meta's error number only and tried again until 24 hours after the login. The
  owner sees no problem, because Meta's answer for a sync that was already done is not documented.
- typein starts to send only when all five texts are approved as Utility. A text that Meta makes a marketing message is not used.

## Work

- [x] Migration `10ac00000010`, SQL files, rehearsal
- [x] Switches and settings
- [x] Instagram: connect, reconnect, disconnect, callbacks
- [x] Instagram: auto DM form, list, matching, sending, public reply
- [x] Instagram: webhook, backup check, weekly access check, deletion of the log
- [x] `docs/INSTAGRAM_APP_REVIEW.md`
- [x] Privacy page
- [x] WhatsApp: connect, templates, test message, status, disconnect
- [x] WhatsApp: queue and sending for every event, retry, delivery status, STOP
- [x] WhatsApp: Settings, Today card, booking line, consent text
- [x] `CLAUDE.md` rule, data deletion
- [x] Tests from section 5
- [x] All checks on one clean commit, second reading of the diff
- [ ] Ask to push, ask for staging (only after Release 3 is live)
