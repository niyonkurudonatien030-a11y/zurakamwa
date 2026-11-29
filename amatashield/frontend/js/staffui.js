// Staff console. What each person sees depends on their staff role (see backend/staff.py).
import { api } from './api.js';
import { S, go } from './state.js';
import { ROLE_LABEL, fmtDate, fmtDay, formSheet, html, icon, infoSheet, pill, raw, rwf, setHtml, toast } from './ui.js';

const can = (p) => (S.user.permissions || []).includes(p) || S.user.staff_role === 'owner';
const CAT = [{ value: 'conduct', label: 'Code of Conduct' }, { value: 'terms', label: 'Terms of Use' }, { value: 'role_agreement', label: 'Role agreement' }, { value: 'privacy', label: 'Privacy rules' }];
const STATUS_PILL = { active: ['Active', 'green'], suspended: ['Suspended', 'red'], banned: ['Banned', 'red'], self_deactivated: ['Deactivated by user', ''], closed: ['Closed by user', ''] };
const back = html`<a href="#/staff">&larr; Staff console</a>`;

export function staffTabs() {
  const t = [['#/staff', 'home', 'Console']];
  if (can('users.view')) t.push(['#/staff/users', 'users', 'Users']);
  if (can('reports.view') || can('appeals.view')) t.push(['#/staff/reports', 'alert', 'Cases']);
  if (can('deals.view')) t.push(['#/deals', 'deals', 'Deals']);
  t.push(['#/me', 'user', 'Me']);
  return t;
}

export async function consoleView(main) {
  if (S.user.must_change_password) return go('#/settings');
  const o = await api.get('/staff/overview');
  const LINKS = { users: '#/staff/users', suspended_or_banned: '#/staff/users?status=suspended', documents_to_review: '#/staff/docs', password_resets: '#/staff/resets', open_reports: '#/staff/reports', open_appeals: '#/staff/appeals', new_feedback: '#/staff/feedback', subscription_proofs: '#/staff/subs', deals: '#/deals', open_disputes: '#/disputes' };
  setHtml(main, html`<div class="staff-hero"><h1>Staff console</h1><p>${S.user.full_name} - ${o.role_label}</p></div>
    <div class="grid2">${Object.entries(o.counts).map(([k, v]) => html`<a class="stat card-link ${v && k !== 'users' && k !== 'deals' ? 'gold' : 'navy'}" href="${LINKS[k] || '#/staff'}"><b>${v}</b><span>${k.replace(/_/g, ' ')}</span></a>`)}</div>
    <div class="card mt12"><h3>Work</h3>
      ${can('docs.review') ? html`<a class="list-item" href="#/staff/docs">${icon('file', 'sm')} Verification documents</a>` : ''}
      ${can('resets.handle') ? html`<a class="list-item" href="#/staff/resets">${icon('lock', 'sm')} WhatsApp password resets</a>` : ''}
      ${can('reports.view') ? html`<a class="list-item" href="#/staff/reports">${icon('alert', 'sm')} Reports (fake users, scams)</a>` : ''}
      ${can('appeals.view') ? html`<a class="list-item" href="#/staff/appeals">${icon('shield', 'sm')} Appeals</a>` : ''}
      ${can('feedback.view') ? html`<a class="list-item" href="#/staff/feedback">${icon('chat', 'sm')} Website feedback and claims</a>` : ''}
      ${can('subs.review') || can('plans.manage') ? html`<a class="list-item" href="#/staff/subs">${icon('wallet', 'sm')} Pilot subscriptions</a>` : ''}
      ${can('staff.manage') ? html`<a class="list-item" href="#/staff/members">${icon('users', 'sm')} Staff accounts</a>` : ''}
      ${can('audit') ? html`<button class="list-item btn ghost block mt8" data-act="auditVerify">Verify audit history</button><div id="auditOut"></div>` : ''}</div>
    ${o.system ? html`<div class="card"><h3>System (IT)</h3><dl class="kv">${Object.entries(o.system).map(([k, v]) => html`<dt>${k.replace(/_/g, ' ')}</dt><dd>${typeof v === 'boolean' ? (v ? 'yes' : 'no') : v}</dd>`)}</dl>
      <p class="small muted">Keys and passwords are set in Render > Environment. Logs are in Render > Logs. Health check: <a href="/api/health" target="_blank">/api/health</a>.</p></div>` : ''}`);
}

