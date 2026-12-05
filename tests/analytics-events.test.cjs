const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const script = readFileSync(join(__dirname, '../dist/analytics-events.js'), 'utf8');

function openPage(path, prepare = () => {}) {
  const events = [];
  const parameters = [];
  const listeners = new Map();
  const window = {
    location: new URL(path, 'https://maker-career-lab.com/'),
    __mclGa4NewDestinationConfigured: true,
    gtag(command, name, params) {
      if (command === 'event') {
        events.push(name);
        parameters.push(JSON.parse(JSON.stringify(params)));
      }
    },
  };
  const document = {
    readyState: 'interactive',
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: (name, listener) => listeners.set(name, listener),
    removeEventListener: (name) => listeners.delete(name),
  };
  prepare(window, document);
  runInNewContext(script, { document, URL, window });
  return { events, parameters, listeners, window };
}

test('data load check waits for deferred company data', () => {
  const page = openPage('/company-check');
  assert.deepEqual(page.events, []);
  page.window.MCL_COMPANIES = [{}];
  page.listeners.get('DOMContentLoaded')();
  assert.deepEqual(page.events, []);
});

test('nonproduction and unconfigured preview cannot queue events', () => {
  const preview = openPage('/articles/example', (window) => {
    window.__mclGa4NewDestinationConfigured = false;
  });
  const alias = openPage('https://mcl-preview.example.com/articles/example');
  for (const page of [preview, alias]) {
    click(page, 'https://px.a8.net/svt/ejp?a8mat=4BEHXF+78RXAA+test', null, 'article');
    assert.deepEqual(page.events, []);
  }
});

test('inline view observes the banner, needs a loaded image and uninterrupted foreground time', () => {
  const timers = new Map();
  const listeners = new Map();
  const banner = {
    complete: true, naturalWidth: 0,
    addEventListener: (name, f) => listeners.set(name, f),
    removeEventListener: (name) => listeners.delete(name),
  };
  const slot = { getAttribute: (name) => ({
    'data-mcl-affiliate-program': 'onecareer', 'data-mcl-affiliate-creative': 'a8_014',
  })[name] };
  const link = {
    href: 'https://px.a8.net/svt/ejp?a8mat=4BEHXF+78RXAA+test',
    querySelector: () => banner,
    closest: (selector) => selector === 'article' ? {} : selector === '[data-mcl-affiliate-creative]' ? slot : null,
  };
  let intersect;
  let disconnected = false;
  let visibility;
  const page = openPage('/articles/example.html', (window, document) => {
    visibility = document;
    document.visibilityState = 'visible';
    document.querySelector = (selector) => selector.startsWith('article [data-') ? link : null;
    window.IntersectionObserver = class {
      constructor(callback, options) {
        intersect = (ratio) => callback([{ intersectionRatio: ratio }]);
        assert.equal(options.threshold, 0.5);
      }
      observe(target) { assert.equal(target, banner); }
      unobserve() {}
      disconnect() { disconnected = true; }
    };
    window.setTimeout = (callback, delay) => {
      assert.equal(delay, 1000);
      timers.set(1, callback);
      return 1;
    };
    window.clearTimeout = (handle) => timers.delete(handle);
  });
  intersect(0.6);
  assert.equal(timers.size, 0);
  banner.naturalWidth = 300;
  listeners.get('load')();
  intersect(0.49);
  assert.equal(timers.size, 0);
  intersect(0.5);
  visibility.visibilityState = 'hidden';
  page.listeners.get('visibilitychange')();
  assert.equal(timers.size, 0);
  visibility.visibilityState = 'visible';
  page.listeners.get('visibilitychange')();
  assert.equal(timers.size, 0);
  intersect(0.6);
  timers.get(1)();
  intersect(0.8);
  assert.equal(disconnected, true);
  assert.deepEqual(page.events, ['affiliate_view']);
  assert.deepEqual(page.parameters[0], {
    affiliate_network: 'a8', affiliate_program: 'onecareer', affiliate_placement: 'article_inline',
    affiliate_creative_id: 'a8_014', source_page: '/articles/example',
  });
});

function click(page, href, cta = null, placement = null) {
  const link = {
    getAttribute: (attr) => ({ href, 'data-mcl-cta': cta })[attr],
    closest: (selector) => selector === placement ? link : null,
  };
  page.listeners.get('click')({
    target: { closest: (selector) => selector === 'a[href]' ? link : null },
  });
}

