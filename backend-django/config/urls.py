from django.urls import path
from studio import views as v
from studio import owner
from studio import showcase
from studio import owner_credits
from studio import webapp, web_auth
from studio import web_feedback
from studio import search_indexing
from studio import sharing
from studio import daily_inspiration
from studio import video_studio_api

from studio.experience import public_context

urlpatterns = [
    path("api/v1/experience", public_context),
    path("robots.txt", search_indexing.robots),
    path("sitemap.xml", search_indexing.sitemap),
    path("", webapp.index),
    path("app/", webapp.index),
    path("app/pricing/", webapp.pricing, name="web-pricing"),
    path("discover/", webapp.discover, name="web-discover"),
    *[
        path(url.strip("/") + "/", webapp.feature_landing, {"feature": feature}, name=f"web-{feature}")
        for feature, url in search_indexing.FEATURE_PATHS.items()
    ],
    path("app/assets/<str:fingerprint>/<str:name>", webapp.asset),
    path("app/fonts/<str:name>", webapp.font_asset),
    path("app/session/", web_auth.BrowserConfig.as_view()),
    path("app/login/", web_auth.BrowserSignIn.as_view()),
    path("app/logout/", web_auth.BrowserSignOut.as_view()),
    path("app/account/restore/", web_auth.BrowserRestore.as_view()),
    path("app/feedback/", web_feedback.Feedback.as_view()),
    path("app/visitor-interest/", web_feedback.VisitorInterest.as_view()),
    path("app/packs/", webapp.Packs.as_view()),
    path("app/activity/", webapp.ActivityEvent.as_view()),
    path("app/landing-activity/", webapp.LandingActivityEvent.as_view()),
    path("app/payments/", webapp.Orders.as_view()),
    path("app/payments/<uuid:identifier>/verify/", webapp.OrderStatus.as_view()),
    path("app/payments/<uuid:identifier>/confirm/", webapp.CheckoutConfirm.as_view()),
    path("app/payments/razorpay/webhook/", webapp.RazorpayWebhook.as_view()),
    path("app/media/<uuid:identifier>/", webapp.MediaOpen.as_view()),
    path("owner/", owner.dashboard, name="owner-dashboard"),
    path("owner/visitors/", owner.visitors, name="owner-visitors"),
    path("owner/activity/", owner.activity, name="owner-activity"),
    path("owner/feedback/", owner.feedback, name="owner-feedback"),
    path("owner/content-reports/", owner.content_reports, name="owner-content-reports"),
    path("owner/content-reports/<int:identifier>/media/", owner.content_report_media, name="owner-content-report-media"),
    path("owner/content-reports/<int:identifier>/review/", owner.review_content_report, name="owner-review-content-report"),
    path("owner/daily-inspiration/", daily_inspiration.schedule, name="owner-daily-inspiration"),
    path("owner/credits/", owner_credits.grant_credits, name="owner-credit-grant"),
    path("owner/credits/<uuid:identifier>/", owner_credits.receipt, name="owner-credit-receipt"),
    path("owner/showcase/", showcase.owner_templates, name="owner-templates"),
    path("owner/showcase/banners/", showcase.owner_banners, name="owner-banners"),
    path("owner/showcase/banners/<uuid:identifier>/", showcase.owner_banners, name="owner-banner-edit"),
    path("owner/showcase/<uuid:identifier>/", showcase.owner_templates, name="owner-template-edit"),
    path("owner/showcase/<uuid:identifier>/unpublish/", showcase.unpublish_template, name="owner-template-unpublish"),
    path("owner/login/", owner.sign_in, name="owner-login"),
    path("owner/logout/", owner.sign_out, name="owner-logout"),
    path("owner/records/<str:kind>/", owner.records, name="owner-records"),
    path("owner/accounts/<str:identifier>/recovery/", owner.account_recovery, name="owner-account-recovery"),
    path("owner/jobs/<uuid:identifier>/", owner.job_detail, name="owner-job"),
    path("owner/add/<str:kind>/", owner.add_entry, name="owner-add"),
    path("owner/reverse/<uuid:identifier>/", owner.reverse_entry, name="owner-reverse"),
    path("owner/export/<str:kind>/", owner.export, name="owner-export"),
    path("health", v.Health.as_view()), path("ready", v.Ready.as_view()),
    path("auth/motion-ai/config", v.AuthConfig.as_view()),
    path("auth/motion-ai/google/native", v.SignIn.as_view()),
    path("auth/motion-ai/account/restore", v.RestoreAccount.as_view()),
    path("api/v1/account/delete", v.DeleteAccount.as_view()),
    path("auth/motion-ai/refresh", v.Refresh.as_view()),
    path("auth/motion-ai/revoke", v.RevokeRefresh.as_view()),
    path("auth/motion-ai/me", v.Me.as_view()), path("auth/motion-ai/logout", v.Logout.as_view()),
    path("api/v1/capabilities", v.Capabilities.as_view()),
    path("api/v2/video-studio/templates", video_studio_api.Templates.as_view()),
    path("api/v2/video-studio/templates/<slug:slug>/preview", video_studio_api.TemplatePreview.as_view()),
    path("api/v2/video-studio/plans", video_studio_api.Plans.as_view()),
    path("api/v2/video-studio/trial/quotes", video_studio_api.TrialQuote.as_view()),
    path("api/v2/video-studio/trial/jobs", video_studio_api.TrialJobs.as_view()),
    path("api/v1/templates", showcase.ShowcaseFeed.as_view()),
    path("api/v1/templates/<uuid:identifier>", showcase.ShowcaseTemplateDetail.as_view()),
    path("api/v1/templates/artwork/<str:filename>", showcase.bundled_artwork, name="template-artwork"),
    path("api/v1/wallet", v.WalletView.as_view()), path("api/v1/transactions", v.Transactions.as_view()),
    path("api/v1/activity", v.ActivityEvent.as_view()),
    path("api/v1/feedback", v.FeedbackEvent.as_view()),
    path("api/v1/content-reports", v.ContentReports.as_view()),
    path("api/v1/daily-inspiration", v.DailyInspirationOfferConfig.as_view()),
    path("api/v1/daily-inspiration/artwork/<uuid:identifier>", daily_inspiration.artwork, name="daily-inspiration-artwork"),
    path("api/v1/daily-inspiration/registration", v.DailyInspirationRegistration.as_view()),
    path("api/v1/shares", sharing.Shares.as_view()),
    path("api/v1/shares/accept", sharing.AcceptShare.as_view()),
    path("api/v1/shares/<uuid:identifier>", sharing.RemoveShare.as_view()),
    path("api/v1/quotes", v.Quotes.as_view()), path("api/v1/jobs", v.Jobs.as_view()), path("api/v1/jobs/<uuid:identifier>", v.JobDetail.as_view()),
    path("api/v1/assets", v.Assets.as_view()), path("api/v1/assets/<uuid:identifier>", v.AssetDetail.as_view()),
    path("api/v1/assets/<uuid:identifier>/thumbnail", v.AssetThumbnail.as_view()),
    path("api/v1/billing/products", v.Products.as_view()), path("api/v1/billing/verify", v.VerifyPurchase.as_view()), path("api/v1/billing/purchases", v.Purchases.as_view()),
    path("api/v1/billing/entitlement", v.Entitlement.as_view()), path("api/v1/billing/subscriptions/verify", v.VerifySubscription.as_view()),
    path("api/v1/billing/play-notifications", v.PlayNotifications.as_view()),
]
