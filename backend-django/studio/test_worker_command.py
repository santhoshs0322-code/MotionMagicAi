import io
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase


class WorkerCommandDiagnosticsTests(SimpleTestCase):
    def test_iteration_failure_reports_location_without_exception_secrets(self):
        def fail():
            raise ValueError("secret-key private-prompt signed-url")

        output = io.StringIO()
        command = "studio.management.commands.run_generation_worker"
        with patch(command + ".configured", return_value=True), \
             patch(command + ".signal.signal"), \
             patch(command + ".close_old_connections"), \
             patch(command + ".run_one", side_effect=fail):
            call_command("run_generation_worker", once=True, stderr=output)
        diagnostic = output.getvalue()
        self.assertIn("error_type=ValueError", diagnostic)
        self.assertIn("test_worker_command.py:", diagnostic)
        self.assertIn("pending job retained for retry", diagnostic)
        for secret in ("secret-key", "private-prompt", "signed-url"):
            self.assertNotIn(secret, diagnostic)