test('phase 1 CTA classifications are allowlisted and do not pass query strings', () => {
  const path = '/articles/production-management-career';
  const page = openPage(path + '?private=input');
  click(page, '../company-check', 'compare_tool');
  click(page, 'manufacturer-engineer-agent-selection#mcl-makersjob', 'service_guide');
  click(page, 'https://example.test/articles/manufacturer-engineer-agent-selection', 'service_guide');
  assert.deepEqual(page.events, [
    'company_compare_link_click', 'mcl_article_to_tool_click', 'mcl_funnel_action',
  ]);
  assert.deepEqual(page.parameters, [
    { source_page: path, cta_type: 'compare_tool' },
    { source_page: path, cta_type: 'compare_tool' },
    { source_page: path, cta_type: 'service_guide', content_group: 'career_decision',
      funnel_action: 'phase1_service_guide' },
  ]);
});

test('affiliate click records only the program and fixed placement, once', () => {
  const url = 'https://px.a8.net/svt/ejp?a8mat=4BEHXF+78RXAA+test';
  for (const [path, selector, placement] of [
    ['/company-check', null, 'compare_page'],
    ['/articles/agent-guide', 'article', 'article_inline'],
    ['/articles/it-scm-career', '#mcl-onecareer-floating', 'floating'],
  ]) {
    const page = openPage(path);
    click(page, url, null, selector);
    assert.deepEqual(page.events, ['affiliate_click']);
    assert.deepEqual(page.parameters, [{
      affiliate_network: 'a8', affiliate_program: 'onecareer',
      affiliate_placement: placement, source_page: path,
    }]);
  }
});

test('a failed company data load still emits an error', () => {
  const page = openPage('/company-check');
  page.listeners.get('DOMContentLoaded')?.();
  assert.deepEqual(page.events, ['mcl_data_load_error']);
});

test('saved-comparison events carry just the static tool name and require the tool path', () => {
  const page = openPage('/company-check?input=synthetic');
  const handler = page.listeners.get('mcl:compare-saved-action');
  for (const detail of ['save', 'open', 'restore', 'remove']) handler({ detail });
  handler({ detail: { action: 'save', issuer: 'synthetic' } });
  handler({ detail: 'synthetic' });
  assert.deepEqual(page.events, [
    'company_comparison_save', 'company_watchlist_open', 'company_comparison_restore', 'company_watchlist_remove',
  ]);
  assert.deepEqual(page.parameters, Array.from({ length: 4 }, () => ({ tool: 'company_check' })));
  const elsewhere = openPage('/articles/manufacturer-salary-10m-career');
  elsewhere.listeners.get('mcl:compare-saved-action')({ detail: 'save' });
  assert.deepEqual(elsewhere.events, []);
});

test('related article click counts one internal navigation and omits query strings', () => {
  const page = openPage('/articles/quality-assurance-career?query=synthetic');
  click(page, '/articles/procurement-career?input=synthetic#work', 'article_related');
  click(page, '/articles/quality-assurance-career#work', 'article_related');
  click(page, 'https://example.test/articles/procurement-career', 'article_related');
  click(page, '/articles/procurement-career');
  assert.deepEqual(page.events, ['mcl_article_related_click']);
  assert.deepEqual(page.parameters, [{
    source_page: '/articles/quality-assurance-career', target_article: '/articles/procurement-career',
  }]);
});

test('article-to-tool click counts only article sources', () => {
  for (const [source, target, isArticle] of [
    ['/', '/company-check', false],
    ['/about', '/company-check', false],
    ['/articles/manufacturer-career-checklist', '/company-check', true],
    ['/salary-market', '/company-check', true],
    ['/maker-career-lab/articles/salary-market.html', '../company-check.html', true],
    ['/maker-career-lab/salary-market.html', 'company-check.html', true],
  ]) {
    const page = openPage(source);
    page.listeners.get('click')({
      target: { closest: (selector) => selector === 'a[href]' ? { getAttribute: () => target } : null },
    });
    const expected = ['company_compare_link_click'];
    if (isArticle) expected.push('mcl_article_to_tool_click');
    assert.deepEqual(page.events, expected, source);
  }
});
