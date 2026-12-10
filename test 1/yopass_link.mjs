// Yopass helper: turns a password or other secret into a one-time Yopass link, so it never has to be
// pasted into JIRA, Teams or a message.
// Works like the Yopass web page: the secret is encrypted here with OpenPGP under a random key, only the
// encrypted text is sent to the server, and the key is only in the link (after the #, which browsers
// never send to the server). The link stops working after the first view or when it expires.
//
// Usage: node --use-system-ca "test 1/yopass_link.mjs" [options] < secret.txt
//   (no source option)     read the secret from stdin
//   --env NAME             use the value of NAME in test 1/.env, so the secret never appears in the chat
//   --file PATH            use the contents of a file
//   --expires 1h|1d|1w     how long the link works if nobody opens it (default: 1w)
//
// The Yopass address is YOPASS_URL in test 1/.env (internal host, the repo is public).
// Prints only the link, never the secret.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import * as openpgp from 'openpgp';

const HERE = path.dirname(fileURLToPath(import.meta.url));

// The three lifetimes the Yopass page offers (custom lifetimes are switched off on our instance).
export const EXPIRES = { '1h': 3600, '1d': 86400, '1w': 604800 };

const KEY_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

export function parseArgs(argv) {
	const args = { env: null, file: null, expires: '1w' };
	for (let i = 0; i < argv.length; i++) {
		const opt = argv[i];
		const value = argv[i + 1];
		if (!['--env', '--file', '--expires'].includes(opt)) throw new Error(`unknown option ${opt}`);
		if (value === undefined || value.startsWith('--')) throw new Error(`${opt} needs a value`);
		args[opt.slice(2)] = value;
		i++;
	}
	if (args.env && args.file) throw new Error('use either --env or --file, not both');
	if (!(args.expires in EXPIRES)) throw new Error(`--expires must be one of ${Object.keys(EXPIRES).join(', ')}`);
	return args;
}

// Same key as the Yopass page makes: 22 characters from A-Z, a-z, 0-9.
export function generateKey() {
	let key = '';
	for (let i = 0; i < 22; i++) key += KEY_ALPHABET[crypto.randomInt(KEY_ALPHABET.length)];
	return key;
}

export function buildLink(baseUrl, id, key) {
	if (!/^[a-zA-Z0-9-]+$/.test(id)) throw new Error('Yopass returned an unexpected secret ID');
	return `${baseUrl.replace(/\/$/, '')}/#/s/${id}/${key}`;
}

// Value of NAME in a .env file's text, without surrounding quotes.
export function envValue(text, name) {
	const line = text.split(/\r?\n/).find(l => l.startsWith(`${name}=`));
	if (line === undefined) return undefined;
	return line.slice(name.length + 1).trim().replace(/^(["'])(.*)\1$/, '$2');
}

// Same settings as the Yopass page (AEAD with GCM), so its page can decrypt what this makes.
export async function encrypt(secret, key) {
	return openpgp.encrypt({
		message: await openpgp.createMessage({ text: secret }),
		passwords: [key],
		config: { aeadProtect: true, preferredAEADAlgorithm: openpgp.enums.aead.gcm },
	});
}

export async function decrypt(armored, key) {
	const { data } = await openpgp.decrypt({
		message: await openpgp.readMessage({ armoredMessage: armored }),
		passwords: [key],
	});
	return data;
}

function readSecret(args, envText) {
	let secret;
	if (args.env) {
		secret = envValue(envText, args.env);
		if (secret === undefined) throw new Error(`${args.env} is missing from test 1/.env`);
	} else if (args.file) {
		secret = fs.readFileSync(args.file, 'utf8');
	} else {
		secret = fs.readFileSync(0, 'utf8');
	}
	secret = secret.replace(/\r?\n$/, '');
	if (!secret) throw new Error('the secret is empty');
	return secret;
}

async function main() {
	const args = parseArgs(process.argv.slice(2));
	const envText = fs.readFileSync(path.join(HERE, '.env'), 'utf8');
	const baseUrl = envValue(envText, 'YOPASS_URL');
	if (!baseUrl) throw new Error('YOPASS_URL is missing from test 1/.env');
	const secret = readSecret(args, envText);

	const key = generateKey();
	const res = await fetch(`${baseUrl.replace(/\/$/, '')}/create/secret`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ expiration: EXPIRES[args.expires], message: await encrypt(secret, key), one_time: true }),
	});
	const body = await res.json().catch(() => null);
	if (!res.ok || !body?.message) throw new Error(`Yopass refused the secret: HTTP ${res.status}`);
	console.log(buildLink(baseUrl, body.message, key));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	main().catch(e => {
		console.error(`Error: ${e.message}`);
		process.exit(1);
	});
}
