// Unit tests for yopass_link.mjs (no Yopass calls). Run: node --test "test 1/tests/yopass_link.test.mjs"
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseArgs, generateKey, buildLink, envValue, encrypt, decrypt } from '../yopass_link.mjs';

test('defaults: stdin, one week', () => {
	assert.deepEqual(parseArgs([]), { env: null, file: null, expires: '1w' });
});

test('source and lifetime can be chosen', () => {
	assert.deepEqual(parseArgs(['--env', 'MIDOCO_PASSWORD', '--expires', '1h']), { env: 'MIDOCO_PASSWORD', file: null, expires: '1h' });
});

test('unknown options, missing values, two sources and other lifetimes are refused', () => {
	assert.throws(() => parseArgs(['--secret', 'x']), /unknown option/);
	assert.throws(() => parseArgs(['--env']), /needs a value/);
	assert.throws(() => parseArgs(['--env', 'A', '--file', 'b']), /not both/);
	assert.throws(() => parseArgs(['--expires', '2d']), /must be one of/);
});

test('keys are 22 letters or digits and differ each time', () => {
	const key = generateKey();
	assert.match(key, /^[A-Za-z0-9]{22}$/);
	assert.notEqual(key, generateKey());
});

test('link has the secret ID and key after #/s/', () => {
	assert.equal(buildLink('https://yopass.example/', 'ab-12', 'KEY'), 'https://yopass.example/#/s/ab-12/KEY');
	assert.throws(() => buildLink('https://yopass.example', '../x', 'KEY'), /unexpected secret ID/);
});

test('.env values are read without quotes', () => {
	const text = 'A=1\r\nYOPASS_URL="https://yopass.example"\nB=\'p=w\'\n';
	assert.equal(envValue(text, 'YOPASS_URL'), 'https://yopass.example');
	assert.equal(envValue(text, 'B'), 'p=w');
	assert.equal(envValue(text, 'C'), undefined);
});

test('encrypted text decrypts with the same key only', async () => {
	const armored = await encrypt('s3cret pässword', 'KEY1');
	assert.match(armored, /BEGIN PGP MESSAGE/);
	assert.doesNotMatch(armored, /s3cret/);
	assert.equal(await decrypt(armored, 'KEY1'), 's3cret pässword');
	await assert.rejects(decrypt(armored, 'KEY2'));
});
