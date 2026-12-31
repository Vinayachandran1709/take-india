# Instagram App Review: what to click, write and record

For the founder. Meta must approve three Instagram permissions before typein can serve other
businesses. Meta's pages were read on 31 December 2026. Button names in Meta can differ a little.

## 0. Decide first: the same app or a second app

Meta's pages do not say that adding Instagram changes the approved WhatsApp permissions. They also do
not promise that nothing changes, and **a use case cannot be removed after it was added**.

- **Same app** (your plan): one app to look after. Small, unknown risk for the WhatsApp owner alerts.
- **Second app only for Instagram:** no risk for WhatsApp. It needs its own icon, privacy address and
  business link. typein already has separate settings for Instagram, so no code changes.

Tell Claude which one you choose **before you click anything in part 1**. If you use the same app, first
open App Review > Permissions and features and take a screenshot of the approved WhatsApp permissions.
After part 1 compare it. If anything changed, stop and send both screenshots.

## 1. Add Instagram

1. Open developers.facebook.com > My Apps > typein.
2. Use cases > Add use case > the Instagram one ("Manage messaging & content on Instagram").
3. Open it and choose **API setup with Instagram login**. Do not choose Facebook login.
4. Under Permissions add only these three:
   `instagram_business_basic`, `instagram_business_manage_comments`,
   `instagram_business_manage_messages`.
5. Under **Business login settings** enter the addresses below and save.
6. Under **Webhooks** enter the callback address and your verify word, press Verify and save. Then
   subscribe only to **comments**. Do not subscribe to live_comments or messages.
   The verify word must be in Railway first (part 2).

| Field in Meta | Staging | Production |
|---|---|---|
| OAuth redirect | the dashboard address of staging + `/dashboard/instagram` | `https://app.typein.co/dashboard/instagram` |
| Webhook callback | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram` | `https://api.typein.co/api/v1/webhooks/instagram` |
| Deauthorize callback | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram/deauthorize` | `https://api.typein.co/api/v1/webhooks/instagram/deauthorize` |
| Data deletion request | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram/data-deletion` | `https://api.typein.co/api/v1/webhooks/instagram/data-deletion` |

Both redirect addresses can be saved at the same time. The other three hold one address. Use staging for
the video and change them to production when typein goes live with Instagram.

## 2. Settings in Railway

You type these yourself in the API service **and** in the owner-alert job. Do not send them in chat.

| Name | Where you find it |
|---|---|
| `INSTAGRAM_APP_ID` | API setup with Instagram login > Instagram app ID (not the Meta app ID) |
| `INSTAGRAM_APP_SECRET` | The same page > Instagram app secret |
| `INSTAGRAM_WEBHOOK_VERIFY_TOKEN` | You invent it: a long random word. Only the API needs it |
| `INSTAGRAM_DM_TEST_MERCHANTS` | The store address of the test business, for example `my-test-salon` |
| `INSTAGRAM_DM_ENABLED` | Leave it out or `false` until Meta approved |

The API and the job must have the same `CREDENTIAL_ENCRYPTION_KEY`, `JWT_SECRET_KEY`,
`PUBLIC_STOREFRONT_URL` and `PUBLIC_DASHBOARD_URL`.

## 3. Test account

Before approval only accounts with a role in the app work.

1. Take an Instagram account that is **professional** and **public**. Best is a small business that
   agreed to help.
2. In Meta: App roles > Roles > Add people > **Instagram Tester**, and enter its username.
3. On that Instagram account: Settings > Website permissions > Apps and websites > Tester invites >
   Accept.
4. Add the account that will write the comment as a tester too.

Until Meta gives Advanced Access it sends no comment webhooks. typein then reads new comments with its
job, so the DM can take up to 10 minutes.

## 4. Before you press Submit

- App icon 1024 x 1024, category "Business and pages", privacy address `https://typein.co/privacy`.
- The business is verified (Settings > Basic > Verification).
- Each permission was used once in the last weeks. The recording in part 6 does this.
- App Review > Permissions and features > ask for **Advanced Access** for the three permissions.

## 5. Texts to paste

**instagram_business_basic**

> typein is a booking page for small businesses such as salons and yoga studios. The owner connects their
> own professional Instagram account. We read the account id and username to show the owner which account
> is connected, and the list of the owner's own recent posts so that the owner can choose for which post an
> automatic answer is sent. We do not read other accounts.

**instagram_business_manage_comments**

> The owner chooses a word, for example "BOOK". When somebody comments this word on the owner's own post,
> typein reads the comment to check the word. After the private reply was sent, typein writes one short
> public reply under the comment, for example "Sent you a DM". The owner writes this text and can switch it
> off. We never store the text of a comment or the username. We store the comment id, a one-way code for
> the person and the status, and delete these comment records after 30 days.

**instagram_business_manage_messages**

> When a person comments the owner's word, typein sends one private reply to this comment with the link to
> the owner's booking page. It is one message for one comment and only after the person's own comment. We do
> not read the inbox, do not send marketing messages and do not continue the conversation.

**Instructions for the reviewer**

> 1. Open https://app.typein.co and sign in with the test login in the box below.
> 2. Open More > Instagram auto DM.
> 3. Press "Connect Instagram" and log in with a professional Instagram test account.
> 4. Press "New auto DM". The form is already filled in. Press "Save".
> 5. From another Instagram account comment "BOOK" on a post of the connected account.
> 6. Within 10 minutes the second account receives one DM with the booking link, and "Sent you a DM"
>    appears under the comment. The page shows "DMs sent: 1".
> 7. Press "Disconnect" to remove the access.

You type the test login into Meta's form yourself. Make a separate typein test business for it, add its
store address to `INSTAGRAM_DM_TEST_MERCHANTS`, and leave the owner PIN off. Use the addresses of the
place where the feature is switched on for this business.

## 6. The video, less than 3 minutes

Record the computer screen and one phone. English app language. No music. Show the full login.

| Time | Show | Say or write on the screen |
|---|---|---|
| 0:00 | typein, signed in, More > Instagram auto DM | "The owner of a small business opens typein." |
| 0:10 | Press Connect Instagram. The whole Instagram login with the three permissions, press Allow | "The owner connects their own professional account and sees the permissions." |
| 0:40 | "Connected as @…" | "basic: we show which account is connected." |
| 0:50 | New auto DM > One post > the pictures of the posts, choose one | "basic: the owner chooses one of their own posts." |
| 1:05 | Word BOOK, the DM text, the reply text, Save | "The owner writes the word and both texts." |
| 1:20 | Phone, second account: comment "BOOK" on this post | "A customer comments the word." |
| 1:35 | Cut to the arrived DM on the phone. Open the link: the booking page | "manage messages: one private reply with the booking link." |
| 2:00 | The post on the phone: "Sent you a DM 😊" under the comment | "manage comments: one public reply, only after the DM." |
| 2:15 | typein: "DMs sent: 1", then Off, then Disconnect | "The owner can stop it at any time." |

If the DM takes some minutes, cut the waiting time out and write "a few minutes later".

## 7. After approval

1. Meta: change the three single addresses from part 1 to production.
2. Railway production: the settings from part 2.
3. Write **INSTAGRAM DM ON** in chat. Only then `INSTAGRAM_DM_ENABLED` becomes `true`.
