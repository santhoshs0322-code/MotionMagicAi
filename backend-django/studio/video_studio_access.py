from django.conf import settings


def preview_allowed(account, *, browser=False):
    return bool(
        settings.VIDEO_STUDIO_ENABLED
        and (not browser or settings.VIDEO_STUDIO_WEB_PREVIEW_ENABLED)
        and account is not None
        and not getattr(account, "legacy_flow", False)
        and account.email.casefold() in settings.VIDEO_STUDIO_TESTER_EMAILS
    )
