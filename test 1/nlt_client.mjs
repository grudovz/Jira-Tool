// NLT (Amadeus Leisure GraphQL) helper for the /nlt skill.
// Signs in to the NLT playground with the credentials in test 1/.env (no browser) and
// sends every request with the two licence headers.
//
// Usage: node --use-system-ca "test 1/nlt_client.mjs" <command> [args]
//   schema [--refresh]                 download the live schema (cached for 7 days)
//   find <regex> [--desc]              types and fields whose name (or description) matches
//   type <Type> [<Type> ...]           fields of a type, and which fields return it
//   paths <Type> [--max N]             how to reach a type from a Query/Mutation root field
//   select <Type> [--depth N]          selection set of every field of a type, to paste into a query
//   offers [--type package|hotel] [--brand A,B] [--from D] [--to D] [--per-brand N]
//                                      fresh offer IDs, saved to temp/nlt/offers.json
//   run <query.graphql> [vars.json]    run one query, print the JSON response
//   sample <query.graphql> [--offers file] [--out file]
//                                      run a query with $offerId once per saved offer, print the
//                                      value of every field per tour operator
//
// Never prints credentials, cookies or hosts. Mutations are refused unless they are known
// read-only checks (ALLOWED_MUTATIONS), so nothing is booked, changed or cancelled.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.join(HERE, 'temp', 'nlt');
const SCHEMA_FILE = path.join(OUT_DIR, 'schema.json');
const OFFERS_FILE = path.join(OUT_DIR, 'offers.json');
const SCHEMA_MAX_AGE_DAYS = 7;

// Read-only availability/price checks. Add one only after the user agrees it can't book,
// change, cancel or pay for anything.
export const ALLOWED_MUTATIONS = ['checkBookingOfferAnonymous'];

// ---------- environment ----------

