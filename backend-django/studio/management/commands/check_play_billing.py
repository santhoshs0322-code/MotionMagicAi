"""One-time, read-only Play configuration diagnostic. Never prints secrets."""
import json
from urllib.parse import quote
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.management.base import BaseCommand
from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession
from google.auth.exceptions import GoogleAuthError
from requests.exceptions import RequestException
from studio.models import Purchase


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--check-google", action="store_true", help="Make one read-only Google product-list request.")

    def handle(self, *args, **options):
        report = {"play_enabled": settings.PLAY_ENABLED, "package": settings.PLAY_PACKAGE}
        credentials = None
        try:
            credentials = service_account.Credentials.from_service_account_file(settings.PLAY_CREDENTIALS_FILE,
                scopes=["https://www.googleapis.com/auth/androidpublisher"])
            report["credentials_readable_and_valid"] = True
        except (OSError, ValueError, GoogleAuthError):
            report["credentials_readable_and_valid"] = False
        try:
            key = Fernet(settings.BILLING_ENCRYPTION_KEY.encode())
            report["encryption_key_valid"] = True
        except (ValueError, TypeError, AttributeError):
            key = None
            report["encryption_key_valid"] = False
        if key is not None:
            saved = Purchase.objects.order_by("-created_at").values_list("token_encrypted", flat=True).first()
            report["latest_saved_purchase_decrypts"] = None
            if saved:
                try:
                    key.decrypt(saved.encode())
                    report["latest_saved_purchase_decrypts"] = True
                except (InvalidToken, ValueError):
                    report["latest_saved_purchase_decrypts"] = False
        if options["check_google"] and credentials is not None:
            url = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/" + quote(settings.PLAY_PACKAGE, safe="") + "/oneTimeProducts?pageSize=1"
            try:
                with AuthorizedSession(credentials) as session:
                    response = session.get(url, timeout=15, allow_redirects=False)
                    report["google_product_list_status"] = response.status_code
            except (GoogleAuthError, RequestException) as exc:
                report["google_request_error_type"] = type(exc).__name__
        self.stdout.write(json.dumps(report, indent=2))