// ---------- users ----------
let userQ = '';
export async function usersView(main, query) {
  const status = new URLSearchParams(query || '').get('status') || '';
  const list = await api.get('/staff/users?' + new URLSearchParams({ q: userQ, status }));
  setHtml(main, html`${back}<h1 class="mt8">Users</h1>
    <form class="inline-form" data-search><input name="q" value="${userQ}" placeholder="Name, phone or business"><button class="btn small">Search</button></form>
    <div class="chips mt8">${[['', 'All'], ['active', 'Active'], ['suspended', 'Suspended'], ['banned', 'Banned']].map(([v, l]) => html`<a class="chip ${status === v ? 'on' : ''}" href="#/staff/users${v ? '?status=' + v : ''}">${l}</a>`)}</div>
    <div class="card">${list.length ? list.map((u) => html`<a class="list-item" href="#/staff/user/${u.public_id}"><div class="row between"><b>${u.full_name}</b>${pill(STATUS_PILL[u.account_status] || [u.account_status, ''])}</div>
      <div class="small muted">${ROLE_LABEL[u.role]} - ${u.account_kind} - ${u.phone} - ${u.district || ''}</div>
      <div class="small">${u.is_verified ? pill(['Verified', 'green']) : pill(['Not verified', ''])} ${u.docs_pending ? pill([u.docs_pending + ' document(s) to review', 'gold']) : ''} ${u.strikes ? pill([u.strikes + ' strike(s)', 'red']) : ''}</div></a>`) : html`<div class="empty">No users found.</div>`}</div>`);
  main.querySelector('[data-search]').addEventListener('submit', (e) => { e.preventDefault(); userQ = e.target.q.value.trim(); S.rerender(); });
}

