/**
 * ---------------------------------------------------------------------------
 * core.js - shared namespace, configuration, state and helpers
 * ---------------------------------------------------------------------------
 * Loaded first. Every other script works through window.AIOA:
 *
 *   AIOA.config    fixed values (icon folder, API URLs, default settings)
 *   AIOA.boot      what the platform sent: domain, name, email (any may be empty)
 *   AIOA.state     values that change while the page is open
 *   AIOA.util      DOM and validation helpers
 *   AIOA.storage   localStorage that never throws
 *   AIOA.api       requests to the server route and the Skynet API
 */
(function (window, document) {
  'use strict';

  const AIOA = window.AIOA = window.AIOA || {};

  /* ---------- Boot data (printed by the page layout in #aioa-boot) ---------- */

  let boot = {};
  try {
    const bootEl = document.getElementById('aioa-boot');
    boot = JSON.parse(bootEl ? bootEl.textContent : '{}') || {};
  } catch (e) {
    boot = {};
  }

  /* ---------- Configuration ---------- */

  // Element that holds the whole page. The styles and the theme are scoped to it, so the
  // settings page never changes how the surrounding admin looks.
  AIOA.root = document.getElementById('aioa-root') || document.documentElement;

  AIOA.config = {
    iconBase: boot.iconBase || 'assets/images/icons/', // bundled icons (assets/images/icons)
    defaultColor: boot.defaultColor || '420083',
    routeUrl: boot.routeUrl || 'route/', // server route, printed by the page (the admin's own route URL)
    csrfToken: boot.csrfToken || '',     // Django CSRF token, sent to the server route only (never to the Skynet API)
    // "Dashboard" button: route action (GET) that redirects to the dashboard sign-in link, printed by the page
    dashboardUrl: boot.dashboardUrl || '',
    apiUpdateUrl: boot.apiUpdateUrl || 'https://ada.skynettechnologies.us/api/widget-setting-update-platform',
    geoApiUrl: boot.geoApiUrl || 'https://ipapi.co/json', // EU check (in_eu), only before a website is registered

    // Used until the settings of a registered website are loaded
    defaults: {
      widget_position: 'bottom_right',
      widget_color_code: '#' + (boot.defaultColor || '420083'),
      widget_icon_type: 'aioa-icon-type-1',
      widget_icon_size: 'aioa-default-icon',
      widget_size: 0
    }
  };

  // Website and admin details sent by the platform (empty on headless platforms).
  // A new website is registered with them; see app.js for the fallbacks.
  AIOA.boot = {
    domain: boot.domain || '',
    name: boot.name || '',
    email: boot.email || ''
  };

  /* ---------- Helpers ---------- */

  const util = AIOA.util = {
    // Website host: a domain name or "localhost", never an IP address (same rules as the server's isValidDomain)
    DOMAIN_RE: /^(?:localhost|(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})$/,

    /** First element that matches a CSS selector */
    $(selector) {
      return document.querySelector(selector);
    },

    /** Every element that matches a CSS selector, as an array */
    $$(selector) {
      return Array.from(document.querySelectorAll(selector));
    },

    /** "https://www.Example.com/shop" -> "www.example.com" (same rules as the server's normalizeDomain) */
    normalizeDomain(value) {
      return String(value || '').trim().toLowerCase()
        .replace(/^[a-z][a-z0-9+.-]*:\/\//, '') // scheme
        .replace(/[/?#].*$/, '')               // path, query, hash
        .replace(/:\d+$/, '')                  // port
        .replace(/^\.+|\.+$/g, '');
    },

    /** "#abc" / "aabbcc" -> "AABBCC", or null when the value is not a hex color */
    parseHex(value) {
      let hex = String(value || '').trim().replace(/^#/, '');
      if (/^[0-9a-f]{3}$/i.test(hex)) {
        hex = hex.split('').map((c) => c + c).join('');
      }
      return /^[0-9a-f]{6}$/i.test(hex) ? hex.toUpperCase() : null;
    },

    /** Value of the checked radio button in a group, or '' */
    checkedValue(name) {
      const input = document.querySelector('input[name="' + name + '"]:checked');
      return input ? input.value : '';
    },

    /** Check the radio button with the given value (ignored when it doesn't exist) */
    checkRadio(name, value) {
      const input = document.querySelector('input[name="' + name + '"][value="' + CSS.escape(String(value)) + '"]');
      if (input) {
        input.checked = true;
      }
    },

    /**
     * Saved widget position -> grid value. Older saves use the spelling
     * "middel_left" / "middel_right"; the grid uses "middle_left" / "middle_right".
     */
    positionValue(value) {
      return String(value || '').replace(/^middel_/, 'middle_');
    },

    /**
     * Side of one axis an exact offset was saved on: true for the first side (right / bottom),
     * false for the second (left / top). The API keeps a saved 0 as 0 and stores the side that
     * was not chosen as null, so "To the left, 0 px" is told apart from nothing saved:
     * a value above 0 wins first (the first side when both have one), then a side saved as 0.
     * Nothing saved: the first side.
     */
    firstSide(first, second) {
      const a = util.wholeNumber(first, null);
      const b = util.wholeNumber(second, null);
      if (a > 0) return true;
      if (b > 0) return false;
      if (a === 0) return true;
      return b !== 0;
    },

    /** Whole number from a field or API value ("40", 40.7, "0.500" -> 40, 40, 0); fallback when empty or not a number */
    wholeNumber(value, fallback) {
      if (value === null || value === undefined || String(value).trim() === '') {
        return fallback;
      }
      const number = Math.trunc(Number(value));
      return Number.isFinite(number) ? number : fallback;
    },

    /**
     * Whole numbers only in a number field: ".", ",", "e", "+" and "-" can't be typed, and a
     * pasted or dropped value such as "0.500" becomes a whole number (0). With max, the value
     * is also kept between 0 and max while typing.
     */
    wholeNumberField(input, max) {
      input.addEventListener('keydown', (e) => {
        if (!e.ctrlKey && !e.metaKey && ['.', ',', 'e', 'E', '+', '-'].includes(e.key)) {
          e.preventDefault();
        }
      });
      const normalize = () => {
        let number = util.wholeNumber(input.value, null);
        if (number === null) {
          return; // empty
        }
        if (max !== undefined) {
          number = Math.min(Math.max(number, 0), max);
        }
        if (String(number) !== input.value) {
          input.value = number;
        }
      };
      input.addEventListener('input', normalize);
      input.addEventListener('change', normalize);
    },

    /**
     * Fields that must hold a valid value before saving, such as an exact position ("0" is a
     * value, an empty field is not) or an exact icon size. isValid(input) is the rule; without
     * it a field only has to be filled in. Returns { check, reset }:
     *   check()  marks each invalid field (red border, aria-invalid), puts message in the
     *            error element under them and returns the first invalid field, or null
     *   reset()  clears the marks and the message
     * Once the message is shown, the marks follow what the admin types.
     */
    requiredFields(inputs, error, message, isValid) {
      const valid = isValid || ((input) => input.value.trim() !== '');
      const mark = (input, empty) => {
        input.setAttribute('aria-invalid', empty ? 'true' : 'false');
        const box = document.querySelector('[data-for="' + input.id + '"]');
        if (box) {
          box.classList.toggle('is-invalid', empty);
        }
      };
      // The error element stays empty while hidden, so screen readers never read a stale message
      const show = (text) => {
        error.textContent = text;
        error.hidden = !text;
      };
      const check = () => {
        const invalid = inputs.filter((input) => !valid(input));
        inputs.forEach((input) => mark(input, invalid.includes(input)));
        show(invalid.length ? message : '');
        return invalid[0] || null;
      };
      const reset = () => {
        inputs.forEach((input) => mark(input, false));
        show('');
      };
      inputs.forEach((input) => {
        input.addEventListener('input', () => {
          if (!error.hidden) {
            check();
          }
        });
      });
      return { check: check, reset: reset };
    }
  };

  /* ---------- Storage ---------- */

  AIOA.storage = {
    get(key) {
      try { return window.localStorage.getItem(key) || ''; } catch (e) { return ''; }
    },
    set(key, value) {
      try { window.localStorage.setItem(key, value); } catch (e) { /* storage blocked */ }
    },
    remove(key) {
      try { window.localStorage.removeItem(key); } catch (e) { /* storage blocked */ }
    }
  };

  /* ---------- State ---------- */

  // Website: the platform's `url`, otherwise this page's own hostname (a domain or localhost, not an IP address).
  // An invalid `url` never falls back to the hostname (on a platform's admin page that is not the website).
  const domain = util.normalizeDomain(AIOA.boot.domain || window.location.hostname);
  const activeDomain = util.DOMAIN_RE.test(domain) ? domain : '';

  AIOA.state = {
    activeDomain: activeDomain, // website whose settings are shown ('' = none found)
    isPaid: false,              // true for a paid plan: Paid Features and Accessibility Score are unlocked
    customPosition: 0,          // 1 = exact offsets instead of the preset positions
    customSize: 0               // 1 = exact icon size instead of the preset sizes
  };

  /* ---------- API ---------- */

  /**
   * POST form fields and resolve with the parsed JSON (or the raw text).
   * null / undefined values are sent as empty strings.
   */
  function post(url, data, headers) {
    const body = new URLSearchParams();
    Object.keys(data).forEach((key) => {
      const value = data[key];
      body.append(key, value === null || value === undefined ? '' : value);
    });

    return fetch(url, { method: 'POST', body: body, headers: headers || {}, credentials: 'same-origin' }).then((res) => res.text().then((text) => {
      if (!res.ok) {
        throw new Error('Request failed (' + res.status + ')');
      }
      try { return JSON.parse(text); } catch (e) { return text; }
    }));
  }

  AIOA.api = {
    post: post,

    /** POST <routeUrl>?action=<action>: the server route (actions: docs/API.md) */
    route(action, data) {
      const headers = AIOA.config.csrfToken ? { 'X-CSRFToken': AIOA.config.csrfToken } : {};
      return post(AIOA.config.routeUrl + '?action=' + encodeURIComponent(action), data || {}, headers);
    }
  };
})(window, document);
