{% verbatim %}
/* GeoGuard bystander alerts service worker (scope /alert/). */
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (event) { event.waitUntil(self.clients.claim()); });

self.addEventListener('push', function (event) {
  var data = { title: 'Restricted area alert', body: 'Open the alert page for details.', url: '/alert/' };
  if (event.data) {
    try { data = Object.assign(data, event.data.json()); }
    catch (e) { data.body = event.data.text(); }
  }
  var critical = data.level === 'CRITICAL';
  event.waitUntil(self.registration.showNotification(data.title, {
    body: data.body,
    tag: data.tag || 'geoguard-alert',
    renotify: true,
    requireInteraction: critical,
    vibrate: critical ? [500, 200, 500, 200, 900] : [300, 150, 300],
    data: { url: data.url || '/alert/' }
  }));
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  var target = (event.notification.data && event.notification.data.url) || '/alert/';
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (list) {
    for (var i = 0; i < list.length; i++) {
      if (list[i].url.indexOf('/alert/') !== -1 && 'focus' in list[i]) return list[i].focus();
    }
    return self.clients.openWindow(target);
  }));
});
{% endverbatim %}
