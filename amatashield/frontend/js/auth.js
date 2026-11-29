// Login, registration and the "account not active" + appeal screen.
import { api, apiConfig } from './api.js';
import { initPrefs } from './prefs.js';
import { DISTRICTS, esc } from './ui.js';

initPrefs();
apiConfig.redirectOn401 = false;   // a 401 on the login page just means "wrong password"
const $ = (id) => document.getElementById(id);
const show = (msg, id = 'err') => { const e = $(id); e.textContent = msg; e.classList.toggle('hidden', !msg); };

// If someone is already logged in, skip straight to the app.
api.get('/auth/me').then(() => { location.href = '/app.html'; }).catch(() => {});

const login = $('login');
if (login) {
  if (new URLSearchParams(location.search).get('reset')) { $('ok').textContent = 'Password changed. Log in with your new password.'; $('ok').classList.remove('hidden'); }
  let creds = null;
  login.addEventListener('submit', async (e) => {
    e.preventDefault(); show('');
    creds = { phone: login.phone.value, password: login.password.value };
    try {
      const r = await api.post('/auth/login', creds);
      if (r.note) sessionStorage.setItem('as_note', r.note);
      location.href = '/app.html';
    } catch (err) {
      if (err.code === 'STAFF_LOGIN') { location.href = '/staff.html'; return; }
      if (err.code === 'ACCOUNT_SUSPENDED' || err.code === 'ACCOUNT_BANNED') {
        $('loginCard').classList.add('hidden'); $('blocked').classList.remove('hidden');
        $('blockedMsg').textContent = err.message;
        if (err.data && err.data.document) $('docLink').href = err.data.document;
        if (err.data && err.data.appeal_open) { $('appeal').classList.add('hidden'); show('Your appeal is waiting for review.', 'appealDone'); }
        return;
      }
      show(err.message);
    }
  });
  $('backLogin').addEventListener('click', () => { $('blocked').classList.add('hidden'); $('loginCard').classList.remove('hidden'); });
  $('appeal').addEventListener('submit', async (e) => {
    e.preventDefault(); show('', 'appealErr');
    try {
      const r = await api.post('/appeals', { ...creds, message: $('appealMsg').value });
      $('appeal').classList.add('hidden'); show(r.message, 'appealDone');
    } catch (err) { show(err.message, 'appealErr'); }
  });
}

const reg = $('register');
if (reg) {
  const ROLES = [['farmer', 'Farmer', 'I sell milk'], ['buyer', 'Buyer', 'I buy milk'], ['driver', 'Driver / rider', 'I deliver milk'], ['collector', 'Supplier / collector', 'I gather and sell'], ['coop_admin', 'Cooperative', 'I manage a cooperative']];
  let role = 'farmer';
  const rolesEl = $('roles');
  const extra = $('extra');
  $('district').innerHTML = '<option value="">Choose district</option>' + DISTRICTS.map((d) => `<option>${esc(d)}</option>`).join('');
  const kindSelect = '<label for="account_kind">Account type</label><select id="account_kind"><option value="personal">Personal (one person)</option><option value="company">Company / business</option></select><div class="hint">Companies upload documents showing they operate legally; personal users upload an ID document. This gives the Verified badge.</div>';
  const drawRoles = () => {
    rolesEl.innerHTML = ROLES.map(([v, l, s]) => `<button type="button" class="role-opt ${v === role ? 'on' : ''}" data-role="${v}">${esc(l)}<small>${esc(s)}</small></button>`).join('');
    extra.innerHTML = role === 'driver'
      ? '<label for="vehicle_type">Vehicle</label><select id="vehicle_type"><option>motorcycle</option><option>bicycle</option><option>car</option><option>truck</option></select>'
      : role === 'coop_admin'
        ? '<label for="cooperative_name">Cooperative name *</label><input id="cooperative_name" required><div class="hint">Cooperatives upload documents showing they operate legally to get the Verified badge.</div>'
        : '<label for="business_name">Business / farm name (optional)</label><input id="business_name">' + (['buyer', 'collector'].includes(role) ? kindSelect : '');
  };
  rolesEl.addEventListener('click', (e) => { const b = e.target.closest('[data-role]'); if (b) { role = b.dataset.role; drawRoles(); } });
  drawRoles();
  reg.addEventListener('submit', async (e) => {
    e.preventDefault(); show('');
    const val = (id) => ($(id) || {}).value || '';
    const body = { role, full_name: val('full_name'), phone: val('phone'), password: val('password'), district: val('district'), email: val('email'), consent: $('consent').checked, language: document.documentElement.lang === 'rw' ? 'rw' : 'en' };
    if (role === 'driver') body.vehicle_type = val('vehicle_type');
    else if (role === 'coop_admin') body.cooperative_name = val('cooperative_name');
    else { if (val('business_name')) body.business_name = val('business_name'); if (val('account_kind')) body.account_kind = val('account_kind'); }
    for (const k of Object.keys(body)) if (body[k] === '') delete body[k];
    try { await api.post('/auth/register', body); location.href = '/app.html'; }
    catch (err) { show(err.message); }
  });
}
