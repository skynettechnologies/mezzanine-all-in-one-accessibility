/**
 * ---------------------------------------------------------------------------
 * theme-init.js - runs right after the page root is printed, before the first paint
 * ---------------------------------------------------------------------------
 * Applies the light / dark theme to the settings page (the #aioa-root element only,
 * never to <html>, so the rest of the admin is not touched).
 * The page always follows the Django admin theme:
 *   <html data-theme="light|dark"> -> the same theme here, followed live when the admin's
 *                                     theme switch is used
 *   <html data-theme="auto"> or none -> light or dark by the admin page's own background
 */
(function () {
  'use strict';

  var root = document.getElementById('aioa-root');
  if (!root) {
    return;
  }

  // An older version saved its own theme choice here; it is no longer used
  try {
    localStorage.removeItem('aioa-theme');
  } catch (e) {
    // storage is blocked (e.g. private mode)
  }

  // Light or dark, from the real page background (the admin does not always set data-theme,
  // and its page can stay light while the system is dark)
  function pageLooksDark() {
    var m = /rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/.exec(getComputedStyle(document.body).backgroundColor);
    if (!m || (m[4] !== undefined && parseFloat(m[4]) === 0)) {
      return false;
    }
    return (0.299 * m[1] + 0.587 * m[2] + 0.114 * m[3]) < 128;
  }

  function follow() {
    var admin = document.documentElement.getAttribute('data-theme');
    if (admin === 'light' || admin === 'dark') {
      root.setAttribute('data-theme', admin);
    } else {
      root.setAttribute('data-theme', pageLooksDark() ? 'dark' : 'light');
    }
  }

  follow();

  if (window.MutationObserver) {
    new MutationObserver(follow).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  }
})();
