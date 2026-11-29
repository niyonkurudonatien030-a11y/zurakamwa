// Password reset: request a code (email or WhatsApp-assisted), then enter it with a new password.
import { api, apiConfig } from './api.js';
import { initPrefs } from './prefs.js';

initPrefs();
apiConfig.redirectOn401 = false;
const $ = (id) => document.getElementById(id);
const show = (el, msg) => { el.textContent = msg || ''; el.classList.toggle('hidden', !msg); };
let phone = '';

api.get('/public/config').then((c) => { if (!c.email_enabled) $('emailOpt').classList.add('hidden'); }).catch(() => {});

$('req').addEventListener('submit', async (e) => {
  e.preventDefault(); show($('err1'));
  phone = $('phone').value;
  const channel = new FormData(e.target).get('channel');
  try {
    const r = await api.post('/auth/reset/request', { phone, channel });
    $('msg').textContent = r.message;
    $('step1').classList.add('hidden'); $('step2').classList.remove('hidden'); $('code').focus();
  } catch (err) { show($('err1'), err.message); }
});

$('conf').addEventListener('submit', async (e) => {
  e.preventDefault(); show($('err2'));
  try {
    await api.post('/auth/reset/confirm', { phone, code: $('code').value, new_password: $('new_password').value });
    location.href = '/login.html?reset=1';
  } catch (err) { show($('err2'), err.message); }
});
$('back').addEventListener('click', () => { $('step2').classList.add('hidden'); $('step1').classList.remove('hidden'); });
