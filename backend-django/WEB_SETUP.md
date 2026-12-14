# MotionMagic AI web studio

The web uses Google sign-in and the same Account, Wallet, Ledger, cloud Jobs and private S3 media as Android. There is no web testing ceiling, arrival questionnaire, generation survey or automatic testing-to-pricing redirect. The browser has its own HttpOnly session; logout does not revoke Android. Account changes clear private drafts and files.

## Shared welcome credits

```ini
MOTION_AI_WELCOME_CREDITS=300
MOTION_AI_WEB_TEST_GATE_ENABLED=false
MOTION_AI_WEB_ENABLED=true
MOTION_AI_WEB_PUBLIC_URL=https://motionmagicai.in
```

A new Google account receives 300 one-time welcome credits. Both Android and web use this same setting and immutable welcome ledger. Existing balances, purchased credits and earlier 100/200-credit welcome grants are preserved; logging in again never grants a replacement or refills the wallet. Changing the default is not a migration of existing balances.

The retired `MOTION_AI_WEB_TRIAL_MODE` and `MOTION_AI_WEB_WELCOME_CREDITS` environment variables are ignored and can be removed. Historical survey answers and web-generation records remain in the owner report, but the retired survey endpoints no longer accept submissions. Traffic and web-account activity reporting continue.

## Google login

Use the existing Web application OAuth client matching `/auth/motion-ai/config`'s `googleWebClientId`. Add `https://motionmagicai.in` under Authorized JavaScript origins in Google Cloud Console. Use only the origin: no path or trailing slash. Keep existing origins and Android clients. GIS uses a popup ID-token callback, nonce and CSRF; no new redirect URI or browser client secret is needed. If Google shows `invalid_client / no registered origin`, check this exact Web client and origin. Add test users under Audience if the Google OAuth app is in Testing.

Keep `MOTION_AI_CURRENT_SITE_URL=https://api.motionmagicai.in` and the existing Play Pub/Sub audience. Caddy serves the studio on the apex and Android on the API hostname. Terms/Privacy redirect to the existing Gamixtv legal pages.

## Razorpay web payments

The browser uses Razorpay Standard Checkout. Android purchases remain exclusively on Google Play Billing; its product IDs, API routes, credentials and Pub/Sub callback are unchanged.

Razorpay must activate the merchant account and issue API credentials before live checkout can be enabled. The current account-activation message says the selected Gaming → Game marketplace category is unsupported. Ask Razorpay support which accurate business category they will accept for an AI image/video generation service; do not enable live checkout until the account is approved and UPI/cards are enabled on the merchant account.

Keep all keys in the backend .env only:

MOTION_AI_RAZORPAY_ENABLED=false
MOTION_AI_RAZORPAY_MODE=test
MOTION_AI_RAZORPAY_ALLOW_LIVE=false
MOTION_AI_RAZORPAY_KEY_ID=rzp_test_...
MOTION_AI_RAZORPAY_KEY_SECRET=...
MOTION_AI_RAZORPAY_WEBHOOK_SECRET=...

In Razorpay Dashboard → Account & Settings → Webhooks, add the HTTPS endpoint https://motionmagicai.in/app/payments/razorpay/webhook/ and subscribe to payment.captured, payment.failed and refund.processed. Copy the webhook secret into the server environment; it is separate from the API key secret. Keep test keys with MODE=test. For live, add live keys, set MODE=live, set ALLOW_LIVE=true, and only then enable purchases with RAZORPAY_ENABLED=true. Do not reuse test credentials in live mode.

Checkout creates a Razorpay order on the server using the synchronized web pack price. The browser only receives the public key, order ID and amount. The server verifies the checkout HMAC and independently fetches the payment from Razorpay, checks its order, amount, INR currency and captured status, then credits the wallet once. The signed webhook provides recovery if the browser closes after paying. Test-mode checkouts never add spendable credits or live cash receipts. International checkout remains unavailable until separately approved and configured.

