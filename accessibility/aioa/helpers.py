"""
---------------------------------------------------------------------------
All in One Accessibility - view helpers (Mezzanine / Django)
---------------------------------------------------------------------------
Small functions used by the admin view (accessibility/admin.py) and the
Jinja2 templates in accessibility/aioa/templates.
"""

import os
import re
from urllib.parse import urljoin

from django.templatetags.static import static

from . import config


def aioa_request(values):
    """
    Clean the admin details sent to the settings page (a dict of name -> value or list of values).

    Platforms that cannot provide the admin details may send raw placeholders such as
    "{email}". Those are treated as missing values, so the website is registered with
    no-reply@<website>. The last value wins when a name is repeated.
    """
    cleaned = {}
    for key, value in values.items():
        if isinstance(value, (list, tuple)):
            value = value[-1] if value else ''
        if not isinstance(value, str) or re.fullmatch(r'\{.*\}', value.strip()):
            cleaned[key] = ''
        else:
            cleaned[key] = value.replace('{', '').replace('}', '').strip()
    return cleaned


def asset(path):
    """
    URL of a file below static/accessibility/aioa with a version stamp (file modified
    time), so browsers always load the latest CSS / JS after an update.
    """
    name = config.AIOA_STATIC_PREFIX + path
    file = os.path.join(os.path.dirname(config.AIOA_ROOT), 'static', *name.split('/'))
    stamp = int(os.path.getmtime(file)) if os.path.isfile(file) else 1
    try:
        url = static(name)
    except ValueError:  # manifest storage without collectstatic: fall back to the plain path
        url = urljoin(_static_base(), name)
    return url + '?v=' + str(stamp)


def icon_base():
    """
    URL of the folder with the widget icons, with a trailing slash. Built from STATIC_URL
    (not static()) because the icons are picked by name in the browser; with a manifest
    storage the unhashed copies stay next to the hashed ones after collectstatic.
    """
    return urljoin(_static_base(), config.AIOA_STATIC_PREFIX + config.AIOA_ICON_BASE)


def _static_base():
    base = static('')  # STATIC_URL with the script prefix, e.g. "/static/"
    return base if base.endswith('/') else base + '/'


def aioa_slug(value):
    """Element id slug: "top_left" => "top-left", "aioa-extra-small-icon" => "extra-small"."""
    return value.replace('aioa-', '').replace('-icon', '').replace('_', '-')


def display_name(user):
    """Admin name sent when a new website is registered: full name, otherwise the username."""
    name = ''
    if hasattr(user, 'get_full_name'):
        name = (user.get_full_name() or '').strip()
    return name or getattr(user, 'get_username', lambda: '')()


def domain_of(request):
    """
    Website of this request ("example.com", "localhost:8000"). The port and the rest are removed
    by normalize_domain() on the server and by AIOA.util.normalizeDomain() in the page.
    """
    return request.get_host()
