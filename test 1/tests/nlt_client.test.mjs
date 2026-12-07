// Unit tests for nlt_client.mjs (no NLT calls). Run: node --test "test 1/tests/nlt_client.test.mjs"
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { assertReadOnly, writeOperations, indexSchema, findPaths, buildSelection, leaves, display } from '../nlt_client.mjs';

test('queries pass the read-only guard', () => {
	assert.doesNotThrow(() => assertReadOnly('{ packageOffers(limit: 1) { id } }'));
	assert.doesNotThrow(() => assertReadOnly('query Q { tourOperators { code } }'));
});

test('the allowed check mutation passes, with arguments, aliases and fragments', () => {
	const q = `mutation ($id: String!) {
		check: checkBookingOfferAnonymous(checkBookingOfferRequest: { offerId: $id, meta: { target: PRODUCTION } }) {
			bookingData { bookingOffer { ... on PackageOffer { offerTourOperator { ...T } } } }
		}
	}
	fragment T on OfferTourOperator { marketingCode }`;
	assert.deepEqual(writeOperations(q).map(o => o.field), ['checkBookingOfferAnonymous']);
	assert.doesNotThrow(() => assertReadOnly(q));
});

test('other mutations are refused', () => {
	assert.throws(() => assertReadOnly('mutation { bookOffer(input: {}) { id } }'), /bookOffer/);
	assert.throws(() => assertReadOnly('mutation { checkBookingOfferAnonymous(x: 1) { a } cancelBooking(id: "1") { ok } }'), /cancelBooking/);
	assert.throws(() => assertReadOnly('mutation { ...Root }'), /Refused/);
	assert.throws(() => assertReadOnly('subscription { packageOffers { id } }'), /Subscriptions/);
});

test('mutation keywords inside strings and comments are ignored', () => {
	assert.doesNotThrow(() => assertReadOnly('# mutation { bookOffer }\n{ search(q: "mutation { bookOffer }") { id } }'));
});

const scalar = name => ({ kind: 'SCALAR', name });
const obj = name => ({ kind: 'OBJECT', name });
const nonNull = t => ({ kind: 'NON_NULL', name: null, ofType: t });
const schema = indexSchema({
	queryType: { name: 'Query' },
	mutationType: null,
	types: [
		{ kind: 'OBJECT', name: 'Query', fields: [{ name: 'offer', args: [], type: { kind: 'UNION', name: 'Offer' } }] },
		{ kind: 'UNION', name: 'Offer', possibleTypes: [{ name: 'Hotel' }, { name: 'Package' }] },
		{ kind: 'OBJECT', name: 'Hotel', fields: [{ name: 'operator', args: [], type: obj('Operator') }] },
		{ kind: 'OBJECT', name: 'Package', fields: [{ name: 'price', args: [], type: scalar('Int') }] },
		{ kind: 'OBJECT', name: 'Operator', fields: [
			{ name: 'name', args: [], type: scalar('String') },
			{ name: 'logo', args: [{ name: 'size', type: nonNull(scalar('Int')) }], type: scalar('String') },
			{ name: 'old', args: [], isDeprecated: true, type: scalar('String') },
			{ name: 'parent', args: [], type: obj('Operator') },
		] },
		scalar('Int'),
		scalar('String'),
	],
});

test('paths step through unions', () => {
	assert.deepEqual(findPaths(schema, 'Operator'), ['Query → offer → ... on Hotel → operator']);
});

test('selection skips required-argument, deprecated and cyclic fields', () => {
	assert.equal(buildSelection(schema, 'Operator', 3), '  name');
	const sel = buildSelection(schema, 'Offer', 3);
	assert.match(sel, /\.\.\. on Hotel \{\n\s+operator \{\n\s+name/);
	assert.match(sel, /\.\.\. on Package \{\n\s+price/);
});

test('leaves list every value with its path', () => {
	assert.deepEqual(leaves({ a: { b: '', c: [1, null] }, d: [] }), [['a.b', ''], ['a.c[0]', 1], ['a.c[1]', null], ['d', '[]']]);
	assert.equal(display(''), '""');
	assert.equal(display(null), 'null');
});
