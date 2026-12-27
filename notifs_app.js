/* Notifications de l'application Android (remplace notifs.js). Même interface : window.flexNotif. */
(function () {
  "use strict";
  if (window.flexNotif) { return; }
  var FLAG = "flex_notif", TOK = "flex_notif_tok";
  var N = window.flexNotif = { busy: false, err: "", etape: "", jeton: "" };
  var perm = "", ecoute = false, attente = null;

  function P() { return window.Capacitor && Capacitor.Plugins && Capacitor.Plugins.PushNotifications; }
  function lire(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function ecrire(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function effacer(k) { try { localStorage.removeItem(k); } catch (e) {} }
  function toast(msg, ok) {
    var d = document.createElement("div");
    d.style.cssText = "position:fixed;left:50%;bottom:8%;transform:translateX(-50%);max-width:88%;padding:10px 16px;" +
      "border-radius:10px;font:600 14px sans-serif;color:#fff;z-index:2147483647;text-align:center;pointer-events:none;" +
      "background:" + (ok ? "rgba(0,120,70,.95)" : "rgba(170,30,50,.95)");
    d.textContent = msg;
    document.body.appendChild(d);
    setTimeout(function () { d.remove(); }, ok ? 4000 : 10000);
  }
  function base() {
    return new Promise(function (ok) {
      (function boucle() {
        if (window.firebase && firebase.apps && firebase.apps.length) { ok(firebase.firestore()); return; }
        setTimeout(boucle, 300);
      })();
    });
  }
  function enregistrer(tok) {
    return base().then(function (db) {
      var uid = "";
      try { uid = (firebase.auth().currentUser || {}).uid || ""; } catch (e) {}
      var ancien = lire(TOK);
      if (ancien && ancien !== tok) { db.collection("notif_tokens").doc(ancien).delete().catch(function () {}); }
      ecrire(TOK, tok); ecrire(FLAG, "1"); N.jeton = tok;
      /* "fr-app" : le programme d'envoi sait qu'il s'agit de l'application */
      return db.collection("notif_tokens").doc(tok).set({
        t: tok, uid: uid, l: "fr-app", maj: firebase.firestore.FieldValue.serverTimestamp()
      });
    });
  }
  function demanderJeton() {
    var p = P();
    var pret = ecoute ? Promise.resolve() : Promise.all([
      p.addListener("registration", function (j) { if (attente) { attente.ok(j.value); } }),
      p.addListener("registrationError", function (e) { if (attente) { attente.ko(new Error(e.error)); } })
    ]).then(function () { ecoute = true; });
    return pret.then(function () {
      return new Promise(function (ok, ko) {
        var t = setTimeout(function () { ko(new Error("delai, vérifie Internet")); }, 30000);
        attente = { ok: function (v) { clearTimeout(t); ok(v); }, ko: function (e) { clearTimeout(t); ko(e); } };
        p.register().catch(attente.ko);
      });
    });
  }

  N.etat = function () {
    if (!P()) { return "indispo"; }
    if (perm === "denied") { return "refuse"; }
    if (N.busy) { return "demande"; }
    return (lire(FLAG) === "1" && perm !== "prompt") ? "actif" : "inactif";
  };
  N.activer = function () {
    if (N.busy || !P()) { return; }
    N.busy = true; N.err = "";
    P().requestPermissions().then(function (r) {
      perm = r.receive;
      if (perm !== "granted") { throw new Error("Autorise les notifications dans les réglages Android."); }
      return demanderJeton().then(enregistrer).then(function () { toast("Rappels activés ✅", true); });
    }).catch(function (e) {
      N.err = String((e && e.message) || e);
      effacer(FLAG);
      toast("Rappels : " + N.err, false);
    }).then(function () { N.busy = false; });
  };
  N.desactiver = function () {
    var tok = lire(TOK);
    effacer(FLAG); effacer(TOK);
    if (tok) { base().then(function (db) { return db.collection("notif_tokens").doc(tok).delete(); }).catch(function () {}); }
    if (P()) { P().unregister().catch(function () {}); }
  };

  function invitation() {
    if (N.etat() !== "inactif" || lire("flex_notif_inv_stop") === "1") { return; }
    var c = document.createElement("div");
    c.style.cssText = "position:fixed;left:50%;top:10px;transform:translateX(-50%);width:min(92%,420px);box-sizing:border-box;" +
      "padding:12px;border-radius:12px;background:rgba(8,10,28,.96);border:1px solid #00e5ff;color:#fff;" +
      "font:600 14px sans-serif;z-index:2147483646;text-align:center";
    c.innerHTML = "<div style='margin-bottom:10px'>📲 Veux-tu des rappels pour tes missions et tes défis ?</div>";
    function bouton(texte, action) {
      var b = document.createElement("button");
      b.textContent = texte;
      b.style.cssText = "margin:4px;padding:8px 14px;border-radius:8px;border:0;background:#00e5ff;color:#000;font:700 13px sans-serif";
      b.onclick = function () { c.remove(); action(); };
      c.appendChild(b);
    }
    bouton("Oui", N.activer);
    bouton("Plus tard", function () {});
    bouton("Ne plus proposer", function () { ecrire("flex_notif_inv_stop", "1"); });
    document.body.appendChild(c);
  }
  setTimeout(invitation, 30000);
  /* à chaque lancement : on lit l'autorisation et on rafraîchit l'adresse */
  setTimeout(function () {
    if (!P()) { return; }
    P().checkPermissions().then(function (r) {
      perm = r.receive;
      if (perm === "granted" && lire(FLAG) === "1") { return demanderJeton().then(enregistrer); }
    }).catch(function () {});
  }, 8000);
})();
