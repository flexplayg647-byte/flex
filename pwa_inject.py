"""Ajoute la fiche d'application (PWA) à la page du jeu générée par pygbag.
Usage : python pwa_inject.py game/build/web
Le script peut être relancé sans risque : il n'ajoute rien deux fois."""
import re
import sys
from pathlib import Path

dossier = Path(sys.argv[1] if len(sys.argv) > 1 else "game/build/web")
page = dossier / "index.html"
html = page.read_text(encoding="utf-8")

TETE = """
<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#05060f">
<meta name="application-name" content="Flex Cyberpunk">
<link rel="icon" type="image/png" sizes="192x192" href="pwa-icon-192.png">
<link rel="apple-touch-icon" href="pwa-icon-192.png">
<meta name="mobile-web-app-capable" content="yes">
<script>
/* garde la proposition d'installation de Chrome pour le bouton "Telecharger le jeu" */
window.__flexInstallEvt = null;
window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); window.__flexInstallEvt = e; });
</script>
"""
PIED = """
<script>
/* TEST : ?nosw dans l'adresse = ne pas installer le service worker */
if ("serviceWorker" in navigator && location.search.indexOf("nosw") < 0) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("sw.js").catch(function () {});
  });
}
</script>
<script src="install.js"></script>
<script src="controls.js"></script>
<script src="notifs.js"></script>
<script src="offline.js"></script>
"""

# validation du site chez la régie publicitaire Mondiad (propriété du site)
MONDIAD = '<meta name="mnd-ver" content="hpsde4hjri79orspougnoa" />'

# publicité Mondiad (interstitiel) : le jeu appelle window.flexPub() sur l'écran de fin de mission
PUB_JS = """
<script>
window.flexPub = function () {
  try {
    var ancien = document.getElementById("flex-pub-mondiad");
    if (ancien) { ancien.remove(); }
    var s = document.createElement("script");
    s.id = "flex-pub-mondiad";
    s.async = true;
    s.src = "https://ss.mrmnd.com/interstitial.js";
    s.setAttribute("data-mndintid", "7c641f72-6c25-4dcb-ac96-3ab156b8ee29");
    document.head.appendChild(s);
  } catch (e) {}
};
</script>
"""

if 'rel="manifest"' not in html:
    if re.search(r"</head>", html, re.I):
        html = re.sub(r"</head>", TETE + "</head>", html, count=1, flags=re.I)
    else:
        html = TETE + html
if "__flexInstallEvt" not in html and 'rel="manifest"' in html:
    html = re.sub(r"</head>", TETE.split('<meta name="mobile-web-app-capable" content="yes">')[1] + "</head>", html, count=1, flags=re.I)
if 'src="controls.js"' not in html and 'src="install.js"' in html:
    html = html.replace('<script src="install.js"></script>', '<script src="install.js"></script>\n<script src="controls.js"></script>', 1)
if 'src="install.js"' not in html and "serviceWorker.register" in html:
    html = re.sub(r"</body>", '<script src="install.js"></script>\n</body>', html, count=1, flags=re.I)
if "serviceWorker.register" not in html:
    if re.search(r"</body>", html, re.I):
        html = re.sub(r"</body>", PIED + "</body>", html, count=1, flags=re.I)
    else:
        html = html + PIED
if 'src="notifs.js"' not in html:
    if 'src="controls.js"' in html:
        html = html.replace('<script src="controls.js"></script>', '<script src="controls.js"></script>\n<script src="notifs.js"></script>', 1)
    elif re.search(r"</body>", html, re.I):
        html = re.sub(r"</body>", '<script src="notifs.js"></script>\n</body>', html, count=1, flags=re.I)
    else:
        html = html + '\n<script src="notifs.js"></script>'
# mode hors ligne
if 'src="offline.js"' not in html:
    if 'src="notifs.js"' in html:
        html = html.replace('<script src="notifs.js"></script>', '<script src="notifs.js"></script>\n<script src="offline.js"></script>', 1)
    elif re.search(r"</body>", html, re.I):
        html = re.sub(r"</body>", '<script src="offline.js"></script>\n</body>', html, count=1, flags=re.I)
    else:
        html = html + '\n<script src="offline.js"></script>'
if 'name="mnd-ver"' not in html:
    if re.search(r"</head>", html, re.I):
        html = re.sub(r"</head>", MONDIAD + "\n</head>", html, count=1, flags=re.I)
    else:
        html = MONDIAD + "\n" + html
if False:  # publicité désactivée pour le moment (voir la confidentialité et les déclarations Play avant de la réactiver)
    if "window.flexPub" not in html:
        if re.search(r"</head>", html, re.I):
            html = re.sub(r"</head>", PUB_JS + "</head>", html, count=1, flags=re.I)
        else:
            html = PUB_JS + html
html = re.sub(r"<title>[^<]*</title>", "<title>Flex Cyberpunk</title>", html, count=1, flags=re.I)

page.write_text(html, encoding="utf-8")
print("Fiche d'application ajoutée à", page)
