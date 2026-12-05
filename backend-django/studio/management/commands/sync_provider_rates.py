from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from studio import fal, fal_catalog
from studio.models import Product, Rate


class Command(BaseCommand):
    help = "Sync Google and fal rates; a missing key, storage, budget or price keeps them disabled."

    def handle(self, *args, **options):
        call_command("sync_gemini_rates", stdout=self.stdout)
        from studio.credit_packs import sync_mini_products
        sync_mini_products(settings.PLAY_ENABLED and settings.ENABLE_MINI_PACKS)
        configured = fal.configured() and settings.DAILY_PROVIDER_BUDGET_PAISE > 0
        from studio.long_story import sync_rate
        sync_rate(configured)
        for slug, model, config, _ in fal_catalog.variants():
            video = "resolution" in config
            cost = settings.FAL_RATE_COSTS.get(slug, 0)
            values = dict(title=f"{model['title']} {config.get('resolution', config.get('image_size'))}" + (" + audio" if config.get("generated_audio") else ""),
                          kind="video" if video else "image", enabled=bool(configured and cost > 0 and (not settings.FAL_ONLY or "fal:" + config["app_model_id"] in fal_catalog.LAUNCH_MODELS)),
                          provider_model="fal:" + config["app_model_id"], config=config,
                          unit_cost_paise=cost, overhead_paise=settings.FAL_OVERHEAD_PAISE,
                          max_units=max(config["durations"]) if video else 1)
            rate = Rate.objects.filter(pk=slug).first()
            if rate is None:
                Rate.objects.create(slug=slug, revision=1, **values)
            elif any(getattr(rate, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(rate, key, value)
                rate.revision += 1
                rate.save()
            self.stdout.write(f"{slug}: {'enabled' if values['enabled'] else 'disabled'}")
        # Creator and Legend are recurring subscriptions, not consumable products.
        Product.objects.filter(pk__in=("motion_creator_credits", "motion_legend_credits")).update(enabled=False)
        Product.objects.filter(pk__in=("motion_topup_500", "motion_credits_500_k7p4")).update(enabled=False)
        Product.objects.filter(pk="motion_pack_2500").update(enabled=settings.PLAY_ENABLED and settings.ENABLE_PACK_2500)
        Product.objects.filter(pk="motion_pack_5000").update(enabled=settings.PLAY_ENABLED and settings.ENABLE_PACK_5000)
        Product.objects.filter(pk="motion_pack_10000").update(enabled=settings.PLAY_ENABLED and settings.ENABLE_PACK_10000)
        Product.objects.filter(pk="motion_pack_20000").update(enabled=settings.PLAY_ENABLED and settings.ENABLE_PACK_20000)
        self.stdout.write("500-credit packs: retired from sale; verified purchase recovery remains available")
        call_command("sync_showcase_templates", stdout=self.stdout)
