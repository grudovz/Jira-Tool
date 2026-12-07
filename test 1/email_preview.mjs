// Email template preview helper for the /emailpreview skill.
// Renders the offer email templates through the staging gateway's preview route (the gateway asks the
// Mail service to render them, nothing is sent) and saves them as HTML to open in the browser.
//
// Usage: node --use-system-ca "test 1/email_preview.mjs" [options]
//   --templates compact,compactextra,detailed   which templates (default: all three)
//   --offers 2,6                                render with the first N offers on staging (default: 2)
//   --offer-ids ID1,ID2                         render with these gateway offer IDs instead (one file, "custom")
//   --agent <email or id>                       agent shown as sender (default: first agent with an email)
//   --out <dir>                                 output folder (default: test 1/drafts/mockups/email-previews)
//   --list                                      list the offers on staging (ID, hotel, travel date), render nothing
//
// The login link and token are read from BISTRO_STAGING_URL in test 1/.env and never printed. The staging
// host is never saved either: images that the Mail service serves from the staging host are downloaded to
// <out>/assets and the HTML points at those local copies. Prints file names and counts only.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_OUT = path.join(HERE, 'drafts', 'mockups', 'email-previews');

// Template IDs from trsc-client's EmailTemplateId enum; the names are the ones in the app's dropdown.
export const TEMPLATES = {
	compact: { id: 'ServiceCenterOffersCompact', label: 'Kompakt' },
	compactextra: { id: 'ServiceCenterOffersCompactExtra', label: 'Kompakt Extra' },
	detailed: { id: 'ServiceCenterOffersNew1', label: 'Detail' },
};

// Same placeholders the app uses for its own email preview (trsc-client constants.ts / OfferSendForm.svelte).
const PREVIEW_CUSTOMER = { firstName: 'MusterName', lastName: 'Name', email: 'email@preview.invalid' };
const PREVIEW_EMAIL_DATA = {
	emailSubject: 'Ihr Reise-Angebot',
	emailText: 'Wir haben Ihnen nach Ihren Wünschen folgendes Angebot herausgesucht.',
	greeting: 'Sehr geehrte',
	salutation: 'Frau',
};

export function parseArgs(argv) {
	const args = { templates: Object.keys(TEMPLATES), offers: [2], offerIds: null, agent: null, out: DEFAULT_OUT, list: false };
	for (let i = 0; i < argv.length; i++) {
		const a = argv[i];
		const next = () => {
			if (i + 1 >= argv.length) throw new Error(`${a} needs a value`);
			return argv[++i];
		};
		if (a === '--templates') {
			const v = next();
			args.templates = v === 'all' ? Object.keys(TEMPLATES) : v.split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
			const unknown = args.templates.filter(t => !TEMPLATES[t]);
			if (unknown.length) throw new Error(`unknown template: ${unknown.join(', ')} (use ${Object.keys(TEMPLATES).join(', ')})`);
		} else if (a === '--offers') {
			args.offers = next().split(',').map(Number);
			if (args.offers.some(n => !Number.isInteger(n) || n < 1 || n > 10)) throw new Error('--offers takes numbers from 1 to 10');
		} else if (a === '--offer-ids') {
			args.offerIds = next().split(',').map(s => s.trim()).filter(Boolean);
		} else if (a === '--agent') {
			args.agent = next();
		} else if (a === '--out') {
			args.out = path.resolve(next());
		} else if (a === '--list') {
			args.list = true;
		} else {
			throw new Error(`unknown option ${a}`);
		}
	}
	return args;
}

// Body of POST customer/preview for one template and a list of gateway offer IDs.
export function buildPreviewBody({ agentId, offerIds, templateId }) {
	return {
		firstName: PREVIEW_CUSTOMER.firstName,
		lastName: PREVIEW_CUSTOMER.lastName,
		phone: '',
		emails: [PREVIEW_CUSTOMER.email],
		genderId: 'Weiblich',
		offer: {
			agentId,
			status: { id: 'pending' },
			relatedOffers: offerIds.map(offerId => ({ offerId, accepted: false })),
			offersOrder: offerIds,
		},
		emailData: PREVIEW_EMAIL_DATA,
		disableSendEmail: true,
		emailTemplateId: templateId,
	};
}

