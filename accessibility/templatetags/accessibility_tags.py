from django import template
from django.utils.html import format_html

from ..context_processors import get_widget_url

register = template.Library()


@register.simple_tag(takes_context=True)
def aioa_widget(context):
    """
    {% load accessibility_tags %}{% aioa_widget %}

    Renders the widget <script>. Only needed if you prefer a template tag to the
    middleware; needs no context processor.
    """
    request = context.get("request")
    if request is None:
        return ""
    return format_html('<script id="aioa-adawidget" type="module" defer="defer" src="{}"></script>', get_widget_url(request))
