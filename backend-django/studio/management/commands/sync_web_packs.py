from django.conf import settings
from django.core.management.base import BaseCommand
from studio.models import WebCreditPack
from studio.credit_packs import ALL_PACKS, MINI_DEFAULT_PRICES


class Command(BaseCommand):
    help = "Synchronize web-only PayU credit prices; never edit Google Play products."

    def handle(self, *args, **kwargs):
        for credits, title in ALL_PACKS:
            amount = settings.WEB_PACK_PRICES.get(credits, MINI_DEFAULT_PRICES.get(credits, 0))
            WebCreditPack.objects.update_or_create(slug=f"web-{credits}", defaults=dict(title=title if credits in MINI_DEFAULT_PRICES else title+" Pack", credits=credits,
                amount_paise=amount, enabled=settings.PAYU_ENABLED and amount>0 and (credits not in MINI_DEFAULT_PRICES or settings.ENABLE_MINI_PACKS)))
        WebCreditPack.objects.update_or_create(slug="web-sandbox-test", defaults=dict(title="PayU sandbox test",
            credits=1, amount_paise=100, enabled=settings.PAYU_ENABLED and settings.PAYU_MODE=="test"))
        self.stdout.write("Web credit packs synchronized independently of Play prices")
