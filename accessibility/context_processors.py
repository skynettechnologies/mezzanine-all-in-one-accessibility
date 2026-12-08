# Context processor + helper that give the AIOA widget script URL
import json
import os

# The loader is requested directly (accessibility-loader.js, not the minify script): the minify
# script builds its own follow-up request and appends its own position / icontype / iconsize to
# ours, which produced duplicate keys and "position=undefined" / "token=undefined".
EU_SCRIPT_URL = 'https://eu.skynettechnologies.com/accessibility/js/accessibility-loader.js?'
DEFAULT_SCRIPT_URL = 'https://www.skynettechnologies.com/accessibility/js/accessibility-loader.js?'


# Default location of the state file (EU flag + widget loader query), next to this module
DEFAULT_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".accessibility_api_called.json")


def state_file_path():
    """
    Where the settings page remembers the EU flag and the widget loader query.
    Set AIOA_STATE_FILE in the Django settings to a writable path when the install folder
    is read-only (Docker, system-wide site-packages, ...); the default is next to this module.
    """
    from django.conf import settings

    return getattr(settings, "AIOA_STATE_FILE", None) or DEFAULT_STATE_FILE


def get_widget_url(request=None):
    """
    The widget loader URL (EU or non-EU) with the saved widget settings (color, position, size,
    icon) in its query string. Every key is always sent, exactly once.
    Both the EU flag and the query string are remembered next to this file
    (.accessibility_api_called.json) by the settings page: the EU flag when the website is
    registered, the query string whenever the settings page loads or saves the settings.
    Without them the non-EU script and the default settings are used.
    """
    from .aioa.widget_query import DEFAULT_QUERY

    no_required_eu = 1
    query = DEFAULT_QUERY

    # Path to the file written by the settings page
    FLAG_FILE = state_file_path()

    if os.path.exists(FLAG_FILE):
        try:
            with open(FLAG_FILE, "r") as f:
                data = json.load(f)
            # Use no_required_eu if present, fallback to in_eu
            no_required_eu = data.get("no_required_eu", 1 if not data.get("in_eu", False) else 0)
            query = data.get("widget_query") or DEFAULT_QUERY
        except Exception:
            pass

    return (EU_SCRIPT_URL if no_required_eu == 0 else DEFAULT_SCRIPT_URL) + query


def admin_AIOA(request):
    """
    Optional (kept for existing installs): injects AIOA_URL into templates so the script tag can
    be added by hand. New installs do not need it, use the middleware or {% aioa_widget %}.
    """
    return {'AIOA_URL': get_widget_url(request)}
