// Service worker de Flex Cyberpunk : installation, mode hors ligne, notifications.
// Hors ligne : "internet d'abord" ; la copie gardée sert sans connexion (ou si le réseau traîne).
var CACHE = "flex-v1";
var HOTES = [self.location.host, "pygame-web.github.io", "www.gstatic.com", "cdn.jsdelivr.net", "cdnjs.cloudflare.com"];

self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener("fetch", function (e) {
  var r = e.request, u = new URL(r.url);
  if (r.method !== "GET" || r.headers.has("range") || HOTES.indexOf(u.host) < 0) { return; }
  if (/(admin|supprimer-compte)\.html$/.test(u.pathname)) { return; }
  var cle = r.mode === "navigate" ? u.origin + u.pathname : r;   // ?source=app = même page
  var copie = caches.match(cle);
  var reseau = fetch(r).then(function (rep) {
    if (rep.status === 200 || rep.type === "opaque") {
      var double = rep.clone();
      e.waitUntil(caches.open(CACHE).then(function (c) { return c.put(cle, double); }).catch(function () {}));
    }
    return rep;
  });
  e.waitUntil(reseau.catch(function () {}));
  e.respondWith(new Promise(function (ok, ko) {
    var attente = setTimeout(function () { copie.then(function (c) { if (c) { ok(c); } }); }, 6000);
    reseau.then(function (rep) { clearTimeout(attente); ok(rep); }, function (err) {
      clearTimeout(attente);
      copie.then(function (c) { if (c) { ok(c); } else { ko(err); } });
    });
  }));
});

// ---------- notifications ----------
try {
  importScripts(
    "https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js",
    "https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging-compat.js"
  );
  firebase.initializeApp({
    apiKey: "AIzaSyCVozZHuFiU0Ho64lJhpNkE2V7B9JdPVWw",
    authDomain: "flex-cyberpunk-c49e8.firebaseapp.com",
    projectId: "flex-cyberpunk-c49e8",
    storageBucket: "flex-cyberpunk-c49e8.firebasestorage.app",
    messagingSenderId: "62235176856",
    appId: "1:62235176856:web:eef7cda18333fe1a3645ed"
  });
  var messaging = firebase.messaging();
  var sdkOk = true;
  messaging.onBackgroundMessage(function (p) {
    if (!p || p.notification) { return; }
    var d = p.data || {};
    return self.registration.showNotification(d.titre || "Flex Cyberpunk", {
      body: d.texte || "", icon: "pwa-icon-192.png", badge: "pwa-icon-192.png",
      tag: d.tag || "flex", data: { url: d.url || "./?source=notif" }
    });
  });
} catch (e) { /* pas de notifications cette fois, le jeu marche quand même */ }

self.addEventListener("push", function (e) {
  if (typeof sdkOk !== "undefined" && sdkOk) { return; }
  var p = {};
  try { p = e.data ? e.data.json() : {}; } catch (x) {}
  var n = p.notification || {}, d = p.data || {};
  e.waitUntil(self.registration.showNotification(n.title || d.titre || "Flex Cyberpunk", {
    body: n.body || d.texte || "", icon: "pwa-icon-192.png", badge: "pwa-icon-192.png",
    tag: d.tag || "flex", data: { url: d.url || "./?source=notif" }
  }));
});

self.addEventListener("notificationclick", function (e) {
  if (e.notification.data && e.notification.data.FCM_MSG) { return; }
  e.notification.close();
  var url = (e.notification.data && e.notification.data.url) || "./?source=notif";
  e.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (liste) {
      for (var i = 0; i < liste.length; i++) {
        if ("focus" in liste[i]) { return liste[i].focus(); }
      }
      return self.clients.openWindow(url);
    })
  );
});
