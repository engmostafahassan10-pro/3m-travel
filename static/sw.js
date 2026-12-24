/* مكتب 3M — Service Worker (offline shell) */
const VERSION = '3m-v1.0.0';
const SHELL = [
  '/', '/bookings', '/customers', '/programs', '/reports', '/client',
  '/bookings/new', '/poster', '/settings',
  '/static/app.css', '/static/client.css', '/static/manifest.json', '/static/offline.html',
  '/static/img/icon-192.png', '/static/img/icon-512.png', '/static/img/logo.png',
  '/static/fonts/NotoSansArabic-Regular.ttf', '/static/fonts/NotoSansArabic-Bold.ttf'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // الملفات الثابتة: من الكاش أولاً
  if (url.pathname.startsWith('/static/')) {
    e.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        const copy = res.clone();
        caches.open(VERSION).then((c) => c.put(req, copy));
        return res;
      }).catch(() => caches.match('/static/offline.html')))
    );
    return;
  }

  // الصفحات: الشبكة أولاً، ولو مفيش نت نعرض النسخة المحفوظة
  e.respondWith(
    fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(VERSION).then((c) => c.put(req, copy));
      return res;
    }).catch(() => caches.match(req).then((hit) => hit || caches.match('/static/offline.html')))
  );
});
