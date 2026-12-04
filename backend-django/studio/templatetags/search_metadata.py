from django import template

from studio.search_indexing import PUBLIC_PATHS, public_origin, public_search_enabled

register = template.Library()


@register.simple_tag
def search_metadata(request):
    pricing = request.path == "/app/pricing/"
    return {
        "canonical":public_origin() + ("/app/pricing/" if pricing else "/"),
        "robots":"index, follow" if request.path in PUBLIC_PATHS and public_search_enabled(request) else "noindex, nofollow",
        "title":"AI Credit Packs & Pricing | MotionMagic AI" if pricing else "MotionMagic AI | AI Image & Video Generator",
        "description":"Explore MotionMagic AI credit packs for AI images, videos and stories. Share your account and credits across web and Android." if pricing else "Create AI images and videos from prompts and reference photos with MotionMagic AI. Build multi-scene stories and access your creations on web and Android.",
        "origin":public_origin(),
    }
