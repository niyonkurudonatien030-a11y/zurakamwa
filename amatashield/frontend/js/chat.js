// Help chat. Answers common questions (English or Kinyarwanda) from the server FAQ; nothing is stored.
import { getLang } from './prefs.js';

const T = {
  en: { title: 'Ask AmataShield', hello: 'Hello! Ask me about payments, bookings, quality checks, passwords, verification or your account.', ph: 'Type your question...', send: 'Send', ai: 'AI answer from the FAQ - check important details with the team.', err: 'Could not reach the help service. Check your connection.' },
  rw: { title: 'Baza AmataShield', hello: "Muraho! Mbaza ku kwishyura, gutumiza, igipimo cy'ubuziranenge, ijambo ry'ibanga, kwemezwa cyangwa konti yawe.", ph: 'Andika ikibazo cyawe...', send: 'Ohereza', ai: "Igisubizo cya AI gishingiye ku bibazo bikunze kubazwa - genzura ibintu by'ingenzi n'itsinda.", err: "Ntibishobotse kugera kuri serivisi y'ubufasha. Reba murandasi yawe." },
};

function esc(s) { return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

export function chatBox(container) {
  const lang = getLang(), t = T[lang];
  container.setAttribute('data-no-translate', '');
  container.innerHTML = `<div class="chat-box"><div class="chat-log" aria-live="polite"><div class="bubble bot">${esc(t.hello)}</div></div>
    <div class="chat-sugg"></div><form class="chat-form"><input name="q" maxlength="500" autocomplete="off" placeholder="${esc(t.ph)}" aria-label="${esc(t.ph)}"><button class="btn small" type="submit">${esc(t.send)}</button></form></div>`;
  const log = container.querySelector('.chat-log'), sugg = container.querySelector('.chat-sugg'), form = container.querySelector('form');
  const add = (cls, html) => { const b = document.createElement('div'); b.className = 'bubble ' + cls; b.innerHTML = html; log.appendChild(b); log.scrollTop = log.scrollHeight; };
  const drawSugg = (list) => { sugg.innerHTML = (list || []).map((s) => `<button type="button">${esc(s)}</button>`).join(''); };
  async function ask(q) {
    add('me', esc(q));
    try {
      const r = await fetch('/api/assistant', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'AmataShield' }, body: JSON.stringify({ message: q, lang }) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error);
      add('bot', esc(d.answer) + (d.source === 'ai' ? `<span class="src">${esc(t.ai)}</span>` : ''));
      drawSugg(d.suggestions);
    } catch (e) { add('bot', esc(e.message || t.err)); }
  }
  form.addEventListener('submit', (e) => { e.preventDefault(); const q = form.q.value.trim(); if (q) { form.q.value = ''; ask(q); } });
  sugg.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) ask(b.textContent); });
  drawSugg(lang === 'rw' ? ['Nishyurwa nte?', "Nibagiwe ijambo ry'ibanga"] : ['How do I get paid?', 'I forgot my password']);
}

// Floating "Help" button for the landing page.
export function mountChat() {
  const fab = document.querySelector('[data-chat-fab]');
  let panel = null;
  fab.addEventListener('click', () => {
    if (panel) { panel.remove(); panel = null; return; }
    panel = document.createElement('div');
    panel.className = 'chat-panel';
    document.body.appendChild(panel);
    chatBox(panel);
    panel.querySelector('input').focus();
  });
}
