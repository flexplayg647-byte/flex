// Service worker de Flex Cyberpunk.
// 1) Il rend le jeu installable : il ne met RIEN en cache,
//    donc chaque mise à jour du jeu arrive tout de suite chez les joueurs.
// 2) Il reçoit les notifications (Firebase Cloud Messaging) même quand le jeu est fermé.
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener("fetch", function () { /* le navigateur gère les requêtes normalement */ });

// ---------- notifications ----------
// Tout est dans un try : si Firebase est injoignable, le service worker reste installable.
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
  // Messages « données seulement » (ceux que enverra le programme automatique) : on affiche nous-mêmes.
  // Les messages avec un bloc "notification" (test depuis la console Firebase) sont déjà affichés par Firebase.
  messaging.onBackgroundMessage(function (p) {
    if (!p || p.notification) { return; }
    var d = p.data || {};
    return self.registration.showNotification(d.titre || "Flex Cyberpunk", {
      body: d.texte || "",
      icon: "pwa-icon-192.png",
      badge: "pwa-icon-192.png",
      tag: d.tag || "flex",
      data: { url: d.url || "./?source=notif" }
    });
  });
} catch (e) { /* pas de notifications cette fois, le jeu marche quand même */ }

// Filet de sécurité : si le SDK Firebase n'a pas pu se charger, on affiche nous-mêmes la notification reçue.
self.addEventListener("push", function (e) {
  if (typeof sdkOk !== "undefined" && sdkOk) { return; }
  var p = {};
  try { p = e.data ? e.data.json() : {}; } catch (x) {}
  var n = p.notification || {};
  var d = p.data || {};
  e.waitUntil(self.registration.showNotification(n.title || d.titre || "Flex Cyberpunk", {
    body: n.body || d.texte || "",
    icon: "pwa-icon-192.png",
    badge: "pwa-icon-192.png",
    tag: d.tag || "flex",
    data: { url: d.url || "./?source=notif" }
  }));
});

self.addEventListener("notificationclick", function (e) {
  if (e.notification.data && e.notification.data.FCM_MSG) { return; }   // géré par Firebase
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
