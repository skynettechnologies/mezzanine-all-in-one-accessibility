"""
---------------------------------------------------------------------------
All in One Accessibility - Django admin integration
---------------------------------------------------------------------------
The "All in One Accessibility" entry of the admin opens the settings page
(accessibility/aioa). The page is only reachable inside the admin, for users that
may change this model, and its server route answers JSON:

  admin/accessibility/allinoneaccessibility/             the settings page
  admin/accessibility/allinoneaccessibility/route/       POST ?action=<name>, JSON
  admin/accessibility/allinoneaccessibility/route/       GET ?action=openDashboard&url=<website>, redirect

Route actions (accessibility/aioa/skynet_widget.py): fetchWidgetSettings, registerDomain,
syncWidgetQuery, fetchScanDetails (POST, JSON) and openDashboard (GET, opened in a new tab by the
"Dashboard" button: a 302 redirect to the dashboard sign-in link, or a short error page; the link
is asked for only on the click and never reaches the page's JavaScript). The settings are saved by
the browser straight to Skynet (widget-setting-update-platform), so nothing is kept in the
database (only the loader query of the widget script, in .accessibility_api_called.json).

A website that is not registered yet is registered for the free widget as soon as the
page opens (registerDomain, once), with the admin's name and email.
"""

import html
import json
import logging

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.safestring import mark_safe

from .aioa import skynet_widget
from .aioa.helpers import aioa_request, display_name, domain_of
from .aioa.render import render_settings_page, script_urls, stylesheet_urls
from .aioa.widget_query import SETTING_KEYS, build_widget_query
from .context_processors import state_file_path
from .models import AllInOneAccessibility

# Remembers whether the website is in the EU: accessibility.context_processors.admin_AIOA reads
# it to pick the widget script (EU or not). Written when the website is registered.
# (the path can be changed with the AIOA_STATE_FILE setting, see context_processors.state_file_path)
logger = logging.getLogger('accessibility')

def _update_flag(**values):
    """Merge `values` into the flag file (EU flag + widget loader query). Never raises."""
    FLAG_FILE = state_file_path()
    try:
        try:
            with open(FLAG_FILE) as flag:
                data = json.load(flag)
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data.update(values)
        with open(FLAG_FILE, 'w') as flag:
            json.dump(data, flag)
    except OSError:
        logger.warning('[AIOA] Could not write %s (read-only install folder?): the website keeps using the default widget settings.', FLAG_FILE)


def remember_registration(no_required_eu):
    """Keep no_required_eu ('0' EU, '1' not EU) for the widget script that the website prints."""
    _update_flag(called=True, no_required_eu=0 if str(no_required_eu) == '0' else 1)


def remember_widget_query(settings):
    """Keep the loader query string (color, position, size, icon) for the widget script. Never raises."""
    try:
        query = build_widget_query(settings)
    except Exception:
        logger.exception('[AIOA] could not build the widget loader settings')
        return
    _update_flag(widget_query=query)


def _loaded_settings(data):
    """True for a settings answer of the API (not an error, "not_registered" or "pending")."""
    return isinstance(data, dict) and not any(k in data for k in ('error', 'not_registered', 'pending'))


def _fetch_widget_settings(fields):
    """fetchWidgetSettings: the settings of the website; the widget loader follows them."""
    data = skynet_widget.fetch_widget_settings(fields)
    if _loaded_settings(data):
        remember_widget_query(data)
    return data


def _register_domain(fields):
    """registerDomain: registers the free widget; the page remembers the EU flag afterwards (route_view)."""
    data = skynet_widget.register_domain(fields)
    if _loaded_settings(data):
        remember_widget_query(data)
    return data


def _sync_widget_query(fields):
    """
    syncWidgetQuery: called by the page after the settings were saved. The saved values come from
    the form (the Skynet API can take a few seconds to show them); build_widget_query checks and
    encodes every one of them, so only a valid query string is ever stored.
    """
    remember_widget_query({key: fields[key] for key in SETTING_KEYS if key in fields})
    return {'ok': True}


ACTIONS = {
    'fetchWidgetSettings': _fetch_widget_settings,
    'registerDomain': _register_domain,
    'syncWidgetQuery': _sync_widget_query,
    'fetchScanDetails': skynet_widget.get_scan_details,
}

