// Settings, verification documents, help (chat + feedback + reports), public profiles, following, subscriptions.
import { api } from './api.js';
import { S, go } from './state.js';
import { chatBox } from './chat.js';
import { getLang, setLang, setTheme } from './prefs.js';
import { ROLE_LABEL, confirmSheet, fmtDate, fmtDay, formSheet, html, icon, litres, pill, rwf, setHtml, toast } from './ui.js';

export const stars = (n) => html`<span class="stars" aria-label="${n} of 5">${'★'.repeat(Math.round(n || 0))}${'☆'.repeat(5 - Math.round(n || 0))}</span>`;
const DOC_LABEL = { national_id: 'National ID', passport: 'Passport', driving_licence: 'Driving licence', other_id: 'Other identity document', company_registration: 'Company registration (RDB)', cooperative_certificate: 'Cooperative certificate (RCA)', other_legal: 'Other legal operation document' };
const DOC_STATUS = { PENDING: ['Waiting for review', 'gold'], APPROVED: ['Approved', 'green'], REJECTED: ['Not accepted', 'red'] };
const REPORT_CATS = [{ value: 'fake_user', label: 'Fake user' }, { value: 'scam', label: 'Scam or fraud' }, { value: 'fake_listing', label: 'Fake listing' }, { value: 'booked_milk_sold_elsewhere', label: 'Booked milk sold to someone else' }, { value: 'harassment', label: 'Harassment or threats' }, { value: 'other', label: 'Something else' }];

// ---------- settings ----------
export async function settingsView(main) {
  const [{ user: u }, cfg] = await Promise.all([api.get('/auth/me'), api.get('/public/config')]);
  S.user = u;
  const staff = u.role === 'admin';
  setHtml(main, html`<a href="#/me">&larr; Me</a><h1 class="mt8">Settings</h1>
    <div class="card"><h3>Language</h3><div class="btn-row"><button class="btn ${getLang() === 'en' ? '' : 'ghost'}" data-act="setUiLang" data-v="en">English</button><button class="btn ${getLang() === 'rw' ? '' : 'ghost'}" data-act="setUiLang" data-v="rw">Kinyarwanda</button></div>
      <p class="hint">Kinyarwanda words on buttons and labels were translated for the pilot and are being checked by fluent speakers.</p></div>
    <div class="card"><h3>Theme</h3><div class="btn-row"><button class="btn ${document.documentElement.dataset.theme === 'night' ? 'ghost' : ''}" data-act="setUiTheme" data-v="light">Light</button><button class="btn ${document.documentElement.dataset.theme === 'night' ? '' : 'ghost'}" data-act="setUiTheme" data-v="night">Night</button></div></div>
    <div class="card"><h3>${icon('bell')} Notifications</h3><p class="small">You always see notifications in the app (bell icon).</p>
      ${cfg.email_enabled ? html`<label class="check"><input type="checkbox" data-act="toggleNotifyEmail" ${u.notify_email ? html`checked` : ''}> <span>Also send them to my email</span></label>
      <p class="small">Email: <b>${u.email || 'none'}</b> ${u.email ? (u.email_verified ? pill(['Confirmed', 'green']) : pill(['Not confirmed', 'gold'])) : ''}</p>
      <button class="btn small ghost" data-act="verifyEmail">${u.email ? (u.email_verified ? 'Change email' : 'Confirm my email') : 'Add an email'}</button>` : html`<p class="small muted">Email notifications are not switched on for this server yet.</p>`}
      <p class="hint">SMS notifications are not available in the pilot.</p></div>
    <div class="card"><h3>${icon('lock')} Security</h3><button class="btn ghost block" data-act="changePassword">Change password</button></div>
    ${staff ? '' : html`<div class="card"><h3>Your account</h3>
      <p class="small">Deactivate: your account is hidden and you cannot be booked. Log in again any time to reactivate it.</p>
      <button class="btn ghost block" data-act="deactivateMe">Deactivate my account</button>
      <p class="small mt12">Delete: your account is closed for good. You need no open deals. Account details are deleted 3 months later; deal records and evidence are kept for 1 year for the other people in your deals.</p>
      <button class="btn danger block" data-act="deleteMe">Delete my account</button></div>`}
    <p class="center small"><a href="/legal.html#privacy">Privacy Policy</a> | <a href="/legal.html#terms">Terms</a> | <a href="/legal.html#cookies">Cookies</a></p>`);
}

