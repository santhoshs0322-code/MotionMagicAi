# MotionMagic Django API

This is the dedicated MotionMagic backend. It replaces the shared CandyCraze/Node authentication module and owns MotionMagic accounts, wallet transactions, quotes, generation jobs, media metadata and verified one-time Google Play credit packs.

Google sign-in now issues a one-day access JWT plus an opaque, hashed-at-rest refresh session valid for at most 90 days. Android renews the access JWT silently and stores both tokens encrypted with Android Keystore. Refresh tokens rotate on use, preserve the original expiry date, and are revoked on sign-out. Previously issued app sessions without a refresh token require one fresh Google sign-in after updating.

Cloud services require the appropriate fal.ai key, private S3 storage, positive configured costs and a positive provider budget. Missing configuration keeps the affected services out of `/api/v1/capabilities`. Play credit products additionally require billing configuration. Android uploads references, obtains a quote, confirms a credit hold, polls jobs and downloads image/video results; Device Voice runs locally. See [PROVIDERS.md](PROVIDERS.md) for the complete model and environment mapping.

## Deploy on Render first

Use the root [`render.yaml`](../render.yaml) from branch `dev` to create the API using external PostgreSQL and Valkey services (such as Aiven). Supply `MOTION_AI_DATABASE_URL` and `MOTION_AI_REDIS_URL` privately in Render. It runs migrations before deploy, reads Render's HTTPS hostname and port, and generates separate secrets. The Blueprint includes a paid web service; apply it from your Render dashboard after reviewing the displayed cost. Follow [RENDER_SETUP.md](RENDER_SETUP.md) for exact setup, OAuth, Android connection and the later AWS cutover.

## Local verification

```powershell
$env:MOTION_AI_TESTING='true'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test
```

For a container-based development environment, copy `.env.example` to `.env`, replace local secrets and database/Redis hosts, then run `docker compose up --build`. Do not use those example credentials in AWS.

Build Android with the new HTTPS API address:

```powershell
powershell -ExecutionPolicy Bypass -File ..\scripts\build-android.ps1 -PmotionAiApiBaseUrl=https://api.example.com assembleRelease
```

The API preserves the existing Android login paths, so the app only needs a new base URL. Old Node JWTs intentionally do not carry over. Import MotionMagic accounts with `import_motion_accounts.py`, deploy, switch the API URL, and require users to sign in again.

## Financial rule

`MOTION_AI_MARKUP_BPS=15000` means a 150% markup: before store fees, customer charge = complete variable cost × 2.5. That produces a 60% gross margin at a zero store fee. With a configured store fee, the formula grosses up the price so net receipts still contain the 150% markup:

`charge = ceil(cost × (1 + markup) / (1 - store fee))`

Rates use integer paise. Quotes freeze model settings, cost, markup and fee assumptions for five minutes. Submission locks the wallet, holds the maximum charge, and uses an account-scoped idempotency key. Google/fal responses do not supply an authoritative INR invoice cost: successful jobs settle at the configured conservative cost allowance; the `actual_cost_paise` field records that allowance for these adapters. Gateway adapters may report actual costs. Failed jobs release the customer's entire hold. Ambiguous submissions are never repeated automatically. fal polling failures preserve the request ID and retry for up to 24 hours before refunding; ambiguous failed submissions still consume the daily budget allowance.

