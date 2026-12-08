"""
---------------------------------------------------------------------------
All in One Accessibility - page renderer
---------------------------------------------------------------------------
The settings page templates (accessibility/aioa/templates) are Jinja2 templates,
the same files as the reference Python (Flask) app. They are rendered here with a
private Jinja2 environment, so the project's own TEMPLATES setting is not touched.
"""

import os
from types import SimpleNamespace

import jinja2

from . import config
from .helpers import aioa_slug, asset, icon_base

# Stylesheets in cascade order and scripts in dependency order (the same lists as the
# reference layout.html). The admin template prints them.
STYLES = [
    'tokens.css', 'base.css', 'components.css', 'banners.css', 'settings.css',
    'tabs.css', 'paid.css', 'score.css', 'responsive.css',
]
SCRIPTS = [
    'core.js', 'ui.js', 'tabs.js', 'plan.js', 'paid-features.js',
    'score.js', 'settings-form.js', 'save.js', 'dashboard.js', 'app.js',
]

_env = None


def _environment():
    global _env
    if _env is None:
        _env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(os.path.join(config.AIOA_ROOT, 'templates')),
            autoescape=jinja2.select_autoescape(['html']),
            undefined=jinja2.StrictUndefined,
        )
    return _env


def stylesheet_urls():
    return [asset('css/' + name) for name in STYLES]


def script_urls():
    return [asset('js/' + name) for name in SCRIPTS]


def render_settings_page(page):
    """
    HTML of the settings page.

    page: dict with domain, name, email, csrf_token and route_url
    """
    # Every AIOA_* value of config.py, with the icon folder resolved to a static URL
    cfg = SimpleNamespace(**{key: getattr(config, key) for key in dir(config) if key.startswith('AIOA_')})
    cfg.AIOA_ICON_BASE = icon_base()

    template = _environment().get_template('settings_page.html')
    return template.render(cfg=cfg, asset=asset, slug=aioa_slug, page=SimpleNamespace(**page))