// ---------- verification documents ----------
export async function verifyView(main) {
  const [{ user: u }, docs] = await Promise.all([api.get('/auth/me'), api.get('/users/me/documents')]);
  const org = ['company', 'cooperative'].includes(u.account_kind);
  setHtml(main, html`<a href="#/me">&larr; Me</a><h1 class="mt8">Verification</h1>
    <div class="card">${u.is_verified ? html`<div class="notice ok">Your account is verified.</div>` : html`<div class="notice">Not verified yet.</div>`}
      <p class="small">${org ? 'Companies and cooperatives must upload a document showing they operate legally (for example RDB company registration or RCA cooperative certificate).' : 'Upload your national ID number and a photo of it. If you do not have an ID card, use a passport, driving licence or another document that shows who you are.'}</p>
      <p class="small muted">Only staff who verify users can see the full number and the file. The Verified badge shows that staff checked your document; it is not a guarantee.</p>
      <button class="btn gold block" data-act="uploadDoc" data-org="${org ? 1 : ''}">${icon('file', 'sm')} Upload a document</button></div>
    <div class="card"><h3>My documents</h3>${docs.length ? docs.map((d) => html`<div class="list-item"><div class="row between"><b>${DOC_LABEL[d.doc_type]}</b>${pill(DOC_STATUS[d.status])}</div><div class="small muted">${d.doc_number ? 'Number ' + d.doc_number + ' - ' : ''}${fmtDate(d.created_at)}</div>${d.review_note ? html`<div class="small">${d.review_note}</div>` : ''}</div>`) : html`<div class="empty">No documents yet.</div>`}</div>`);
}

// ---------- help ----------
export async function helpView(main) {
  const [mine, reports] = await Promise.all([api.get('/feedback/mine'), api.get('/reports/mine')]);
  setHtml(main, html`<h1>Help</h1><div id="chat"></div>
    <div class="card mt12"><h3>${icon('chat')} Tell the AmataShield team</h3><p class="small">Rate the website, report a bug, suggest an idea, or make a complaint or claim. The team reads every message.</p>
      <div class="btn-row"><button class="btn gold" data-act="siteFeedback" data-kind="rating">Rate the website</button><button class="btn ghost" data-act="siteFeedback" data-kind="bug">Report a bug</button></div>
      <div class="btn-row mt8"><button class="btn ghost" data-act="siteFeedback" data-kind="idea">Suggest an idea</button><button class="btn ghost" data-act="siteFeedback" data-kind="complaint">Complaint or claim</button></div></div>
    ${mine.length ? html`<div class="card"><h3>My messages</h3>${mine.map((f) => html`<div class="list-item"><div class="row between"><b>${f.kind}</b>${pill([f.status.replace('_', ' ').toLowerCase(), f.status === 'CLOSED' ? 'green' : 'gold'])}</div>${f.stars ? stars(f.stars) : ''}<div class="small">${f.message || ''}</div>${f.staff_note ? html`<div class="notice ok small">Reply: ${f.staff_note}</div>` : ''}<div class="small muted">${fmtDate(f.created_at)}</div></div>`)}</div>` : ''}
    ${reports.length ? html`<div class="card"><h3>My reports</h3>${reports.map((r) => html`<div class="list-item row between"><span>${r.id} - ${r.category.replace(/_/g, ' ')}</span>${pill([r.status.toLowerCase(), r.status === 'OPEN' ? 'gold' : 'green'])}</div>`)}</div>` : ''}
    <div class="card"><h3>Rules and privacy</h3><a class="list-item" href="/legal.html#privacy">Privacy Policy (version 1.0)</a><a class="list-item" href="/legal.html#terms">Terms of Use</a><a class="list-item" href="/legal.html#conduct">Code of Conduct for all roles</a><a class="list-item" href="/legal.html#roles">Role agreements</a><a class="list-item" href="/legal.html#enforcement">Warnings, suspension and appeals</a><a class="list-item" href="/legal.html#cookies">Cookies</a></div>`);
  chatBox(document.getElementById('chat'));
}

