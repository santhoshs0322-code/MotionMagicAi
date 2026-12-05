# Mini packs, languages and international checkout

The four main packs stay visible. **Explore Mini Packs** opens the two smaller packs. All purchased credits use the same account wallet, never expire, and can fund images or videos when the balance covers the quoted cost.

## Google Play setup

Create two **one-time products**, with a **Buy** purchase option:

| Product ID (exact) | Name | Credits | India price |
| --- | --- | ---: | ---: |
| `motion_mini_80` | Image Mini — 80 AI credits | 80 | ₹49 |
| `motion_mini_200` | Image Plus — 200 AI credits | 200 | ₹99 |

Description: “One-time AI credits for image and video creation in MotionMagic AI. Credits never expire. Creation costs vary by model and settings.”

If asked for purchase-option IDs, use `mini-80-buy` and `mini-200-buy`. Enable the desired countries, review Google's converted regional prices, activate the purchase options/products, and release the updated signed Android bundle to a test track. Install from the Play testing link with a license tester. Check that each verified purchase grants credits once and that another purchase is possible after consumption.

Android displays the actual Google Play formatted price and currency. Country detection on the website does not override Play prices. An unavailable product has no enabled purchase button.

## Web prices and switches

New defaults (optional overrides):

```dotenv
MOTION_AI_ENABLE_MINI_PACKS=true
MOTION_AI_WEB_PACK_80_PRICE_PAISE=4900
MOTION_AI_WEB_PACK_200_PRICE_PAISE=9900
```

Existing PayU enable/test switches still control checkout. To update a VPS with customized website files, fetch the focused installer through Git. It backs up changed files and preserves the existing page layout, artwork and account flow:

```bash
cd /root/MotionMagicAi
git fetch origin dev
git show origin/dev:scripts/apply-mini-packs-locales.py > /root/apply-mini-packs-locales.py
python3 /root/apply-mini-packs-locales.py
cd /root/MotionMagicAi/backend-django
docker compose -f compose.aws.yaml up -d --no-deps --build api worker
docker compose -f compose.aws.yaml exec -T api python manage.py sync_provider_rates
docker compose -f compose.aws.yaml exec -T api python manage.py sync_web_packs
```

For a clean Git checkout, `git pull --ff-only origin dev` can replace the installer step. The installer stops before writing if an expected source anchor is missing. No new database migration is required for mini packs or localization. Existing migrations required by other changes still apply. Rebuild your payments service too if it is running under the `web-payments` Compose profile.

Rebuild Android from the updated project, then generate the signed Android App Bundle with your existing release key in Android Studio. Upload it to the Play test track after activating the two products. Debug APKs cannot replace the Play release signing configuration.

## PayU request is pending

International checkout remains blocked in this version. INR checkout and Play billing retain their existing verification flows. No USD price has been approved by the owner, and setting a USD display price does not enable USD charging.

Ask PayU to confirm:

1. International cards enabled on the **live** merchant account.
2. Whether they enabled INR checkout with dynamic currency conversion, or fixed-price **USD hosted checkout**. These are different capabilities.
3. Supported currencies, required request fields, verification API and callback currency fields, settlement currency, fees and taxes.

After approval, define a USD price for each of the six packs. Fixed USD checkout still needs currency-aware order snapshots, signed checkout requests, callback/API verification, reporting and sandbox validation before activation. Never convert a USD amount into an INR order merely by relabeling it.

Optional display-only variables are `MOTION_AI_WEB_PACK_<credits>_PRICE_USD_CENTS` for 80, 200, 2500, 5000, 10000 and 20000. They default to zero/Coming soon.

## Trusted country detection

Cloudflare IP Geolocation is available on its Free plan. Use proxied DNS and enable IP Geolocation. The supplied Caddy snippet strips an incoming `X-Motion-Country` header and recreates it from `CF-IPCountry` only when the network peer is in the listed Cloudflare ranges. Keep these ranges current with Cloudflare's official list.

The default installer leaves your Caddy configuration alone. To add country detection later, run it with `--with-country-proxy`. Keep port 8000 private. Validate and reload Caddy before enabling:

```dotenv
MOTION_AI_TRUST_EDGE_COUNTRY=true
```

```bash
docker compose -f compose.aws.yaml exec -T web caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker compose -f compose.aws.yaml exec -T web caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
```

Leave this false when using DNS-only records or a proxy without header sanitization. The backend ignores arbitrary raw `CF-IPCountry` headers. Country is a presentation hint, not payment eligibility or proof of identity. Confirmed non-Indian web visitors see USD placeholders with checkout blocked pending approval; unknown country falls back to INR. No visitor is charged automatically.

## Languages

English, Hindi, Tamil and Telugu are available from login and Settings. Manual choice is device-wide and survives sign-out. Automatic selection prefers a supported device/browser language, then the trusted country hint (India → Hindi), then English. Country cannot identify a user's regional language reliably; switching remains available.

Primary interface copy is translated. User prompts, project titles, account names, model names and provider error text are preserved. Technical text without a translation falls back to English. Source translations live in `localization/catalog.json`; regenerate resources with `python scripts/build-locales.py` after editing them.

## Verification

The focused release source passes 251 backend tests. Android compilation/unit tests and the mini-pack/language emulator checks pass. Offline browser checks cover 390px and 1440px widths, Tamil persistence, preserving account names/prompts, the four-card default layout, and submitting only the selected pack/phone/request ID to server-priced checkout. No live purchase or generation API was called. The deployment installer was checked against both a clean source tree and the customized local website, including repeated application.

## References

- [Play one-time products](https://support.google.com/googleplay/android-developer/answer/16430488?hl=en)
- [Cloudflare IP Geolocation](https://developers.cloudflare.com/network/ip-geolocation/)
- [PayU international payment activation](https://docs.payu.in/docs/payu-payment-page-customization)
- [PayU hosted checkout and dynamic currency conversion](https://docs.payu.in/docs/payu-hosted-checkout-integration-dynamic-currency-conversion)
