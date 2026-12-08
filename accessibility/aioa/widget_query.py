"""
widget_query.py
---------------
Query string of the widget loader (accessibility-loader.js).

The loader reads these keys straight from its own <script src>, so every key is
always sent, and exactly once. A missing key reaches the widget as "undefined"
(token=undefined, position=undefined), which is what happened when the page
loaded all-in-one-accessibility-js-widget-minify.js with only "?colorcode=": the
minify script then builds its own follow-up request and appends its own defaults.

    colorcode=%23420083&token=&position=bottom_right&size=regular&icontype=aioa-icon-type-1&iconsize=aioa-default-icon

An exact position is sent as left|right + top|bottom and then no position:

    colorcode=%23420083&token=&right=20&bottom=20&size=regular&...

Every value is checked and URL-encoded here, so whatever reaches this module can
only produce a harmless query string. No Django imports (can be tested on its own).
"""

import re
from urllib.parse import quote

from . import config

DEFAULT_QUERY = (
    'colorcode=%23' + config.AIOA_DEFAULT_COLOR
    + '&token=&position=bottom_right&size=regular'
    + '&icontype=aioa-icon-type-1&iconsize=aioa-default-icon'
)

# Setting names read by build_widget_query (widget-settings / widget-setting-update-platform)
SETTING_KEYS = (
    'widget_color_code', 'widget_position', 'is_widget_custom_position',
    'widget_position_right', 'widget_position_left', 'widget_position_top', 'widget_position_bottom',
    'widget_size', 'widget_icon_type', 'widget_icon_size',
    'is_widget_custom_size', 'widget_icon_size_custom',
)

_HEX_RE = re.compile(r'[0-9a-fA-F]{6}')
_HEX3_RE = re.compile(r'[0-9a-fA-F]{3}')
_ICON_TYPE_RE = re.compile(r'aioa-icon-type-(\d{1,3})')
_POSITIONS = {p[0] for p in config.AIOA_POSITIONS if p}
_ICON_SIZES = {s[0] for s in config.AIOA_ICON_SIZES}


def _has(value):
    return value is not None and str(value).strip() != ''


def _int(value):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError, OverflowError):
        return 0


POSITION_MIN, POSITION_MAX = 0, 500   # exact position, px
SIZE_MIN, SIZE_MAX = 24, 150          # exact icon size, px


def _px(value):
    """0 - 500"""
    return min(max(_int(value), POSITION_MIN), POSITION_MAX)


def build_widget_query(s):
    """
    Query string of accessibility-loader.js for the settings `s`
    (a dict in the shape of widget-settings / widget-setting-update-platform).
    """
    s = s or {}

    # Color: 3 or 6 digit hex, sent as %23RRGGBB
    color = str(s.get('widget_color_code') or '').strip().lstrip('#')
    if _HEX3_RE.fullmatch(color):
        color = ''.join(c + c for c in color)
    color = color.upper() if _HEX_RE.fullmatch(color) else config.AIOA_DEFAULT_COLOR

    # Position: a preset, or exact offsets (right wins over left, bottom over top, as in the form)
    if _int(s.get('is_widget_custom_position')) == 1:
        right, left = _px(s.get('widget_position_right')), _px(s.get('widget_position_left'))
        bottom, top = _px(s.get('widget_position_bottom')), _px(s.get('widget_position_top'))
        if right > 0:
            x = ('right', right)
        elif left > 0:
            x = ('left', left)
        elif _has(s.get('widget_position_left')) and not _has(s.get('widget_position_right')):
            x = ('left', 0)
        else:
            x = ('right', 0)
        if bottom > 0:
            y = ('bottom', bottom)
        elif top > 0:
            y = ('top', top)
        elif _has(s.get('widget_position_top')) and not _has(s.get('widget_position_bottom')):
            y = ('top', 0)
        else:
            y = ('bottom', 0)
        position = '%s=%d&%s=%d' % (x[0], x[1], y[0], y[1])
    else:
        preset = str(s.get('widget_position') or '').strip().replace('middel_', 'middle_', 1)
        position = 'position=' + (preset if preset in _POSITIONS else 'bottom_right')

    # Icon type: aioa-icon-type-1 ... aioa-icon-type-<count>
    icon_type = str(s.get('widget_icon_type') or '').strip()
    match = _ICON_TYPE_RE.fullmatch(icon_type)
    if not match or not 1 <= int(match.group(1)) <= config.AIOA_ICON_TYPE_COUNT:
        icon_type = 'aioa-icon-type-1'

    # Icon size: an exact size in px (24 - 150), or a preset class
    custom = _int(s.get('widget_icon_size_custom'))
    if _int(s.get('is_widget_custom_size')) == 1 and SIZE_MIN <= custom <= SIZE_MAX:
        icon_size = str(custom)
    else:
        icon_size = str(s.get('widget_icon_size') or '').strip()
        if icon_size not in _ICON_SIZES:
            icon_size = 'aioa-default-icon'

    return (
        'colorcode=%23' + color
        + '&token='
        + '&' + position
        + '&size=' + ('oversize' if _int(s.get('widget_size')) == 1 else 'regular')
        + '&icontype=' + quote(icon_type, safe='')
        + '&iconsize=' + quote(icon_size, safe='')
    )
