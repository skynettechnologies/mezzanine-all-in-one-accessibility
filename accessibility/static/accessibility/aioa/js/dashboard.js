/**
 * ---------------------------------------------------------------------------
 * dashboard.js - "Dashboard" (paid plan) and "Renew Plan" (expired paid plan) buttons
 * ---------------------------------------------------------------------------
 * The dashboard sign-in link ("manage_domain" from check-website) is asked for only
 * when the button is clicked, never when the page loads. A new tab is opened inside
 * the click, so popup blockers allow it:
 *   server versions  (AIOA.config.dashboardUrl set) the tab opens
 *                    route?action=openDashboard&url=<domain>; the server asks check-website
 *                    and redirects the tab (302) to the link, or shows an error page there.
 *                    The link never reaches this page's JavaScript.
 *   HTML version     (no server, dashboardUrl empty) the tab shows "Opening…" while
 *                    route.js asks check-website (getDashboardLink), then goes to the link.
 * When the browser blocks the new tab anyway, a toast offers a link to open it.
 */
(function (AIOA, window) {
  'use strict';

  const { $$ } = AIOA.util;

  /** Point a tab at a URL; when the browser blocked the tab, offer the URL in a toast */
  function openIn(win, url) {
    if (win && !win.closed) {
      win.opener = null;
      win.location.href = url;
    } else {
      AIOA.ui.toast('success', 'Your dashboard is ready to open', 'Your browser blocked the new tab.', { href: url, label: 'Open dashboard' });
    }
  }

  function showError(err) {
    const reason = err instanceof TypeError ? 'Please check your connection.' : (err && err.message) || '';
    AIOA.ui.toast('error', 'Could not open the dashboard', (reason ? reason + ' ' : '') + 'Please try again.');
  }

  /** Server versions: the route URL that redirects to the sign-in link of the website shown */
  function redirectUrl() {
    const base = AIOA.config.dashboardUrl;
    const url = base + (base.includes('?') ? '&' : '?') + 'url=' + encodeURIComponent(AIOA.state.activeDomain);
    return new URL(url, window.location.href).href;
  }

  /** HTML version: ask for the link now and point the tab (opened in the click) at it */
  function openWithLink(button) {
    const win = window.open('', '_blank');
    if (win) {
      try {
        win.document.title = 'Opening dashboard…';
        win.document.body.style.cssText = 'font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;color:#420083';
        win.document.body.textContent = 'Opening your All in One Accessibility dashboard…';
      } catch (e) { /* the new tab is not scriptable, the link still works */ }
    }
    AIOA.ui.setBusy(button, true, 'Opening…');

    AIOA.api.route('getDashboardLink', { url: AIOA.state.activeDomain })
      .then((result) => {
        const link = result && result.link;
        // Only ever open an https link
        if (!link || !/^https:\/\//i.test(link)) {
          throw new Error((result && result.error) || 'Unable to load the dashboard link.');
        }
        openIn(win, link);
      })
      .catch((err) => {
        if (win && !win.closed) {
          win.close();
        }
        showError(err);
      })
      .finally(() => AIOA.ui.setBusy(button, false));
  }

  function openDashboard(button) {
    if (AIOA.config.dashboardUrl) {
      openIn(window.open('', '_blank'), redirectUrl());
    } else {
      openWithLink(button);
    }
  }

  $$('[data-aioa-dashboard]').forEach((button) => {
    button.addEventListener('click', () => openDashboard(button));
  });
})(window.AIOA, window);
