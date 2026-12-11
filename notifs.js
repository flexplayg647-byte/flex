/* Notifications de Flex Cyberpunk (côté jeu).
   Le jeu appelle window.flexNotif.activer() / desactiver() depuis PARAMÈTRES.
   Python lit window.flexNotif.etat() : "actif" | "demande" | "inactif" | "refuse" | "indispo". */
(function () {
  "use strict";
  if (window.flexNotif) { return; }

  // Clé publique « Web Push » (VAPID) : console Firebase > Paramètres du projet > Cloud Messaging > Certificats Web Push.
  var VAPID = "BPF_LDRQy_JFoeJY1A8wG8IHBATbDX_zB3TyUXTDK5ddsFEU-glJ-N5mQtJNVS6kuPMGAb2X95ngtNg2WfmCBfQ";
  var V = "10.14.1";
  var FLAG = "flex_notif", TOK = "flex_notif_tok";
  var N = window.flexNotif = { busy: false, err: "", jeton: "" };

  function supporte() {
    return ("Notification" in window) && ("serviceWorker" in navigator) && ("PushManager" in window);
  }
  function lire(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function ecrire(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function effacer(k) { try { localStorage.removeItem(k); } catch (e) {} }

  N.etat = function () {
    if (!supporte()) { return "indispo"; }
    if (Notification.permission === "denied") { return "refuse"; }
    if (N.busy) { return "demande"; }
    return (lire(FLAG) === "1" && Notification.permission === "granted") ? "actif" : "inactif";
  };

  function attendreFirebase(ms) {
    return new Promise(function (ok, ko) {
      var t0 = Date.now();
      (function boucle() {
        if (window.firebase && firebase.apps && firebase.apps.length) { ok(); return; }
        if (Date.now() - t0 > ms) { ko(new Error("firebase-absent")); return; }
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
      s.onerror = function () { ko(new Error("script-messaging")); };
      document.head.appendChild(s);
    });
  }
  function obtenirJeton() {
    if (VAPID.indexOf("COLLE") === 0) { return Promise.reject(new Error("cle-vapid-manquante")); }
    return attendreFirebase(15000).then(chargerMessaging).then(function () {
      return navigator.serviceWorker.ready;
    }).then(function (reg) {
      return firebase.messaging().getToken({ vapidKey: VAPID, serviceWorkerRegistration: reg });
    });
  }
  function enregistrer(tok) {
    var uid = "";
    try { uid = (firebase.auth().currentUser || {}).uid || ""; } catch (e) {}
    return firebase.firestore().collection("notif_tokens").doc(tok).set({
      t: tok, uid: uid, l: "fr", maj: firebase.firestore.FieldValue.serverTimestamp()
    }, { merge: true }).catch(function (e) { N.err = "enregistrement:" + ((e && e.code) || e); });
  }

  N.activer = function () {
    if (N.busy) { return; }
    N.busy = true; N.err = "";
    var p;
    try { p = supporte() ? Notification.requestPermission() : Promise.reject(new Error("non-supporte")); }
    catch (e) { p = Promise.reject(e); }
    Promise.resolve(p).then(function (perm) {
      if (perm !== "granted") { throw new Error("refuse"); }
      return obtenirJeton();
    }).then(function (tok) {
      if (!tok) { throw new Error("pas-de-jeton"); }
      N.jeton = tok; ecrire(FLAG, "1"); ecrire(TOK, tok);
      return enregistrer(tok);
    }).catch(function (e) {
      N.err = String((e && e.message) || e); effacer(FLAG);
    }).then(function () { N.busy = false; });
  };

  N.desactiver = function () {
    var tok = lire(TOK);
    effacer(FLAG); effacer(TOK);
    if (!tok) { return; }
    attendreFirebase(8000).then(chargerMessaging).then(function () {
      return Promise.all([
        firebase.firestore().collection("notif_tokens").doc(tok).delete().catch(function () {}),
        firebase.messaging().deleteToken().catch(function () {})
      ]);
    }).catch(function () {});
  };

  // À chaque lancement : on renouvelle l'adresse de notification (elle change parfois) et la date « vu pour la dernière fois ».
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
