from django.core.management.base import BaseCommand
from studio.models import Asset, Job


class Command(BaseCommand):
    help = "Queue failed result previews again, without regenerating or charging for media."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)
        parser.add_argument("--refresh-videos", action="store_true",
                            help="Replace previews for the most recent completed videos, including black first frames.")

    def handle(self, *args, **options):
        assets = Asset.objects.filter(ready=True, deleted=False)
        if options["refresh_videos"]:
            assets = assets.filter(mime="video/mp4", thumbnail_state__in=("ready", "failed", "none"),
                                   pk__in=Job.objects.filter(state="succeeded").values("output_id"))
        else:
            assets = assets.filter(thumbnail_state="failed")
        order = "-created_at" if options["refresh_videos"] else "created_at"
        identifiers = list(assets.order_by(order).values_list("pk", flat=True)[:max(1, min(options["limit"], 1000))])
        count = assets.filter(pk__in=identifiers).update(
            thumbnail_state="pending", thumbnail_lease_until=None, thumbnail_attempts=0)
        self.stdout.write(f"Queued {count} result previews. The worker will process them when idle.")
