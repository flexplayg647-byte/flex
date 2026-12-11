/* Notifications de Flex Cyberpunk (côté jeu).
   Le jeu appelle window.flexNotif.activer() / desactiver() depuis PARAMÈTRES.
   Python lit window.flexNotif.etat() : "actif" | "demande" | "inactif" | "refuse" | "indispo".
   Un message s'affiche en bas de l'écran pour dire si ça a marché, ou à quelle étape ça a échoué. */
(function () {
  "use strict";
  if (window.flexNotif) { return; }

  // Clé publique « Web Push » (VAPID) : console Firebase > Cloud Messaging > Certificats Web Push.
  var VAPID = "BPF_LDRQy_JFoeJY1A8wG8IHBATbDX_zB3TyUXTDK5ddsFEU-glJ-N5mQtJNVS6kuPMGAb2X95ngtNg2WfmCBfQ";
  var V = "10.14.1";
  var FLAG = "flex_notif", TOK = "flex_notif_tok";
  var N = window.flexNotif = { busy: false, err: "", etape: "", jeton: "" };

  function supporte() {
    return ("Notification" in window) && ("serviceWorker" in navigator) && ("PushManager" in window);
  }
  function lire(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function ecrire(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function effacer(k) { try { localStorage.removeItem(k); } catch (e) {} }

  function toast(msg, ok) {
    try {
      var d = document.getElementById("flex-notif-toast");
      if (!d) {
        d = document.createElement("div");
        d.id = "flex-notif-toast";
        d.style.cssText = "position:fixed;left:50%;bottom:8%;transform:translateX(-50%);max-width:88%;" +
          "padding:10px 16px;border-radius:10px;font:600 14px/1.35 sans-serif;color:#fff;z-index:2147483647;" +
          "text-align:center;box-shadow:0 0 14px rgba(0,0,0,.6);pointer-events:none;";
        document.body.appendChild(d);
      }
      d.style.background = ok ? "rgba(0,120,70,.95)" : "rgba(170,30,50,.95)";
      d.textContent = msg;
      d.style.display = "block";
      clearTimeout(d._t);
      d._t = setTimeout(function () { d.style.display = "none"; }, ok ? 4000 : 12000);
    } catch (e) {}
  }

  // Une étape qui ne répond pas au bout de ms millisecondes devient une erreur claire.
  function etape(nom, ms, fn) {
    N.etape = nom;
    return new Promise(function (ok, ko) {
      var t = setTimeout(function () { ko(new Error("delai")); }, ms);
      var p;
      try { p = Promise.resolve(fn()); } catch (e) { p = Promise.reject(e); }
      p.then(function (v) { clearTimeout(t); ok(v); }, function (e) { clearTimeout(t); ko(e); });
    });
  }

  N.etat = function () {
    if (!supporte()) { return "indispo"; }
    if (Notification.permission === "denied") { return "refuse"; }
    if (N.busy) { return "demande"; }
    return (lire(FLAG) === "1" && Notification.permission === "granted") ? "actif" : "inactif";
  };

  function attendreFirebase() {
    return new Promise(function (ok) {
      (function boucle() {
        if (window.firebase && firebase.apps && firebase.apps.length) { ok(); return; }
        setTimeout(boucle, 200);
      })();
    });
  }
  function chargerMessaging() {
    return new Promise(function (ok, ko) {
      if (typeof firebase.messaging === "function") { ok(); return; }
      var s = document.createElement("script");
      s.src = "https://www.gstatic.com/firebasejs/" + V + "/firebase-messaging-compat.js";
      s.onload = function () { ok(); };
      s.onerror = function () { ko(new Error("script")); };
      document.head.appendChild(s);
    });
  }
  function serviceWorkerPret() {
    return navigator.serviceWorker.getRegistration().then(function (r) {
      return r || navigator.serviceWorker.register("sw.js");
    }).then(function () { return navigator.serviceWorker.ready; });
  }
  function obtenirJeton() {
    return etape("firebase", 15000, attendreFirebase)
      .then(function () { return etape("messagerie", 15000, chargerMessaging); })
      .then(function () { return etape("service-worker", 20000, serviceWorkerPret); })
      .then(function (reg) {
        // La toute première demande peut être lente sur une connexion mobile : 45 s, puis un 2e essai automatique.
        function demander() {
          return etape("adresse", 45000, function () {
            return firebase.messaging().getToken({ vapidKey: VAPID, serviceWorkerRegistration: reg });
          });
        }
        return demander().catch(function (e) {
          if (String((e && e.message) || e) !== "delai") { throw e; }
          return demander();
        });
      });
  }
  function enregistrer(tok) {
    return etape("base-de-donnees", 15000, function () {
      var uid = "";
      try { uid = (firebase.auth().currentUser || {}).uid || ""; } catch (e) {}
      return firebase.firestore().collection("notif_tokens").doc(tok).set({
        t: tok, uid: uid, l: "fr", maj: firebase.firestore.FieldValue.serverTimestamp()
      }, { merge: true });
    });
  }

  N.activer = function () {
    if (N.busy) { return; }
    N.busy = true; N.err = ""; N.etape = "autorisation";
    var p;
    try { p = supporte() ? Notification.requestPermission() : Promise.reject(new Error("non-supporte")); }
    catch (e) { p = Promise.reject(e); }
    etape("autorisation", 90000, function () { return p; }).then(function (perm) {
      if (perm !== "granted") { throw new Error("refuse"); }
      return obtenirJeton();
    }).then(function (tok) {
      if (!tok) { throw new Error("pas-de-jeton"); }
      N.jeton = tok;
      return enregistrer(tok).then(function () {
        ecrire(FLAG, "1"); ecrire(TOK, tok);
        toast("Rappels activés ✅", true);
        // Vraie notification Android tout de suite : si elle apparaît, l'affichage fonctionne sur ce téléphone.
        navigator.serviceWorker.ready.then(function (r) {
          return r.showNotification("Flex Cyberpunk", {
            body: "Rappels activés. On se retrouve bientôt, runner 😈",
            icon: "pwa-icon-192.png", badge: "pwa-icon-192.png", tag: "flex-bienvenue",
            data: { url: "./?source=notif" }
          });
        }).catch(function (e) {
          toast("Affichage des notifications impossible (" + ((e && (e.name || e.message)) || e) + ")", false);
        });
      });
    }).catch(function (e) {
      var m = String((e && (e.code || e.message)) || e);
      N.err = N.etape + ":" + m;
      effacer(FLAG);
      if (m === "refuse") {
        toast("Notifications refusées. Autorise-les pour Flex Cyberpunk dans les réglages Android.", false);
      } else if (m === "non-supporte") {
        toast("Ce téléphone ne gère pas les notifications du jeu.", false);
      } else {
        toast("Rappels : échec à l'étape « " + N.etape + " » (" + m + ")", false);
      }
    }).then(function () { N.busy = false; });
  };

  N.desactiver = function () {
    var tok = lire(TOK);
    effacer(FLAG); effacer(TOK);
    if (!tok) { return; }
    attendreFirebase().then(chargerMessaging).then(function () {
      return Promise.all([
        firebase.firestore().collection("notif_tokens").doc(tok).delete().catch(function () {}),
        firebase.messaging().deleteToken().catch(function () {})
      ]);
    }).catch(function () {});
  };

  // Invitation à activer les rappels : une petite carte à chaque lancement, tant que le joueur n'a pas activé les rappels.
  function invitation() {
    try {
      if (!supporte() || N.etat() !== "inactif" || Notification.permission === "denied") { return; }
      if (document.visibilityState !== "visible" || document.getElementById("flex-notif-invit")) { return; }
      if (lire("flex_notif_inv_stop") === "1") { return; }   // le joueur a choisi « Ne plus me le proposer »
      var avantNoel = Date.now() / 1000 < 1798153200;   // ouverture de Santa's Secret : 25 décembre 2026, 00h Paris
      var c = document.createElement("div");
      c.id = "flex-notif-invit";
      c.style.cssText = "position:fixed;left:50%;top:10px;transform:translateX(-50%);width:min(92%,420px);" +
        "box-sizing:border-box;padding:12px 14px;border-radius:12px;background:rgba(8,10,28,.96);" +
        "border:1px solid #00e5ff;box-shadow:0 0 16px rgba(0,229,255,.45);color:#fff;" +
        "font:600 14px/1.35 sans-serif;z-index:2147483646;text-align:center;";
      c.innerHTML = "<div style='margin-bottom:10px'>" +
        (avantNoel ? "🎅 La mission <b>Santa's Secret</b> s'ouvre le 25 décembre ! Veux-tu un rappel ?"
                   : "📲 Veux-tu des rappels pour tes missions et tes défis ?") + "</div>" +
        "<button id='flex-inv-oui' style='margin:0 6px;padding:8px 16px;border-radius:8px;border:0;background:#00e5ff;color:#000;font:700 14px sans-serif'>Oui, me rappeler</button>" +
        "<button id='flex-inv-non' style='margin:0 6px;padding:8px 16px;border-radius:8px;border:1px solid #888;background:transparent;color:#ccc;font:600 14px sans-serif'>Plus tard</button>" +
        "<div id='flex-inv-stop' style='margin-top:10px;font:500 12px sans-serif;color:#8a93a6;text-decoration:underline;cursor:pointer'>Ne plus me le proposer</div>";
      document.body.appendChild(c);
      function fermer() { try { c.remove(); } catch (e) {} }
      document.getElementById("flex-inv-oui").onclick = function () { fermer(); N.activer(); };
      document.getElementById("flex-inv-non").onclick = fermer;
      document.getElementById("flex-inv-stop").onclick = function () { ecrire("flex_notif_inv_stop", "1"); fermer(); };
    } catch (e) {}
  }
  setTimeout(invitation, 30000);

  // À chaque lancement : on renouvelle l'adresse de notification (elle change parfois), sans rien afficher.
  setTimeout(function () {
    if (N.etat() !== "actif") { return; }
    obtenirJeton().then(function (tok) {
      if (!tok) { return; }
      var ancien = lire(TOK);
      ecrire(TOK, tok);
      if (ancien && ancien !== tok) {
        try { firebase.firestore().collection("notif_tokens").doc(ancien).delete().catch(function () {}); } catch (e) {}
      }
      return enregistrer(tok);
    }).catch(function () {});
  }, 12000);
})();