// ---------- public profile ----------
export async function userView(main, id) {
  const p = await api.get(`/users/${id}/profile`);
  setHtml(main, html`<a href="#/market" data-act="goBack">&larr; Back</a><div class="card mt8">
    <div class="row">${p.has_photo ? html`<img class="avatar" src="/api/users/${p.id}/photo" alt="">` : ''}<div><h2>${p.full_name}</h2><div class="small muted">${ROLE_LABEL[p.role]}${p.business_name ? ' - ' + p.business_name : ''} - ${p.district || 'Rwanda'}</div></div></div>
    <div class="row wrap mt8">${p.is_verified ? pill(['Verified', 'green']) : pill(['Not verified', ''])}${p.account_kind !== 'personal' ? pill([p.account_kind, '']) : ''}</div>
    <dl class="kv mt12"><dt>Rating</dt><dd>${p.rating.count ? html`${stars(p.rating.average)} ${p.rating.average} (${p.rating.count})` : 'No ratings yet'}</dd><dt>Completed deals</dt><dd>${p.completed_deals}</dd><dt>Followers</dt><dd>${p.followers}</dd><dt>Member since</dt><dd>${fmtDay(p.member_since)}</dd></dl>
    ${p.is_me ? '' : html`<div class="btn-row">${p.i_follow ? html`<button class="btn ghost" data-act="follow" data-id="${p.id}" data-on="0">Following - stop</button>` : html`<button class="btn gold" data-act="follow" data-id="${p.id}" data-on="1">Follow</button>`}<button class="btn ghost" data-act="report" data-user="${p.id}">Report</button></div>
      <p class="hint">Following means you get a notification when ${p.full_name.split(' ')[0]} posts milk for sale or a buy request.</p>`}</div>
    ${p.open_listings.length ? html`<div class="card"><h3>Open listings</h3>${p.open_listings.map((l) => html`<a class="list-item" href="#/listing/${l.id}"><b>${litres(l.litres_remaining)}</b> ${l.listing_type === 'SELL' ? 'for sale' : 'wanted'} at ${rwf(l.price_per_litre)}/L <span class="muted small">${l.location_name}</span></a>`)}</div>` : ''}
    <div class="card"><h3>What others say</h3>${p.comments.length ? p.comments.map((c) => html`<div class="list-item">${stars(c.stars)} <span class="small muted">${ROLE_LABEL[c.from_role] || ''} - ${fmtDay(c.created_at)}</span><div>${c.comment}</div></div>`) : html`<div class="empty">No comments yet.</div>`}</div>`);
}

