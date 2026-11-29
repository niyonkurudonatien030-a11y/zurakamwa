// Run with:  node tests/frontend_unit.mjs      (tests the pure helper functions in frontend/js/ui.js without a browser)
import assert from 'node:assert/strict';
import { esc, html, raw, rwf, litres, sg, STATUS } from '../frontend/js/ui.js';

assert.equal(esc('<img src=x onerror=alert(1)>'), '&lt;img src=x onerror=alert(1)&gt;');
const evil = '"><script>alert(1)</script>';
assert.ok(!html`<a title="${evil}">${evil}</a>`.s.includes('<script>'), 'user text must be escaped in attributes and text');
assert.equal(html`<b>${raw('<i>ok</i>')}</b>`.s, '<b><i>ok</i></b>');
assert.equal(html`${[html`<li>${'a&b'}</li>`, html`<li>2</li>`]}`.s, '<li>a&amp;b</li><li>2</li>');
assert.equal(html`${null}${false}${undefined}x`.s, 'x');
assert.equal(rwf(13300), '13,300 RWF');
assert.equal(litres(38), '38 L');
assert.equal(sg(1.029), '1.029');
for (const s of ['REQUESTED', 'AGREED', 'IN_TRANSIT', 'DELIVERED', 'ACCEPTED', 'COMPLETED', 'DISPUTED', 'EXPIRED', 'DECLINED', 'CANCELLED']) assert.ok(STATUS[s], s);
console.log('frontend helper tests: all passed');