// Points every URL on the given origin at a local file name, so the saved HTML never contains the host.
// Returns the rewritten HTML and the original URLs, in the order of their local names.
export function localizeOrigin(html, origin) {
	const escaped = origin.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
	const re = new RegExp(`${escaped}[^\\s"'()<>\\\\]*`, 'g');
	const urls = [];
	const out = html.replace(re, (url) => {
		let i = urls.indexOf(url);
		if (i === -1) i = urls.push(url) - 1;
		return `assets/${assetName(url)}`;
	});
	return { html: out, urls };
}

export function assetName(url) {
	const ext = (new URL(url).pathname.match(/\.[A-Za-z0-9]{2,5}$/) || [''])[0];
	return crypto.createHash('sha1').update(url).digest('hex').slice(0, 12) + ext;
}

// ---------- staging access ----------

function readLogin() {
	const line = fs.readFileSync(path.join(HERE, '.env'), 'utf8').split(/\r?\n/).find(l => l.startsWith('BISTRO_STAGING_URL='));
	if (!line) throw new Error('BISTRO_STAGING_URL is missing from test 1/.env');
	const url = new URL(line.slice('BISTRO_STAGING_URL='.length).trim().replace(/^["']|["']$/g, ''));
	const token = url.searchParams.get('data');
	if (!token) throw new Error('BISTRO_STAGING_URL has no data= token');
	return { origin: url.origin, token };
}

async function main() {
	const args = parseArgs(process.argv.slice(2));
	const { origin, token } = readLogin();
	const call = async (method, route, body) => {
		const res = await fetch(`${origin}/gateway/${route}`, {
			method,
			headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
			body: body ? JSON.stringify(body) : undefined,
		});
		const text = await res.text();
		let data = text;
		try { data = JSON.parse(text); } catch { /* html or plain text */ }
		return { status: res.status, data };
	};

	const offersRes = await call('GET', 'offers');
	const offers = Array.isArray(offersRes.data) ? offersRes.data : offersRes.data?.offers ?? [];
	if (offersRes.status !== 200) throw new Error(`GET offers failed: HTTP ${offersRes.status}`);
	console.log(`${offers.length} offers on staging`);

	if (args.list) {
		offers.forEach((o, i) => console.log(String(i + 1).padStart(2), o.id, '|', o.hotelName ?? o.accommodationName ?? '?', '|', String(o.travelDate ?? o.departureDate ?? '').slice(0, 10)));
		return;
	}

	const agentsRes = await call('GET', 'agent/list');
	if (agentsRes.status !== 200 || !Array.isArray(agentsRes.data)) throw new Error(`GET agent/list failed: HTTP ${agentsRes.status}`);
	const agent = args.agent
		? agentsRes.data.find(a => a.id === args.agent || a.email === args.agent)
		: agentsRes.data.find(a => a.email);
	if (!agent) throw new Error('no matching agent with an email address');

	// One run = every requested template for every requested offer set.
	const sets = args.offerIds ? [{ name: 'custom', ids: args.offerIds }] : args.offers.map(n => ({ name: `${n}-offers`, ids: offers.slice(0, n).map(o => o.id), want: n }));
	fs.mkdirSync(path.join(args.out, 'assets'), { recursive: true });
	const downloaded = new Set();

	for (const set of sets) {
		if (set.want && set.ids.length < set.want) {
			console.log(`skip ${set.name}: only ${set.ids.length} offers on staging`);
			continue;
		}
		for (const key of args.templates) {
			const { id: templateId } = TEMPLATES[key];
			const res = await call('POST', 'customer/preview', buildPreviewBody({ agentId: agent.id, offerIds: set.ids, templateId }));
			const html = typeof res.data === 'string' ? res.data : res.data?.template ?? res.data?.htmlBody ?? null;
			const name = `${templateId}-${set.name}.html`;
			if (res.status !== 200 || !html) {
				console.log('FAIL', name, `HTTP ${res.status}`);
				continue;
			}
			const local = localizeOrigin(html, origin);
			for (const url of local.urls) {
				const file = path.join(args.out, 'assets', assetName(url));
				if (downloaded.has(file)) continue;
				downloaded.add(file);
				try {
					const img = await fetch(url);
					if (img.ok) fs.writeFileSync(file, Buffer.from(await img.arrayBuffer()));
					else console.log('  asset not downloaded: HTTP', img.status);
				} catch {
					console.log('  asset not downloaded');
				}
			}
			fs.writeFileSync(path.join(args.out, name), local.html);
			console.log('OK  ', name, `(${TEMPLATES[key].label}, ${set.ids.length} offers, ${local.urls.length} local assets)`);
		}
	}
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	main().catch(err => {
		console.error('Error:', err.message);
		process.exit(1);
	});
}
