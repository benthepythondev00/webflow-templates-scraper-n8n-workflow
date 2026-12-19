import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'webflow-template-monitor.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Compare template snapshot');
const code = node.parameters.jsCode;

const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'raw-run.json'), 'utf8')
);
assert.equal(realRows.length, 5);

const settings = {
  searchUrls: 'https://webflow.com/templates',
  maxResults: 10,
  includeKeywords: '',
  excludeKeywords: '',
  pricing: 'all',
  minPrice: 0,
  maxPrice: 0,
  retentionDays: 30,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};
const watchKey = 'urls:https://webflow.com/templates|limit:10|pricing:all|min:0|max:0|days:30|kw:|ex:';

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

function rawByKey(rows, key) {
  return rows.find((row) => row.url.endsWith(`/${key}`));
}

// First run: every returned template is new, normalized and stored under the watch scope.
const state = {};
let out = runCode([realRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.price_changed_count, 0);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.complete, true);
assert.equal(out[0].json.subject, 'Webflow templates update: 5 new templates');
assert.equal(out[0].json.watch_key, watchKey);
assert.equal(out[0].json.max_results, 10);
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.deepEqual(
  out[0].json.changes.map((change) => change.template_key),
  [
    'halvie-website-template',
    'harvora-website-template',
    'kryon-website-template',
    'portfolio-starter-website-template',
    'second-unit-website-template',
  ]
);

const halvie = out[0].json.changes[0];
assert.equal(halvie.change_type, 'new');
assert.equal(halvie.name, 'Halvie');
assert.equal(halvie.price_usd, 169);
assert.equal(halvie.is_free, false);
assert.equal(halvie.designer, 'Serevine Studio');
assert.equal(halvie.published_date, '2026-11-29');
assert.equal(halvie.url, 'https://webflow.com/templates/html/halvie-website-template');
assert.equal(halvie.previous_price_usd, null);
assert.equal(halvie.price_change_pct, null);
assert.deepEqual(halvie.previous, {});
assert.ok(halvie.first_seen);
assert.equal(halvie.first_seen, halvie.last_seen);

const portfolio = out[0].json.changes.find((change) => change.template_key === 'portfolio-starter-website-template');
assert.equal(portfolio.name, 'Portfolio Starter');
assert.equal(portfolio.price_usd, 0);
assert.equal(portfolio.is_free, true);
assert.equal(portfolio.designer, '');
assert.equal(portfolio.published_date, '');

const secondUnit = out[0].json.changes.find((change) => change.template_key === 'second-unit-website-template');
assert.equal(secondUnit.name, 'Second Unit');
assert.equal(secondUnit.price_usd, 79);
assert.equal(secondUnit.designer, 'Baroc Creative');
assert.equal(secondUnit.published_date, '2026-11-25');

