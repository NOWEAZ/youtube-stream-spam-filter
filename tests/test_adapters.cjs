const test = require('node:test');
const assert = require('node:assert/strict');
const { expandXLink } = require('../extension/adapters.js');

const anchor = (href, textContent) => ({ href, textContent });

test('X t.co links are judged by the destination shown in the post', () => {
  assert.equal(expandXLink(anchor('https://t.co/AbC123', 'https://phishing.test/login')), 'https://phishing.test/login');
  assert.equal(expandXLink(anchor('https://t.co/AbC123', 'https://example.com/very/long/pa…')), 'https://example.com/very/long/pa');
  assert.equal(expandXLink(anchor('https://t.co/AbC123', 'open.kakao.com/o/promo')), 'https://open.kakao.com/o/promo');
});

test('non-t.co links and unreadable t.co text are left unchanged', () => {
  assert.equal(expandXLink(anchor('https://x.com/alice', '@alice')), 'https://x.com/alice');
  assert.equal(expandXLink(anchor('https://t.co/AbC123', '@alice')), 'https://t.co/AbC123');
  assert.equal(expandXLink(anchor('https://t.co/AbC123', '사진')), 'https://t.co/AbC123');
  assert.equal(expandXLink(anchor('https://t.co/AbC123', '')), 'https://t.co/AbC123');
});
