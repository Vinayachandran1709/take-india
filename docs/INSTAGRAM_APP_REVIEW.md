# Instagram App Review: a separate app, from creating it to submitting it

For the founder. You chose a **second app only for Instagram** on 31 December 2026. It belongs to the same
verified business. **Never open or change the WhatsApp app for this.** Check the app name at the top of the
page before every click.

Meta's pages were read on 1 January 2027. A new app has only **API setup with Unified login**. The older
"Instagram login" is not offered to new apps. A button can have a slightly different name. If a screen looks different, stop and send Claude a screenshot without secrets.

**Order:** part 1 can be done now. Parts 2 to 6 need typein Release 4 on staging, because Meta checks the
addresses. Claude tells you when it is there.

## 1. Create the app (can be done now)

1. Open https://developers.facebook.com/apps/creation/ with the Facebook account that manages your business.
2. **App details:** name `typein bookings`, your business email. Press Next.
   Do not put "Instagram", "Insta", "IG" or "Meta" in the name.
3. **Use cases:** choose the one for Instagram messaging and content ("Manage messaging & content on
   Instagram"). If it is not in the list, choose **Other**, Next, then **Business**, Next.
   Choose nothing for WhatsApp, Facebook Login or ads. A use case cannot be removed later.
4. **Business:** choose your **verified business portfolio**, the same one as the WhatsApp app. Press Next.
5. **Requirements:** Next. **Overview:** check the name and the business, then **Go to dashboard**.
6. App settings > Basic > Verification: it must show the business as verified. A new verification is not
   needed when the app is connected to the verified business.

## 2. Basic settings

App settings > Basic of **typein bookings**:

| Field | Value |
|---|---|
| App icon | The typein logo, 1024 x 1024 |
| Privacy policy URL | `https://typein.co/privacy` |
| Category | Business and pages |
| Contact email | A business email that you read. Meta sends the decision there |
| App purpose, if Meta asks | **Clients**, because other businesses use typein |

Save. On this page you also find the **App ID** and the **App secret** for part 4.

## 3. Instagram settings

Use cases > **Customise** > **API setup with Unified login**. Do not choose Facebook login.

**First the configuration.** Press **Create new configuration**, then **Edit permissions**. Keep only these
three and remove everything else, also content publishing and both ads permissions:

- `instagram_basic`
- `instagram_manage_comments`
- `instagram_manage_messages`

The preview must say that the access **never expires**. With an end date every owner must connect again on
that day. Then press **Use this configuration** and note its number (the configuration ID). It is not secret.

**Redirect URL:** enter the staging address and press Save.

**Then part 4 (Railway).** Meta can check the webhook only after the verify word is there.

**Webhooks:** press Configure. Enter the callback address and your verify word, press Save. Switch on only
**comments**. Leave live_comments, mentions and everything about messages off. Meta's own pages name two
places for this: here, or Webhooks > Instagram in the left menu.

| Field in Meta | Staging, for the test and the review | Production, only after approval |
|---|---|---|
| Redirect URL | Claude gives you the exact staging address, ending in `/dashboard/instagram` | `https://app.typein.co/dashboard/instagram` |
| Webhook callback | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram` | `https://api.typein.co/api/v1/webhooks/instagram` |
| Deauthorize callback | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram/deauthorize` | `https://api.typein.co/api/v1/webhooks/instagram/deauthorize` |
| Data deletion callback | `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/instagram/data-deletion` | `https://api.typein.co/api/v1/webhooks/instagram/data-deletion` |

The data deletion address is in App settings > Basic > User data deletion (choose **callback URL**). The
deauthorize address is in Facebook Login for Business > Settings.

## 4. Settings in Railway staging

You type these yourself in the API service **and** in the owner-alert job. Never send the secret or the
verify word in chat. Do not change `WHATSAPP_APP_SECRET` or `META_APP_ID`. They belong to the WhatsApp app.

| Name | Where you find it in **typein bookings** |
|---|---|
| `INSTAGRAM_APP_ID` | App settings > Basic > App ID |
| `INSTAGRAM_APP_SECRET` | App settings > Basic > App secret |
| `INSTAGRAM_LOGIN_CONFIG_ID` | The number of the configuration from part 3 |
| `INSTAGRAM_WEBHOOK_VERIFY_TOKEN` | You invent it: a long random word. Type the same word in Meta |
| `INSTAGRAM_DM_TEST_MERCHANTS` | The store address of the test business, for example `my-test-salon` |
| `INSTAGRAM_DM_ENABLED` | Leave it out or `false` |

## 5. Test accounts

Until Meta approves, only accounts with a role in this app work.

1. Take an Instagram account that is **professional** and **public**. Best is a small business that agreed
   to help. Take a second account for writing the comment.
2. App Roles > Roles > Add people > **Instagram Tester**. Enter the username. Do this for both accounts.
   If Meta sends you to Business settings for the roles, add them there.
3. On each Instagram account, in a browser: Settings > Website permissions > Apps and websites > Tester
   invites > Accept.
4. The connected account needs a Meta **business portfolio**. Meta writes that every professional account has
   one, and that an owner who logs in with Facebook can make one during the login.
5. On the connected account, in the Instagram app: message settings > switch on **Allow access to messages**.
   Without it Meta refuses the DM.

Meta sends comment webhooks only for a published app with Advanced Access. Before that, typein reads new
comments with its job, so a DM can take up to 10 minutes.

Claude then runs the test with you. It also makes the successful call for each permission that Meta wants to
see. Submit **within 4 weeks** after it. Meta can need 2 days to show the calls.

## 6. Submit

Wait until the test worked and the video is ready.

1. Use cases > Customise > Permissions and features: press **Add to app review** only for the three
   permissions from part 3. Then Review > App Review > Requests > Edit.
2. The list must hold only the three permissions from part 3, each with **Advanced Access**. Remove others.
3. **App settings:** check the values from part 2.
4. **Data handling questions:** answer as below. Read each question. If one is not in the list, ask Claude.
5. **App verification:** paste the reviewer instructions and enter the test login of typein.
6. For **each** permission: paste its text and upload the video.
7. Press **Submit for Review** and accept Meta's terms. Meta writes that a decision usually comes within a
   week.

**Facts for the data handling questions**

| Question about | Answer |
|---|---|
| Who is responsible for the data | Your registered business, with its legal name and country |
| Companies that process the data for typein | Railway (hosting) and Neon (database) handle the Instagram data. Vercel serves the pages |
| What is stored | Account id and username of the connected business, its encrypted access, the auto DM settings, comment ids, a one-way code of the person, status and time |
| What is not stored | Text of comments, usernames of people who comment, messages |
| How long | Comment records 30 days. The access until the business disconnects |
| Selling or using it for ads | No |
| Requests from public authorities | Answer what is true for your company. Claude does not know this |

### Texts for the three permissions

**instagram_basic**

> typein is a booking page for small businesses such as salons and yoga studios. The owner connects their
> own professional Instagram account. We read the account id and username to show the owner which account
> is connected, and the list of the owner's own recent posts so that the owner can choose for which post an
> automatic answer is sent. We do not read other accounts.

**instagram_manage_comments**

> The owner chooses a word, for example "BOOK". When somebody comments this word on the owner's own post,
> typein reads the comment to check the word. After the private reply was sent, typein writes one short
> public reply under the comment, for example "Sent you a DM". The owner writes this text and can switch it
> off. We never store the text of a comment or the username. We store the comment id, a one-way code for
> the person and the status, and delete these comment records after 30 days.

**instagram_manage_messages**

> When a person comments the owner's word, typein sends one private reply to this comment with the link to
> the owner's booking page. It is one message for one comment and only after the person's own comment. We do
> not read the inbox, do not send marketing messages and do not continue the conversation.

### Instructions for the reviewer

Replace OWNER_APP with the staging address that Claude gives you.

> 1. Open OWNER_APP and sign in with the typein test login given here.
> 2. Open More > Instagram auto DM.
> 3. Press "Connect Instagram". Log in with Instagram or Facebook, choose the business and share one
>    professional Instagram test account.
> 4. Press "New auto DM". The form is already filled in. Press "Save".
> 5. From another Instagram account comment "BOOK" on a post of the connected account.
> 6. Within 10 minutes the second account receives one DM with the booking link, and "Sent you a DM"
>    appears under the comment. The page shows "DMs sent: 1".
> 7. Press "Disconnect" to remove the access.

- The founder chose the staging business **Razorpay Test C** and the account `typein_demo_salon` for the
  video and the reviewer. Its password must not be used anywhere else. Leave the owner PIN off.
- This business must stay open until Meta decides. Its trial ends on 8 January 2027. After that auto DMs
  stop, so subscribe it with a Razorpay test payment before.
- Before you submit, open OWNER_APP in a private browser window. You must see typein's sign-in page. If you
  see a Vercel login, stop and tell Claude, because the reviewer cannot get in.
- Staging must stay switched on, with these settings, until Meta decides.

### The video, less than 3 minutes

Record the computer screen and one phone, 1080p or better. English app language, no sound. Write the
sentences on the screen. Show the full login.

| Time | Show | Write on the screen |
|---|---|---|
| 0:00 | typein, signed in, More > Instagram auto DM | "The owner of a small business opens typein." |
| 0:10 | Press Connect Instagram. The whole Meta login: choose the business and the Instagram account, and confirm the three permissions | "The owner connects their own professional account and sees the permissions." |
| 0:40 | "Connected as @…" | "basic: we show which account is connected." |
| 0:50 | New auto DM > One post > the pictures of the posts, choose one | "basic: the owner chooses one of their own posts." |
| 1:05 | Word BOOK, the DM text, the reply text, Save | "The owner writes the word and both texts." |
| 1:20 | Phone, second account: comment "BOOK" on this post | "A customer comments the word." |
| 1:35 | The arrived DM on the phone, in Message requests. Open the link: the booking page | "manage messages: one private reply with the booking link." |
| 2:00 | The post on the phone: "Sent you a DM 😊 Please check Message requests too" under the comment | "manage comments: one public reply, only after the DM." |
| 2:15 | typein: "DMs sent: 1", then Off, then Disconnect | "The owner can stop it at any time." |

If the DM takes some minutes, cut the waiting time out and write "a few minutes later".

## 7. After approval

1. Release 4 must be live in production first, after your GO LIVE.
2. Railway production: the settings from part 4, with the same values from **typein bookings**. Add the
   production redirect address in Meta.
3. Meta, **typein bookings**: change the webhook, deauthorize and data deletion addresses to production.
4. Publish the app: switch the app mode at the top from Development to **Live**. Only the Instagram app.
5. Write **INSTAGRAM DM ON** in chat. Only then `INSTAGRAM_DM_ENABLED` becomes `true`.