# Error page of the Dashboard tab, when there is no sign-in link to redirect to
DASHBOARD_ERROR_PAGE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Could not open the dashboard</title>
<style>
  body { margin: 0; padding: 16px; min-height: 90vh; display: grid; place-items: center; font-family: system-ui, sans-serif; color: #1f1d2b; background: #fff; }
  main { max-width: 32rem; text-align: center; }
  h1 { font-size: 1.25rem; color: #420083; }
  @media (prefers-color-scheme: dark) { body { color: #ece9f5; background: #16141f; } h1 { color: #c9b5ff; } }
</style>
</head>
<body>
<main>
  <h1>Could not open the dashboard</h1>
  <p>{TEXT}</p>
  <p>Close this tab and click <strong>Dashboard</strong> on the settings page again.</p>
</main>
</body>
</html>
'''


def _dashboard_response(result):
    """Send the Dashboard tab to the sign-in link (302), or show a short error page there."""
    if 'location' in result:
        response = HttpResponseRedirect(result['location'])
    else:
        response = HttpResponse(
            DASHBOARD_ERROR_PAGE.replace('{TEXT}', html.escape(result['error'])),
            status=result['status'], content_type='text/html; charset=utf-8')
    response['Cache-Control'] = 'no-store'
    response['Referrer-Policy'] = 'no-referrer'
    return response


@admin.register(AllInOneAccessibility)
class AllInOneAccessibilityAdmin(admin.ModelAdmin):
    """The model only gives the admin its menu entry; the settings page replaces the model form."""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        info = self.model._meta.app_label
        return [
            path('route/', self.admin_site.admin_view(self.route_view), name='%s_aioa_route' % info),
        ] + super().get_urls()

    # ---- The settings page ------------------------------------------------

    def changelist_view(self, request, extra_context=None):
        if not self.has_change_permission(request):
            raise PermissionDenied

        request.current_app = self.admin_site.name
        # A placeholder such as "{email}" counts as missing (the website then gets no-reply@<website>)
        admin_details = aioa_request({
            'name': display_name(request.user),
            'email': getattr(request.user, 'email', '') or '',
        })
        page = {
            'domain': domain_of(request),
            'name': admin_details['name'],
            'email': admin_details['email'],
            'csrf_token': get_token(request),
            'route_url': reverse('%s:%s_aioa_route' % (self.admin_site.name, self.model._meta.app_label)),
        }
        context = {
            **self.admin_site.each_context(request),
            'title': self.model._meta.verbose_name,
            'opts': self.model._meta,
            'aioa_html': mark_safe(render_settings_page(page)),
            'aioa_styles': stylesheet_urls(),
            'aioa_scripts': script_urls(),
            **(extra_context or {}),
        }
        return TemplateResponse(request, 'admin/accessibility/settings.html', context)

    # The model has no form any more: every other admin page leads back to the settings page
    def _to_settings(self, request, *args, **kwargs):
        return HttpResponseRedirect(reverse('%s:%s_%s_changelist' % (
            self.admin_site.name, self.model._meta.app_label, self.model._meta.model_name)))

    add_view = change_view = delete_view = history_view = _to_settings

    # ---- The route called by the page -------------------------------------

    def route_view(self, request):
        # "Dashboard" button: GET route?action=openDashboard&url=<domain>, opened in a new tab
        if request.GET.get('action') == 'openDashboard' and request.method == 'GET':
            if not self.has_change_permission(request):
                return _dashboard_response({'status': 403, 'error': 'Permission denied.'})
            return _dashboard_response(skynet_widget.dashboard_redirect({
                'url': (request.GET.getlist('url') or [''])[-1],
            }))

        if not self.has_change_permission(request):
            return JsonResponse({'error': 'Permission denied.'}, status=403)
        # Every other action: only POST requests are accepted
        if request.method != 'POST':
            return JsonResponse({'error': 'Method Not Allowed.'}, status=405)

        handler = ACTIONS.get(request.GET.get('action', 'default'))
        if handler is None:
            return JsonResponse({'error': 'Unknown action.'})

        fields = {key: values[-1] for key, values in request.POST.lists()}
        result = handler(fields)

        # The website was just registered: remember its EU flag for the widget script
        if request.GET.get('action') == 'registerDomain' and 'error' not in result:
            remember_registration(fields.get('no_required_eu'))

        return JsonResponse(result)
