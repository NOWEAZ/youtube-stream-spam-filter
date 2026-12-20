const test = require('node:test');
const assert = require('node:assert/strict');
const { expandXLink, resolveTarget } = require('../extension/adapters.js');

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

test('only video and reply pages are analysed; feeds, search and profiles are not', () => {
  const at = url => resolveTarget(new URL(url));
  assert.equal(at('https://www.youtube.com/watch?v=abc').targetId, 'abc');
  assert.equal(at('https://x.com/alice/status/1234567890').targetId, 'x:1234567890');
  assert.equal(at('https://www.threads.com/@alice/post/C9xAbCd123').targetId, 'threads:C9xAbCd123');
  for (const url of ['https://www.youtube.com/', 'https://www.youtube.com/results?search_query=test',
    'https://www.youtube.com/shorts/abc', 'https://x.com/home', 'https://www.threads.com/', 'https://www.threads.com/@alice']) {
    assert.equal(at(url), null, url);
  }
});
