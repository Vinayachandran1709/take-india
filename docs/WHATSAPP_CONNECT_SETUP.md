# Connect my WhatsApp: what to click once in Meta and Railway

For the founder. Meta's pages were read on 1 January 2027. Button names in Meta can differ a little.
Do this only after Claude asks for it. Claude changes nothing in Meta.

## 1. Before the first click

- The typein app needs **Advanced Access** for `whatsapp_business_messaging` and
  `whatsapp_business_management`, and a verified business.
  Look in App Review > Permissions and features. If one is missing, stop and tell Claude.
- If Meta shows **Tech Provider onboarding** (Use cases > Customize > Customize for WhatsApp), finish it.

## 2. Login settings

Facebook Login for Business > Settings > Client OAuth settings:

1. Switch to **Yes**: Client OAuth login, Web OAuth login, Enforce HTTPS, Embedded Browser OAuth Login,
   Use Strict Mode for redirect URIs, Login with the JavaScript SDK.
2. Add the staging address of the owner app and `https://app.typein.co/` to **Allowed domains** and to
   **Valid OAuth redirect URIs**. Save. Do not remove an address that is already there.

## 3. The login configuration

Facebook Login for Business > Configurations > **Create configuration**:

Always make a **new** configuration. Meta ended versions v2 and v3 on 15 October 2026. A new configuration
in which you choose products uses version 4, which typein uses and Meta supports. Version 5 is newer, but
version 4 has no end date.

1. Name: `typein connect WhatsApp`. Login variation: **WhatsApp Embedded Signup**.
   When Meta asks for products, choose only **WhatsApp Cloud API** and **WhatsApp Business app user
   onboarding**. Do not choose ads, Marketing Messages or Conversions API.
2. If Meta asks when the access ends, choose **never**. Meta's ready template "With 60 Expiration Token"
   ends after 60 days, and then every owner must connect again every 60 days.
   If "never" is not offered, tell Claude before you save.
3. Meta fills in the assets and permissions from the products. Check them before you save.
   Assets: only WhatsApp accounts. Permissions: only `whatsapp_business_management` and
   `whatsapp_business_messaging`.
4. Save and copy the configuration ID.

## 4. Webhook

WhatsApp > Configuration > Webhook fields. Keep everything that is on now. The address stays the same.

- On: `messages`, `account_update`, `message_template_status_update`, `history`, `smb_app_state_sync`.
- `history` and `smb_app_state_sync` are needed. Meta wants the owner's chats and contacts to be synced
  within 24 hours after the login, or the owner must connect again. typein asks for the sync by itself,
  accepts these events and throws them away at once. It never reads, saves or logs a chat or a contact.
- Leave off: `smb_message_echoes`. It carries every new message that the owner writes in the app. Meta's page
  lists it, but the 24-hour rule is only about chats and contacts. If it is on, typein throws it away too.
- Meta has one webhook address for the whole app, and it is the live one. So events of a number that is
  connected on staging also go to the live service, not to staging.

## 5. Railway

You type these yourself in the API service **and** in the owner-alert job. Do not send secrets in chat.

| Name | Value |
|---|---|
| `META_APP_ID` | App settings > Basic > App ID |
| `WHATSAPP_SIGNUP_CONFIG_ID` | The configuration ID from part 3 |
| `CUSTOMER_MESSAGES_TEST_MERCHANTS` | The store address of the test business |
| `CUSTOMER_MESSAGES_ENABLED` | Leave it out or `false`. It becomes `true` only after **CUSTOMER MESSAGES ON** |

The owner-alert job also needs the same `WHATSAPP_APP_SECRET`, `CREDENTIAL_ENCRYPTION_KEY` and
`PUBLIC_STOREFRONT_URL` as the API.

## 6. The test number

Use the WhatsApp Business number of another small business that agreed to help. An account of typein's own
business cannot be connected (Meta error 3441128). The app must be version 2.24.17 or newer.

- The number must already be in normal use in the WhatsApp Business app. Meta refuses a number that is too new
  (errors 3441045 and 3441077) and does not say how many days are needed. typein then tells the owner to use
  the app for some days and try again.
- Keep the WhatsApp Business app open on the phone until the connection is finished.
- Look again after 24 hours: the connection must still work.
