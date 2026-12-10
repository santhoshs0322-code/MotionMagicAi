from io import StringIO
import json
from unittest.mock import patch, MagicMock
from django.test import TestCase, override_settings
from django.core.management import call_command
from google.auth.exceptions import RefreshError
from requests.exceptions import Timeout
from . import billing
from .errors import Problem

@override_settings(PLAY_ENABLED=True, PLAY_CREDENTIALS_FILE="/missing/private.json", BILLING_ENCRYPTION_KEY="invalid", PLAY_PACKAGE="com.example.test")
class PlayDiagnosticsTests(TestCase):
    def test_missing_credentials_are_actionable_and_private(self):
        with self.assertRaises(Problem) as caught:
            billing.play_request("pack", "secret-token")
        self.assertNotIn("private.json", str(caught.exception))
        self.assertIn("do not pay again", str(caught.exception))

    def test_invalid_encryption_key_is_actionable(self):
        with self.assertRaises(Problem):
            billing.cipher()

    @patch("studio.billing.service_account.Credentials.from_service_account_file")
    @patch("studio.billing.AuthorizedSession")
    def test_auth_network_and_invalid_receipts_are_retryable(self, session, credentials):
        client = session.return_value.__enter__.return_value
        for error in (RefreshError("private auth details"), Timeout("secret-token")):
            client.get.side_effect = error
            with self.assertRaises(Problem) as caught:
                billing.play_request("pack", "secret-token")
            self.assertNotIn("secret-token", str(caught.exception))
        client.get.side_effect = None
        client.get.return_value.status_code = 200
        client.get.return_value.json.return_value = []
        with self.assertRaises(Problem):
            billing.play_request("pack", "secret-token")

    @override_settings(BILLING_ENCRYPTION_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
    @patch("studio.billing.play_request")
    def test_unreadable_saved_receipt_never_calls_google_or_changes_balance(self, request):
        from types import SimpleNamespace
        with self.assertRaises(Problem) as caught:
            billing.reconcile_purchase(SimpleNamespace(token_encrypted="old-encryption-key", pk="test-purchase"))
        self.assertIn("contact support", str(caught.exception))
        request.assert_not_called()

    def test_diagnostic_never_prints_paths_or_keys(self):
        output = StringIO()
        call_command("check_play_billing", stdout=output)
        report = json.loads(output.getvalue())
        self.assertFalse(report["credentials_readable_and_valid"])
        self.assertFalse(report["encryption_key_valid"])
        self.assertNotIn("private.json", output.getvalue())

    @patch("studio.management.commands.check_play_billing.service_account.Credentials.from_service_account_file")
    @patch("studio.management.commands.check_play_billing.AuthorizedSession")
    def test_google_check_is_read_only(self, session, credentials):
        client = session.return_value.__enter__.return_value
        client.get.return_value.status_code = 403
        output = StringIO()
        call_command("check_play_billing", check_google=True, stdout=output)
        self.assertEqual(json.loads(output.getvalue())["google_product_list_status"], 403)
        client.post.assert_not_called()
        self.assertIn("/oneTimeProducts?pageSize=1", client.get.call_args.args[0])