assert.ok(out[0].json.digest.startsWith('Webflow templates update: 5 new templates\n\n1. [new] Halvie - price: $169.00 | designer: Serevine Studio | published: 2026-11-29'));
assert.ok(out[0].json.digest.includes('https://webflow.com/templates/html/halvie-website-template'));
assert.ok(out[0].json.digest.includes('Data from the Webflow Templates Scraper Actor at run time'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/webflow-templates-scraper'));
assert.equal(Object.keys(state.webflowTemplatesSeen[watchKey]).length, 5);

// Second run with the same rows reports nothing and keeps the snapshot.
out = runCode([realRows], state);
assert.deepEqual(out, []);
assert.equal(Object.keys(state.webflowTemplatesSeen[watchKey]).length, 5);

// A price change is detected with the previous price and signed percentage.
const priceState = {};
runCode([realRows], priceState);
const cheaperRows = structuredClone(realRows);
rawByKey(cheaperRows, 'halvie-website-template').description = 'View detailsHalvie$149 USDSerevine StudioNovember 29, 202616918.07';
out = runCode([cheaperRows], priceState);
assert.equal(out.length, 1);
assert.equal(out[0].json.price_changed_count, 1);
assert.equal(out[0].json.subject, 'Webflow templates update: 1 price change');
const priceChange = out[0].json.changes[0];
assert.equal(priceChange.change_type, 'price_changed');
assert.equal(priceChange.changed_fields, 'price_usd');
assert.equal(priceChange.previous_price_usd, 169);
assert.equal(priceChange.price_usd, 149);
assert.equal(priceChange.price_change_pct, -11.83);
assert.deepEqual(priceChange.previous, { price_usd: 169 });
assert.ok(out[0].json.digest.includes('$169.00 -> $149.00 (-11.8%)'));
assert.equal(priceState.webflowTemplatesSeen[watchKey]['halvie-website-template'].price_usd, 149);

// A free template becoming paid reports a price change with no percentage.
const freeState = {};
runCode([realRows], freeState);
const paidRows = structuredClone(realRows);
rawByKey(paidRows, 'portfolio-starter-website-template').description = 'Portfolio StarterPortfolio$29 USDStudio NineNovember 20, 202629';
out = runCode([paidRows], freeState);
assert.equal(out[0].json.changes[0].change_type, 'price_changed');
assert.equal(out[0].json.changes[0].changed_fields, 'price_usd, is_free');
assert.equal(out[0].json.changes[0].previous_price_usd, 0);
assert.equal(out[0].json.changes[0].price_usd, 29);
assert.equal(out[0].json.changes[0].price_change_pct, null);
assert.ok(out[0].json.digest.includes('$0.00 -> $29.00'));

// A missing template on a complete result becomes removed and leaves the scope.
const removeState = {};
runCode([realRows], removeState);
out = runCode([realRows.slice(0, 3)], removeState);
assert.equal(out.length, 1);
assert.equal(out[0].json.removed_count, 2);
assert.equal(out[0].json.complete, true);
assert.equal(out[0].json.subject, 'Webflow templates update: 2 removed');
assert.ok(out[0].json.changes.every((change) => change.change_type === 'removed'));
assert.deepEqual(
  out[0].json.changes.map((change) => change.template_key).sort(),
  ['harvora-website-template', 'second-unit-website-template']
);
assert.ok(out[0].json.digest.includes('[removed]'));
assert.ok(out[0].json.digest.includes('https://webflow.com/templates/html/harvora-website-template'));
assert.equal(Object.keys(removeState.webflowTemplatesSeen[watchKey]).length, 3);

// A capped run never reports removals, even when fewer rows come back later.
const cappedState = {};
const cappedConfig = { ...settings, maxResults: 2 };
const cappedKey = 'urls:https://webflow.com/templates|limit:2|pricing:all|min:0|max:0|days:30|kw:|ex:';
out = runCode([realRows], cappedState, cappedConfig);
assert.equal(out[0].json.complete, false);
assert.equal(out[0].json.new_count, 5);
out = runCode([realRows.slice(0, 2)], cappedState, cappedConfig);
assert.deepEqual(out, []);
assert.equal(Object.keys(cappedState.webflowTemplatesSeen[cappedKey]).length, 5);

// A full page equal to maxResults is treated as capped.
const equalState = {};
const equalConfig = { ...settings, maxResults: 5 };
out = runCode([realRows], equalState, equalConfig);
assert.equal(out[0].json.max_results, 5);
assert.equal(out[0].json.complete, false);

// Local keyword, pricing and price-range filters.
const keywordState = {};
out = runCode([realRows], keywordState, { ...settings, includeKeywords: 'studio' });
assert.equal(out[0].json.new_count, 2);
assert.equal(out[0].json.watch_key, 'urls:https://webflow.com/templates|limit:10|pricing:all|min:0|max:0|days:30|kw:studio|ex:');

const excludeState = {};
out = runCode([realRows], excludeState, { ...settings, excludeKeywords: 'kitpro' });
assert.equal(out[0].json.new_count, 4);
assert.equal(out[0].json.watch_key, 'urls:https://webflow.com/templates|limit:10|pricing:all|min:0|max:0|days:30|kw:|ex:kitpro');

const freeOnlyState = {};
out = runCode([realRows], freeOnlyState, { ...settings, pricing: 'free' });
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.changes[0].price_usd, 0);

const paidState = {};
out = runCode([realRows], paidState, { ...settings, pricing: 'paid' });
assert.equal(out[0].json.new_count, 4);

const rangeState = {};
out = runCode([realRows], rangeState, { ...settings, minPrice: 50, maxPrice: 100 });
assert.equal(out[0].json.new_count, 2);
assert.deepEqual(
  out[0].json.changes.map((change) => change.template_key),
  ['harvora-website-template', 'second-unit-website-template']
);

// Two watch URLs require rows for each; a missing URL is incomplete and reports no removals.
const multiConfig = {
  ...settings,
  searchUrls: 'https://webflow.com/templates\nhttps://webflow.com/templates/category/portfolio',
};
const multiState = {};
out = runCode([realRows], multiState, multiConfig);
assert.equal(out[0].json.complete, false);
assert.equal(out[0].json.watch_key, 'urls:https://webflow.com/templates,https://webflow.com/templates/category/portfolio|limit:10|pricing:all|min:0|max:0|days:30|kw:|ex:');

// A no_results marker or empty response reports nothing and keeps the snapshot.
const markerState = {};
runCode([realRows], markerState);
out = runCode([[{ status: 'no_results' }]], markerState);
assert.deepEqual(out, []);
out = runCode([], markerState);
assert.deepEqual(out, []);
assert.equal(Object.keys(markerState.webflowTemplatesSeen[watchKey]).length, 5);

// retentionDays prunes old snapshot entries on runs that are not complete.
const pruneState = {
  webflowTemplatesSeen: {
    [watchKey]: {
      'old-website-template': { template_key: 'old-website-template', name: 'Old', last_seen: '2020-01-01T00:00:00Z' },
    },
  },
};
const pruneConfig = { ...settings, maxResults: 2, retentionDays: 30 };
const pruneKey = 'urls:https://webflow.com/templates|limit:2|pricing:all|min:0|max:0|days:30|kw:|ex:';
out = runCode([realRows], pruneState, pruneConfig);
assert.equal(out[0].json.complete, false);
assert.equal(pruneState.webflowTemplatesSeen[pruneKey]['old-website-template'], undefined);
assert.equal(Object.keys(pruneState.webflowTemplatesSeen[pruneKey]).length, 5);

// URL normalization, filter order and case do not change the watch key.
const scopeState = {};
out = runCode([realRows], scopeState, { ...settings, searchUrls: '  HTTPS://Webflow.com/templates/?ref=x  ' });
assert.equal(out[0].json.watch_key, watchKey);
out = runCode([realRows], scopeState, { ...settings, includeKeywords: 'Studio, Halvie' });
const studioKey = 'urls:https://webflow.com/templates|limit:10|pricing:all|min:0|max:0|days:30|kw:halvie,studio|ex:';
assert.equal(out[0].json.watch_key, studioKey);
out = runCode([realRows], scopeState, { ...settings, includeKeywords: 'halvie; studio' });
assert.deepEqual(out, []);

// Defaults and validation match the HTTP node expression.
const defaultState = {};
out = runCode([realRows], defaultState, { ...settings, maxResults: undefined });
assert.equal(out[0].json.max_results, 10);
assert.equal(out[0].json.watch_key, watchKey);
assert.throws(() => runCode([realRows], {}, { ...settings, maxResults: 0 }), /maxResults/);
assert.throws(() => runCode([realRows], {}, { ...settings, maxResults: 1001 }), /maxResults/);
assert.throws(() => runCode([realRows], {}, { ...settings, maxResults: 'ten' }), /maxResults/);
assert.throws(() => runCode([realRows], {}, { ...settings, pricing: 'cheap' }), /pricing must be/);
assert.throws(() => runCode([realRows], {}, { ...settings, minPrice: 50, maxPrice: 10 }), /minPrice cannot be greater than maxPrice/);
assert.throws(() => runCode([realRows], {}, { ...settings, retentionDays: -1 }), /retentionDays/);
assert.throws(() => runCode([realRows], {}, { ...settings, includeKeywords: 'x'.repeat(81) }), /includeKeywords/);
assert.throws(() => runCode([realRows], {}, { ...settings, includeKeywords: Array.from({ length: 21 }, (_, i) => 'kw' + i).join(',') }), /includeKeywords/);
assert.throws(() => runCode([realRows], {}, { ...settings, searchUrls: 'webflow.com/templates' }), /http/);

// Pluralization of a mixed change set.
const mixedState = {};
runCode([realRows], mixedState);
const mixedRows = structuredClone(realRows);
rawByKey(mixedRows, 'halvie-website-template').description = 'View detailsHalvie$149 USDSerevine StudioNovember 29, 202616918.07';
rawByKey(mixedRows, 'kryon-website-template').description = 'View detailsKryon$39 USDKitpro StudioNovember 29, 202616918.07';
out = runCode([mixedRows.slice(0, 4)], mixedState);
assert.equal(out[0].json.price_changed_count, 2);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'Webflow templates update: 2 price changes, 1 removed');

console.log('workflow code harness: all checks passed');
