"""
---------------------------------------------------------------------------
All in One Accessibility - API service
---------------------------------------------------------------------------
Server side calls to the Skynet Technologies API. Used by the route in
app.py, which the page calls with fetch(). Every public function returns a
dict that the route sends back as JSON.

Loading never registers: fetch_widget_settings answers {"not_registered": true}
for a new website. The page then calls register_domain once, with the EU flag
(no_required_eu, from ipapi.co in the browser) and the admin's name and email
from the platform, or the website and no-reply@<website>.

Saving the widget settings is done by the browser directly
(assets/js/save.js -> widget-setting-update-platform).

Only the Python standard library is used here, so this module also works
outside Flask (Django, FastAPI, ...).
"""

import base64
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import config

# Website host: a domain name such as "example.com", or "localhost". Same rule in every language.
DOMAIN_RE = re.compile(r'(?:localhost|(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})')

# An email address the registration accepts (the same cases as PHP's FILTER_VALIDATE_EMAIL)
EMAIL_RE = re.compile(
    r"(?=.{1,254}$)(?=[^@]{1,64}@)"
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+(?![0-9]+$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
)

# =======================================================================
# Validation helpers
# =======================================================================


def normalize_domain(value):
    """Normalize user input such as "https://www.Example.com/shop" to "www.example.com"."""
    value = str(value or '').strip().lower()
    value = re.sub(r'^[a-z][a-z0-9+.-]*://', '', value)  # scheme
    value = re.sub(r'[/?#].*$', '', value)               # path, query, hash
    value = re.sub(r':\d+$', '', value)                  # port
    return value.strip('.')


def is_valid_domain(domain):
    """
    True for a website host: a domain name such as "example.com", or "localhost"
    (platforms that run on a local machine). IP addresses such as "127.0.0.1" are not
    accepted. Skynet keeps one registration per host, without the port.
    """
    return bool(DOMAIN_RE.fullmatch(domain))


def is_valid_email(email):
    return bool(EMAIL_RE.fullmatch(email))


# =======================================================================
# Actions (called from the route in app.py)
# =======================================================================


def fetch_widget_settings(req):
    """
    Load the widget settings of a domain. Never registers anything: a domain that
    is not registered yet answers {"not_registered": true}, and the page then calls
    register_domain (once).

    req: {'url': domain}
    Returns: settings | {"not_registered": true} | {"error": "..."}
    """
    url = normalize_domain(req.get('url', ''))

    if not is_valid_domain(url):
        return {'error': 'A valid domain is required, for example example.com or localhost.'}

    data = _get_settings_data(url)

    if data is False:
        return {'error': 'Unable to load widget settings. Please try again.'}

    if data is None:
        return {'not_registered': True}

    return data


def register_domain(req):
    """
    Register the free widget for a domain (add-user-domain), then wait for its settings.
    The page calls it only after fetch_widget_settings answered not_registered, and at
    most once per website (assets/js/app.js). widget-settings is checked again first,
    so a website that is already registered is never registered twice, and nothing is
    registered when the API can't be reached.

    req: {'url': domain, 'username': admin name, 'email': admin email,
          'no_required_eu': '0' EU (ipapi.co in_eu true) | '1' not EU (anything else)}
    Returns: settings | {"error": "...", "pending": true} | {"error": "..."}
    """
    url = normalize_domain(req.get('url', ''))

    if not is_valid_domain(url):
        return {'error': 'A valid domain is required, for example example.com or localhost.'}

    data = _get_settings_data(url)

    # API not reachable: never register a website that may already be registered
    if data is False:
        return {'error': 'Unable to load widget settings. Please try again.'}

    if data is None:
        no_required_eu = '0' if req.get('no_required_eu') == '0' else '1'
        _register(url, req.get('username', ''), req.get('email', ''), no_required_eu)
        data = _wait_for_settings(url)

    # Registered, but the settings did not appear yet: the page waits instead of registering again
    if data is None:
        return {
            'error': 'Your website was registered, but its settings are not ready yet. Please try again in a moment.',
            'pending': True,
        }

    return data


def dashboard_redirect(req):
    """
    "Dashboard" button: the dashboard sign-in link, "manage_domain" from check-website.
    Asked for only when the button is clicked: the page opens
    GET route?action=openDashboard&url=<domain> in a new tab, and the route redirects
    that tab (302) to the link. The link never reaches the settings page's JavaScript;
    api_key and the rest of check-website stay here. Only https links are used.
    An unknown website gets an empty manage_domain.

    req: {'url': domain}
    Returns: {'location': 'https://...'} | {'status': 400 | 404 | 502, 'error': '...'}
    """
    url = normalize_domain(req.get('url', ''))
    if not is_valid_domain(url):
        return {'status': 400, 'error': 'A valid domain is required, for example example.com or localhost.'}

    res = _post(config.AIOA_CHECK_WEBSITE_API, {'domain': url})
    if res is None:
        return {'status': 502, 'error': 'Unable to load the dashboard link right now.'}

    link = _to_str(res.get('manage_domain'))
    if not re.fullmatch(r'https://\S+', link, re.I):
        return {'status': 404, 'error': 'No dashboard link was found for ' + url + '.'}

    return {'location': link}


def get_scan_details(req):
    """
    Accessibility Score tab: the scan results of a domain, trimmed to what the score card shows,
    with Alt Text Remediated from check-website's alt_count (asked only when there are scan results).

    No finished results yet (the page shows "Scanning in progress"):
      not scanned yet  {"Data": [], "status": 404, "msg": "Domain details not found or package information is unavailable."}
      scan running     {"Data": {...partial...}, "status": 201, "msg": "Domain scan is currently in progress. ..."}
                       The partial Data has a running score but no summary, page counts or last scan.

    req: {'url': domain}
    Returns: score summary | {"no_scan": true, "in_progress": bool, "message": "..."} | {"error": "..."}
    """
    url = normalize_domain(req.get('url', ''))
    if not is_valid_domain(url):
        return {'error': 'Enter a valid domain, for example example.com or localhost'}

    res = _post(config.AIOA_SCAN_API, {'lang_code': config.AIOA_SCAN_LANG, 'website': _base64(url)})
    if res is None:
        return {'error': 'Unable to load the accessibility score right now. Please try again.'}

    data = res.get('Data')
    in_progress = _to_int(res.get('status')) == 201
    if in_progress or not data or not isinstance(data, (dict, list)):
        return {'no_scan': True, 'in_progress': in_progress, 'message': _to_str(res.get('msg'))}

    # Alt Text Remediated comes from check-website (alt_count)
    site = _post(config.AIOA_CHECK_WEBSITE_API, {'domain': url})
    alt_count = site.get('alt_count') if isinstance(site, dict) else None

    return _score_summary(data if isinstance(data, dict) else {}, alt_count)


# =======================================================================
# Internal
# =======================================================================


def _register(url, name, email, no_required_eu):
    """
    Register the free widget for a domain (add-user-domain).
      name            the admin's name, or the website when the platform sent none
      email           the admin's email, or no-reply@<website> (without "www.") when the platform sent none
      no_required_eu  '0' the admin is in the EU, '1' not in the EU (ipapi.co in_eu, checked by the browser)
      aioa_icon_type, aioa_icon_size, aioa_icon_size_mb
                      the widget icon defaults for a new website: icon type 1, Medium size on desktop and mobile

    Returns the raw API response (dict) or None.
    """
    name = str(name or '').strip()
    email = str(email or '').strip()
    now = datetime.now(timezone.utc)

    post_fields = {
        'name': name if name != '' else url,
        'email': email if is_valid_email(email) else 'no-reply@' + re.sub(r'^www\.', '', url),
        'company_name': '',
        'website': _base64(url),
        'package_type': 'free-widget',
        'start_date': now.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'end_date': '',
        'price': '',
        'discount_price': '0',
        'platform': config.AIOA_PLATFORM,
        'api_key': '',
        'is_trial_period': '',
        'is_free_widget': '1',
        'no_required_eu': no_required_eu,
        'bill_address': '',
        'country': '',
        'state': '',
        'city': '',
        'post_code': '',
        'transaction_id': '',
        'subscr_id': '',
        'payment_source': '',
        # Widget icon defaults for a new website: icon type 1, Medium size on desktop and mobile
        'aioa_icon_type': 'aioa-icon-type-1',
        'aioa_icon_size': 'aioa-medium-icon',
        'aioa_icon_size_mb': 'aioa-medium-icon',
    }

    return _api_post('add-user-domain', post_fields)


def _get_settings_data(url):
    """
    Settings of a registered domain (dict), None when the domain is not registered,
    or False when the API could not be reached or did not answer with JSON.
    """
    res = _api_post('widget-settings', {'website_url': url})
    if res is None:
        return False
    data = res.get('Data')
    if not data or not isinstance(data, dict):
        return None
    return _with_plan_status(url, data)


def _with_plan_status(url, data):
    """
    Add plan_expired (True / False) to the settings of a paid plan. widget-settings keeps
    is_free_widget = 0 after a paid plan expires; check-website says plan_status "expired"
    (status 3). The page then shows the website like the free plan. Only plan_expired is
    passed on: check-website also holds the dashboard links and the api_key.
    When check-website can't be reached or has no plan status, the plan stays paid.
    """
    if _to_int(data.get('is_free_widget')) == 1:
        return data

    res = _post(config.AIOA_CHECK_WEBSITE_API, {'domain': url})
    data['plan_expired'] = isinstance(res, dict) and (
        str(res.get('plan_status') or '').strip().lower() == 'expired' or _to_int(res.get('status')) == 3)
    return data


def _wait_for_settings(url, attempts=3):
    """Poll for the settings of a domain that was just registered (the API needs a moment to sync)."""
    for _ in range(attempts):
        time.sleep(1)
        data = _get_settings_data(url)
        if isinstance(data, dict):
            return data
    return None


def _score_summary(data, alt_count):
    """
    Score card values from the scanner's "Data":
      score       success_percentage, rounded, 0 - 99 (100 is shown as 99), labeled with AIOA_SCORE_LEVELS
      violations  fixed / total violations (summary)
      alt_text    images from check-website's alt_count (see _alt_text)
      pages       scanned / all pages of the website (total_pages, as the dashboard and the PDF report show)
    A check's total is its fixed plus its still open (total_error) violations.
    """
    # Up to 99, never 100: a scanner score of 100 is shown as 99
    score = max(0, min(99, int(_php_round(_to_float(data.get('success_percentage'))))))

    level = config.AIOA_SCORE_LEVELS[-1]
    for candidate in config.AIOA_SCORE_LEVELS:
        if score >= candidate[0]:
            level = candidate
            break

    # Every check: fixed by the widget, or still waiting for a manual fix
    groups = data.get('acessibility_voilation') or {}  # API spelling
    if not isinstance(groups, dict):
        groups = {}
    checks = _as_list(groups.get('voilation_remediated')) + _as_list(groups.get('require_manual_action'))

    fixed = total = 0
    for check in checks:
        if not isinstance(check, dict):
            continue
        check_fixed = _to_int(check.get('total_fixed'))
        check_total = check_fixed + _to_int(check.get('total_error'))
        fixed += check_fixed
        total += check_total

    # The summary wins when the API sends it
    summary = data.get('summary')
    if isinstance(summary, dict) and summary.get('total_violations') is not None and summary.get('total_fixed') is not None:
        fixed = _to_int(summary['total_fixed'])
        total = _to_int(summary['total_violations'])

    report_url = _to_str(data.get('pdf_report_url'))
    pages_total = data.get('total_pages')
    if pages_total is None:
        pages_total = data.get('total_selected_pages')

    return {
        'domain': _to_str(data.get('domain')),
        'score': score,
        'level': level[1],
        'status': level[2],
        'violations': _ratio(fixed, total),
        'alt_text': _alt_text(alt_count),
        'pages': {
            'scanned': _to_int(data.get('total_scan_pages')),
            'total': _to_int(pages_total),
        },
        'last_scan': _to_str(data.get('last_scan')),
        'report_url': report_url if re.match(r'https://', report_url, re.I) else '',
    }


def _alt_text(alt_count):
    """
    Alt Text Remediated from check-website's alt_count, the same figure as the dashboard:
      fixed  total_decorative_images + total_update_alt_text (alt text remediated)
      total  fixed + total_missing_alt_tag (still missing)
    total_other_images (images that already had alt text) is not counted.
    No alt_count (check-website failed or sent none): 0 / 0.
    """
    count = alt_count if isinstance(alt_count, dict) else {}

    def images(key):
        return max(0, _to_int(count.get(key)))

    fixed = images('total_decorative_images') + images('total_update_alt_text')
    return _ratio(fixed, fixed + images('total_missing_alt_tag'))


def _ratio(fixed, total):
    """{'fixed': 38, 'total': 44, 'percentage': 86.36}"""
    return {
        'fixed': fixed,
        'total': total,
        'percentage': _php_round(fixed / total * 100, 2) if total > 0 else 0,
    }


def _api_post(endpoint, fields):
    """POST form fields to a Skynet API endpoint (relative to AIOA_API_BASE)."""
    return _post(config.AIOA_API_BASE + endpoint, fields)


def _post(url, fields):
    """
    POST form fields to a URL and decode the JSON answer.

    Returns the decoded JSON object (also for 4xx answers with a JSON body),
    or None on a network / JSON error. Redirects are not followed, and TLS
    certificates are verified.
    """
    body = urllib.parse.urlencode(fields).encode('utf-8')
    request = urllib.request.Request(url, data=body, method='POST', headers={
        # The API firewall rejects requests without a User-Agent (HTTP 406)
        'User-Agent': config.AIOA_USER_AGENT,
        'Accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded',
    })

    try:
        with _OPENER.open(request, timeout=config.AIOA_HTTP_TIMEOUT) as response:
            raw = response.read()
    except urllib.error.HTTPError as err:
        raw = err.read()  # 4xx / 5xx answers may still carry JSON
    except (urllib.error.URLError, OSError, ValueError):
        return None

    try:
        decoded = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return None
    return decoded if isinstance(decoded, dict) else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A 3xx answer is returned as an error (no JSON), like the other language folders."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


# ---------- Small conversions (API values may be numbers, numeric strings or null) ----------

_NUMBER_RE = re.compile(r'\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')


def _to_float(value):
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else 0.0
    if isinstance(value, str):
        match = _NUMBER_RE.match(value)
        return float(match.group()) if match else 0.0
    return 0.0


def _to_int(value):
    number = _to_float(value)
    return int(number) if math.isfinite(number) else 0


def _to_str(value):
    if value is None or value is False:
        return ''
    if value is True:
        return '1'
    if isinstance(value, (dict, list)):
        return ''
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))  # 98.0 -> "98", as in PHP
    return str(value)


def _as_list(value):
    return value if isinstance(value, list) else []


def _php_round(value, precision=0):
    """Round half away from zero, like PHP's round() (Python's round() rounds half to even)."""
    factor = 10 ** precision
    shifted = float('%.15g' % (abs(value) * factor))
    result = math.floor(shifted + 0.5) / factor
    return -result if value < 0 else result


def _base64(value):
    return base64.b64encode(value.encode('utf-8')).decode('ascii')
