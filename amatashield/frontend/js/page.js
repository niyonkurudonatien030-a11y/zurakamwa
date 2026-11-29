// Shared start-up for the simple pages (landing, legal): theme, language, footer year.
import { initPrefs } from './prefs.js';
import { mountChat } from './chat.js';

initPrefs();
document.querySelectorAll('[data-year]').forEach((el) => { el.textContent = new Date().getFullYear(); });
if (document.querySelector('[data-chat-fab]')) mountChat();
// Contact details for the legal pages come from the server settings (CONTACT_EMAIL / CONTACT_PHONE on Render).
fetch('/api/public/config').then((r) => r.json()).then((c) => {
  document.querySelectorAll('[data-contact]').forEach((el) => {
    const parts = [c.contact_email, c.contact_phone, c.support_whatsapp && `WhatsApp ${c.support_whatsapp}`].filter(Boolean);
    if (parts.length) el.textContent = parts.join(' | ');
  });
}).catch(() => {});