function readEnv() {
	const env = Object.fromEntries(
		fs.readFileSync(path.join(HERE, '.env'), 'utf8').split(/\r?\n/)
			.map(l => l.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$/))
			.filter(Boolean)
			.map(m => [m[1], m[2].replace(/^(['"])(.*)\1$/, '$2')]),
	);
	for (const k of ['NLT_PLAYGROUND_URL', 'NLT_PLAYGROUND_USER', 'NLT_PLAYGROUND_PASSWORD', 'NLT_PRODUCT_LICENSEID', 'NLT_PRODUCT_LICENSEEID']) {
		if (!env[k]) throw new Error(`Missing ${k} in test 1/.env`);
	}
	return env;
}

// ---------- session: sign-in and requests ----------

class Session {
	constructor(env) {
		this.env = env;
		// Accepts the playground address or the sign-in page address (whose redirect_uri is the playground)
		const configured = new URL(env.NLT_PLAYGROUND_URL);
		this.playground = new URL(configured.searchParams.get('redirect_uri') ?? configured.href);
		this.jar = new Map();
		this.signedIn = false;
	}

	mask(url) {
		const u = new URL(url);
		return `<${u.host === this.playground.host ? 'playground' : 'auth'}>${u.pathname}`;
	}

	async request(url, init = {}) {
		const host = new URL(url).host;
		const cookies = this.jar.get(host) ?? new Map();
		const cookie = [...cookies].map(([k, v]) => `${k}=${v}`).join('; ');
		const res = await fetch(url, { ...init, redirect: 'manual', headers: { ...init.headers, cookie } });
		for (const c of res.headers.getSetCookie()) {
			const [pair] = c.split(';');
			const i = pair.indexOf('=');
			cookies.set(pair.slice(0, i).trim(), pair.slice(i + 1).trim());
		}
		this.jar.set(host, cookies);
		if (process.env.NLT_DEBUG === '1') console.error(res.status, init.method ?? 'GET', this.mask(url));
		return res;
	}

	// Follows redirects by hand so cookies are kept across the playground and sign-in hosts
	async follow(url, init) {
		let res = await this.request(url, init);
		for (let i = 0; i < 10 && res.status >= 300 && res.status < 400; i++) {
			url = new URL(res.headers.get('location'), url).href;
			res = await this.request(url);
		}
		return { res, url };
	}

	async signIn() {
		if (this.signedIn) return;
		const { res, url } = await this.follow(this.playground.href);
		const html = await res.text();
		const action = html.match(/<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"/)?.[1]
			?? html.match(/<form[^>]*action="([^"]+)"/)?.[1];
		if (action) {
			const body = new URLSearchParams({
				username: this.env.NLT_PLAYGROUND_USER,
				password: this.env.NLT_PLAYGROUND_PASSWORD,
				credentialId: '',
			});
			const done = await this.follow(new URL(action.replaceAll('&amp;', '&'), url).href, {
				method: 'POST',
				body,
				headers: { 'content-type': 'application/x-www-form-urlencoded' },
			});
			if (new URL(done.url).host !== this.playground.host) {
				const err = (await done.res.text()).match(/class="[^"]*(?:kc-feedback-text|alert-error|input-error)[^"]*"[^>]*>\s*([^<]+)/)?.[1];
				throw new Error(`Sign-in failed (status ${done.res.status})${err ? ': ' + err.trim() : ''}`);
			}
		} else if (new URL(url).host !== this.playground.host) {
			throw new Error(`No sign-in form at ${this.mask(url)} (status ${res.status})`);
		}
		this.signedIn = true;
	}

	async graphql(query, variables) {
		await this.signIn();
		const res = await this.request(new URL('/query', this.playground).href, {
			method: 'POST',
			headers: {
				'content-type': 'application/json',
				// Sent by the playground's own GraphiQL; without it NLT refuses schema introspection
				'Playground-Origin': 'Amadeus-Local',
				'AMA-LEISURE-PRODUCTLICENSEID': this.env.NLT_PRODUCT_LICENSEID,
				'AMA-LEISURE-LICENSEEID': this.env.NLT_PRODUCT_LICENSEEID,
			},
			body: JSON.stringify({ query, variables }),
		});
		const text = await res.text();
		if (!res.ok) throw new Error(`HTTP ${res.status}: ${text.slice(0, 300)}`);
		return JSON.parse(text);
	}
}

// ---------- mutation guard ----------

// Root field names of every mutation/subscription operation in a document
export function writeOperations(query) {
	const src = query.replace(/#[^\n]*/g, '').replace(/"(?:[^"\\]|\\.)*"/g, '""');
	const found = [];
	const opRe = /\b(mutation|subscription)\b[^{]*\{/g;
	let m;
	while ((m = opRe.exec(src))) {
		// Keep only the operation's top-level text: no arguments, no nested selections
		let depth = 1, parens = 0, top = '';
		for (let i = opRe.lastIndex; i < src.length && depth > 0; i++) {
			const ch = src[i];
			if (ch === '(') parens++;
			else if (ch === ')') parens--;
			else if (parens === 0 && ch === '{') depth++;
			else if (parens === 0 && ch === '}') { depth--; top += ' '; }
			else if (depth === 1 && parens === 0) top += ch;
		}
		const tokens = top.replace(/\w+\s*:\s*(\w+)/g, '$1').replace(/@\w+/g, ' ').split(/[\s,]+/).filter(Boolean);
		// A fragment spread at the root hides its fields, so it stays in as an unknown name and is refused
		for (const t of tokens) found.push({ kind: m[1], field: t });
	}
	return found;
}

export function assertReadOnly(query) {
	for (const op of writeOperations(query)) {
		if (op.kind === 'subscription') throw new Error('Subscriptions are not supported');
		if (!ALLOWED_MUTATIONS.includes(op.field)) {
			throw new Error(`Refused: mutation ${op.field} is not a known read-only check (ALLOWED_MUTATIONS in nlt_client.mjs)`);
		}
	}
}

// ---------- schema ----------

const TYPE_REF = 'kind name ofType { kind name ofType { kind name ofType { kind name ofType { kind name ofType { kind name ofType { kind name } } } } } }';
const INTROSPECTION = `query {
  __schema {
    queryType { name } mutationType { name }
    types {
      kind name description
      fields(includeDeprecated: true) { name description isDeprecated deprecationReason args { name type { ${TYPE_REF} } } type { ${TYPE_REF} } }
      inputFields { name description type { ${TYPE_REF} } }
      enumValues(includeDeprecated: true) { name }
      possibleTypes { name }
    }
  }
}`;

async function loadSchema(session, refresh = false) {
	const fresh = fs.existsSync(SCHEMA_FILE)
		&& (Date.now() - fs.statSync(SCHEMA_FILE).mtimeMs) / 86400000 < SCHEMA_MAX_AGE_DAYS;
	if (refresh || !fresh) {
		const r = await session().graphql(INTROSPECTION);
		if (!r.data?.__schema) throw new Error('Schema download failed: ' + JSON.stringify(r.errors ?? r).slice(0, 300));
		fs.mkdirSync(OUT_DIR, { recursive: true });
		fs.writeFileSync(SCHEMA_FILE, JSON.stringify(r.data));
	}
	return indexSchema(JSON.parse(fs.readFileSync(SCHEMA_FILE, 'utf8')).__schema);
}

export function indexSchema(schema) {
	return { schema, types: new Map(schema.types.map(t => [t.name, t])) };
}

export const typeName = t => t.kind === 'NON_NULL' ? typeName(t.ofType) + '!' : t.kind === 'LIST' ? `[${typeName(t.ofType)}]` : t.name;
export const baseType = t => t.ofType ? baseType(t.ofType) : t;
const short = (s, n = 110) => (s ?? '').replace(/\s+/g, ' ').trim().slice(0, n);
const isBuiltin = name => name.startsWith('__');

// Shortest routes from the root fields to a type. Unions/interfaces step into their members.
export function findPaths({ schema, types }, target, max = 10, maxDepth = 8) {
	const roots = [schema.queryType?.name, schema.mutationType?.name].filter(Boolean);
	const results = [];
	const queue = roots.map(r => ({ type: r, path: [r], seen: new Set([r]) }));
	while (queue.length && results.length < max) {
		const { type, path, seen } = queue.shift();
		if (path.length > maxDepth) continue;
		const t = types.get(type);
		const steps = [
			...(t.fields ?? []).map(f => ({ label: f.name, next: baseType(f.type).name })),
			...(t.possibleTypes ?? []).map(p => ({ label: `... on ${p.name}`, next: p.name })),
		];
		for (const { label, next } of steps) {
			if (seen.has(next) || isBuiltin(next)) continue;
			const nextPath = [...path, label];
			if (next === target) { results.push(nextPath.join(' → ')); if (results.length >= max) break; continue; }
			const nt = types.get(next);
			if (nt && ['OBJECT', 'UNION', 'INTERFACE'].includes(nt.kind)) {
				queue.push({ type: next, path: nextPath, seen: new Set([...seen, next]) });
			}
		}
	}
	return results;
}

// Selection set of every field reachable from a type, to a depth. Skips fields with required
// arguments and types already on the current path (cycles).
export function buildSelection({ types }, name, depth = 3, indent = '  ', trail = []) {
	const t = types.get(name);
	if (!t || depth < 0) return '';
	if (t.kind === 'UNION' || t.kind === 'INTERFACE') {
		return ['__typename', ...(t.possibleTypes ?? []).map(p => {
			const inner = buildSelection({ types }, p.name, depth, indent + '  ', [...trail, name]);
			return inner ? `... on ${p.name} {\n${inner}\n${indent}}` : null;
		}).filter(Boolean)].map(l => indent + l).join('\n');
	}
	const lines = [];
	for (const f of t.fields ?? []) {
		if (f.isDeprecated) continue;
		if ((f.args ?? []).some(a => a.type.kind === 'NON_NULL')) continue;
		const b = types.get(baseType(f.type).name);
		if (['SCALAR', 'ENUM'].includes(b.kind)) { lines.push(indent + f.name); continue; }
		if (depth === 0 || trail.includes(b.name) || b.name === name) continue;
		const inner = buildSelection({ types }, b.name, depth - 1, indent + '  ', [...trail, name]);
		if (inner) lines.push(`${indent}${f.name} {\n${inner}\n${indent}}`);
	}
	return lines.join('\n');
}

// ---------- sampling ----------

// Every leaf in a JSON value as [path, value]; list items are numbered
export function leaves(value, prefix = '') {
	if (value === null || typeof value !== 'object') return [[prefix, value]];
	const entries = Array.isArray(value) ? value.map((v, i) => [`${prefix}[${i}]`, v]) : Object.entries(value).map(([k, v]) => [prefix ? `${prefix}.${k}` : k, v]);
	if (!entries.length) return [[prefix, Array.isArray(value) ? '[]' : '{}']];
	return entries.flatMap(([p, v]) => leaves(v, p));
}

export function display(v) {
	if (v === null || v === undefined) return 'null';
	if (v === '') return '""';
	return short(String(v), 60);
}

// ---------- offers ----------

const isoDay = d => d.toISOString().slice(0, 10);

async function searchOffers(session, { type, brands, from, to, perBrand }) {
	const pkg = type === 'package';
	const field = pkg ? 'packageOffers' : 'accommodationOffers';
	const dateFilter = pkg
		? `flightOutboundDepartureDate: { range: { min: "${from}", max: "${to}" } }, flightBookableStatus: { in: ["bookable"] }`
		: `accommodationCheckInDate: { range: { min: "${from}", max: "${to}" } }`;
	const search = async brand => {
		const brandFilter = brand ? `distributingBrand: { in: ["${brand}"] },` : '';
		const limit = brand ? perBrand : 300;
		const q = `{ ${field}(limit: ${limit}, where: { travelers: { equals: [35, 35] }, ${brandFilter} ${dateFilter}, accommodationBookableStatus: { in: ["bookable"] } }) { id distributingBrand } }`;
		const r = await session.graphql(q);
		if (r.errors) throw new Error('Offer search failed: ' + JSON.stringify(r.errors).slice(0, 300));
		return r.data[field];
	};
	const found = brands.length ? (await Promise.all(brands.map(search))).flat() : await search(null);
	const byBrand = new Map();
	for (const o of found) {
		const list = byBrand.get(o.distributingBrand) ?? [];
		if (list.length < perBrand) list.push(o.id);
		byBrand.set(o.distributingBrand, list);
	}
	return [...byBrand].flatMap(([brand, ids]) => ids.map(id => ({ brand, offerType: pkg ? 'PACKAGE' : 'HOTEL', id })));
}

// ---------- CLI ----------

function parseArgs(argv) {
	const opts = {}, pos = [];
	for (let i = 0; i < argv.length; i++) {
		if (argv[i].startsWith('--')) {
			const key = argv[i].slice(2);
			opts[key] = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true;
		} else pos.push(argv[i]);
	}
	return { opts, pos };
}

async function main() {
	const [command, ...rest] = process.argv.slice(2);
	const { opts, pos } = parseArgs(rest);
	let s;
	const session = () => (s ??= new Session(readEnv()));

	switch (command) {
		case 'schema': {
			const { schema } = await loadSchema(session, !!opts.refresh);
			const updated = fs.statSync(SCHEMA_FILE).mtime.toISOString().slice(0, 16).replace('T', ' ');
			console.log(`${schema.types.length} types, downloaded ${updated}`);
			break;
		}
		case 'find': {
			const { schema } = await loadSchema(session);
			const re = new RegExp(pos[0], 'i');
			const hit = (name, desc) => re.test(name) || (opts.desc && re.test(desc ?? ''));
			const typeHits = schema.types.filter(t => !isBuiltin(t.name) && hit(t.name, t.description)).map(t => `${t.name} (${t.kind})`);
			console.log('Types: ' + (typeHits.join(', ') || 'none'));
			for (const t of schema.types) {
				if (isBuiltin(t.name)) continue;
				for (const f of [...(t.fields ?? []), ...(t.inputFields ?? [])]) {
					if (hit(f.name, f.description)) console.log(`${t.name}.${f.name}: ${typeName(f.type)}  ${short(f.description, 90)}`);
				}
			}
			break;
		}
		case 'type': {
			const idx = await loadSchema(session);
			for (const name of pos) {
				const t = idx.types.get(name);
				if (!t) { console.log(`== ${name}: no such type`); continue; }
				console.log(`== ${name} (${t.kind}) ${short(t.description)}`);
				for (const f of [...(t.fields ?? []), ...(t.inputFields ?? [])]) {
					const args = (f.args ?? []).map(a => `${a.name}: ${typeName(a.type)}`).join(', ');
					const dep = f.isDeprecated ? ' [DEPRECATED]' : '';
					console.log(`  ${f.name}${args ? `(${args})` : ''}: ${typeName(f.type)}${dep}  ${short(f.description)}`);
				}
				if (t.enumValues?.length) console.log('  values: ' + t.enumValues.map(e => e.name).join(', '));
				if (t.possibleTypes?.length) console.log('  one of: ' + t.possibleTypes.map(p => p.name).join(', '));
				const usedBy = idx.schema.types.flatMap(o => (o.fields ?? []).filter(f => baseType(f.type).name === name).map(f => `${o.name}.${f.name}`));
				if (usedBy.length) console.log('  returned by: ' + usedBy.join(', '));
			}
			break;
		}
		case 'paths': {
			const idx = await loadSchema(session);
			if (!idx.types.has(pos[0])) throw new Error(`No such type: ${pos[0]}`);
			const paths = findPaths(idx, pos[0], Number(opts.max ?? 10));
			console.log(paths.join('\n') || 'No path found');
			break;
		}
		case 'select': {
			const idx = await loadSchema(session);
			if (!idx.types.has(pos[0])) throw new Error(`No such type: ${pos[0]}`);
			console.log(buildSelection(idx, pos[0], Number(opts.depth ?? 3)));
			break;
		}
		case 'offers': {
			const today = new Date();
			const offers = await searchOffers(session(), {
				type: opts.type === 'hotel' ? 'hotel' : 'package',
				brands: opts.brand ? String(opts.brand).split(',').map(b => b.trim()) : [],
				from: opts.from ?? isoDay(new Date(today.getTime() + 60 * 86400000)),
				to: opts.to ?? isoDay(new Date(today.getTime() + 100 * 86400000)),
				perBrand: Number(opts['per-brand'] ?? 1),
			});
			fs.mkdirSync(OUT_DIR, { recursive: true });
			fs.writeFileSync(OFFERS_FILE, JSON.stringify(offers, null, 1));
			const counts = offers.reduce((m, o) => m.set(o.brand, (m.get(o.brand) ?? 0) + 1), new Map());
			console.log(`${offers.length} ${offers[0]?.offerType ?? ''} offers saved to temp/nlt/offers.json: ` + [...counts].map(([b, n]) => `${b} (${n})`).join(', '));
			break;
		}
		case 'run': {
			const query = fs.readFileSync(pos[0], 'utf8');
			assertReadOnly(query);
			const variables = pos[1] ? JSON.parse(fs.readFileSync(pos[1], 'utf8')) : undefined;
			console.log(JSON.stringify(await session().graphql(query, variables), null, 1));
			break;
		}
		case 'sample': {
			const query = fs.readFileSync(pos[0], 'utf8');
			assertReadOnly(query);
			const offers = JSON.parse(fs.readFileSync(opts.offers ?? OFFERS_FILE, 'utf8'));
			const usesType = /\$offerType\b/.test(query);
			const results = [];
			for (const o of offers) {
				const vars = { offerId: o.id, ...(usesType ? { offerType: o.offerType } : {}) };
				const r = await session().graphql(query, vars);
				results.push({ brand: o.brand, offerType: o.offerType, data: r.data, errors: r.errors?.map(e => `${e.message} ${e.extensions?.code ?? ''} ${(e.path ?? []).join('.')}`.trim()) });
			}
			const out = opts.out ?? path.join(OUT_DIR, `sample-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.json`);
			fs.writeFileSync(out, JSON.stringify(results, null, 1));
			// One line per field: brand=value for each sampled offer
			const brands = results.map((r, i) => `${r.brand}#${i + 1}`);
			const rows = new Map();
			results.forEach((r, i) => {
				for (const [p, v] of leaves(r.data ?? {})) {
					const key = p.replace(/\[\d+\]/g, '[]');
					const row = rows.get(key) ?? new Map();
					if (!row.has(brands[i])) row.set(brands[i], display(v));
					rows.set(key, row);
				}
			});
			console.log(`Sampled: ${brands.join(', ')}  (full responses: ${path.relative(HERE, out)})`);
			for (const [i, r] of results.entries()) if (r.errors) console.log(`Errors for ${brands[i]}: ${r.errors.join(' | ')}`);
			for (const [key, row] of rows) {
				console.log(`${key}: ` + brands.map(b => `${b}=${row.get(b) ?? '(absent)'}`).join('  '));
			}
			break;
		}
		default:
			console.log(fs.readFileSync(fileURLToPath(import.meta.url), 'utf8').split('\n').filter(l => l.startsWith('//')).slice(0, 18).map(l => l.slice(3)).join('\n'));
	}
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	main().catch(e => { console.error(e.message); process.exit(1); });
}