export async function userDetailView(main, id) {
  const u = await api.get('/staff/users/' + id);
  setHtml(main, html`<a href="#/staff/users">&larr; Users</a><div class="card mt8"><div class="row between"><h2>${u.full_name}</h2>${pill(STATUS_PILL[u.account_status] || [u.account_status, ''])}</div>
    <dl class="kv"><dt>Role</dt><dd>${ROLE_LABEL[u.role]} (${u.account_kind})</dd><dt>Phone</dt><dd>${u.phone}</dd><dt>Email</dt><dd>${u.email || '-'}</dd><dt>Business</dt><dd>${u.business_name || '-'}</dd><dt>District</dt><dd>${u.district || '-'}</dd>
      <dt>Verified</dt><dd>${u.is_verified ? 'yes' : 'no'}</dd><dt>Strikes</dt><dd>${u.strikes} of 3</dd>${u.suspended_until ? html`<dt>Suspended until</dt><dd>${fmtDate(u.suspended_until)}</dd>` : ''}
      <dt>Rating</dt><dd>${u.rating.count ? `${u.rating.average} / 5 (${u.rating.count})` : '-'}</dd><dt>Joined</dt><dd>${fmtDay(u.created_at)}</dd><dt>Last seen</dt><dd>${fmtDate(u.last_seen_at)}</dd></dl>
    <div class="btn-row">${can('moderate.warn') ? html`<button class="btn small ghost" data-act="moderate" data-id="${u.public_id}" data-do="WARNING">Warn</button>` : ''}
      ${can('moderate.suspend') ? html`<button class="btn small" data-act="moderate" data-id="${u.public_id}" data-do="SUSPENSION">Suspend</button>` : ''}
      ${can('moderate.ban') ? html`<button class="btn small danger" data-act="moderate" data-id="${u.public_id}" data-do="BAN">Ban</button>` : ''}
      ${can('moderate.suspend') && ['suspended', 'banned'].includes(u.account_status) ? html`<button class="btn small gold" data-act="moderate" data-id="${u.public_id}" data-do="REINSTATE">Reinstate</button>` : ''}</div></div>
    <div class="card"><h3>Documents</h3>${u.documents.length ? u.documents.map((d) => html`<div class="list-item"><div class="row between"><b>${d.doc_type.replace(/_/g, ' ')}</b>${pill([d.status.toLowerCase(), d.status === 'APPROVED' ? 'green' : d.status === 'PENDING' ? 'gold' : 'red'])}</div><div class="small">Number: ${d.doc_number || '-'}</div>${can('docs.review') ? html`<a class="small" href="/api/staff/docs/${d.id}/file" target="_blank" rel="noopener">Open file</a>` : ''}</div>`) : html`<div class="empty">No documents.</div>`}</div>
    <div class="card"><h3>Enforcement history</h3>${u.moderation.length ? u.moderation.map((m) => html`<div class="list-item"><b>${m.action}</b> ${m.strike ? pill(['strike', 'red']) : ''} <span class="small muted">${m.category} - ${fmtDate(m.created_at)} - ${m.by_staff || 'system'}</span>${m.until ? html`<div class="small">Until ${fmtDate(m.until)}</div>` : ''}${m.internal_note ? html`<div class="small">${m.internal_note}</div>` : ''}</div>`) : html`<div class="empty">None.</div>`}</div>
    <div class="card"><h3>Reports against this user</h3>${u.reports_against.length ? u.reports_against.map((r) => html`<div class="list-item"><b>${r.category.replace(/_/g, ' ')}</b> ${pill([r.status.toLowerCase(), ''])}<div class="small">${r.description}</div></div>`) : html`<div class="empty">None.</div>`}</div>`);
}

// ---------- documents ----------
export async function docsView(main) {
  const list = await api.get('/staff/docs');
  setHtml(main, html`${back}<h1 class="mt8">Verification documents</h1><div class="notice info small">Check the photo matches the name, the number is readable, and for companies/cooperatives that the document shows legal operation. Write a reason when you refuse.</div>
    <div class="card">${list.length ? list.map((d) => html`<div class="list-item"><div class="row between"><b>${d.user_name}</b>${pill([d.account_kind, ''])}</div><div class="small">${d.doc_type.replace(/_/g, ' ')} - number <b>${d.doc_number || '-'}</b> - ${fmtDate(d.created_at)}</div>
      <div class="btn-row mt8"><a class="btn small ghost" href="/api/staff/docs/${d.id}/file" target="_blank" rel="noopener">Open file</a><button class="btn small gold" data-act="reviewDoc" data-id="${d.id}" data-ok="1">Approve</button><button class="btn small ghost" data-act="reviewDoc" data-id="${d.id}" data-ok="0">Refuse</button></div></div>`) : html`<div class="empty">Nothing to review.</div>`}</div>`);
}

// ---------- WhatsApp resets ----------
export async function resetsView(main) {
  const list = await api.get('/staff/resets');
  setHtml(main, html`${back}<h1 class="mt8">WhatsApp password resets</h1>
    <div class="notice info small">Before sending a code, make sure the request is genuine (for example call the number). Send the code only from the official AmataShield WhatsApp number. Never ask the user for their password.</div>
    <div class="card">${list.length ? list.map((r) => html`<div class="list-item"><div class="row between"><b>${r.full_name}</b>${pill([r.status === 'CODE_SENT' ? 'code sent' : 'waiting', r.status === 'CODE_SENT' ? 'green' : 'gold'])}</div><div class="small muted">${ROLE_LABEL[r.role]} - ${r.phone} - ${fmtDate(r.created_at)}</div>
      <div class="btn-row mt8"><button class="btn small gold" data-act="resetCode" data-id="${r.id}">${r.status === 'CODE_SENT' ? 'New code' : 'Make code and open WhatsApp'}</button><button class="btn small ghost" data-act="resetClose" data-id="${r.id}">Close</button></div></div>`) : html`<div class="empty">No reset requests.</div>`}</div>`);
}

