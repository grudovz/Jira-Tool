// Unit tests for email_preview.mjs (no staging calls). Run: node --test "test 1/tests/email_preview.test.mjs"
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { TEMPLATES, parseArgs, buildPreviewBody, localizeOrigin, assetName } from '../email_preview.mjs';

test('defaults: all three templates, two offers', () => {
	const a = parseArgs([]);
	assert.deepEqual(a.templates, ['compact', 'compactextra', 'detailed']);
	assert.deepEqual(a.offers, [2]);
	assert.equal(a.list, false);
});

test('templates and offer counts can be chosen', () => {
	const a = parseArgs(['--templates', 'Detailed,compact', '--offers', '5,6']);
	assert.deepEqual(a.templates, ['detailed', 'compact']);
	assert.deepEqual(a.offers, [5, 6]);
});

test('unknown templates, bad counts and unknown options are refused', () => {
	assert.throws(() => parseArgs(['--templates', 'fancy']), /unknown template/);
	assert.throws(() => parseArgs(['--offers', '11']), /1 to 10/);
	assert.throws(() => parseArgs(['--offers', 'x']), /1 to 10/);
	assert.throws(() => parseArgs(['--nope']), /unknown option/);
	assert.throws(() => parseArgs(['--offers']), /needs a value/);
});

test('template ids match the three templates of the app', () => {
	assert.deepEqual(Object.values(TEMPLATES).map(t => t.id), [
		'ServiceCenterOffersCompact',
		'ServiceCenterOffersCompactExtra',
		'ServiceCenterOffersNew1',
	]);
});

test('preview body lists the offers in order and never sends an email', () => {
	const b = buildPreviewBody({ agentId: 'a1', offerIds: ['o1', 'o2', 'o3'], templateId: 'ServiceCenterOffersCompact' });
	assert.equal(b.offer.agentId, 'a1');
	assert.deepEqual(b.offer.offersOrder, ['o1', 'o2', 'o3']);
	assert.deepEqual(b.offer.relatedOffers.map(o => o.offerId), ['o1', 'o2', 'o3']);
	assert.equal(b.disableSendEmail, true);
	assert.equal(b.emailTemplateId, 'ServiceCenterOffersCompact');
	assert.equal(b.emailData.greeting, 'Sehr geehrte');
	assert.equal(b.emailData.salutation, 'Frau');
	assert.equal(b.lastName, 'Name');
});

test('urls on the staging origin become local files, other urls are left alone', () => {
	const origin = 'https://staging.example.test';
	const html = `<img src="${origin}/images/logo.jpeg"><div style="background:url('${origin}/images/logo.jpeg')"></div><img src="https://cdn.example.test/hotel.jpg">`;
	const { html: out, urls } = localizeOrigin(html, origin);
	assert.deepEqual(urls, [`${origin}/images/logo.jpeg`]);
	assert.ok(!out.includes('staging.example.test'));
	assert.ok(out.includes('https://cdn.example.test/hotel.jpg'));
	assert.equal(out.match(new RegExp(`assets/${assetName(urls[0])}`, 'g')).length, 2);
	assert.match(assetName(urls[0]), /^[0-9a-f]{12}\.jpeg$/);
});
