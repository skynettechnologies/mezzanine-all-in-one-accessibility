"""
middleware.py
-------------
Adds the widget <script> to every public HTML page automatically, so there is no
template to edit and no context processor to configure:

    MIDDLEWARE = [
        # ...
        "accessibility.middleware.AccessibilityWidgetMiddleware",
    ]

Pages that already contain the widget script (for example because the tag was
added to base.html by hand in an earlier version) are left untouched, so
upgrading never loads the widget twice.

Troubleshooting: set the "accessibility" logger to DEBUG to see why a page was
skipped (status code, content type, admin page, no </body>, ...).
"""

import gzip
import logging
import re

from django.utils.html import escape

from .context_processors import get_widget_url

logger = logging.getLogger("accessibility")

SCRIPT_ID = "aioa-adawidget"
_BODY_CLOSE = re.compile(rb"</body\s*>", re.IGNORECASE)
# A widget tag added by hand, e.g. <script id="aioa-adawidget" src="{{ AIOA_URL }}"></script>
_OLD_TAG = re.compile(rb"<script\b[^>]*\bid=[\"']aioa-adawidget[\"'][^>]*>\s*</script\s*>", re.IGNORECASE)
_REAL_SRC = re.compile(rb"\bsrc=[\"']\s*(https?:)?//", re.IGNORECASE)


def _in_admin(request):
    """True for pages under the admin (not when the admin is mounted at the site root)."""
    try:
        from django.urls import reverse
        admin_root = reverse("admin:index")
    except Exception:
        return False
    return admin_root != "/" and request.path.startswith(admin_root)


def _skip_reason(request, response):
    if getattr(response, "streaming", False):
        return "streaming response"
    if response.status_code != 200:
        return "status %s" % response.status_code
    if "text/html" not in response.get("Content-Type", ""):
        return "content type %r" % response.get("Content-Type", "")
    if response.get("Content-Disposition"):
        return "file download"
    if _in_admin(request):
        return "admin page"
    return None


class AccessibilityWidgetMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self._inject(request, response)
        except Exception:  # the widget must never break a page
            logger.exception("[AIOA] could not add the widget script to %s", request.path)
        return response

    def _inject(self, request, response):
        reason = _skip_reason(request, response)
        if reason:
            logger.debug("[AIOA] %s skipped: %s", request.path, reason)
            return

        encoding = (response.get("Content-Encoding") or "").lower()
        content = response.content
        if encoding == "gzip":  # the middleware sits above GZipMiddleware
            content = gzip.decompress(content)
        elif encoding:
            logger.debug("[AIOA] %s skipped: Content-Encoding %s", request.path, encoding)
            return

        old_tags = _OLD_TAG.findall(content)
        if any(_REAL_SRC.search(tag) for tag in old_tags):
            logger.debug("[AIOA] %s skipped: script already on the page", request.path)
            return
        if old_tags:
            # A hand-written tag whose src is empty (the context processor is not
            # enabled, so {{ AIOA_URL }} renders nothing) would never load: replace it.
            logger.debug("[AIOA] %s has a widget tag with an empty src: replacing it", request.path)
            content = _OLD_TAG.sub(b"", content)
        elif SCRIPT_ID.encode() in content:
            logger.debug("[AIOA] %s skipped: unrecognised widget tag on the page", request.path)
            return

        matches = list(_BODY_CLOSE.finditer(content))
        if not matches:
            logger.debug("[AIOA] %s skipped: no </body> found", request.path)
            return
        index = matches[-1].start()

        # type="module": accessibility-loader.js is an ES module (the "&" of the query is escaped)
        tag = ('<script id="%s" type="module" defer="defer" src="%s"></script>' % (SCRIPT_ID, escape(get_widget_url(request)))).encode()
        content = content[:index] + tag + content[index:]
        if encoding == "gzip":
            content = gzip.compress(content)

        response.content = content
        if response.has_header("Content-Length"):
            response["Content-Length"] = str(len(content))
