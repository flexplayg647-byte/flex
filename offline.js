// Prépare le mode hors ligne : une fois le jeu chargé, on demande au service worker de tout garder.
(function () {
  if (!("serviceWorker" in navigator) || !("caches" in window)) { return; }
  var CLE = "flex_offline_v2";
  var pret = false;
  try { pret = localStorage.getItem(CLE) === "1"; } catch (e) {}
  var boite = null, timer = null;

  function message(texte, duree) {
    if (!boite) {
      boite = document.createElement("div");
      boite.style.cssText = "position:fixed;left:50%;bottom:10px;transform:translateX(-50%);z-index:99999;" +
        "background:rgba(5,6,15,.92);color:#00ebff;border:1px solid #00ebff;border-radius:10px;padding:6px 14px;" +
        "font:600 13px system-ui,sans-serif;pointer-events:none;max-width:90%;text-align:center";
      document.body.appendChild(boite);
    }
    boite.textContent = texte;
    boite.style.display = "block";
    clearTimeout(timer);
    if (duree) { timer = setTimeout(function () { boite.style.display = "none"; }, duree); }
  }

  function envoyer() {
    if (!navigator.onLine) { return; }
    var urls = performance.getEntriesByType("resource").map(function (r) { return r.name; });
    urls.push(location.origin + location.pathname);
    navigator.serviceWorker.ready.then(function (reg) {
      if (reg.active) { reg.active.postMessage({ type: "precache", urls: urls }); }
    });
  }

  navigator.serviceWorker.addEventListener("message", function (e) {
    var d = e.data || {};
    if (d.type === "offline-progress" && !pret) {
      message("Préparation du mode hors ligne… " + d.fait + "/" + d.total);
    } else if (d.type === "offline-ready") {
      if (!pret) {
        try { localStorage.setItem(CLE, "1"); } catch (x) {}
        pret = true;
        message("Prêt pour jouer hors ligne ✅", 4500);
      }
    }
  });

  window.addEventListener("load", function () {
    try { if (navigator.storage && navigator.storage.persist) { navigator.storage.persist(); } } catch (e) {}
    // plusieurs passages : certains fichiers ne sont chargés que plus tard (menu, sons, ...)
    [8000, 30000, 90000].forEach(function (t) { setTimeout(envoyer, t); });
  });
})();