// ---------- reports ----------
export async function reportsView(main) {
  const list = await api.get('/staff/reports');
  setHtml(main, html`${back}<h1 class="mt8">Reports</h1>${can('appeals.view') ? html`<div class="chips"><a class="chip on" href="#/staff/reports">Reports</a><a class="chip" href="#/staff/appeals">Appeals</a></div>` : ''}
    <div class="card">${list.length ? list.map((r) => html`<div class="list-item"><div class="row between"><b>${r.category.replace(/_/g, ' ')}</b><span class="small muted">${fmtDate(r.created_at)}</span></div>
      <div class="small">Against <a href="#/staff/user/${r.target}">${r.target_name}</a> (${r.target_strikes} strike(s)) - by ${r.reporter}${r.transaction_id ? html` - deal <a href="#/transaction/${r.transaction_id}">${r.transaction_id}</a>` : ''}${r.listing_id ? html` - listing <a href="#/listing/${r.listing_id}">${r.listing_id}</a>` : ''}</div>
      <p>${r.description}</p>${can('reports.decide') ? html`<div class="btn-row"><button class="btn small gold" data-act="decideReport" data-id="${r.id}" data-up="1">Uphold</button><button class="btn small ghost" data-act="decideReport" data-id="${r.id}" data-up="0">Dismiss</button></div>` : ''}</div>`) : html`<div class="empty">No open reports.</div>`}</div>`);
}

export async function appealsView(main) {
  const list = await api.get('/staff/appeals');
  setHtml(main, html`${back}<h1 class="mt8">Appeals</h1><div class="chips">${can('reports.view') ? html`<a class="chip" href="#/staff/reports">Reports</a>` : ''}<a class="chip on" href="#/staff/appeals">Appeals</a></div>
    <div class="notice info small">An appeal should be heard by someone who did not make the first decision.</div>
    <div class="card">${list.length ? list.map((a) => html`<div class="list-item"><div class="row between"><a href="#/staff/user/${a.user}"><b>${a.full_name}</b></a>${pill([a.account_status, 'red'])}</div><div class="small muted">${a.category || ''} - ${a.strikes} strike(s) - ${fmtDate(a.created_at)}</div><p>${a.message}</p>
      ${can('appeals.decide') ? html`<div class="btn-row"><button class="btn small gold" data-act="decideAppeal" data-id="${a.id}" data-ok="1">Accept and reinstate</button><button class="btn small ghost" data-act="decideAppeal" data-id="${a.id}" data-ok="0">Reject</button></div>` : ''}</div>`) : html`<div class="empty">No open appeals.</div>`}</div>`);
}

// ---------- feedback ----------
export async function feedbackView(main) {
  const d = await api.get('/staff/feedback');
  setHtml(main, html`${back}<h1 class="mt8">Website feedback and claims</h1>
    <div class="card"><b>Website rating:</b> ${d.site_rating.count ? `${d.site_rating.average} / 5 from ${d.site_rating.count} rating(s)` : 'no ratings yet'}</div>
    <div class="card">${d.items.length ? d.items.map((f) => html`<div class="list-item"><div class="row between"><b>${f.kind}</b>${pill([f.status.replace('_', ' ').toLowerCase(), f.status === 'CLOSED' ? 'green' : 'gold'])}</div>
      <div class="small muted">${f.full_name || 'anonymous'} - ${fmtDate(f.created_at)}${f.stars ? ` - ${f.stars} star(s)` : ''}</div>${f.message ? html`<p>${f.message}</p>` : ''}${f.staff_note ? html`<div class="small">Reply: ${f.staff_note}</div>` : ''}
      ${can('feedback.handle') && f.status !== 'CLOSED' ? html`<button class="btn small ghost mt8" data-act="handleFeedback" data-id="${f.id}">Reply / change status</button>` : ''}</div>`) : html`<div class="empty">No feedback yet.</div>`}</div>`);
}

