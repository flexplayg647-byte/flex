"""Prépare l'application Android : met le moteur Python DANS l'application, puis vérifie
que le jeu démarre sans aucun accès à Internet.  Usage : python app_prep.py www"""
import mimetypes, os, re, sys, time, urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit
from playwright.sync_api import sync_playwright

WWW = Path(sys.argv[1]).resolve()
CDN = "https://pygame-web.github.io/"
APP = "https://app.flexplay/"          # adresse interne de l'application (voir capacitor.config.json)
LOCAL = APP + "pygweb/"
TEXTE = (".js", ".mjs", ".json", ".html", ".css")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


def reecrire(data):
    return data.replace(CDN.encode(), LOCAL.encode())


def telecharger(chemin):
    with urllib.request.urlopen(CDN + chemin, timeout=120) as r:
        return r.read()


# Android décompresse et renomme les fichiers .gz d'une application : on change donc leur nom
for f in WWW.glob("*.tar.gz"):
    f.rename(f.with_name(f.name[:-3] + ".bin"))
index = WWW / "index.html"
page_html = reecrire(index.read_bytes()).replace(b".tar.gz", b".tar.bin")
# Le moteur fabrique certaines adresses Internet pendant l'exécution : on les redirige vers l'application
REDIRIGER = ("""<script>(function(){var a=%r,b=%r;
function r(u){return typeof u==="string"&&u.indexOf(a)===0?b+u.slice(a.length):u;}
var f=window.fetch;window.fetch=function(u,o){
 if(u&&u.url){var n=r(u.url);if(n!==u.url){u=new Request(n,u);}}else{u=r(String(u));}
 return f.call(window,u,o);};
var x=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(){
 var t=[].slice.call(arguments);t[1]=r(String(t[1]));return x.apply(this,t);};
/* application Android : ces fonctions du navigateur y sont refusées, inutile d'afficher une fenêtre */
var al=window.alert;window.alert=function(m){
 if(String(m).indexOf("Rejection occurred")===0){console.log(m);return;}return al.call(window,m);};
var ok=function(){return Promise.resolve();};
try{if(screen.orientation){screen.orientation.lock=ok;}}catch(e){}
try{Element.prototype.requestFullscreen=ok;}catch(e){}
/* connexion Google native (la fenêtre Google du web ne marche pas dans une application) */
function plug(){return window.Capacitor&&Capacitor.Plugins&&Capacitor.Plugins.FirebaseAuthentication;}
window.flexGoogle=function(auth){
 if(!plug()){return Promise.reject({code:"auth/plugin-absent"});}
 function essai(moderne){return plug().signInWithGoogle({skipNativeAuth:true,useCredentialManager:moderne});}
 /* certains téléphones n'ont pas le "Credential Manager" : on repasse par la méthode classique */
 return essai(true).catch(function(e){
  if(/credential/i.test(String(e&&e.message))){return essai(false);}
  throw e;}).then(function(res){
  return auth.signInWithCredential(firebase.auth.GoogleAuthProvider.credential(res.credential.idToken));});};
window.flexGoogleOut=function(){if(plug()){plug().signOut().catch(function(){});}};
})();</script>""" % (CDN, LOCAL)).encode()
page_html, n = re.subn(rb"<head[^>]*>", lambda m: m.group(0) + REDIRIGER, page_html, count=1, flags=re.I)
if not n:
    page_html = REDIRIGER + page_html
index.write_bytes(page_html)


def essai(navigateur, telechargement):
    manquants, journal = [], []

    def servir(route):
        u = urlsplit(route.request.url)
        if u.scheme not in ("http", "https"):
            return route.continue_()
        if u.netloc != "app.flexplay":
            journal.append("bloqué (Internet) : " + route.request.url)
            return route.abort()
        nom = re.sub("/+", "/", unquote(u.path)).lstrip("/") or "index.html"
        fichier = WWW / nom
        if nom.endswith("/"):
            fichier = fichier / "index.html"
        if not fichier.is_file() and telechargement and nom.startswith("pygweb/"):
            try:
                data = telecharger(nom[len("pygweb/"):])
                fichier.parent.mkdir(parents=True, exist_ok=True)
                fichier.write_bytes(reecrire(data) if fichier.suffix in TEXTE else data)
                print("ajouté :", nom, len(data))
            except Exception as e:
                journal.append("téléchargement impossible : %s (%s)" % (nom, e))
        if not fichier.is_file():
            manquants.append(nom)
            return route.fulfill(status=404, body="")
        route.fulfill(status=200, body=fichier.read_bytes(),
                      content_type=mimetypes.guess_type(fichier.name)[0] or "application/octet-stream")

    contexte = navigateur.new_context(viewport={"width": 1280, "height": 620}, service_workers="block")
    contexte.route("**/*", servir)
    page = contexte.new_page()
    page.on("console", lambda m: journal.append(m.text[:300]))
    page.on("pageerror", lambda e: journal.append("ERREUR : " + str(e)[:300]))
    page.goto(APP + "index.html")
    demarre, fin = False, time.time() + 300
    while time.time() < fin and not demarre:
        page.wait_for_timeout(3000)
        page.mouse.click(5, 5)
        demarre = page.evaluate("!!window.flexAuth")
    page.wait_for_timeout(15000)
    page.screenshot(path="essai_%s.png" % ("1" if telechargement else "hors_ligne"))
    contexte.close()
    print("\n".join(journal[-60:]))
    print("fichiers non trouvés :", sorted(set(manquants)))
    return demarre


with sync_playwright() as p:
    nav = p.chromium.launch()
    print("=== 1. récupération du moteur ===")
    if not essai(nav, True):
        sys.exit("ÉCHEC : le jeu n'a pas démarré pendant la récupération")
    print("=== 2. vérification SANS Internet ===")
    if not essai(nav, False):
        sys.exit("ÉCHEC : le jeu ne démarre pas sans Internet")
    print("OK : le jeu démarre sans Internet")

interdits = [str(d) for d in WWW.rglob("_*") if d.is_dir()]
if interdits:
    sys.exit("Dossiers qu'Android ignorerait : %s" % interdits)
