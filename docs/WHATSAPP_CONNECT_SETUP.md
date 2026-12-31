# Connect my WhatsApp: what to click once in Meta and Railway

For the founder. Meta's pages were read on 31 December 2026. Button names in Meta can differ a little.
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

1. Name: `typein connect WhatsApp`. Login variation: **WhatsApp Embedded Signup**.
2. If Meta asks when the access ends, choose **never**. Meta's ready template "With 60 Expiration Token"
   ends after 60 days, and then every owner must connect again every 60 days.
   If "never" is not offered, tell Claude before you save.
3. Assets: only WhatsApp accounts. Permissions: only `whatsapp_business_management` and
   `whatsapp_business_messaging`.
4. Save and copy the configuration ID.

## 4. Webhook

WhatsApp > Configuration > Webhook fields. Keep everything that is on now. The address stays the same.

- On: `messages`, `account_update`, `message_template_status_update`.
- Leave off: `history`, `smb_app_state_sync`, `smb_message_echoes`. They carry the owners' old chats and
  contacts, which typein does not want. Meta's page lists them for this login. If the real test shows that
  a connection ends after 24 hours without them, Claude tells you before anything changes.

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
