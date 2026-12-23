# Meta Go-Live Checklist

Local drafts work without Meta credentials. Live account connection and publishing require the external setup below. Never paste app secrets, cloud keys, or Instagram tokens into chat or commit them to source control.

## Meta app and account access

- Create a Meta app and add Instagram API with Instagram Login. Configure Business Login in the Meta App Dashboard.
- Copy the Instagram App ID and App Secret into `META_APP_ID` and `META_APP_SECRET` in the local `.env` file.
- Register the exact `META_REDIRECT_URI` from `.env` in Business Login settings. For production, use a stable public HTTPS hostname.
- The app requests `instagram_business_basic` and `instagram_business_content_publish` by default. Keep the dashboard's granted permissions aligned with `META_SCOPES`.
- While the Meta app is in development, add eligible test accounts and accept any tester invitations. To serve Professional accounts the app owner does not own or manage, request the access level Meta requires; Meta's Business Login guide specifies Advanced Access for that use case.
- Each Instagram account owner must connect their eligible Professional account through the app's OAuth flow. If Meta requires Page Publishing Authorization for an account, complete that authorization before publishing.

References: [Business Login for Instagram](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login), [Content Publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing).

## Public media storage

- Create a private S3-compatible bucket and a restricted service credential that can read/write only the app's media objects.
- Set `S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, and `S3_PUBLIC_ENDPOINT_URL` in `.env`.
- Confirm the generated signed media URLs use HTTPS and can be fetched by Meta while a publish job is running. Keep bucket writes private; the URL is time-limited.
- The local Docker `media_data` volume is for drafts only. It is not reachable by Meta and is never accepted as a live publishing URL.

## Before a campaign

1. Set a unique admin password, `SESSION_SECRET`, and Fernet `TOKEN_ENCRYPTION_KEY`; store all secrets locally or in a deployment secret manager.
2. Run `docker compose up --build -d` and check `/api/health`. `meta_configured`, `storage_configured`, and `publishing_ready` should all be `true`.
3. Connect one authorized test account and verify its status and granted permissions in the app.
4. Publish one approved test Reel. Check the queue, Instagram account, and worker logs before attempting a larger campaign.
5. For production, configure HTTPS, backups, monitoring, and a stable public callback URL. Increase worker capacity gradually while respecting API limits and queue outcomes.

Publishing to each account is a separate API job. Review each account's authorization and the app's access before selecting it; no app can guarantee how Meta will classify or distribute a campaign.
