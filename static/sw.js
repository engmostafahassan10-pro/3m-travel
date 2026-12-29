/* مكتب 3M — Service Worker
   الشبكة أولاً لكل حاجة (HTML + JS + CSS)، والكاش للطوارئ بس،
   عشان أي تحديث يظهر فورًا ومحدش يعلق على نسخة قديمة.
   لو السيرفر رد خطأ (502 وقت الريلود) أو الشبكة قطعت، بنعرض صفحة عربية مفهومة. */
const VERSION = '3m-v1.3.0';
const MAINT = '/static/maintenance.html';
const OFFLINE = '/static/offline.html';
const SHELL = [
  '/', '/app', '/bookings', '/customers', '/programs', '/reports', '/client',
  '/posters', '/settings', MAINT, OFFLINE
];
const APP_SHELL = '/app';   // شاشة البداية: بتترسم من الكاش فورًا عشان مفيش فاصل أسود قبل الانترو

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(VERSION)
      .then((c) => Promise.all(SHELL.map((u) => c.add(u).catch(() => null))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('message', (e) => {
  if (e.data === 'skipWaiting') self.skipWaiting();
});

function fallback(req) {
  if (req.mode === 'navigate') {
    return caches.match(MAINT).then((hit) => hit || caches.match(OFFLINE));
  }
  return caches.match(req).then((hit) => hit || new Response('', { status: 504 }));
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // شاشة البداية /app: الكاش الأول (لو موجود) والتحديث في الخلفية — الانترو يرسم قبل ما الشبكة ترد
  if (req.mode === 'navigate' && url.pathname === APP_SHELL) {
    e.respondWith(
      caches.open(VERSION).then((c) =>
        c.match(APP_SHELL).then((hit) => {
          const net = fetch(req, { cache: 'no-store' })
            .then((res) => {
              if (res && res.status === 200 && res.type === 'basic') {
                c.put(APP_SHELL, res.clone()).catch(() => {});
              }
              return res;
            })
            .catch(() => null);
          if (hit) { net.then(() => {}).catch(() => {}); return hit; }
          return net.then((r) => r || fallback(req));
        })
      )
    );
    return;
  }

  e.respondWith(
    fetch(req, { cache: 'no-store' })
      .then((res) => {
        if (res && res.status >= 500) {
          return fallback(req).then((hit) => hit || res);
        }
        if (res && res.status === 200 && res.type === 'basic') {
          const copy = res.clone();
          caches.open(VERSION).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      })
      .catch(() => fallback(req))
  );
});
