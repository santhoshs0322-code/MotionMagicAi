"""Video Studio offers, separate from the live v1 credit-pack catalogue."""

PLANS = {
    "starter": ("Starter", 59900, 1000, 30, 15),
    "creator": ("Creator", 149900, 2500, 45, 45),
    "pro": ("Pro", 199900, 3500, 160, 60),
    "studio": ("Studio", 359900, 6500, 190, 120),
    "max": ("Max", 549900, 10000, 300, 180),
}

# A duration allowance is consumed by output seconds, rather than by requests.
FREE_ALLOWANCES = {"template_videos": 6, "images": 15, "motion_seconds": 15, "avatar_videos": 1}
FREE_AVATAR_SECONDS = 5


def estimated_output_counts(credits, image_story_seconds, motion_seconds):
    image_story_credits = (image_story_seconds * 200 + 29) // 30
    return {
        "template_videos": credits // 100,
        "images": credits // 10,
        "image_stories_at_max": credits // image_story_credits,
        "motion_videos_at_max": credits // (motion_seconds * 50),
        "avatar_videos_15_seconds": credits // 250,
    }


def plan_catalogue():
    return [
        {
            "id": slug, "name": name, "monthly_price_paise": price,
            "monthly_credits": credits,
            "image_story_max_seconds": image_seconds, "motion_max_seconds": motion_seconds,
            "estimated_outputs": estimated_output_counts(credits, image_seconds, motion_seconds),
        }
        for slug, (name, price, credits, image_seconds, motion_seconds) in PLANS.items()
    ]
