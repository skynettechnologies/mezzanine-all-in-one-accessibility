/**
 * ---------------------------------------------------------------------------
 * plan.js - what is shown above the settings, and the tabs for the plan
 * ---------------------------------------------------------------------------
 *   free plan  -> "Upgrade to Paid Plan" banner   (#free_plan_upgrade_block); its links
 *                 carry the website, email and name (upgradeLinks)
 *   paid plan  -> paid card with "Dashboard"      (#paid_plan_block)
 *   expired paid plan (plan_expired, from check-website) -> shown like the free plan,
 *                 with "Paid plan expired" texts on the banner and the lock cards. Their
 *                 "Upgrade to Paid Plan" trial links are replaced by "Renew Plan" buttons
 *                 ([data-renew]), which open the dashboard signed in (dashboard.js), where
 *                 the plan is renewed
 * plus the "Widget installed on <domain>" line.
 * Tabs (AIOA.tabs.setPlan): a paid plan starts with Accessibility Score;
 * on the free plan Paid Features and Accessibility Score are locked.
 */
(function (AIOA, document) {
  'use strict';

  const { $, $$ } = AIOA.util;
  const state = AIOA.state;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  /**
   * "Upgrade to Paid Plan" links (the banner and the lock overlays, [data-upgrade-link]):
   * add what the trial form can fill in, for example
   *   …/trial-subscription?website=example.com&email=dev@example.com&first_name=Jane&last_name=Doe
   * website is the website shown, email the admin's email (only a valid one), first_name the
   * first word of the admin's name and last_name the rest. Empty values are left out.
   */
  function upgradeLinks() {
    const name = String(AIOA.boot.name || '').trim().split(/\s+/).filter(Boolean);
    const email = String(AIOA.boot.email || '').trim();
    const query = [
      ['website', state.activeDomain],
      ['email', EMAIL_RE.test(email) ? email : ''],
      ['first_name', name[0] || ''],
      ['last_name', name.slice(1).join(' ')]
    ]
      .filter((pair) => pair[1] !== '')
      .map((pair) => pair[0] + '=' + encodeURIComponent(pair[1]).replace(/%40/g, '@'))
      .join('&');

    if (query) {
      $$('a[data-upgrade-link]').forEach((link) => {
        const base = link.getAttribute('href');
        link.setAttribute('href', base + (base.includes('?') ? '&' : '?') + query);
      });
    }
  }

  upgradeLinks();

  /**
   * Texts of an expired paid plan on the upgrade banner and the lock cards ([selector, html]).
   * The free plan texts come from the markup and are kept in data-free-text.
   * An expired plan also shows "Renew Plan" ([data-renew]) instead of the trial links ([data-upgrade-link]).
   */
  const EXPIRED_TEXTS = [
    ['#free_plan_upgrade_block .aioa-upgrade-tag', '<i aria-hidden="true"></i>Paid plan expired'],
    ['#upgrade-title', 'Your paid plan has expired'],
    ['#free_plan_upgrade_block .aioa-upgrade-intro > p:not(.aioa-upgrade-tag)', 'Renew your plan to unlock <strong>100+ Premium Accessibility Features</strong> again. Paid Features and Accessibility Score are locked until then.'],
    ['#free_plan_upgrade_block .aioa-upgrade-cta small', 'Renew from your dashboard'],
    ['.aioa-lock-text', 'Your paid plan has expired. Renew it to view all 100+ features again.']
  ];

  /** Expired paid plan texts on (true) or the free plan texts back (false) */
  function expiredTexts(expired) {
    EXPIRED_TEXTS.forEach(([selector, html]) => {
      $$(selector).forEach((element) => {
        if (element.dataset.freeText === undefined) {
          element.dataset.freeText = element.innerHTML;
        }
        element.innerHTML = expired ? html : element.dataset.freeText;
      });
    });
    $$('#free_plan_upgrade_block .aioa-upgrade-tag').forEach((element) => {
      element.classList.toggle('is-expired', expired);
    });
    $$('[data-upgrade-link]').forEach((element) => {
      element.hidden = expired;
    });
    $$('[data-renew]').forEach((element) => {
      element.hidden = !expired;
    });
  }

  AIOA.plan = {
    /**
     * @param {number|string} is_free_widget from the widget settings response: 1 = free plan, anything else = paid plan
     * @param {boolean} plan_expired from fetchWidgetSettings: true when check-website says the paid plan expired.
     *   widget-settings still sends is_free_widget = 0 then, so an expired plan is shown like the free plan
     *   (upgrade banner, paid tabs locked, Paid Features not saved), with the expired texts.
     */
    render(is_free_widget, plan_expired) {
      state.planExpired = [true, 1, '1', 'true'].includes(plan_expired);
      state.isPaid = parseInt(is_free_widget, 10) !== 1 && !state.planExpired;

      $('#free_plan_upgrade_block').hidden = state.isPaid;
      $('#paid_plan_block').hidden = !state.isPaid;
      expiredTexts(state.planExpired);
      AIOA.tabs.setPlan(state.isPaid);

      const domain = document.createElement('strong');
      domain.textContent = state.activeDomain;
      $('#site-text').replaceChildren('Widget installed on ', domain);
    }
  };
})(window.AIOA, document);
