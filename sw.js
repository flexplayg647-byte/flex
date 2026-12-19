// Service worker de Flex Cyberpunk : mode hors ligne, installation, notifications.
// Règle : internet d'abord (le joueur a toujours la dernière version) ; sans réseau ou réseau très lent, on utilise la copie gardée.
var CACHE = "flex-v2";
var HOTES = [self.location.host, "pygame-web.github.io", "www.gstatic.com", "cdn.jsdelivr.net", "cdnjs.cloudflare.com"];
var EXCLUS = /(admin|supprimer-compte)\.html$|sw\.js$/;

function utile(u) {
  try {
    var x = new URL(u);
    return (x.protocol === "https:" || x.protocol === "http:") && HOTES.indexOf(x.host) >= 0 && !EXCLUS.test(x.pathname);
  } catch (e) { return false; }
}
function cleDe(req) {
  var u = new URL(req.url);
  return req.mode === "navigate" ? u.origin + u.pathname : req;
}

self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (cles) {
      return Promise.all(cles.filter(function (c) { return c !== CACHE && c.indexOf("flex-") === 0; })
        .map(function (c) { return caches.delete(c); }));
    }).then(function () { return self.clients.claim(); })
  );
});

// Lecture partielle (sons, fichiers lourds) servie depuis la copie gardée
function partielle(req, rep) {
  var m = /bytes=(\d*)-(\d*)/.exec(req.headers.get("range") || "");
  if (!m || !rep || rep.type === "opaque") { return Promise.resolve(rep); }
  return rep.arrayBuffer().then(function (buf) {
    var total = buf.byteLength;
    var debut = m[1] === "" ? Math.max(0, total - parseInt(m[2], 10)) : parseInt(m[1], 10);
    var fin = m[1] === "" || m[2] === "" ? total - 1 : Math.min(parseInt(m[2], 10), total - 1);
    return new Response(buf.slice(debut, fin + 1), {
      status: 206,
      headers: {
        "Content-Type": rep.headers.get("Content-Type") || "application/octet-stream",
        "Content-Range": "bytes " + debut + "-" + fin + "/" + total,
        "Content-Length": String(fin - debut + 1)
      }
    });
  });
}

self.addEventListener("fetch", function (e) {
  var r = e.request;
  if (r.method !== "GET" || !utile(r.url)) { return; }
  if (r.headers.has("range")) {
    e.respondWith(
      fetch(r).catch(function () {
        return caches.match(r.url).then(function (c) { return c ? partielle(r, c) : Response.error(); });
      })
    );
    return;
  }
  var cle = cleDe(r);
  var reseau = fetch(r).then(function (rep) {
    if (rep.status === 200 || rep.type === "opaque") {
      var double = rep.clone();
      e.waitUntil(caches.open(CACHE).then(function (c) { return c.put(cle, double); }).catch(function () {}));
    }
    return rep;
  });
  reseau.catch(function () {});
  e.respondWith(new Promise(function (ok, ko) {
    var fini = false;
    var attente = setTimeout(function () {
      caches.match(cle).then(function (c) { if (c && !fini) { fini = true; ok(c); } });
    }, 7000);
    reseau.then(function (rep) { if (!fini) { fini = true; clearTimeout(attente); ok(rep); } }, function (err) {
      clearTimeout(attente);
      caches.match(cle).then(function (c) { if (!fini) { fini = true; if (c) { ok(c); } else { ko(err); } } });
    });
  }));
});

// La page envoie la liste de tout ce qu'elle a chargé : on s'assure que tout est gardé pour le hors ligne.
function prevenir(msg) {
  return self.clients.matchAll({ includeUncontrolled: true }).then(function (l) {
    l.forEach(function (c) { c.postMessage(msg); });
  });
}
self.addEventListener("message", function (e) {
  var d = e.data || {};
  if (d.type !== "precache" || !Array.isArray(d.urls)) { return; }
  e.waitUntil(caches.open(CACHE).then(function (c) {
    var urls = d.urls.filter(utile);
    var total = urls.length, fait = 0, i = 0;
    function suivant() {
      if (i >= urls.length) { return Promise.resolve(); }
      var u = urls[i++];
      return c.match(u).then(function (deja) {
        if (deja) { return null; }
        var same = new URL(u).host === self.location.host;
        return fetch(new Request(u, { mode: same ? "same-origin" : "no-cors" })).then(function (rep) {
          if (rep.status === 200 || rep.type === "opaque") { return c.put(u, rep); }
        }).catch(function () {});
      }).then(function () {
        fait++;
        if (fait % 5 === 0 || fait === total) { prevenir({ type: "offline-progress", fait: fait, total: total }); }
        return suivant();
      });
    }
    return Promise.all([suivant(), suivant(), suivant(), suivant()]).then(function () {
      return prevenir({ type: "offline-ready", total: total });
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