Zero means unavailable, not free. Use your chosen integer INR paise amounts (INR 1499.00 would be 149900). Do not infer fal cost or profit from the retail price. `/app/pricing/` displays synchronized real prices before Google login. The INR 1 sandbox panel works independently of these four prices, so they may remain zero during payment testing.

MOTION_AI_WEB_PACK_2500_PRICE_PAISE=149900
MOTION_AI_WEB_PACK_5000_PRICE_PAISE=279900
MOTION_AI_WEB_PACK_10000_PRICE_PAISE=549900
MOTION_AI_WEB_PACK_20000_PRICE_PAISE=1099900

Zero means unavailable, not free. Mini pack prices use MOTION_AI_WEB_PACK_80_PRICE_PAISE and MOTION_AI_WEB_PACK_200_PRICE_PAISE.

## Deploy on AWS

```bash
cd ~/MotionMagicAi
git pull origin dev
cd backend-django
nano .env
docker compose -f compose.aws.yaml --profile web-payments up -d --build
docker compose -f compose.aws.yaml exec -T api python manage.py sync_web_packs
```

Compose setup applies existing migrations and synchronizes rates/packs. This change needs no new schema migration. The separate payments worker reconciles web orders without holding up the AI worker. Do not change Android Play products, package ID or subscription callback settings. The optional Android UI text correction to 300 welcome credits appears in the next Android build; web changes do not require rebuilding Android.

Compose setup applies migration 0030_razorpay_web_checkout. The old gateway reconciliation worker is removed; Razorpay signed webhooks and the authenticated status-check endpoint reconcile purchases. Do not change Android Play products, package ID or subscription callback settings. No Android rebuild is needed for this web checkout change.

Existing legacy payment rows are retained as historical records in the owner report. Resolve any pending legacy payment with its original provider before removing those old credentials. Never add Razorpay credentials to the Android app.
## Owner reports and verification

This merges an exact-origin S3 CORS rule without making the bucket public. The server identity needs GetBucketCors/PutBucketCors permission. Files upload directly to S3 and downloads stream from owned signed URLs. Public static assets have fingerprinted URLs; private API/session responses are not cached.

Run Django tests with `MOTION_AI_TESTING=true`. `scripts/test-web-ui.py` uses mocked Google, quotes, jobs, S3 and payment endpoints against a local TESTING server at port 8877; it does not perform purchases or AI generations. It checks normal login, account isolation, creation/recovery/cancellation, mobile/desktop themes, pricing and Razorpay checkout visibility.

Official references:
- https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid
- https://developers.google.com/identity/gsi/web/guides/verify-google-id-token

## Account deletion and recovery

Android and web share one soft-deletion lifecycle. Account → Delete account requires typing `DELETE`. The server sets `deleted_at`, blocks access, advances the token version, revokes Android refresh sessions and removes browser sessions. Queued generations are cancelled with their holds released; work already sent to a provider is reconciled normally. Purchased credits and saved projects stay attached to the same account.

## Owner reports and verification

`/owner/visitors/` is owner-only and includes anonymous daily browser/page-view estimates, source/device/landing categories, active web accounts, new accounts, sign-ins, restored-session visits, web job outcomes and historical feedback. Signed cookies deduplicate browser/day counts, not people across devices. No raw IP, full referrer URL or raw user agent is stored. Set `MOTION_AI_WEB_VISITOR_TRACKING_ENABLED=false` to stop anonymous page counters. Keep the privacy notice consistent with analytics and account activity records.

This is an access-blocking soft deletion, not physical erasure after 30 days: the records are retained to support the requested owner-approved late recovery and financial reconciliation. Downloaded device files remain on their devices. Support links use the existing GamixTV contact page.

Deploy migration `0029_account_lifecycle` before starting the updated API and workers (`python manage.py migrate --noinput`). Rebuild Android for the deletion and restore dialogs; deploy the web assets for the browser controls. No new environment variables are required. Older sessions stay revoked after restoration; new sessions are issued only on explicit confirmation.
