# Google Play monthly internal test

Only allowlisted Video Studio accounts can start new monthly checkouts. Keep the old subscription flag and live credit settings unchanged. The new switch defaults to off. Migration 0040 tags existing subscriptions as legacy. Previously verified Creator tokens retain their wallet behavior. A new monthly Essential subscription uses the same product ID with feature limits and grants no wallet credits.

| Name | Product ID | Base plan |
| --- | --- | --- |
| Lite | motion_starter_monthly | monthly |
| Essential | motion_creator_monthly | monthly |
| Plus | motion_pro_monthly | monthly |
| Premium | motion_studio_monthly | monthly |
| Ultimate | motion_max_monthly | monthly |

## Backend

Deploy the API and worker with migration 0041 before installing the updated Android build. The app checks for deferred_changes on the server before allowing a downgrade. Older internal builds can still request an immediate switch, so update testers before testing changes.

Back up the database and deploy the new code and migration before uploading the Android build. Keep the existing Play package, service account, encryption key and provider costs. Set a positive MOTION_AI_USD_INR_RATE and confirm all model costs. Use only dedicated tester addresses in MOTION_AI_VIDEO_STUDIO_TESTER_EMAILS. Leaving the simulated plan set disables new Play checkout.

```dotenv
MOTION_AI_VIDEO_STUDIO_ENABLED=true
MOTION_AI_VIDEO_STUDIO_PLAY_MONTHLY=true
MOTION_AI_VIDEO_STUDIO_TEST_PLAN=
MOTION_AI_VIDEO_STUDIO_TESTER_EMAILS=tester@example.com
```

Only the internal Android variant sends the Studio flow header. Existing APKs and release builds keep credit billing on the same account. The header selects compatibility behavior only. The server still requires the allowlist and verified purchases for paid plans. Clear the simulated plan setting before testing billing. Set MOTION_AI_VIDEO_STUDIO_WEB_PREVIEW_ENABLED=true only for web plan previews. Subscription checkout is Android only.

Verify authenticated Google Pub/Sub push to https://api.motionmagicai.in/api/v1/billing/play-notifications using the existing MOTION_AI_PLAY_PUBSUB_SERVICE_ACCOUNT and audience. Confirm the Play Console test notification reaches the server. A successful test notification checks transport only. Test an actual subscription lifecycle with license testers. No new scheduled job is required.

## Android

Generate a signed Android App Bundle in Android Studio using the internal variant. Add the purchasing account to Play license testing and the internal track. Install through the internal link. Verify the Play payment sheet shows a test instrument before continuing.

1. Confirm monthly localized prices for all five products. Verify no yearly option appears.
2. Cancel checkout, decline and try a pending payment. Confirm no entitlement until successful verification.
3. Buy Lite. Restore twice and reinstall. Confirm unchanged usage, no wallet credit grants and acknowledgement.
4. Upgrade to Plus. Check that Play charges the full price immediately and the server applies Plus after verification. Use one feature and record usage. Select Essential. Check that Play schedules the downgrade at renewal with no charge today. Restore twice and check that Plus usage and the period remain unchanged. My Plan should show the pending tier and date. At the first successful renewal, check that Essential starts with a fresh allowance and the old token cannot restore Plus.
5. Check renewal with the app closed. A new successful order resets usage. Grace keeps access and cancellation keeps access until expiry. Hold, pause, expiry and revocation remove paid access.
6. Confirm an account outside the allowlist can still use the existing credit packs. Check the production credit balance before and after testing.

To stop new checkouts set MOTION_AI_VIDEO_STUDIO_PLAY_MONTHLY=false. Keep Play credentials, notifications and Studio access for existing subscribers. Never delete subscription rows or rotate the encryption key as a rollback.
