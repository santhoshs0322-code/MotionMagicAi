"""One source of truth for permanent credit grants; prices stay platform-specific."""
MAIN_PACKS = ((2500, 'Creator'), (5000, 'Pro'), (10000, 'Studio'), (20000, 'Ultimate'))
MINI_PACKS = ((80, 'Image Mini'), (200, 'Image Plus'))
ALL_PACKS = MAIN_PACKS + MINI_PACKS
MINI_DEFAULT_PRICES = {80: 4900, 200: 9900}
MINI_SKUS = {80: 'motion_mini_80', 200: 'motion_mini_200'}


def sync_mini_products(enabled):
    from .models import Product
    for credits, title in MINI_PACKS:
        Product.objects.update_or_create(sku=MINI_SKUS[credits], defaults={
            'title': title, 'credit_paise': credits, 'enabled': enabled,
        })