Google Play has two recurring plans and one consumable, permanent top-up: `motion_creator_monthly` grants 1,200 credits per verified billing period, `motion_legend_monthly` grants 2,400, and `motion_topup_500` grants 500 credits that never expire. A verified new Google account receives 300 welcome credits once across Android and web. Existing earlier welcome grants are preserved. Monthly credits are spent first and unused monthly credits expire at the paid period's end; each renewal starts with a fresh grant. Welcome credits are spent next, then permanent top-ups. Cancelling renewal leaves the current period active until its Play expiry, after which only welcome/top-up credits remain. The wallet API and Android account page show monthly and top-up balances separately. One customer credit has a US$0.005 face value (200 credits = US$1); provider allowances remain raw USD-cent values. Set `MOTION_AI_PLAY_ENABLED=true`, `MOTION_AI_SUBSCRIPTIONS_ENABLED=true` and `MOTION_AI_ENABLE_TOPUPS=true` only after the matching Play products and service-account verification are ready. The backend verifies the token and obfuscated account binding, encrypts tokens at rest, and uses immutable Play order IDs so retries cannot double grant. Configure the authenticated Google Pub/Sub RTDN callback to refresh renewals, cancellations and payment failures; a cancelled or expired membership returns model access to Free while permanent top-up credits remain in the wallet.

With the default credit-only mode, any account can use every enabled model if it has enough credits. The following restrictions apply only to the retained legacy subscription mode: free accounts can spend credits on Qwen Image 720p and PixVerse V6 720p silent only. Creator and Legend can spend credits on every enabled model, resolution and audio variant. The app shows upgrade options for restricted selections, and the API enforces the same rule at quote and job submission. A top-up does not unlock the paid catalog. At the example fal allowances and 90,000-basis-point markup, the minimum PixVerse silent video costs 250 credits for five seconds, so the 200-credit welcome grant alone is insufficient for that generation.

The server allows three active generation jobs per account by default (`MOTION_AI_MAX_ACTIVE_JOBS=3`). Set that value explicitly on the API and generation worker if an older deployment still has `2`. Android shows each creation in My Projects with a stage estimate. The provider does not expose a reliable completion percentage; download progress is measured from transferred bytes.

`GET /api/v1/jobs?scope=recent` reads only the signed-in account's saved database records, 30 per page. Pass the returned opaque `next_cursor` as `cursor` for older pages. The signed cursor binds the account, scope, creation timestamp and UUID; it does not use an offset or count the history. Optional tracked recovery IDs are account-filtered and do not change the page boundary. `scope=active` remains a bounded database lookup for monitoring active creations. Listing projects never calls fal. The existing account/history indexes support pagination.

Completed creations include private 480-pixel JPEG result previews. The worker reads the saved original from S3, creates the preview with FFmpeg, then settles the generation; thumbnail failure never restarts a paid provider request or prevents the original result from completing. Transient preview failures retry up to three times. The migration queues older completed results for background processing when the worker is idle. Project lists sign preview URLs locally in one batch and perform no media downloads or provider polls. `GET /api/v1/assets/{id}/thumbnail` refreshes an expired preview URL after checking account ownership.

For this preview update, rebuild and redeploy **both API and worker** with `docker compose -f compose.aws.yaml up -d --build`; the setup service applies migration `0017_asset_thumbnails`, and the image includes FFmpeg. Rebuild Android too. No new environment variables are required. Failed previews can be requeued without AI charges using `python manage.py retry_project_thumbnails --limit 100`.

## Commands

- `python manage.py sync_provider_rates`: synchronize all Google and fal model/resolution/audio rates from integer-paise environment costs. Zero disables a rate. The older `sync_gemini_rates` remains Google-only.
- `python manage.py run_generation_worker`: claim jobs from the PostgreSQL outbox with `SKIP LOCKED`, submit/reconcile Google, fal or private-gateway jobs, stream outputs to S3 and settle them.
- `python manage.py reconcile_purchases`: scheduled Play status/consumption/refund reconciliation.
- `python manage.py cleanup_expired`: bounded cleanup for expired sessions and unused quotes.
- `python manage.py import_motion_accounts export.jsonl --apply`: import only the old MotionMagic users. Run without `--apply` first.

See [API.md](API.md) for endpoints and [AWS_ARCHITECTURE.md](AWS_ARCHITECTURE.md) for deployment and scaling boundaries.

## Companion browser studio

See [WEB_SETUP.md](WEB_SETUP.md) for Google web sign-in, shared Android/web accounts, separate Razorpay prices, S3 browser uploads and deployment. Native Google Play Billing and its callback remain unchanged.