// ---------- subscriptions ----------
export async function subsView(main) {
  const [plans, pending] = await Promise.all([api.get('/staff/plans'), can('subs.review') ? api.get('/staff/subscriptions') : []]);
  setHtml(main, html`${back}<h1 class="mt8">Pilot subscriptions</h1>
    <div class="card"><div class="row between"><h3>Plans</h3>${can('plans.manage') ? html`<button class="btn small gold" data-act="newPlan">${icon('plus', 'sm')} New plan</button>` : ''}</div>
      ${plans.length ? plans.map((p) => html`<div class="list-item"><div class="row between"><b>${p.name}</b><span>${rwf(p.price_rwf)} / ${p.period_days} days</span></div><div class="small muted">${p.audience || ''} ${p.is_active ? '' : '- hidden'}</div>${can('plans.manage') ? html`<button class="btn small ghost mt8" data-act="togglePlan" data-id="${p.id}">${p.is_active ? 'Hide' : 'Show'}</button>` : ''}</div>`) : html`<div class="empty">No plans yet. Everything stays free during the pilot.</div>`}</div>
    ${can('subs.review') ? html`<div class="card"><h3>Payment proofs to check</h3><p class="small muted">Accept only after you see the money in the AmataShield MoMo or bank statement.</p>${pending.length ? pending.map((s) => html`<div class="list-item"><div class="row between"><b>${s.full_name}</b><span>${s.plan}</span></div><div class="small">${rwf(s.amount_rwf)} paid (price ${rwf(s.price_rwf)}) - ref <b>${s.payment_reference}</b> - ${s.phone}</div>
      <div class="btn-row mt8"><a class="btn small ghost" href="/api/staff/subscriptions/${s.id}/proof" target="_blank" rel="noopener">Open proof</a><button class="btn small gold" data-act="decideSub" data-id="${s.id}" data-ok="1">Accept</button><button class="btn small ghost" data-act="decideSub" data-id="${s.id}" data-ok="0">Refuse</button></div></div>`) : html`<div class="empty">Nothing to check.</div>`}</div>` : ''}`);
}

// ---------- staff accounts ----------
export async function membersView(main) {
  const list = await api.get('/staff/members');
  setHtml(main, html`${back}<h1 class="mt8">Staff accounts</h1><button class="btn gold block" data-act="newMember">${icon('plus', 'sm')} Add a staff member</button>
    <div class="card mt12">${list.map((m) => html`<div class="list-item"><div class="row between"><b>${m.full_name}</b>${pill([m.role_label, m.staff_role === 'owner' ? 'gold' : ''])}</div><div class="small muted">@${m.username} ${m.email ? '- ' + m.email : ''} - ${m.totp_enabled ? 'authenticator set' : 'authenticator not set'} - last seen ${fmtDate(m.last_seen_at)}</div>
      ${m.username !== S.user.username ? html`<div class="btn-row mt8"><button class="btn small ghost" data-act="memberReset" data-id="${m.id}">Reset password and code</button><button class="btn small ghost" data-act="memberActive" data-id="${m.id}" data-do="${m.is_active ? 'deactivate' : 'activate'}">${m.is_active ? 'Remove access' : 'Give access back'}</button></div>` : ''}</div>`)}</div>
    <div class="notice info small">Remove access the day a staff member leaves. Each person must have their own account; never share a login.</div>`);
}

