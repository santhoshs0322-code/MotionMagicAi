import signal
import logging
import time
import traceback
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.core.cache import cache
from studio import daily_inspiration, fal_billing
from studio.worker import run_one
from studio.provider import configured

class Command(BaseCommand):
    help = "Run one bounded generation worker; scale separate ECS tasks, never API threads."
    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
    def handle(self, *args, **options):
        if not configured():
            raise CommandError("Configure fal.ai, Gemini or the generation gateway first")
        # The container command must emit application progress even without a root
        # logging configuration. Do not enable verbose HTTP/SDK logging.
        application_log = logging.getLogger("studio")
        if not application_log.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
            application_log.addHandler(handler)
        application_log.setLevel(logging.INFO)
        application_log.propagate = False
        application_log.info("generation_worker_started")
        stopping = False
        def stop(*_):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        last_cost_sync = 0
        last_notification_check = 0
        while not stopping:
            close_old_connections()
            try:
                worked = run_one()
            except Exception as exc:
                # Exception messages/locals may include SQL values, signed URLs,
                # prompts or credentials. Emit only types and code locations.
                frames = " > ".join(
                    f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                    for frame in traceback.extract_tb(exc.__traceback__)[-10:]
                )
                cause = exc.__cause__
                sqlstate = getattr(cause, "sqlstate", None)
                sqlstate = sqlstate if isinstance(sqlstate, str) and len(sqlstate) == 5 and sqlstate.isalnum() else "none"
                self.stderr.write(
                    f"generation_worker_iteration_failed error_type={type(exc).__name__} "
                    f"cause_type={type(cause).__name__ if cause else 'none'} "
                    f"sqlstate={sqlstate} frames={frames}; pending job retained for retry."
                )
                worked = False
            if options["once"]:
                break
            if daily_inspiration.configured() and time.monotonic() - last_notification_check >= 60:
                last_notification_check = time.monotonic()
                try:
                    daily_inspiration.send_due()
                except Exception as exc:
                    self.stderr.write(f"Daily inspiration check failed ({type(exc).__name__}).")
            if fal_billing.configured() and time.monotonic() - last_cost_sync >= 300:
                last_cost_sync = time.monotonic()
                try:
                    if cache.add("motion:fal-cost-sync", True, 300):
                        fal_billing.sync_recent(days=7, limit=25)
                except Exception:
                    self.stderr.write("Provider cost sync delayed; records retained. Check billing permissions and FX settings.")
            if not worked:
                time.sleep(2)