export async function followingView(main) {
  const list = await api.get('/users/me/following');
  setHtml(main, html`<a href="#/me">&larr; Me</a><h1 class="mt8">People I follow</h1><div class="card">${list.length ? list.map((u) => html`<a class="list-item" href="#/user/${u.id}"><b>${u.full_name}</b> ${u.is_verified ? pill(['Verified', 'green']) : ''}<div class="small muted">${ROLE_LABEL[u.role]} - ${u.district || ''}</div></a>`) : html`<div class="empty">You do not follow anyone yet. Open a listing and tap the seller's name to follow them.</div>`}</div>`);
}

// ---------- subscriptions ----------
export async function subscriptionView(main) {
  const [plans, mine] = await Promise.all([api.get('/plans'), api.get('/subscriptions/mine')]);
  const active = mine.find((s) => s.status === 'ACTIVE' && new Date(s.paid_until) > new Date());
  setHtml(main, html`<a href="#/me">&larr; Me</a><h1 class="mt8">Pilot subscription</h1>
    <div class="notice ok">AmataShield is free during the pilot. A subscription is optional and does not lock any of your records.</div>
    ${active ? html`<div class="card"><b>${active.plan}</b> is active until ${fmtDay(active.paid_until)}.</div>` : ''}
    <div class="card"><h3>Plans</h3>${plans.length ? plans.map((p) => html`<div class="list-item"><div class="row between"><b>${p.name}</b><span class="price">${rwf(p.price_rwf)}</span></div><div class="small muted">${p.period_days} days${p.audience ? ' - for ' + p.audience : ''}</div>${p.description ? html`<div class="small">${p.description}</div>` : ''}${p.pay_to ? html`<div class="small">Pay to: <b>${p.pay_to}</b></div>` : ''}
      <button class="btn small gold mt8" data-act="sendProof" data-id="${p.id}" data-price="${p.price_rwf}">I paid - send proof</button></div>`) : html`<div class="empty">No plans are offered at the moment.</div>`}</div>
    <div class="card"><h3>How it works</h3><ol class="small"><li>Pay the price shown by MoMo or bank to the account shown.</li><li>Press "I paid - send proof" and upload the payment message or receipt with the reference.</li><li>A staff member checks the payment and accepts it. You get a notification.</li></ol><p class="small muted">Never send your PIN or password. AmataShield staff will never ask for them.</p></div>
    ${mine.length ? html`<div class="card"><h3>My payment proofs</h3>${mine.map((s) => html`<div class="list-item"><div class="row between"><b>${s.plan}</b>${pill([s.status.toLowerCase(), s.status === 'ACTIVE' ? 'green' : s.status === 'PENDING' ? 'gold' : 'red'])}</div><div class="small muted">${rwf(s.amount_rwf)} - ref ${s.payment_reference || '-'} - ${fmtDate(s.created_at)}</div>${s.paid_until ? html`<div class="small">Until ${fmtDay(s.paid_until)}</div>` : ''}${s.decision_note ? html`<div class="small">${s.decision_note}</div>` : ''}</div>`)}</div>` : ''}`);
}

// ---------- shared: report form ----------
export function reportSheet({ user, listing, tx }) {
  formSheet({
    title: 'Report a problem', submitLabel: 'Send report', intro: 'Reports go to the AmataShield team. Give facts and dates. False reports break the Code of Conduct.',
    fields: [{ name: 'category', label: 'What happened?', type: 'select', options: REPORT_CATS, value: listing ? 'fake_listing' : 'fake_user' },
      ...(tx && !user ? [{ name: 'target', label: 'Who are you reporting?', type: 'select', options: tx.people }] : []),
      { name: 'description', label: 'Describe it', type: 'textarea', required: true, maxlength: 2000 }],
    onSubmit: async (v) => {
      const body = { category: v.category, description: v.description };
      if (user) body.user = user; if (listing) body.listing_id = listing; if (tx) { body.transaction_id = tx.id; if (v.target) body.user = v.target; }
      const r = await api.post('/reports', body); toast(r.message);
    },
  });
}

// ---------- actions ----------
const refresh = () => S.rerender();
export const actions = {
  setUiLang: async (el) => { await api.patch('/users/me/settings', { language: el.dataset.v }).catch(() => {}); setLang(el.dataset.v); },
  setUiTheme: async (el) => { setTheme(el.dataset.v); await api.patch('/users/me/settings', { theme: el.dataset.v }).catch(() => {}); refresh(); },
  toggleNotifyEmail: async (el) => { await api.patch('/users/me/settings', { notify_email: el.checked }); toast('Saved'); },
  verifyEmail: () => formSheet({ title: 'Confirm your email', intro: 'We send a 6-digit code to this address.', submitLabel: 'Send code',
    fields: [{ name: 'email', label: 'Email', type: 'email', required: true, value: S.user.email || '' }],
    onSubmit: async (v) => {
      await api.post('/users/me/email/send-code', { email: v.email });
      setTimeout(() => formSheet({ title: 'Enter the code', submitLabel: 'Confirm', fields: [{ name: 'code', label: '6-digit code from the email', type: 'text', required: true, inputmode: 'numeric', maxlength: 6 }],
        onSubmit: async (c) => { await api.post('/users/me/email/verify', { code: c.code }); toast('Email confirmed'); refresh(); } }), 50);
    } }),
  deactivateMe: () => formSheet({ title: 'Deactivate my account?', intro: 'You will be logged out. Log in again any time to reactivate.', submitLabel: 'Deactivate', danger: true,
    fields: [{ name: 'password', label: 'Your password', type: 'password', required: true, autocomplete: 'current-password' }],
    onSubmit: async (v) => { await api.post('/users/me/deactivate', v); location.href = '/login.html'; } }),
  deleteMe: () => formSheet({ title: 'Delete my account', intro: 'This cannot be undone. Type DELETE to confirm.', submitLabel: 'Delete for good', danger: true,
    fields: [{ name: 'password', label: 'Your password', type: 'password', required: true, autocomplete: 'current-password' }, { name: 'confirm', label: 'Type DELETE', type: 'text', required: true }],
    onSubmit: async (v) => { const r = await api.post('/users/me/delete', v); alert(r.message); location.href = '/'; } }),
  uploadDoc: (el) => {
    const org = !!el.dataset.org;
    const types = Object.entries(DOC_LABEL).filter(([k]) => org || ['national_id', 'passport', 'driving_licence', 'other_id'].includes(k)).map(([value, label]) => ({ value, label }));
    formSheet({ title: 'Upload a document', submitLabel: 'Upload',
      fields: [{ name: 'doc_type', label: 'Document', type: 'select', options: types, value: org ? 'company_registration' : 'national_id' },
        { name: 'doc_number', label: 'Document number', type: 'text', maxlength: 40, hint: 'Required for ID, passport and driving licence.' },
        { name: 'file', label: 'Photo or PDF of the document', type: 'photo', required: true }],
      onSubmit: async (v) => { const fd = new FormData(); fd.append('doc_type', v.doc_type); if (v.doc_number) fd.append('doc_number', v.doc_number); fd.append('file', v.file); await api.upload('/users/me/documents', fd); toast('Uploaded. Staff will review it.'); refresh(); } });
  },
  siteFeedback: (el) => {
    const kind = el.dataset.kind;
    const title = { rating: 'Rate the website', bug: 'Report a bug', idea: 'Suggest an idea', complaint: 'Complaint or claim' }[kind];
    formSheet({ title, submitLabel: 'Send',
      fields: [...(kind === 'rating' ? [{ name: 'stars', label: 'Stars (1 = bad, 5 = excellent)', type: 'select', options: ['5', '4', '3', '2', '1'], value: '5' }] : []),
        ...(kind === 'complaint' ? [{ name: 'kind', label: 'Type', type: 'select', options: [{ value: 'complaint', label: 'Complaint about the service' }, { value: 'claim', label: 'Claim (I lost something because of the service)' }] }] : []),
        { name: 'message', label: kind === 'rating' ? 'Comment (optional)' : 'Message', type: 'textarea', required: kind !== 'rating', maxlength: 2000 }],
      onSubmit: async (v) => { await api.post('/feedback', { kind: v.kind || kind, stars: v.stars ? Number(v.stars) : undefined, message: v.message || undefined }); toast('Thank you. The team will read it.'); refresh(); } });
  },
  follow: async (el) => { if (el.dataset.on === '1') { await api.post(`/users/${el.dataset.id}/follow`); toast('Following'); } else { await api.del(`/users/${el.dataset.id}/follow`); toast('Stopped following'); } refresh(); },
  report: (el) => reportSheet({ user: el.dataset.user || null, listing: el.dataset.listing || null }),
  sendProof: (el) => formSheet({ title: 'Send proof of payment', submitLabel: 'Send', intro: 'Upload the MoMo message screenshot or the bank receipt.',
    fields: [{ name: 'amount_rwf', label: 'Amount paid (RWF)', type: 'number', required: true, min: 0, value: el.dataset.price }, { name: 'payment_reference', label: 'Transaction reference / ID', type: 'text', required: true, maxlength: 80 }, { name: 'file', label: 'Proof of payment', type: 'photo', required: true }],
    onSubmit: async (v) => { const fd = new FormData(); fd.append('plan_id', el.dataset.id); fd.append('amount_rwf', v.amount_rwf); fd.append('payment_reference', v.payment_reference); fd.append('file', v.file); await api.upload('/subscriptions', fd); toast('Sent. Staff will check it.'); refresh(); } }),
};
export { confirmSheet };
