// Staff sign-in: name + strong password, then an authenticator-app code or an email code.
import { api, apiConfig } from './api.js';
import { initPrefs } from './prefs.js';

initPrefs();
apiConfig.redirectOn401 = false;
const $ = (id) => document.getElementById(id);
const err = (id, m) => { $(id).textContent = m || ''; $(id).classList.toggle('hidden', !m); };
let method = 'totp', tempPw = '';

$('f1').addEventListener('submit', async (e) => {
  e.preventDefault(); err('e1');
  tempPw = $('password').value;
  try {
    const r = await api.post('/staff/login', { username: $('username').value, password: tempPw });
    $('s1').classList.add('hidden'); $('s2').classList.remove('hidden');
    if (r.step === 'enroll') {
      $('enroll').classList.remove('hidden');
      $('secret').textContent = r.secret.replace(/(.{4})/g, '$1 ').trim();
      $('otpLink').href = r.otpauth_uri;
    }
    const methods = r.step === 'enroll' ? ['totp'] : r.methods;
    method = methods[0] || 'totp';
    $('methods').innerHTML = methods.length > 1 ? methods.map((m) => `<button type="button" class="chip ${m === method ? 'on' : ''}" data-m="${m}">${m === 'totp' ? 'Authenticator app' : 'Email code'}</button>`).join('') : '';
    $('code').focus();
  } catch (ex) { err('e1', ex.message); }
});

$('methods').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-m]'); if (!b) return;
  method = b.dataset.m;
  $('methods').querySelectorAll('[data-m]').forEach((x) => x.classList.toggle('on', x === b));
  if (method === 'email') { try { await api.post('/staff/otp/email'); $('emailSent').classList.remove('hidden'); } catch (ex) { err('e2', ex.message); } }
});

$('f2').addEventListener('submit', async (e) => {
  e.preventDefault(); err('e2');
  try {
    const r = await api.post('/staff/verify', { method, code: $('code').value });
    if (r.must_change_password) { $('s2').classList.add('hidden'); $('enroll').classList.add('hidden'); $('s3').classList.remove('hidden'); $('cur').value = tempPw; return; }
    location.href = '/app.html#/staff';
  } catch (ex) {
    if (ex.code === 'STAFF_RESTART') { location.reload(); return; }
    err('e2', ex.message);
  }
});

$('f3').addEventListener('submit', async (e) => {
  e.preventDefault(); err('e3');
  try { await api.post('/users/me/password', { current_password: $('cur').value, new_password: $('npw').value }); location.href = '/app.html#/staff'; }
  catch (ex) { err('e3', ex.message); }
});
