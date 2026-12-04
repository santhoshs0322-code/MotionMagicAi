from django import template
from django.utils.safestring import mark_safe

from studio.web_performance import theme_bootstrap

register = template.Library()


@register.simple_tag
def theme_bootstrap_source():
    # Only fixed, developer-owned bundle text; never user or request data.
    return mark_safe(theme_bootstrap()[0])