// ---------- actions ----------
const refresh = () => S.rerender();
export const actions = {
  moderate: (el) => {
    const a = el.dataset.do, id = el.dataset.id;
    const title = { WARNING: 'Warn this user', SUSPENSION: 'Suspend this user', BAN: 'Ban this user permanently', REINSTATE: 'Reinstate this user' }[a];
    formSheet({ title, danger: a === 'BAN', submitLabel: title.split(' ')[0],
      intro: a === 'REINSTATE' ? 'The account becomes active again.' : 'The user is told which document was not followed, not your internal note.',
      fields: [...(a !== 'REINSTATE' ? [{ name: 'category', label: 'Document not followed', type: 'select', options: CAT }] : []),
        ...(a === 'SUSPENSION' ? [{ name: 'days', label: 'Days (depends on the case)', type: 'number', min: 1, max: 365, value: 7, required: true }] : []),
        ...(a === 'WARNING' || a === 'SUSPENSION' ? [{ name: 'strike', label: 'Count as a strike (fake post, booked milk sold elsewhere...). The 3rd strike bans the account.', type: 'checkbox' }] : []),
        { name: 'note', label: 'Internal reason (kept in the case file)', type: 'textarea', required: a === 'SUSPENSION' || a === 'BAN' }],
      onSubmit: async (v) => { const r = await api.post(`/staff/users/${id}/moderate`, { action: a, ...v }); toast(r.auto_ban ? 'Third strike: account banned' : 'Done'); refresh(); } });
  },
  reviewDoc: (el) => {
    const ok = el.dataset.ok === '1';
    if (ok) return api.post(`/staff/docs/${el.dataset.id}/review`, { approve: true }).then(() => { toast('Approved - user is verified'); refresh(); });
    formSheet({ title: 'Refuse document', fields: [{ name: 'note', label: 'Reason shown to the user', type: 'text', required: true, placeholder: 'e.g. Photo is blurred; number not readable' }],
      onSubmit: async (v) => { await api.post(`/staff/docs/${el.dataset.id}/review`, { approve: false, note: v.note }); refresh(); } });
  },
  resetCode: async (el) => {
    const r = await api.post(`/staff/resets/${el.dataset.id}/code`);
    infoSheet('Send this code by WhatsApp', html`<div class="code-big" data-no-translate>${r.code}</div><p class="small">Valid for ${r.minutes} minutes. The button opens WhatsApp with the message ready; check the number, then press send.</p><a class="btn gold block" href="${r.whatsapp_url}" target="_blank" rel="noopener">Open WhatsApp</a>`);
    refresh();
  },
  resetClose: async (el) => { await api.post(`/staff/resets/${el.dataset.id}/close`); refresh(); },
  decideReport: (el) => {
    const up = el.dataset.up === '1';
    formSheet({ title: up ? 'Uphold report' : 'Dismiss report', submitLabel: up ? 'Uphold' : 'Dismiss',
      fields: [{ name: 'note', label: 'Decision reason', type: 'textarea', required: true },
        ...(up ? [{ name: 'action', label: 'Action on the account', type: 'select', options: [{ value: '', label: 'No action' }, { value: 'WARNING', label: 'Warning' }, { value: 'SUSPENSION', label: 'Temporary suspension' }, ...(can('moderate.ban') ? [{ value: 'BAN', label: 'Permanent ban' }] : [])] },
          { name: 'category', label: 'Document not followed', type: 'select', options: CAT }, { name: 'days', label: 'Suspension days', type: 'number', min: 1, max: 365, value: 7 },
          { name: 'strike', label: 'Count as a strike (3 strikes = ban)', type: 'checkbox', value: true }] : [])],
      onSubmit: async (v) => { const body = { uphold: up, note: v.note }; if (up && v.action) Object.assign(body, { action: v.action, category: v.category, days: v.days, strike: v.strike }); const r = await api.post(`/staff/reports/${el.dataset.id}/decide`, body); toast(r.enforcement && r.enforcement.auto_ban ? 'Third strike: account banned' : 'Decision saved'); refresh(); } });
  },
  decideAppeal: (el) => formSheet({ title: el.dataset.ok === '1' ? 'Accept appeal' : 'Reject appeal', fields: [{ name: 'note', label: 'Reason', type: 'textarea', required: true }],
    onSubmit: async (v) => { await api.post(`/staff/appeals/${el.dataset.id}/decide`, { accept: el.dataset.ok === '1', note: v.note }); refresh(); } }),
  handleFeedback: (el) => formSheet({ title: 'Reply to feedback', fields: [{ name: 'status', label: 'Status', type: 'select', options: [{ value: 'IN_PROGRESS', label: 'In progress' }, { value: 'CLOSED', label: 'Closed' }] }, { name: 'staff_note', label: 'Reply to the user (optional)', type: 'textarea' }],
    onSubmit: async (v) => { await api.post(`/staff/feedback/${el.dataset.id}`, v); refresh(); } }),
  newPlan: () => formSheet({ title: 'New pilot plan', intro: 'Do not invent prices: decide them from pilot evidence.',
    fields: [{ name: 'name', label: 'Name', type: 'text', required: true }, { name: 'audience', label: 'For whom (e.g. cooperatives)', type: 'text' }, { name: 'price_rwf', label: 'Price (RWF)', type: 'number', min: 0, required: true }, { name: 'period_days', label: 'Period (days)', type: 'number', min: 1, value: 30, required: true }, { name: 'pay_to', label: 'Where to pay (e.g. MoMo Pay code)', type: 'text' }, { name: 'description', label: 'What it includes', type: 'textarea' }],
    onSubmit: async (v) => { await api.post('/staff/plans', v); refresh(); } }),
  togglePlan: async (el) => { await api.post(`/staff/plans/${el.dataset.id}/toggle`); refresh(); },
  decideSub: (el) => {
    const ok = el.dataset.ok === '1';
    formSheet({ title: ok ? 'Accept payment' : 'Refuse payment proof', fields: [{ name: 'note', label: ok ? 'Note (optional)' : 'Reason shown to the user', type: 'text', required: !ok }],
      onSubmit: async (v) => { await api.post(`/staff/subscriptions/${el.dataset.id}/decide`, { accept: ok, note: v.note || undefined }); refresh(); } });
  },
  newMember: () => formSheet({ title: 'Add a staff member', intro: 'They sign in at the staff page (the three dots at the bottom of the home page) and must set up an authenticator app.',
    fields: [{ name: 'full_name', label: 'Full name', type: 'text', required: true }, { name: 'username', label: 'Staff name (for sign-in)', type: 'text', required: true, autocomplete: 'off' },
      { name: 'staff_role', label: 'Role', type: 'select', options: [{ value: 'operations', label: 'Operations (support) admin' }, { value: 'dispute_reviewer', label: 'Dispute reviewer / lawyer' }, { value: 'legal_adviser', label: 'External legal adviser (read-only)' }, { value: 'it_admin', label: 'IT admin' }, ...(S.user.staff_role === 'owner' ? [{ value: 'owner', label: 'Owner' }] : [])] },
      { name: 'email', label: 'Email (for email codes, optional)', type: 'email' }],
    onSubmit: async (v) => { const r = await api.post('/staff/members', v); setTimeout(() => infoSheet('Temporary password', html`<div class="secret" data-no-translate>${r.temporary_password}</div><p class="small">${r.message}</p>`), 50); refresh(); } }),
  memberReset: async (el) => { const r = await api.post(`/staff/members/${el.dataset.id}/reset`); infoSheet('New temporary password', html`<div class="secret" data-no-translate>${r.temporary_password}</div><p class="small">The authenticator was also reset; they set it up again at sign-in.</p>`); },
  memberActive: async (el) => { await api.post(`/staff/members/${el.dataset.id}/${el.dataset.do}`); refresh(); },
};
export { raw };
