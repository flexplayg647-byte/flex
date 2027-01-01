import asyncio
import pygame
import sys
import math
import random
import json
import os
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")
import time as _time
import traceback
import hashlib
import hmac
import re


def _asset(nom):
    """Chemin d'un fichier du jeu (image, son) : dossier courant d'abord, sinon le dossier de main.py.
    Pydroid lance parfois le jeu depuis un autre dossier, et les images ne se chargeaient alors pas."""
    if os.path.exists(nom):
        return nom
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), nom)
        if os.path.exists(p):
            return p
    except Exception:
        pass
    return nom


# Dossier des sauvegardes : sur Android (APK) c'est le stockage privé de l'application (conservé lors des mises à jour) ;
# sur Pydroid ou PC, rien ne change : les fichiers restent à côté du jeu.
IS_WEB = sys.platform == "emscripten"
_DOSSIER_DONNEES = os.environ.get("ANDROID_PRIVATE", "")
if IS_WEB:
    _DOSSIER_DONNEES = "/data/data/flexcyber"   # dossier persistant du navigateur (pygbag)
    try:
        os.makedirs(_DOSSIER_DONNEES, exist_ok=True)
    except Exception:
        _DOSSIER_DONNEES = ""


# --- Web : le dossier de jeu est une mémoire temporaire. On recopie donc les sauvegardes dans le localStorage du navigateur
#     (mémoire permanente) et on les restaure au démarrage.
_CLOUD = {"mode": "guest", "dirty": False, "last": 0.0, "gel": False}
_LS = None
_SYNC_ETAT = {}
if IS_WEB:
    try:
        import platform as _pfs
        _LS = _pfs.window.localStorage
    except Exception:
        _LS = None


def _restaurer_sauvegardes():
    if _LS is None:
        return
    try:
        brut = _LS.getItem("flexsave:index")
        noms = json.loads(str(brut)) if brut is not None else []
        for nom in noms:
            nom = os.path.basename(str(nom))
            val = _LS.getItem("flexsave:" + nom)
            if not nom.endswith(".json") or val is None:
                continue
            with open(os.path.join(_DOSSIER_DONNEES or ".", nom), "w", encoding="utf-8") as f:
                f.write(str(val))
            _SYNC_ETAT[nom] = str(val)
    except Exception as e:
        print("restauration impossible :", e)


def _sync_sauvegardes():
    if _LS is None or _CLOUD["gel"]:
        return
    try:
        base = _DOSSIER_DONNEES or "."
        for nom in os.listdir(base):
            if not nom.endswith(".json"):
                continue
            with open(os.path.join(base, nom), "r", encoding="utf-8") as f:
                txt = f.read()
            if _SYNC_ETAT.get(nom) != txt:
                _LS.setItem("flexsave:" + nom, txt)
                _SYNC_ETAT[nom] = txt
                _LS.setItem("flexsave:index", json.dumps(sorted(_SYNC_ETAT.keys())))
                _LS.setItem("flexsave_t", str(int(_time.time() * 1000)))
                _CLOUD["dirty"] = True
    except Exception:
        pass


if IS_WEB:
    _restaurer_sauvegardes()


# ==================== CONNEXION GOOGLE + SAUVEGARDE EN LIGNE (Firebase) — version web uniquement ====================
_JS_FIREBASE = r"""
(function(){
if(window.flexAuth){return;}
var A=window.flexAuth={ready:false,uid:"",name:"",err:"",busy:false,cloud:"",cloudState:"",pushState:"",pseudo:""};
var CFG={apiKey:"AIzaSyCVozZHuFiU0Ho64lJhpNkE2V7B9JdPVWw",authDomain:"flex-cyberpunk-c49e8.firebaseapp.com",projectId:"flex-cyberpunk-c49e8",storageBucket:"flex-cyberpunk-c49e8.firebasestorage.app",messagingSenderId:"62235176856",appId:"1:62235176856:web:eef7cda18333fe1a3645ed"};
var V="10.14.1";
var urls=["app","auth","firestore"].map(function(n){return "https://www.gstatic.com/firebasejs/"+V+"/firebase-"+n+"-compat.js";});
function code(e){return (e&&e.code)?e.code:String(e);}
function fail(m){A.err=m;A.ready=true;}
function load(i){
  if(i>=urls.length){init();return;}
  var s=document.createElement("script");
  s.src=urls[i];
  s.onload=function(){load(i+1);};
  s.onerror=function(){fail("chargement-script-"+i);};
  document.head.appendChild(s);
}
function init(){
  try{
    firebase.initializeApp(CFG);
    A.auth=firebase.auth();
    A.db=firebase.firestore();
    A.auth.onAuthStateChanged(function(u){
      if(u){A.uid=u.uid;A.name=u.displayName||u.email||"Joueur";try{if(!sessionStorage.getItem("flex_login")){sessionStorage.setItem("flex_login","1");A.log("login",0);try{A.db.collection("profils").doc(u.uid).set({email:String(u.email||"").slice(0,120),nom:String(u.displayName||"").slice(0,80),last:firebase.firestore.FieldValue.serverTimestamp()}).catch(function(){});}catch(x){}}}catch(e){}try{A.profile(u);}catch(e){}try{A.loadSkins();}catch(e){}}else{A.uid="";A.name="";A.pseudo="";A.skins=[];A.skinActif="";}
      A.ready=true;
    });
    setTimeout(function(){A.ready=true;},6000);
  }catch(e){fail(String(e));}
}
A.signIn=function(){
  A.err="";A.busy=true;
  try{
    var p=new firebase.auth.GoogleAuthProvider();
    A.auth.signInWithPopup(p).then(function(){A.busy=false;}).catch(function(e){A.busy=false;A.err=code(e);});
  }catch(e){A.busy=false;A.err=String(e);}
};
A.signOut=function(){try{A.auth.signOut();}catch(e){}};
A.pull=function(){
  A.cloudState="loading";A.cloud="";
  try{
    A.db.collection("saves").doc(A.auth.currentUser.uid).get().then(function(d){
      A.cloud=d.exists?JSON.stringify(d.data()):"";A.cloudState="done";
    }).catch(function(e){A.err=code(e);A.cloudState="error";});
  }catch(e){A.err=String(e);A.cloudState="error";}
};
A.push=function(txt){
  A.pushState="loading";
  try{
    var data=JSON.parse(txt);
    A.db.collection("saves").doc(A.auth.currentUser.uid).set(data).then(function(){A.pushState="done";}).catch(function(e){A.err=code(e);A.pushState="error";});
  }catch(e){A.err=String(e);A.pushState="error";}
};
var B=document.createElement("button");
B.id="flexgbtn";
B.setAttribute("aria-label","Se connecter avec Google");
B.style.cssText="position:fixed;display:none;opacity:0;z-index:100000;border:0;padding:0;margin:0;background:transparent;";
document.body.appendChild(B);
B.onclick=function(){A.signIn();};
A.showBtn=function(x,y,w,h,rw){
  var c=document.getElementById("canvas")||document.querySelector("canvas");
  if(!c){return;}
  var r=c.getBoundingClientRect();var k=r.width/rw;
  B.style.left=(r.left+x*k)+"px";B.style.top=(r.top+y*k)+"px";
  B.style.width=(w*k)+"px";B.style.height=(h*k)+"px";B.style.display="block";
};
A.hideBtn=function(){B.style.display="none";};
var Q=[];
var vid="";
try{vid=localStorage.getItem("flex_vid")||"";if(!vid){vid=Math.random().toString(36).slice(2)+Date.now().toString(36);localStorage.setItem("flex_vid",vid);}}catch(e){vid="anon";}
var FILE_ATT="flex_attente",T_DEBUT=Date.now(),enCours=false;
function lireAtt(){try{return JSON.parse(localStorage.getItem(FILE_ATT)||"[]");}catch(x){return [];}}
function ecrireAtt(l){try{localStorage.setItem(FILE_ATT,JSON.stringify(l.slice(-200)));}catch(x){}}
function vider(){
  try{
    if(enCours||!navigator.onLine||!A.db||!(A.ready||Date.now()-T_DEBUT>20000)){return;}
    if(!lireAtt().length){return;}
    enCours=true;
    (function pas(){
      var l=lireAtt();
      if(!l.length||!navigator.onLine){enCours=false;return;}
      var it=l[0];
      if(it.pj&&A.uid&&A.uid===it.uid&&!A.pseudo&&Date.now()-T_DEBUT<30000){enCours=false;return;}
      var fini=false;
      function retirer(){var m=lireAtt();m.shift();ecrireAtt(m);}
      function suite(){if(fini){return;}fini=true;retirer();pas();}
      var tm=setTimeout(function(){if(fini){return;}fini=true;retirer();enCours=false;},15000);
      var ev={t:firebase.firestore.FieldValue.serverTimestamp(),type:it.type,lvl:it.lvl|0,vid:vid,uid:it.uid||""};
      if(it.d){ev.tj=it.d;}
      A.db.collection("events").add(ev)
        .then(function(){
          if(it.pj&&A.uid&&A.uid===it.uid&&A.pseudo){
            var f={last:firebase.firestore.FieldValue.serverTimestamp()};
            f[it.type==="level_win"?"wins":"losses"]=firebase.firestore.FieldValue.increment(1);
            return A.db.collection("players").doc(A.uid).set(f,{merge:true});
          }
        })
        .then(function(){clearTimeout(tm);suite();},function(){clearTimeout(tm);suite();});
    })();
  }catch(x){enCours=false;}
}
function send(e){
  try{
    var l=lireAtt();
    l.push({d:Date.now(),type:e.type,lvl:e.lvl|0,uid:A.uid||"",pj:((e.type==="level_win"||e.type==="level_lose")&&A.uid&&A.pseudo)?1:0});
    ecrireAtt(l);
  }catch(x){}
  vider();
}
window.addEventListener("online",function(){setTimeout(vider,1500);});
setInterval(vider,20000);
function esc(t){return String(t).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c];});}
var CSS="*{box-sizing:border-box;margin:0;padding:0}html,body{height:100%}"+
"body{display:flex;align-items:center;justify-content:center;font-family:Arial,Helvetica,sans-serif;color:#eaf0ff;background:radial-gradient(ellipse at center,rgba(22,8,44,.94),rgba(3,4,12,.98) 70%);overflow:hidden}"+
"body:before{content:'';position:fixed;left:0;top:0;right:0;bottom:0;background:repeating-linear-gradient(0deg,rgba(0,235,255,.05) 0,rgba(0,235,255,.05) 1px,transparent 1px,transparent 4px);pointer-events:none}"+
".pn{position:relative;width:min(92%,460px);max-height:94%;overflow:auto;padding:16px 18px;text-align:center;background:linear-gradient(160deg,rgba(14,18,40,.97),rgba(6,8,20,.97));border:2px solid #00ebff;border-radius:16px;box-shadow:0 0 24px rgba(0,235,255,.45),inset 0 0 22px rgba(255,0,180,.12)}"+
".pn.col{display:flex;flex-direction:column;overflow:hidden}"+
".t{font-size:clamp(22px,6vw,32px);font-weight:900;letter-spacing:2px;color:#fff;text-shadow:-3px 0 #ff00b4,3px 0 #00ebff}"+
".s{margin:4px 0 10px;font-size:12px;letter-spacing:3px;color:#ff00b4;font-weight:700}"+
".av{width:56px;height:56px;border-radius:50%;border:2px solid #00ff80;box-shadow:0 0 12px rgba(0,255,128,.6);margin:0 auto 8px;display:block;object-fit:cover}"+
".h{font-size:14px;color:#b8c4ee;margin-bottom:10px;line-height:1.35}"+
"input{width:100%;padding:12px 14px;font-size:20px;text-align:center;color:#fff;font-weight:700;letter-spacing:1px;background:#070a18;border:2px solid #00ebff;border-radius:10px;outline:none;box-shadow:0 0 10px rgba(0,235,255,.35)}"+
"input:focus{border-color:#ff00b4;box-shadow:0 0 14px rgba(255,0,180,.6)}"+
".r{font-size:11px;color:#7f8bbd;margin-top:6px}"+
".e{min-height:18px;margin:8px 0 2px;font-size:13px;color:#ff3a6e;font-weight:700}"+
".ok{color:#00ff80}"+
".b{display:flex;gap:10px;margin-top:8px}"+
"button{flex:1;padding:13px 8px;font-size:16px;font-weight:900;letter-spacing:1px;border-radius:10px;cursor:pointer;font-family:inherit}"+
".bp{background:#ff00b4;color:#05050a;border:2px solid #ff00b4;box-shadow:0 0 16px rgba(255,0,180,.7);animation:pu 1.6s infinite}"+
".bs{background:transparent;color:#00ebff;border:2px solid #00ebff}"+
"button:disabled{opacity:.5}@keyframes pu{50%{box-shadow:0 0 26px rgba(255,0,180,1)}}"+
".lg{text-align:left;margin:6px 0;overflow-y:auto;flex:1 1 auto;min-height:0;-webkit-overflow-scrolling:touch}"+
".rw{display:flex;align-items:center;gap:10px;padding:6px 10px;margin:5px 0;background:rgba(0,235,255,.06);border:1px solid rgba(0,235,255,.25);border-radius:10px}"+
".rw.me{background:rgba(255,0,180,.16);border-color:#ff00b4;box-shadow:0 0 10px rgba(255,0,180,.5)}"+
".rw.first{border-color:#ffdc00;box-shadow:0 0 12px rgba(255,220,0,.5)}"+
".n{width:34px;text-align:center;font-size:22px;font-weight:900;color:#ff00b4}"+
".nm{flex:1;min-width:0;font-weight:800;font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"+
".sc{text-align:right;font-size:12px;color:#8a94c8;line-height:1.3}.sc b{color:#00ff80;font-size:15px}"+
".mo{font-size:13px;color:#00ebff;margin:6px 0 2px;font-weight:700;text-align:center}";
function fermer(){var f=document.getElementById("flexui");if(f&&f.parentNode){f.parentNode.removeChild(f);}window.flexModal=false;}
function sortirPleinEcran(cb){
  try{
    if(document.fullscreenElement&&document.exitFullscreen){
      var r=document.exitFullscreen();
      if(r&&r.then){r.then(function(){setTimeout(cb,250);}).catch(function(){setTimeout(cb,250);});return;}
    }
  }catch(e){}
  setTimeout(cb,50);
}
var TACT=(("ontouchstart" in window)||(navigator.maxTouchPoints>0));
var PRIVURL="confidentialite.html";
try{PRIVURL=new URL("confidentialite.html",location.href).href;}catch(e){}
function saisir(inp,question,cb){
  sortirPleinEcran(function(){
    var v=null;
    try{v=window.prompt(question,inp.value||"");}catch(e){}
    if(v!==null&&v!==undefined){inp.value=String(v).trim();}
    if(cb){cb();}
  });
}
function pseudoAlea(){
  var a=["Neo","Cyber","Ghost","Nova","Volt","Zero","Apex","Rogue","Pixel","Storm","Blaze","Hex","Echo","Viper","Onyx","Flux"];
  var b=["Wolf","Fox","Hawk","Rider","Blade","Spark","Byte","Drone","Raven","Titan","Ninja","Pilot"];
  return a[Math.floor(Math.random()*a.length)]+b[Math.floor(Math.random()*b.length)]+(10+Math.floor(Math.random()*90));
}
function ouvrir(cb){
  fermer();
  window.flexModal=true;
  var f=document.createElement("iframe");
  f.id="flexui";
  f.style.cssText="position:fixed;left:0;top:0;width:100%;height:100%;border:0;z-index:2147483647;background:transparent";
  f.srcdoc="<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><style>"+CSS+"</style></head><body><div id='box'></div></body></html>";
  f.onload=function(){try{cb(f.contentDocument);}catch(e){fermer();}};
  document.body.appendChild(f);
}
var MSG={invalid:"Pseudo invalide : 3 &agrave; 16 caract&egrave;res (lettres, chiffres, espace, _ ou -).",taken:"Ce pseudo est d&eacute;j&agrave; pris ou refus&eacute;. Essaies-en un autre.",error:"Erreur. R&eacute;essaie dans un instant.",auth:"Tu n'es plus connect&eacute;."};
A.savePseudo=function(p,cb){
  var u=A.auth.currentUser;
  if(!u){cb("auth");return;}
  p=String(p||"").trim();
  if(!/^[A-Za-z0-9_ -]{3,16}$/.test(p)){cb("invalid");return;}
  var b=A.db.batch();
  b.set(A.db.collection("pseudos").doc(p.toLowerCase()),{uid:u.uid});
  b.set(A.db.collection("players").doc(u.uid),{pseudo:p,photo:(u.photoURL||"").slice(0,400),wins:0,losses:0,last:firebase.firestore.FieldValue.serverTimestamp()});
  b.commit().then(function(){A.pseudo=p;cb("ok");}).catch(function(e){cb(code(e)==="permission-denied"?"taken":"error");});
};
function dlgPseudo(u){
  ouvrir(function(d){
    var photo=u.photoURL?"<img class='av' referrerpolicy='no-referrer' src='"+esc(u.photoURL)+"'>":"";
    d.getElementById("box").className="kbd";
    d.getElementById("box").innerHTML="<div class='pn kbp'><div class='t'>FLEX CYBERPUNK</div><div class='s'>IDENTIT&Eacute; DU JOUEUR</div>"+photo+
      "<div class='h'>Choisis ton pseudo pour le classement.<br>Il sera visible par tous les joueurs.</div>"+
      "<input id='p' maxlength='16' autocomplete='off' autocapitalize='off' autocorrect='off' spellcheck='false' enterkeyhint='done' inputmode='text' placeholder='"+(TACT?"TOUCHE ICI POUR &Eacute;CRIRE":"TON PSEUDO")+"'"+(TACT?" readonly":"")+">"+
      "<div class='r'>3 &agrave; 16 caract&egrave;res : lettres, chiffres, espace, _ ou -</div><div class='e' id='e'></div>"+
      "<div class='b'><button id='ok' class='bp'>VALIDER</button><button id='al' class='bs'>&#127922; AL&Eacute;ATOIRE</button><button id='no' class='bs'>PLUS TARD</button></div>"+
      "<div class='pv'>En continuant, tu acceptes la <a href='"+PRIVURL+"' target='_blank'>confidentialit&eacute; et les conditions</a>.</div></div>";
    var inp=d.getElementById("p"),e=d.getElementById("e"),ok=d.getElementById("ok");
    d.getElementById("al").onclick=function(){inp.value=pseudoAlea();e.className="e";e.innerHTML="";};
    ok.onclick=function(){
      e.className="e";e.innerHTML="Enregistrement...";ok.disabled=true;
      A.savePseudo(inp.value,function(r){
        if(r==="ok"){e.className="e ok";e.innerHTML="Bienvenue, "+esc(A.pseudo)+" !";setTimeout(fermer,1100);}
        else{e.className="e";e.innerHTML=MSG[r]||MSG.error;ok.disabled=false;}
      });
    };
    inp.onkeydown=function(ev){if(ev.key==="Enter"){ok.onclick();}};
    d.getElementById("no").onclick=fermer;
    if(TACT){
      inp.onclick=function(){saisir(inp,"Choisis ton pseudo (3 \u00e0 16 caract\u00e8res : lettres, chiffres, espace, _ ou -) :");};
    }else{
      sortirPleinEcran(function(){try{inp.focus();}catch(x){}});
    }
  });
}
function plur(n,s){return n+" "+s+(n>1?"s":"");}
function dlgInfo(titre,texte){
  ouvrir(function(d){
    d.getElementById("box").innerHTML="<div class='pn'><div class='t'>"+titre+"</div><div class='h' style='margin-top:14px'>"+texte+"</div><div class='b'><button id='x' class='bs'>FERMER</button></div></div>";
    d.getElementById("x").onclick=fermer;
  });
}
function liste(k){try{return JSON.parse(localStorage.getItem(k)||"[]");}catch(e){return [];}}
function garder(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
A.bloque=function(u){return liste("flex_bloques").indexOf(u)>=0;};
A.rencontre=function(u,p){
  if(!u||u===A.uid){return;}
  var l=liste("flex_vus");
  if(l.some(function(x){return x.u===u&&x.p===p;})){return;}
  l=l.filter(function(x){return x.u!==u;});l.unshift({u:u,p:p});garder("flex_vus",l.slice(0,10));
};
function dlgSignal(d,u,p){
  var box=d.getElementById("box"),b=A.bloque(u);
  box.innerHTML="<div class='pn'><div class='t'>"+esc(p)+"</div><div class='h' id='e' style='margin-top:14px'>Que veux-tu faire ?</div><div class='b'><button id='sg' class='bp'>SIGNALER</button><button id='bl' class='bs'>"+(b?"D&Eacute;BLOQUER":"BLOQUER")+"</button><button id='x' class='bs'>RETOUR</button></div></div>";
  d.getElementById("x").onclick=function(){A.showRank();};
  d.getElementById("bl").onclick=function(){
    var l=liste("flex_bloques").filter(function(x){return x!==u;});
    if(!b){l.push(u);}
    garder("flex_bloques",l);A.showRank();
  };
  d.getElementById("sg").onclick=function(){
    var bt=this,e=d.getElementById("e");bt.disabled=true;e.innerHTML="Envoi...";
    A.db.collection("reports").add({de:A.uid,contre:u,pseudo:String(p).slice(0,20),t:firebase.firestore.FieldValue.serverTimestamp()})
      .then(function(){e.innerHTML="Signalement envoy&eacute;. Merci !";})
      .catch(function(){e.innerHTML="Envoi impossible. R&eacute;essaie.";bt.disabled=false;});
  };
}
A.showRank=function(){
  if(!A.uid){dlgInfo("CLASSEMENT","Connecte-toi avec ton compte Google pour voir le classement et y participer.");return;}
  ouvrir(function(d){
    var box=d.getElementById("box");
    box.innerHTML="<div class='pn'><div class='t'>CLASSEMENT</div><div class='h' style='margin-top:14px'>Chargement...</div></div>";
    A.db.collection("players").orderBy("wins","desc").limit(300).get().then(function(snap){
      var j=[];
      snap.forEach(function(x){var v=x.data();j.push({id:x.id,p:v.pseudo||"?",w:v.wins||0,l:v.losses||0});});
      j=j.filter(function(x){return x.w+x.l>0;});
      j.sort(function(a,b){return (b.w-a.w)||(a.l-b.l);});
      var top=j.slice(0,10),med=["&#129351;","&#129352;","&#129353;"],html="",cibles=[];
      function nom(u,p){return A.bloque(u)?"Joueur bloqu&eacute;":esc(p);}
      function drapeau(u,p){if(u===A.uid){return "";}cibles.push({u:u,p:p});return "<button class='fl' data-i='"+(cibles.length-1)+"' aria-label='Signaler ou bloquer' style='margin-left:8px;padding:6px 10px;background:none;border:1px solid #ff2d75;border-radius:8px;color:#ff2d75'>&#9873;</button>";}
      top.forEach(function(x,i){
        html+="<div class='rw"+(x.id===A.uid?" me":"")+(i===0?" first":"")+"'><div class='n'>"+(i<3?med[i]:(i+1))+"</div><div class='nm'>"+nom(x.id,x.p)+"</div><div class='sc'><b>"+plur(x.w,"victoire")+"</b><br>"+plur(x.l,"d&eacute;faite")+"</div>"+drapeau(x.id,x.p)+"</div>";
      });
      if(!top.length){html="<div class='h' style='text-align:center;margin-top:10px'>Personne n'est encore class&eacute;. Sois le premier !</div>";}
      var vus=liste("flex_vus");
      if(vus.length){html+="<div class='s'>RENCONTR&Eacute;S EN LIGNE</div>";vus.forEach(function(v){html+="<div class='rw'><div class='nm'>"+nom(v.u,v.p)+"</div>"+drapeau(v.u,v.p)+"</div>";});}
      var moi="",idx=-1,i2;
      for(i2=0;i2<j.length;i2++){if(j[i2].id===A.uid){idx=i2;break;}}
      var bouton="<button id='x' class='bs'>FERMER</button>";
      if(!A.pseudo){
        moi="<div class='mo'>Tu n'as pas encore de pseudo.</div>";
        bouton="<button id='ps' class='bp'>CHOISIR MON PSEUDO</button><button id='x' class='bs'>FERMER</button>";
      }else if(idx>=10){
        moi="<div class='mo'>Ton rang : #"+(idx+1)+" - "+plur(j[idx].w,"victoire")+", "+plur(j[idx].l,"d&eacute;faite")+"</div>";
      }else if(idx<0){
        moi="<div class='mo'>Gagne un niveau pour entrer au classement !</div>";
      }
      box.innerHTML="<div class='pn col'><div class='t'>CLASSEMENT</div><div class='s'>TOP 10 DES JOUEURS</div><div class='lg'>"+html+"</div>"+moi+"<div class='b'>"+bouton+"</div></div>";
      d.getElementById("x").onclick=fermer;
      Array.prototype.forEach.call(d.querySelectorAll(".fl"),function(f){f.onclick=function(){var c=cibles[+f.getAttribute("data-i")];dlgSignal(d,c.u,c.p);};});
      var ps=d.getElementById("ps");
      if(ps){ps.onclick=function(){var u=A.auth.currentUser;if(u){dlgPseudo(u);}};}
    }).catch(function(){
      box.innerHTML="<div class='pn'><div class='t'>CLASSEMENT</div><div class='h' style='margin-top:14px'>Classement indisponible pour le moment.</div><div class='b'><button id='x' class='bs'>FERMER</button></div></div>";
      d.getElementById("x").onclick=fermer;
    });
  });
};
A.profile=function(u){
  var ref=A.db.collection("players").doc(u.uid);
  ref.get().then(function(d){
    if(d.exists){
      var x=d.data();
      A.pseudo=x.pseudo||"";
      var ph=(u.photoURL||"").slice(0,400);
      if(ph&&x.photo!==ph){ref.update({photo:ph}).catch(function(){});}
    }else{
      dlgPseudo(u);
    }
  }).catch(function(){});
};
var WORKER="https://flex-licence.flexplayg647.workers.dev";
window.flexAchat="";
var SKD=[{"id":"recrue","n":"Recrue","r":"C","s":"H","l":[["p","survie","PEAU D'ACIER","Survit \u00e0 1 drone de plus avant de tomber."]]},{"id":"sergent_du_desert","n":"Sergent du D\u00e9sert","r":"C","s":"H","l":[["p","bouclier","BOUCLIER LOURD","Absorbe 1 coup de boss avant de subir des d\u00e9g\u00e2ts."],["e","grenades","GRENADES x3","Explosion en zone anti-drones."]]},{"id":"rodeur_urbain","n":"R\u00f4deur Urbain","r":"C","s":"H","l":[["p","sprint","TURBO","Course ultra-rapide pendant 3 secondes \u00e0 chaque niveau."]]},{"id":"fantassin_polaire","n":"Fantassin Polaire","r":"C","s":"H","l":[["p","or","CHASSEUR D'OR","+10 % de pi\u00e8ces gagn\u00e9es \u00e0 chaque mission."]]},{"id":"chasseur_de_primes","n":"Chasseur de Primes","r":"C","s":"H","l":[["p","perforant","TIR PERFORANT","Chaque balle traverse 1 drone d'un seul coup."],["e","munitions","MUNITIONS","Tir 20 % plus rapide."]]},{"id":"mercenaire_rouge","n":"Mercenaire Rouge","r":"R","s":"H","l":[["p","sprint","TURBO","Course ultra-rapide pendant 5 secondes \u00e0 chaque niveau."],["e","grenades","GRENADES x3 + MUNITIONS","Explosion en zone anti-drones. Tir 20 % plus rapide."]]},{"id":"tireur_delite","n":"Tireur d'\u00c9lite","r":"R","s":"H","l":[["p","perforant","TIR PERFORANT","Chaque balle traverse 2 drones d'un seul coup."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","antenne","BROUILLEUR","Ralentit les drones proches de 25 %."]]},{"id":"punk_anarchiste","n":"Punk Anarchiste","r":"R","s":"H","l":[["p","radar","RADAR TACTIQUE","R\u00e9v\u00e8le tous les drones pendant 4 secondes, une fois par niveau."],["e","grenades","GRENADES x3","Explosion en zone anti-drones."]]},{"id":"pilote_jet","n":"Pilote Jet","r":"R","s":"H","l":[["p","fantome","PHASE","Traverse les murs pendant 2 secondes, une fois par niveau."],["e","holo","\u00c9CRAN HOLO","Piratage +50 % et alerte drones."]]},{"id":"gladiateur","n":"Gladiateur","r":"R","s":"H","l":[["p","survie","PEAU D'ACIER","Survit \u00e0 2 drones de plus avant de tomber."]]},{"id":"cow_boy_cyber","n":"Cow-boy Cyber","r":"R","s":"H","l":[["p","or","CHASSEUR D'OR","+20 % de pi\u00e8ces gagn\u00e9es \u00e0 chaque mission."],["e","holo","\u00c9CRAN HOLO + MUNITIONS","Piratage +50 % et alerte drones. Tir 20 % plus rapide."]]},{"id":"colosse_dacier","n":"Colosse d'Acier","r":"E","s":"H","l":[["p","bouclier","BOUCLIER LOURD","Absorbe 3 coups de boss avant de subir des d\u00e9g\u00e2ts."],["e","roquettes","ROQUETTES x2","Gros d\u00e9g\u00e2ts sur le boss."]]},{"id":"cyber_ninja","n":"Cyber-Ninja","r":"E","s":"H","l":[["p","fantome","PHASE","Traverse les murs pendant 4 secondes, une fois par niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","drone","DRONE ALLI\u00c9","Tire seul sur les ennemis proches."]]},{"id":"fantome","n":"Fant\u00f4me","r":"E","s":"H","l":[["p","ralenti","TEMPS RALENTI","Ralentit les ennemis pendant 4 secondes, une fois par niveau."],["e","antenne","BROUILLEUR","Ralentit les drones proches de 25 %."]]},{"id":"samourai_neon","n":"Samoura\u00ef N\u00e9on","r":"E","s":"H","l":[["p","sprint","TURBO","Course ultra-rapide pendant 6 secondes \u00e0 chaque niveau."],["e","holo","\u00c9CRAN HOLO","Piratage +50 % et alerte drones."]]},{"id":"chevalier_toxique","n":"Chevalier Toxique","r":"E","s":"H","l":[["p","survie","PEAU D'ACIER","Survit \u00e0 3 drones de plus avant de tomber."],["e","roquettes","ROQUETTES x2 + GRENADES x3","Gros d\u00e9g\u00e2ts sur le boss. Explosion en zone anti-drones."]]},{"id":"commandant_dore","n":"Commandant Dor\u00e9","r":"L","s":"H","l":[["p","bouclier","BOUCLIER LOURD","Absorbe 2 coups de boss avant de subir des d\u00e9g\u00e2ts."],["p","or","CHASSEUR D'OR","+30 % de pi\u00e8ces gagn\u00e9es \u00e0 chaque mission."],["e","munitions","MUNITIONS","Tir 20 % plus rapide."]]},{"id":"titan_solaire","n":"Titan Solaire","r":"L","s":"H","l":[["p","bouclier","BOUCLIER LOURD","Absorbe 3 coups de boss avant de subir des d\u00e9g\u00e2ts."],["p","survie","PEAU D'ACIER","Survit \u00e0 3 drones de plus avant de tomber."],["e","roquettes","ROQUETTES x2 + MUNITIONS","Gros d\u00e9g\u00e2ts sur le boss. Tir 20 % plus rapide."]]},{"id":"seigneur_du_vide","n":"Seigneur du Vide","r":"L","s":"H","l":[["p","fantome","PHASE","Traverse les murs pendant 6 secondes, une fois par niveau."],["p","ralenti","TEMPS RALENTI","Ralentit les ennemis pendant 4 secondes, une fois par niveau."],["e","drone","DRONE ALLI\u00c9","Tire seul sur les ennemis proches."]]},{"id":"eclaireur_bronze","n":"\u00c9claireur Bronze","r":"C","s":"H","l":[["p","radar","RADAR TACTIQUE","R\u00e9v\u00e8le tous les drones pendant 3 secondes, une fois par niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","antenne","BROUILLEUR","Ralentit les drones proches de 25 %."]]},{"id":"eclaireuse","n":"\u00c9claireuse","r":"C","s":"F","l":[["p","sprint","TURBO","Course ultra-rapide pendant 3 secondes \u00e0 chaque niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","grenades","GRENADES x3","Explosion en zone anti-drones."]]},{"id":"amazone_des_neiges","n":"Amazone des Neiges","r":"R","s":"F","l":[["p","ralenti","TEMPS RALENTI","Ralentit les ennemis pendant 3 secondes, une fois par niveau."],["e","munitions","MUNITIONS","Tir 20 % plus rapide."]]},{"id":"pilote_rose","n":"Pilote Rose","r":"R","s":"F","l":[["p","fantome","PHASE","Traverse les murs pendant 2 secondes, une fois par niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","holo","\u00c9CRAN HOLO","Piratage +50 % et alerte drones."]]},{"id":"chasseresse_verte","n":"Chasseresse Verte","r":"R","s":"F","l":[["p","perforant","TIR PERFORANT","Chaque balle traverse 2 drones d'un seul coup."],["e","munitions","MUNITIONS","Tir 20 % plus rapide."]]},{"id":"alchimiste","n":"Alchimiste","r":"R","s":"F","l":[["p","or","CHASSEUR D'OR","+20 % de pi\u00e8ces gagn\u00e9es \u00e0 chaque mission."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","holo","\u00c9CRAN HOLO","Piratage +50 % et alerte drones."]]},{"id":"valkyrie","n":"Valkyrie","r":"E","s":"F","l":[["p","fantome","PHASE","Traverse les murs pendant 5 secondes, une fois par niveau."]]},{"id":"ninja_violette","n":"Ninja Violette","r":"E","s":"F","l":[["p","sprint","TURBO","Course ultra-rapide pendant 6 secondes \u00e0 chaque niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","holo","\u00c9CRAN HOLO","Piratage +50 % et alerte drones."]]},{"id":"cyber_chat","n":"Cyber-Chat","r":"E","s":"F","l":[["p","radar","RADAR TACTIQUE","R\u00e9v\u00e8le tous les drones pendant 6 secondes, une fois par niveau."],["t","faufile","FAUFIL\u00c9","30 % plus fin. Au mur : +20 % vitesse, boss rat\u00e9 1 fois sur 2."],["e","drone","DRONE ALLI\u00c9","Tire seul sur les ennemis proches."]]},{"id":"reine_ecarlate","n":"Reine \u00c9carlate","r":"L","s":"F","l":[["p","or","CHASSEUR D'OR","+30 % de pi\u00e8ces gagn\u00e9es \u00e0 chaque mission."],["p","ralenti","TEMPS RALENTI","Ralentit les ennemis pendant 4 secondes, une fois par niveau."]]},{"id":"deesse_solaire","n":"D\u00e9esse Solaire","r":"L","s":"F","l":[["p","bouclier","BOUCLIER LOURD","Absorbe 3 coups de boss avant de subir des d\u00e9g\u00e2ts."],["p","fantome","PHASE","Traverse les murs pendant 5 secondes, une fois par niveau."],["e","drone","DRONE ALLI\u00c9","Tire seul sur les ennemis proches."]]}];
var SHEET="skins_sheet.png";
try{SHEET=new URL("skins_sheet.png",location.href).href;}catch(e){}
A.skins=[];A.skinActif="";
try{A.equipped=localStorage.getItem("flex_skin")||"";}catch(e){A.equipped="";}
var RN={C:["COMMUN","C",1,"#aab0be"],R:["RARE","B",2,"#00c8ff"],E:["\u00c9PIQUE","A",3,"#be46ff"],L:["L\u00c9GENDAIRE","S",4,"#ffc828"]};
var ICO={bouclier:"&#128737;",survie:"&#10084;",fantome:"&#128123;",sprint:"&#9889;",perforant:"&#127919;",or:"&#128176;",radar:"&#128225;",ralenti:"&#9203;",faufile:"&#127939;",grenades:"&#128163;",roquettes:"&#128640;",holo:"&#128187;",drone:"&#129302;",antenne:"&#128225;",munitions:"&#128165;"};
var LBL={p:"SUPER POUVOIR",t:"TALENT NATUREL",e:"&Eacute;QUIPEMENT ACTIF"};
var LCOL={p:"#ffd646",t:"#78ffaa",e:"#ff8c3c"};
var MSG2={auth:"Tu n'es plus connect&eacute;. Reconnecte-toi avec Google.",format:"Cl&eacute; invalide : v&eacute;rifie les caract&egrave;res.",cle_inconnue:"Cl&eacute; introuvable. V&eacute;rifie qu'elle est copi&eacute;e en entier.",cle_deja_utilisee:"Cette cl&eacute; a d&eacute;j&agrave; servi.",deja_possede:"Tu poss&egrave;des d&eacute;j&agrave; ce personnage.",revoquee:"Cette cl&eacute; n'est plus valide.",expiree:"Cette cl&eacute; n'est plus valide.",mauvais_produit:"Cette cl&eacute; ne correspond pas &agrave; ce produit.",trop_d_essais:"Trop d'essais. R&eacute;essaie dans une heure.",skin:"Personnage inconnu.",serveur:"Service indisponible. R&eacute;essaie dans un instant.",reseau:"Pas de connexion. R&eacute;essaie dans un instant.",activation_refusee:"Activation refus&eacute;e. Contacte le support.",chariow:"Service indisponible. R&eacute;essaie dans un instant."};
CSS+=".pv{font-size:11px;color:#8fa0d8;margin-top:6px}.pv a{color:#00ebff}"+
"@media (max-height:440px){#box.kbd{align-items:flex-start}.pn.kbp{margin-top:6px;padding:10px 14px}.pn.kbp .av,.pn.kbp .s,.pn.kbp .h,.pn.kbp .r{display:none}.pn.kbp .t{font-size:20px}.pn.kbp input{padding:9px 10px;font-size:18px}.pn.kbp .e{min-height:16px;margin:4px 0 0}.pn.kbp button{padding:10px 6px;font-size:14px}.pn.kbp .b{margin-top:6px}}"+
"#box{width:100%;height:100%;display:flex;align-items:center;justify-content:center}"+
".pn.wide{width:min(96%,920px)}"+
".hd{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;gap:10px}"+
".hd .t{font-size:clamp(18px,4.5vw,26px)}"+
".gr{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;overflow-y:auto;flex:1 1 auto;min-height:0;padding:4px 2px;-webkit-overflow-scrolling:touch}"+
".tl{background:rgba(8,10,24,.9);border:2px solid;border-radius:12px;padding:6px 4px 8px;text-align:center;cursor:pointer}"+
".sp{margin:0 auto}"+
".tn{font-size:12px;font-weight:800;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"+
".tb{font-size:10px;font-weight:800;letter-spacing:1px;margin-top:2px}"+
".dt{display:flex;gap:12px;flex:1 1 auto;min-height:0;overflow:hidden}"+
".dl{width:42%;max-width:230px;text-align:center;flex:none}"+
".dr{flex:1;min-width:0;overflow-y:auto;text-align:left;-webkit-overflow-scrolling:touch}"+
".ln{display:flex;gap:8px;align-items:center;background:rgba(10,14,32,.95);border:1px solid rgba(0,235,255,.3);border-radius:10px;padding:7px 9px;margin:0 0 6px}"+
".ln .ic{font-size:22px;width:30px;text-align:center}"+
".ln .lb{font-size:9px;letter-spacing:1px;color:#00ebff;font-weight:800}"+
".ln .tt{font-size:14px;font-weight:900}"+
".ln .ds{font-size:12px;color:#d7def5}"+
".rr{display:inline-block;padding:2px 10px;border-radius:8px;font-weight:900;font-size:12px;color:#05070f;margin-top:4px}"+
".kb{font-size:20px;letter-spacing:2px;text-transform:uppercase}"+
"@media (max-width:560px){.dt{flex-direction:column;overflow-y:auto}.dl{width:100%;max-width:none}.dr{overflow:visible}}";
function spr(i,sz){var c=i%6,r=Math.floor(i/6);return "width:"+sz+"px;height:"+sz+"px;background:url("+SHEET+") -"+(c*sz)+"px -"+(r*sz)+"px / "+(6*sz)+"px "+(6*sz)+"px no-repeat;";}
function refreshActive(){A.skinActif=(A.equipped&&possede(A.equipped))?A.equipped:"";}
A.estAdmin=function(){try{var u=A.auth.currentUser;return !!(u&&u.email==="flexplayg647@gmail.com");}catch(e){return false;}};
MSG2.interdit="R&eacute;serv&eacute; &agrave; l'administrateur.";
var PRIX={C:15000,R:25000,E:40000,L:60000};
function persos(){try{return JSON.parse(window.flexPersos||"[]");}catch(e){return [];}}
function possede(id){return id===""||A.skins.indexOf(id)>=0||persos().indexOf(id)>=0;}
A.rafraichir=function(){refreshActive();};
A.equip=function(id){A.equipped=id;try{localStorage.setItem("flex_skin",id);}catch(e){}refreshActive();};
function tokenThen(cb){try{A.auth.currentUser.getIdToken().then(cb).catch(function(){cb(null);});}catch(e){cb(null);}}
function api(path,body,cb){
  fetch(WORKER+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}).then(function(r){return r.json();}).then(cb).catch(function(){cb({ok:false,error:"reseau"});});
}
A.loadSkins=function(cb){
  tokenThen(function(t){
    if(!t){if(cb){cb();}return;}
    api("/me",{idToken:t},function(r){
      if(r&&r.ok){A.skins=r.skins||[];}
      refreshActive();
      if(cb){cb();}
    });
  });
};
var gridOpen=false;
function skinDe(i){return i===30?{id:"",n:"CLASSIQUE",r:"C",s:"H",l:[]}:SKD[i];}
function dlgSkins(){
  gridOpen=true;
  ouvrir(function(d){
    var h="",ordre=[30],i;
    for(i=0;i<30;i++){ordre.push(i);}
    ordre.forEach(function(i){
      var s=skinDe(i),rn=RN[s.r],own=possede(s.id),eq=(A.skinActif===s.id);
      var badge=eq?"<span style='color:#ff00b4'>&Eacute;QUIP&Eacute;</span>":own?"<span style='color:#00ff80'>POSS&Eacute;D&Eacute;</span>":"<span style='color:#8a94c8'>&#128274; VERROUILL&Eacute;</span>";
      h+="<div class='tl' data-i='"+i+"' style='border-color:"+rn[3]+"'><div class='sp' style='"+spr(i,96)+"'></div><div class='tn'>"+esc(s.n)+"</div><div class='tb'>"+badge+"</div></div>";
    });
    d.getElementById("box").innerHTML="<div class='pn col wide'><div class='hd'><div class='t'>PERSONNAGES</div><button id='x' class='bs' style='flex:none;padding:8px 14px'>FERMER</button></div><div class='gr'>"+h+"</div></div>";
    d.getElementById("x").onclick=function(){gridOpen=false;fermer();};
    var tl=d.querySelectorAll(".tl"),k;
    for(k=0;k<tl.length;k++){(function(el){el.onclick=function(){dlgDetail(parseInt(el.getAttribute("data-i"),10));};})(tl[k]);}
  });
}
function dlgDetail(i){
  gridOpen=false;
  var s=skinDe(i);
  ouvrir(function(d){
    var rn=RN[s.r],own=possede(s.id),eq=(A.skinActif===s.id),lines="",k;
    for(k=0;k<s.l.length;k++){
      var L=s.l[k];
      lines+="<div class='ln'><div class='ic'>"+(ICO[L[1]]||"")+"</div><div><div class='lb'>"+LBL[L[0]]+"</div><div class='tt' style='color:"+LCOL[L[0]]+"'>"+esc(L[2])+"</div><div class='ds'>"+esc(L[3])+"</div></div></div>";
    }
    if(!s.l.length){lines="<div class='ln'><div class='ic'>&#127894;</div><div><div class='lb'>PERSONNAGE DE BASE</div><div class='ds'>Le soldat classique, gratuit pour tous.</div></div></div>";}
    var stars="",q;
    for(q=0;q<4;q++){stars+=(q<rn[2]?"&#9733;":"&#9734;");}
    var btn="<button id='bk' class='bs'>RETOUR</button>";
    if(own){btn+=eq?"<button class='bp' disabled>&Eacute;QUIP&Eacute;</button>":"<button id='eq' class='bp'>&Eacute;QUIPER</button>";}
    else{btn+="<button id='ac' class='bp'>ACHETER &middot; "+PRIX[s.r]+" PI&Egrave;CES</button>";}
    if(!own&&A.estAdmin()){btn+="<button id='ad' class='bs' style='border-color:#78ffaa;color:#78ffaa'>ADMIN : D&Eacute;BLOQUER</button>";}
    d.getElementById("box").innerHTML="<div class='pn col wide' style='border-color:"+rn[3]+"'><div class='hd'><div class='t'>"+esc(s.n.toUpperCase())+"</div><div class='rr' style='background:"+rn[3]+"'>"+rn[0]+" &middot; RANG "+rn[1]+" "+stars+"</div></div>"+
      "<div class='dt'><div class='dl'><div class='sp' style='"+spr(i,160)+"'></div></div><div class='dr' id='dr'>"+lines+"</div></div><div class='e' id='e'></div><div class='b'>"+btn+"</div></div>";
    d.getElementById("bk").onclick=dlgSkins;
    var eqb=d.getElementById("eq");
    if(eqb){eqb.onclick=function(){A.equip(s.id);dlgDetail(i);};}
    var ad=d.getElementById("ad");
    if(ad){ad.onclick=function(){
      ad.disabled=true;
      tokenThen(function(t){
        api("/grant",{idToken:t,skin:s.id},function(r){
          if(r&&r.ok){A.skins=r.skins||A.skins;A.equip(s.id);dlgDetail(i);}
          else{ad.disabled=false;d.getElementById("e").innerHTML=MSG2[(r&&r.error)||"serveur"]||MSG2.serveur;}
        });
      });
    };}
    var ac=d.getElementById("ac");
    if(ac){ac.onclick=function(){
      var e=d.getElementById("e"),manque=PRIX[s.r]-(window.flexPieces||0);
      if(manque>0){e.innerHTML="Il te manque "+manque+" pi&egrave;ces.";return;}
      ac.disabled=true;window.flexAchat=s.id+":"+PRIX[s.r];
      setTimeout(function(){
        if(possede(s.id)){A.equip(s.id);dlgDetail(i);}
        else{ac.disabled=false;e.innerHTML="Achat impossible. R&eacute;essaie.";}
      },2500);
    };}
  });
}
A.showSkins=function(){
  dlgSkins();
  if(A.uid){A.loadSkins(function(){if(gridOpen&&document.getElementById("flexui")){dlgSkins();}});}
};
A.log=function(type,lvl){
  var e={type:String(type),lvl:lvl|0};
  if(A.db){send(e);}else{if(Q.length<50){Q.push(e);}}
};
A.flush=function(){while(Q.length){send(Q.shift());}vider();};
var T0=setInterval(function(){
  if(A.db){
    clearInterval(T0);
    try{
      if(!sessionStorage.getItem("flex_visit")){sessionStorage.setItem("flex_visit","1");A.log("visit",0);}
    }catch(e){A.log("visit",0);}
    A.flush();
  }
},500);
load(0);
})();
"""


_JS_HEURE = r"""
(function(){
if(window.flexHeure){return;}
var H=window.flexHeure={ok:false,off:0};
try{
  fetch(location.href.split("#")[0],{method:"HEAD",cache:"no-store"}).then(function(r){
    var d=r.headers.get("Date");
    if(d){var t=Date.parse(d);if(!isNaN(t)){H.off=t-Date.now();H.ok=true;}}
  }).catch(function(){});
}catch(e){}
})();
"""
_HEURE = {"off": 0.0, "maj": -100.0}


def heure_serveur_s():
    """Heure UTC en secondes. Sur le web, corrigée avec l'heure du serveur (le joueur ne peut pas la tricher en changeant l'heure du téléphone)."""
    now = _time.time()
    if IS_WEB:
        if now - _HEURE["maj"] > 5.0:
            _HEURE["maj"] = now
            try:
                h = _pfs.window.flexHeure
                if bool(h.ok):
                    _HEURE["off"] = float(h.off) / 1000.0
            except Exception:
                pass
        return now + _HEURE["off"]
    return now



# ==================== MULTIJOUEUR EN LIGNE (Firebase Realtime Database) — version web uniquement ====================
_JS_MULTI = r"""
(function(){
if(window.flexMP){return;}
var DBURL="https://flex-cyberpunk-c49e8-default-rtdb.firebaseio.com";
var V="10.14.1";
var LOBBY=25000, MAXMS=960000, RESULT=20000, ROOM="main";
var M=window.flexMP={status:"idle",err:"",room:"",seed:0,level:0,json:"[]",ver:0,n:0,rtt:0,startAt:0,endAt:0,round:0,roundVer:0,offset:0,en:"",enHas:false,enVer:0,rest:0};
var db=null,myRef=null,listRef=null,connRef=null,roundRef=null,hitsRef=null,uid="",pseudo="",skin="",entered=false,
    lastSend=0,pending=false,pendT=0,lastX=-1e9,lastY=-1e9,lastA=-1e9,lastF=-1,lastFA=0,lastH=-1,hitsIn=[];
function charger(cb){
  if(window.firebase&&firebase.database){cb();return;}
  var s=document.createElement("script");
  s.src="https://www.gstatic.com/firebasejs/"+V+"/firebase-database-compat.js";
  s.onload=cb;
  s.onerror=function(){M.status="err";M.err="script";};
  document.head.appendChild(s);
}
function nowSrv(){return Date.now()+M.offset;}
function nouvelle(id){return {id:id,seed:Math.floor(Math.random()*2000000000),startAt:nowSrv()+LOBBY,endAt:0};}
function appliquer(v){v=v||{};M.round=v.id|0;M.seed=v.seed|0;M.startAt=+v.startAt||0;M.endAt=+v.endAt||0;M.roundVer++;}
M.join=function(level){
  if(M.status==="joining"||M.status==="ok"){return;}
  var A=window.flexAuth;
  if(!A||!A.uid||!A.pseudo){M.status="err";M.err="login";return;}
  uid=A.uid;pseudo=A.pseudo;skin=String(window.flexSkinMission||A.skinActif||"").slice(0,40);
  M.status="joining";M.err="";M.json="[]";M.n=0;M.level=level|0;
  charger(function(){
    try{
      db=firebase.app().database(DBURL);
      db.ref(".info/serverTimeOffset").once("value",function(o){
        M.offset=+o.val()||0;
        roundRef=db.ref("rooms/"+ROOM+"/round");
        roundRef.transaction(function(cur){
          var now=nowSrv();
          if(cur===null||typeof cur!=="object"||!cur.id){return nouvelle(1);}
          if((cur.endAt&&now>=cur.endAt)||now>=cur.startAt+MAXMS){return nouvelle((cur.id|0)+1);}
          return cur;
        },function(err,committed,snap){
          if(err){M.status="err";M.err="reseau";return;}
          appliquer(snap.val());
          roundRef.on("value",function(s){appliquer(s.val());});
          M.room=ROOM;M.status="ok";
        },false);
      },function(){M.status="err";M.err="reseau";});
    }catch(e){M.status="err";M.err=String(e).slice(0,60);}
  });
};
M.enter=function(){
  if(M.status!=="ok"||entered){return;}
  entered=true;
  var rid=M.round;
  myRef=db.ref("rooms/"+ROOM+"/players/"+uid);
  myRef.set({p:pseudo,s:skin,x:0,y:0,a:0,f:0,fa:0,h:100,r:rid});
  myRef.onDisconnect().remove();
  db.ref("rooms/"+ROOM+"/hits/"+uid).remove();
  hitsRef=db.ref("rooms/"+ROOM+"/hits/"+uid);
  hitsRef.on("child_added",function(s){var v=s.val()||{};if((v.r|0)===M.round){hitsIn.push({f:String(v.f||""),d:+v.d||0});}try{s.ref.remove();}catch(e){}});
  listRef=db.ref("rooms/"+ROOM+"/players");
  listRef.on("value",function(s){
    var a=[];
    s.forEach(function(c){var v=c.val()||{};var np=String(v.p||"?").slice(0,16);if(window.flexAuth){window.flexAuth.rencontre(c.key,np);if(window.flexAuth.bloque(c.key)){np="Bloqu\u00e9";}}a.push({u:c.key,p:np,s:String(v.s||"").slice(0,40),x:+v.x||0,y:+v.y||0,a:+v.a||0,f:v.f|0,fa:+v.fa||0,h:(v.h===undefined?100:+v.h),r:v.r|0});});
    M.json=JSON.stringify(a);M.n=a.length;M.ver++;
  });
  connRef=db.ref(".info/connected");
  connRef.on("value",function(s){if(s.val()===true&&entered&&myRef){myRef.onDisconnect().remove();myRef.update({p:pseudo,s:skin,r:rid});}});
};
M.exit=function(){
  entered=false;
  try{if(listRef){listRef.off();listRef=null;}}catch(e){}
  try{if(hitsRef){hitsRef.off();hitsRef=null;}}catch(e){}
  try{if(connRef){connRef.off();connRef=null;}}catch(e){}
  try{if(myRef){myRef.onDisconnect().cancel();myRef.remove();myRef=null;}}catch(e){}
  hitsIn=[];M.json="[]";M.n=0;M.ver++;M.rtt=0;pending=false;lastX=-1e9;lastY=-1e9;lastA=-1e9;lastF=-1;lastH=-1;
};
M.leave=function(){
  M.exit();
  try{if(roundRef){roundRef.off();roundRef=null;}}catch(e){}
  M.status="idle";M.err="";M.room="";M.round=0;M.startAt=0;M.endAt=0;
};
M.endRound=function(id){
  if(M.status!=="ok"||!roundRef){return;}
  roundRef.transaction(function(cur){
    if(cur&&(cur.id|0)===(id|0)&&!cur.endAt){cur.endAt=nowSrv()+RESULT;}
    return cur;
  });
};
M.nextRound=function(id){
  if(M.status!=="ok"||!roundRef){return;}
  roundRef.transaction(function(cur){
    var now=nowSrv();
    if(cur&&(cur.id|0)===(id|0)&&((cur.endAt&&now>=cur.endAt)||now>=cur.startAt+MAXMS)){return nouvelle((cur.id|0)+1);}
    return cur;
  });
};
M.hit=function(u,d){
  if(M.status!=="ok"||!db||!entered){return;}
  try{db.ref("rooms/"+ROOM+"/hits/"+u).push({f:uid,d:d|0,r:M.round});}catch(e){}
};
M.takeHits=function(){var a=hitsIn;hitsIn=[];return JSON.stringify(a);};
M.send=function(x,y,a,f,fa,h){
  if(M.status!=="ok"||!myRef||!entered){return;}
  var t=Date.now();
  if(pending&&t-pendT<3000){return;}
  if(t-lastSend<80){return;}
  x=Math.round(x);y=Math.round(y);a=Math.round(a*10)/10;f=f|0;fa=Math.round(fa*10)/10;h=(h===undefined)?100:(h|0);
  if(x===lastX&&y===lastY&&a===lastA&&f===lastF&&h===lastH){return;}
  lastSend=t;lastX=x;lastY=y;lastA=a;lastF=f;lastFA=fa;lastH=h;pending=true;pendT=t;
  try{
    myRef.update({x:x,y:y,a:a,f:f,fa:fa,h:h}).then(function(){pending=false;M.rtt=Date.now()-t;}).catch(function(){pending=false;});
  }catch(e){pending=false;}
};
M.setHost=function(){};
M.takeKills=function(){return "[]";};
M.kill=function(){};
M.sendDrones=function(){};
})();
"""

MP_NIVEAU = 6          # mission utilisée pour la salle en ligne (provisoire, avant la grande salle dédiée)
MP_MAX = 6             # joueurs maximum par salle
MP = {"actif": False, "etat": "idle", "seed": 0, "niveau": MP_NIVEAU, "salle": "", "autres": [], "ver": -1,
      "n": 1, "msg": [], "t0": 0, "lisse": {}, "pseudo": "", "uid": "", "sprites": {}, "t_dessin": 0, "rtt": 0, "tick": 0,
      "hote": False, "en_cible": {}, "en_lisse": {}, "en_ver": -1, "en_recu": False, "rest": 0, "next_id": 1,
      "tues": {}, "nb_base": 0, "f": 0, "fa": 0.0, "f_vu": {}, "balles_d": [], "t_en": 0, "t_maj": 0, "dbg": "", "n_prev": 0}
_MP_COULEURS = [(0, 255, 255), (255, 60, 200), (255, 230, 60), (120, 255, 120), (255, 140, 40), (170, 120, 255)]
_MP_ERREURS = {
    "login": ["Connecte-toi avec Google et choisis", "ton pseudo (icône profil) pour jouer en ligne."],
    "pleines": ["Toutes les salles sont pleines.", "Réessaie dans un instant."],
    "reseau": ["Réseau indisponible.", "Vérifie ta connexion et réessaie."],
    "script": ["Impossible de charger le multijoueur.", "Vérifie ta connexion et réessaie."],
}


def _mp_js():
    if not IS_WEB:
        return None
    try:
        return _pfs.window.flexMP
    except Exception:
        return None


# Multijoueur en cours de développement : réservé aux comptes de test.
MP_OUVERT_A_TOUS = False          # mettre True pour rouvrir le multijoueur à tout le monde
MP_TESTEURS = ("flexplayg647@gmail.com", "goldennexus672@gmail.com", "kazimirgedeon@gmail.com")
_mp_bloque = {"t": -10000}        # moment du dernier appui refusé (pour afficher le message)


def mp_autorise():
    if MP_OUVERT_A_TOUS:
        return True
    try:
        return str(_fa().auth.currentUser.email).lower() in MP_TESTEURS
    except Exception:
        return False


def mp_chercher_salle():
    """Clic sur MULTIJOUEUR : lance la recherche automatique d'une salle (aucun code à saisir)."""
    MP.update(actif=False, etat="recherche", msg=[], autres=[], ver=-1, n=1, lisse={}, t0=pygame.time.get_ticks())
    j = _mp_js()
    fa = _fa()
    if j is None or fa is None:
        MP.update(etat="erreur", msg=["Le multijoueur est disponible", "dans la version en ligne du jeu."])
        return
    try:
        MP["pseudo"], MP["uid"] = str(fa.pseudo or ""), str(fa.uid or "")
        j.join(int(MP_NIVEAU))
    except Exception:
        MP.update(etat="erreur", msg=_MP_ERREURS["reseau"])


def mp_quitter():
    j = _mp_js()
    try:
        if j is not None:
            j.leave()
    except Exception:
        pass
    MP.update(actif=False, etat="idle", autres=[], ver=-1, n=1, salle="", lisse={})
    _mp_reset_partie()


def _mp_tick():
    """Appelé à chaque image : suit la recherche de salle, puis échange les positions avec les autres joueurs."""
    if MP["etat"] == "recherche":
        if etat_actuel != ETAT_MULTI or TRANS["actif"]:
            return
        j = _mp_js()
        try:
            st = str(j.status)
        except Exception:
            st = "err"
        if st == "ok":
            try:
                MP["seed"], MP["niveau"], MP["salle"] = int(j.seed), int(j.level), str(j.room)
            except Exception:
                MP["seed"], MP["salle"] = 1, ""
            MP["actif"], MP["etat"] = True, "jeu"
            lancer_transition(("arene",))
        elif st == "err":
            try:
                code = str(j.err)
            except Exception:
                code = "reseau"
            MP.update(etat="erreur", msg=_MP_ERREURS.get(code, _MP_ERREURS["reseau"]))
            try:
                j.leave()
            except Exception:
                pass
        elif pygame.time.get_ticks() - MP["t0"] > 20000:
            MP.update(etat="erreur", msg=_MP_ERREURS["reseau"])
            try:
                j.leave()
            except Exception:
                pass
        return
    if not MP["actif"]:
        return
    if etat_actuel == ETAT_MENU:
        mp_quitter()
        return
    if etat_actuel != ETAT_JEU:
        return
    j = _mp_js()
    if j is None:
        return
    try:
        j.send(float(joueur_x), float(joueur_y), math.atan2(angle_visée_y, angle_visée_x), int(MP["f"]), float(MP["fa"]))
        v = int(j.ver)
        if v != MP["ver"]:
            MP["ver"] = v
            tous = json.loads(str(j.json))
            MP["n"] = len(tous)
            MP["autres"] = [o for o in tous if o.get("u") != MP["uid"]]
            for o in MP["autres"]:                                   # tirs des autres joueurs (affichage)
                u, f = o.get("u"), int(o.get("f", 0))
                vu = MP["f_vu"].get(u)
                MP["f_vu"][u] = f
                if vu is not None and f > vu:
                    ang = float(o.get("fa", 0))
                    for q in range(min(f - vu, 3)):
                        MP["balles_d"].append([float(o.get("x", 0)) - math.cos(ang) * 39 * q, float(o.get("y", 0)) - math.sin(ang) * 39 * q,
                                               math.cos(ang) * 13, math.sin(ang) * 13, 50, _mp_couleur(u)])
                    if len(MP["balles_d"]) > 60:
                        del MP["balles_d"][:20]
            uids = sorted(str(o.get("u")) for o in tous)               # l'hôte = le plus petit identifiant présent
            hote = bool(uids) and uids[0] == MP["uid"]
            if hote and not MP["hote"]:
                _mp_devenir_hote(len(tous))
            elif not hote and MP["hote"]:
                MP["hote"] = False
                j.setHost(False)
            if MP["hote"] and len(tous) > MP["n_prev"] > 0:           # un joueur de plus : on ajoute des drones
                global ennemis_restants_a_spawner
                ennemis_restants_a_spawner += MP["nb_base"] // 2
            MP["n_prev"] = len(tous)
        MP["tick"] += 1
        if MP["tick"] % 30 == 0:
            MP["rtt"] = int(j.rtt)
    except Exception:
        pass
    try:
        _mp_sync_drones(j)
    except Exception as e:
        MP["dbg"] = repr(e)[:70]


def _mp_couleur(u):
    return _MP_COULEURS[sum(ord(c) for c in str(u)) % len(_MP_COULEURS)]


def _mp_client():
    """Vrai si on est en multijoueur sans être l'hôte (l'hôte est le seul à déplacer les drones)."""
    return MP["actif"] and not MP["hote"]


def _mp_id():
    if not MP["actif"]:
        return 0
    MP["next_id"] += 1
    return MP["next_id"]


def _mp_cible(x, y):
    """Position du joueur le plus proche d'un drone : le joueur local ou un autre joueur de la salle."""
    cx, cy = joueur_x, joueur_y
    if MP["actif"]:
        meilleur = (cx - x) ** 2 + (cy - y) ** 2
        for o in MP["autres"]:
            ax, ay = float(o.get("x", 0)), float(o.get("y", 0))
            if ax == 0 and ay == 0:
                continue                                  # joueur pas encore placé
            d = (ax - x) ** 2 + (ay - y) ** 2
            if d < meilleur:
                meilleur, cx, cy = d, ax, ay
    return cx, cy


def _mp_tuer(ex):
    """Un drone vient d'être détruit chez ce joueur : l'hôte est prévenu et le retire pour tout le monde."""
    if not MP["actif"] or len(ex) < 4 or MP["hote"]:
        return
    MP["tues"][ex[3]] = pygame.time.get_ticks()
    j = _mp_js()
    try:
        if j is not None:
            j.kill(int(ex[3]))
    except Exception:
        pass


def _mp_tir_local(b):
    """Un tir vient de partir : le compteur de tirs et sa direction sont envoyés aux autres joueurs."""
    MP["f"] += 1
    MP["fa"] = math.atan2(b[3], b[2])


def _mp_reset_partie():
    j = _mp_js()
    try:
        if j is not None:
            j.setHost(False)
    except Exception:
        pass
    MP.update(hote=False, en_cible={}, en_lisse={}, en_ver=-1, en_recu=False, rest=0, tues={}, f=0, fa=0.0,
              f_vu={}, balles_d=[], t_en=0, t_maj=0, dbg="", n_prev=0)


def _mp_devenir_hote(n_joueurs):
    """Ce joueur devient l'hôte : il fait vivre les drones pour toute la salle."""
    global ennemis_restants_a_spawner, minuteur_spawn
    j = _mp_js()
    if j is not None:
        j.setHost(True)
    MP["hote"] = True
    if MP["en_recu"]:                                     # l'ancien hôte est parti : on reprend ses drones
        liste_ennemis[:] = [[x, y, vitesse_ennemis_niveau, i] for i, (x, y) in MP["en_cible"].items()]
        ennemis_restants_a_spawner = MP["rest"]
        MP["next_id"] = max(list(MP["en_cible"]) + [MP["next_id"]]) + 1
    else:
        liste_ennemis[:] = []
        ennemis_restants_a_spawner = int(MP["nb_base"] * max(1, n_joueurs))
    minuteur_spawn = 60


def _mp_sync_drones(j):
    """Hôte : envoie l'état des drones à tous et retire ceux détruits par les autres. Autres joueurs : reçoivent et affichent."""
    global ennemis_restants_a_spawner
    maintenant = pygame.time.get_ticks()
    if MP["hote"]:
        ids = json.loads(str(j.takeKills()))
        if ids:
            ids = set(int(i) for i in ids)
            for ex in liste_ennemis[:]:
                if len(ex) > 3 and ex[3] in ids:
                    liste_ennemis.remove(ex)
                    creer_explosion(ex[0], ex[1], ROUGE_ALERTE, 24, 7.0, 3.0)
        if maintenant - MP["t_en"] >= 160:                 # environ 6 envois par seconde
            MP["t_en"] = maintenant
            txt = ";".join(f"{e[3]},{int(e[0])},{int(e[1])}" for e in liste_ennemis[:80] if len(e) > 3)
            j.sendDrones(txt, int(ennemis_restants_a_spawner))
        return
    v = int(j.enVer)
    if v != MP["en_ver"]:
        MP["en_ver"] = v
        cible = {}
        for part in str(j.en).split(";"):
            if part:
                try:
                    i, x, y = part.split(",")
                    cible[int(i)] = (float(x), float(y))
                except Exception:
                    pass
        MP["en_cible"] = cible
        MP["en_recu"] = bool(j.enHas)
        MP["rest"] = int(j.rest)
    ennemis_restants_a_spawner = MP["rest"]
    dt = min(0.25, max(0.0, (maintenant - MP["t_maj"]) / 1000.0)) if MP["t_maj"] else 0.016
    MP["t_maj"] = maintenant
    k = 1.0 - math.exp(-dt * 12.0)
    cible, lisse, tues = MP["en_cible"], MP["en_lisse"], MP["tues"]
    for i in list(lisse):
        if i not in cible:
            if i not in tues:
                creer_explosion(lisse[i][0], lisse[i][1], ROUGE_ALERTE, 24, 7.0, 3.0)
            del lisse[i]
    sortie = []
    for i, (tx, ty) in cible.items():
        if i in tues:
            continue
        pos = lisse.get(i)
        if pos is None or abs(tx - pos[0]) + abs(ty - pos[1]) > 400:
            pos = lisse[i] = [tx, ty]
        pos[0] += (tx - pos[0]) * k
        pos[1] += (ty - pos[1]) * k
        sortie.append([pos[0], pos[1], vitesse_ennemis_niveau, i])
    liste_ennemis[:] = sortie
    for i in [i for i, t in tues.items() if maintenant - t > 6000]:
        del tues[i]


def _mp_dessiner_balles(ox, oy):
    """Tirs des autres joueurs (affichage seulement : ce sont leurs téléphones qui comptent les touches)."""
    restantes = []
    for b in MP["balles_d"]:
        b[0] += b[2]
        b[1] += b[3]
        b[4] -= 1
        cx, cy = int(b[0] // TAILLE_CASE), int(b[1] // TAILLE_CASE)
        if b[4] <= 0 or not (0 <= cx < len(CARTE[0]) and 0 <= cy < len(CARTE)) or CARTE[cy][cx] == 1:
            continue
        restantes.append(b)
        sx, sy = int(b[0] + ox), int(b[1] + oy)
        DRAW.line(ecran, b[5], (sx, sy), (int(sx - b[2] * 1.6), int(sy - b[3] * 1.6)), 4)
    MP["balles_d"] = restantes


def _mp_sprites(sid):
    """Sprites (droite, gauche) du skin d'un joueur, gardés en mémoire."""
    global _planche_skins
    c = MP["sprites"].get(sid)
    if c is not None:
        return c
    try:
        if sid == SKIN_NOEL_ID:
            img = _skin_noel_img()
        elif sid in SKIN_IDS:
            if _planche_skins is None:
                _planche_skins = pygame.image.load(_asset("skins_sheet.png")).convert_alpha()
            i = SKIN_IDS.index(sid)
            morceau = _planche_skins.subsurface(pygame.Rect((i % 6) * 160, (i // 6) * 160, 160, 160)).copy()
            img = pygame.transform.smoothscale(morceau, (TAILLE_PERSO, TAILLE_PERSO))
        else:
            img = _img_joueur_defaut
        c = (img, pygame.transform.flip(img, True, False))
    except Exception:
        c = (img_joueur_droite, img_joueur_gauche)
    MP["sprites"][sid] = c
    return c


def _mp_dessiner_autres(ox, oy):
    """Dessine les autres joueurs (leur personnage, leur pseudo au-dessus) et le pseudo du joueur local."""
    lisse = MP["lisse"]
    maintenant = pygame.time.get_ticks()
    dt = min(0.25, max(0.0, (maintenant - MP["t_dessin"]) / 1000.0)) if MP["t_dessin"] else 0.016
    MP["t_dessin"] = maintenant
    k = 1.0 - math.exp(-dt * 10.0)                  # lissage indépendant du nombre d'images par seconde
    _mp_dessiner_balles(ox, oy)
    vus = set()
    for o in MP["autres"]:
        u = str(o.get("u", ""))
        vus.add(u)
        tx, ty = float(o.get("x", 0)), float(o.get("y", 0))
        p = lisse.get(u)
        if p is None or abs(tx - p[0]) + abs(ty - p[1]) > 500:
            p = lisse[u] = [tx, ty]                 # trop loin (réapparition) : on le replace d'un coup
        p[0] += (tx - p[0]) * k
        p[1] += (ty - p[1]) * k
        sx, sy = int(p[0] + ox), int(p[1] + oy)
        if sx < -80 or sx > LARGEUR + 80 or sy < -90 or sy > HAUTEUR + 80:
            continue
        col = _MP_COULEURS[sum(ord(c) for c in u) % len(_MP_COULEURS)]
        a = float(o.get("a", 0))
        dessiner_halo(sx, sy, 46, col, 0.45)
        if MODE_GRAPHIQUE == "REALISTE":
            spr = _mp_sprites(str(o.get("s", "")))
            img = spr[0] if math.cos(a) >= 0 else spr[1]
            ecran.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2))
        else:
            DRAW.rect(ecran, col, (sx - TAILLE_PERSO // 2, sy - TAILLE_PERSO // 2, TAILLE_PERSO, TAILLE_PERSO))
        DRAW.circle(ecran, col, (int(sx + 34 * math.cos(a)), int(sy + 34 * math.sin(a))), 4)     # petit point : direction de visée
        tag_j = rendu_texte(police_petite, str(o.get("p", "?")), True, col)
        ecran.blit(tag_j, (sx - tag_j.get_width() // 2, sy - 52))
    for u in list(lisse):
        if u not in vus:
            del lisse[u]
    if MP["pseudo"]:
        tag_moi = rendu_texte(police_petite, MP["pseudo"], True, VERT_FLUO)
        ecran.blit(tag_moi, (int(joueur_x + ox) - tag_moi.get_width() // 2, int(joueur_y + oy) - 52))
    rtt = MP["rtt"]
    txt = f"EN LIGNE  •  {max(1, MP['n'])}/{MP_MAX} joueurs"
    if rtt > 0:
        txt += f"  •  {rtt} ms"
    if MP["hote"]:
        txt += "  •  HÔTE"
    col_info = VERT_FLUO if rtt < 200 else (JAUNE_CYBER if rtt < 500 else ROUGE_ALERTE)
    info = rendu_texte(police_petite, txt, True, col_info)
    ecran.blit(info, (LARGEUR // 2 - info.get_width() // 2, HAUTEUR - 36))
    if MP["dbg"]:
        err = rendu_texte(police_petite, "ERR " + MP["dbg"], True, ROUGE_ALERTE)
        ecran.blit(err, (LARGEUR // 2 - err.get_width() // 2, HAUTEUR - 66))


def dessiner_multi_attente():
    """Écran de recherche de salle (ou message d'erreur)."""
    dessiner_fond_menu()
    dessiner_panneau_neon((LARGEUR - 500) // 2, 500, VERT_FLUO, False, 150)
    dessiner_titre_glitch("MULTIJOUEUR", police_titre, LARGEUR // 2, HAUTEUR // 4)
    if MP["etat"] == "erreur":
        y = HAUTEUR // 2 - 20
        for ligne in MP["msg"]:
            t = rendu_texte(police_petite, ligne, True, ROUGE_ALERTE)
            ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y))
            y += 34
    else:
        points = "." * (1 + (pygame.time.get_ticks() // 400) % 3)
        t = rendu_texte(police_jeu, "RECHERCHE D'UNE SALLE" + points, True, BLANC_NEON)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR // 2 - 30))
        t2 = rendu_texte(police_petite, "Tu rejoins automatiquement les autres joueurs", True, VERT_FLUO)
        ecran.blit(t2, (LARGEUR // 2 - t2.get_width() // 2, HAUTEUR // 2 + 20))
    bouton_neon(rect_retour_niveaux, ROUGE_ALERTE, "< RETOUR", police_bouton)
    dessiner_marque(HAUTEUR - 84)


# ==================== PARC : très grande carte en vue du dessus, créée par zones (test solo) ====================
# Le monde est découpé en zones (« chunks ») de 640 px. Chaque zone est fabriquée à partir du numéro de la partie
# et de ses coordonnées : deux téléphones avec le même numéro obtiennent exactement le même parc (arbres, bâtiments...).
# Seules les zones proches du joueur existent en mémoire ; les autres sont déchargées.
# Le monde est divisé en grandes régions de 4x4 zones qui ont chacune un « biome » (prairie, forêt, ville, lac, rocailles).
PARC_CH = 640                      # taille d'une zone
PARC_NC = 48                       # nombre de zones par côté
PARC_MONDE = PARC_CH * PARC_NC     # 30 720 px de côté (environ 10 fois la surface de la première version)
PARC_PAS, PARC_DEC, PARC_NAXES = 3200, 1600, 10     # allées tous les 3 200 px (10 axes dans chaque sens)
PARC_LARG_ALLEE = 150
PARC_R_PLACE = 330                 # rayon des places (fontaine), placées à certains croisements
PARC_REGION = 4                    # une région = 4x4 zones
PARC = {"actif": False, "seed": 1, "x": 0.0, "y": 0.0, "face": 1, "donnees": {}, "surf": {}, "mini": None,
        "ms_gen": 0.0, "vus": set(), "wip": {}}
_PC_HERBE, _PC_HERBE_CL, _PC_HERBE_FO = (16, 22, 40), (84, 156, 84), (62, 126, 66)     # _PC_HERBE : couleur d'une zone pas encore prête
_PC_SABLE, _PC_SABLE_BORD = (208, 192, 152), (172, 154, 114)
_PC_EAU, _PC_EAU_CL = (52, 122, 198), (110, 170, 226)
_PC_TOITS = [((170, 84, 62), (130, 60, 44)), ((96, 108, 128), (66, 76, 94)), ((196, 168, 108), (150, 124, 74)),
             ((120, 140, 120), (84, 102, 86)), ((176, 120, 150), (132, 84, 108))]
_PC_FLEURS = [(250, 250, 250), (250, 220, 70), (240, 120, 170), (170, 130, 240), (250, 150, 70)]
_PC_BIOMES = ["Parc", "Bois", "Centre néon", "Canal", "Zone industrielle"]
_PC_BIOME_COUL = [(30, 120, 108), (20, 84, 76), (130, 70, 210), (30, 100, 220), (220, 130, 40)]
# paramètres par biome : essais d'arbres, proba de bâtiment, proba d'étang, essais de rochers, de buissons, de fleurs
_PC_BIOME_P = {0: (30, 0.28, 0.05, 4, 24, 22), 1: (70, 0.05, 0.04, 5, 36, 10), 2: (7, 0.95, 0.0, 1, 10, 8),
               3: (24, 0.08, 0.55, 4, 20, 14), 4: (16, 0.05, 0.05, 26, 12, 6)}


def _parc_biome(cx, cy):
    t = random.Random(PARC["seed"] * 131 + (cx // PARC_REGION) * 7919 + (cy // PARC_REGION) * 104729).random()
    return 0 if t < 0.34 else 1 if t < 0.58 else 2 if t < 0.74 else 3 if t < 0.86 else 4


def _parc_dist_axe(v):
    k = min(PARC_NAXES - 1, max(0, round((v - PARC_DEC) / PARC_PAS)))
    return abs(v - (PARC_DEC + k * PARC_PAS))


def _parc_place_proche(x, y):
    """Centre de la place la plus proche (une place sur 3 croisements dans chaque sens), ou None."""
    i, j = round((x - PARC_DEC) / PARC_PAS), round((y - PARC_DEC) / PARC_PAS)
    if 0 <= i < PARC_NAXES and 0 <= j < PARC_NAXES and i % 3 == 1 and j % 3 == 1:
        return PARC_DEC + i * PARC_PAS, PARC_DEC + j * PARC_PAS
    return None


def _parc_sur_allee(x, y, marge=0):
    """Vrai si le point est sur une allée ou sur une place (avec une marge)."""
    m = PARC_LARG_ALLEE // 2 + marge
    if _parc_dist_axe(x) < m or _parc_dist_axe(y) < m:
        return True
    pl = _parc_place_proche(x, y)
    return pl is not None and (x - pl[0]) ** 2 + (y - pl[1]) ** 2 < (PARC_R_PLACE + marge) ** 2


def _parc_bande(v0, v1, m):
    k0 = int((v0 - PARC_DEC) // PARC_PAS)
    for k in (k0, k0 + 1):
        if 0 <= k < PARC_NAXES:
            a = PARC_DEC + k * PARC_PAS
            if v0 < a + m and v1 > a - m:
                return True
    return False


def _parc_rect_sur_allee(x, y, w, h, marge):
    m = PARC_LARG_ALLEE // 2 + marge
    if _parc_bande(x, x + w, m) or _parc_bande(y, y + h, m):
        return True
    pl = _parc_place_proche(x + w / 2, y + h / 2)
    if pl is None:
        return False
    nx, ny = min(max(pl[0], x), x + w), min(max(pl[1], y), y + h)
    return (nx - pl[0]) ** 2 + (ny - pl[1]) ** 2 < (PARC_R_PLACE + marge) ** 2


def _parc_gen(cx, cy):
    """Contenu d'une zone : objets et obstacles (calcul léger, identique sur tous les téléphones)."""
    d = PARC["donnees"].get((cx, cy))
    if d is not None:
        return d
    rng = random.Random(PARC["seed"] * 73856093 ^ cx * 19349663 ^ cy * 83492791)
    x0, y0 = cx * PARC_CH, cy * PARC_CH
    M = 30                                                   # aucun objet ne touche le bord de la zone
    bio = _parc_biome(cx, cy)
    n_arb, p_bat, p_etg, n_roc, n_bus, n_fle = _PC_BIOME_P[bio]
    d = {"biome": bio, "batiments": [], "etangs": [], "arbres": [], "buissons": [], "rochers": [], "bancs": [], "fleurs": [],
         "taches": [], "fontaine": None, "obs_c": [], "obs_r": []}
    for _ in range(rng.randint(8, 13)):
        d["taches"].append((x0 + rng.randint(0, PARC_CH), y0 + rng.randint(0, PARC_CH), rng.randint(50, 130), rng.randint(40, 100), rng.randint(0, 1)))
    pl = _parc_place_proche(x0 + PARC_CH // 2, y0 + PARC_CH // 2)
    if pl is not None and (pl[0] // PARC_CH, pl[1] // PARC_CH) == (cx, cy):
        d["fontaine"] = (pl[0], pl[1], 80)
        d["obs_c"].append((pl[0], pl[1], 88))
    # bâtiments (vus du dessus : simples toits)
    n_bat = (1 + (1 if rng.random() < 0.5 else 0) + (1 if rng.random() < 0.2 else 0)) if rng.random() < p_bat else 0
    if bio == 2:                                                     # centre-ville : 2 x 2 parcelles séparées par des ruelles de 56 px
        n_bat = 0
        lot = (PARC_CH - 2 * M - 56) // 2
        for li in range(2):
            for lj in range(2):
                if rng.random() > 0.9:
                    continue
                bw_, bh_ = rng.randint(190, lot), rng.randint(180, lot)
                bx_ = x0 + M + li * (lot + 56) + rng.randint(0, lot - bw_)
                by_ = y0 + M + lj * (lot + 56) + rng.randint(0, lot - bh_)
                if _parc_rect_sur_allee(bx_, by_, bw_, bh_, 34):
                    continue
                d["batiments"].append((bx_, by_, bw_, bh_, rng.randint(0, len(_PC_TOITS) - 1)))
                d["obs_r"].append((bx_, by_, bw_, bh_))
    for _ in range(n_bat):
        for _essai in range(20):
            w, h = (rng.randint(140, 260), rng.randint(120, 220)) if bio == 2 else (rng.randint(180, 330), rng.randint(150, 270))
            bx, by = x0 + rng.randint(M, PARC_CH - M - w), y0 + rng.randint(M, PARC_CH - M - h)
            if _parc_rect_sur_allee(bx, by, w, h, 34):
                continue
            if any(bx < o[0] + o[2] + 40 and bx + w + 40 > o[0] and by < o[1] + o[3] + 40 and by + h + 40 > o[1] for o in d["batiments"]):
                continue
            d["batiments"].append((bx, by, w, h, rng.randint(0, len(_PC_TOITS) - 1)))
            d["obs_r"].append((bx, by, w, h))
            break
    # étang (grands dans les régions « Lac »)
    if rng.random() < p_etg:
        for _essai in range(6):
            rx, ry = (rng.randint(140, 240), rng.randint(110, 200)) if bio == 3 else (rng.randint(90, 150), rng.randint(70, 120))
            ex, ey = x0 + rng.randint(M + rx + 10, PARC_CH - M - rx - 10), y0 + rng.randint(M + ry + 10, PARC_CH - M - ry - 10)
            if _parc_rect_sur_allee(ex - rx - 10, ey - ry - 10, rx * 2 + 20, ry * 2 + 20, 20):
                continue
            if any(ex - rx < o[0] + o[2] + 30 and ex + rx > o[0] - 30 and ey - ry < o[1] + o[3] + 30 and ey + ry > o[1] - 30 for o in d["batiments"]):
                continue
            d["etangs"].append((ex, ey, rx, ry))
            d["obs_c"].append((ex, ey, int(min(rx, ry) * 0.85)))
            break

    def libre(x, y, r, marge_allee):
        if _parc_sur_allee(x, y, marge_allee):
            return False
        for bx, by, bw, bh, _c in d["batiments"]:
            if bx - r - 14 < x < bx + bw + r + 14 and by - r - 14 < y < by + bh + r + 14:
                return False
        for ex, ey, rx, ry in d["etangs"]:
            if ((x - ex) / (rx + r + 10)) ** 2 + ((y - ey) / (ry + r + 10)) ** 2 < 1.0:
                return False
        return True

    for _ in range(n_arb):                                   # arbres (plus petits, en bac, dans les quartiers urbains)
        r = rng.randint(18, 30) if bio in (2, 3, 4) else rng.randint(26, 48)
        x, y = x0 + rng.randint(M + r, PARC_CH - M - r), y0 + rng.randint(M + r, PARC_CH - M - r)
        if not libre(x, y, r, int(r * 0.5) + 6):
            continue
        if any((x - o[0]) ** 2 + (y - o[1]) ** 2 < (0.5 * (r + o[2])) ** 2 for o in d["arbres"]):
            continue
        d["arbres"].append((x, y, r))
        d["obs_c"].append((x, y, max(9, int(r * 0.3))))
    for _ in range(n_bus):                                   # buissons (on peut passer dessus)
        r = rng.randint(12, 20)
        x, y = x0 + rng.randint(M + r, PARC_CH - M - r), y0 + rng.randint(M + r, PARC_CH - M - r)
        if libre(x, y, r, r):
            d["buissons"].append((x, y, r))
    for _ in range(n_roc):                                   # rochers
        r = rng.randint(14, 34 if bio == 4 else 26)
        x, y = x0 + rng.randint(M + r, PARC_CH - M - r), y0 + rng.randint(M + r, PARC_CH - M - r)
        if libre(x, y, r, r + 4):
            d["rochers"].append((x, y, r))
            d["obs_c"].append((x, y, int(r * 0.9)))
    for _ in range(1):                                       # bancs le long des allées
        ax = PARC_DEC + min(PARC_NAXES - 1, max(0, round((x0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS))) * PARC_PAS
        if x0 <= ax < x0 + PARC_CH and rng.random() < 0.6:
            d["bancs"].append((ax + rng.choice((-96, 96)) - 9, y0 + rng.randint(M, PARC_CH - M - 44), 18, 44))
        ay = PARC_DEC + min(PARC_NAXES - 1, max(0, round((y0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS))) * PARC_PAS
        if y0 <= ay < y0 + PARC_CH and rng.random() < 0.6:
            d["bancs"].append((x0 + rng.randint(M, PARC_CH - M - 44), ay + rng.choice((-96, 96)) - 9, 44, 18))
    for _ in range(n_fle):                                   # fleurs
        x, y = x0 + rng.randint(M, PARC_CH - M), y0 + rng.randint(M, PARC_CH - M)
        if libre(x, y, 4, 4):
            d["fleurs"].append((x, y, rng.randint(0, len(_PC_FLEURS) - 1)))
    PARC["donnees"][(cx, cy)] = d
    return d


def parc_bloque(x, y, r=16):
    """Vrai si un joueur de rayon r à (x, y) touche un obstacle (arbre, bâtiment, rocher, étang, bord du monde)."""
    if x < 60 or y < 60 or x > PARC_MONDE - 60 or y > PARC_MONDE - 60:
        return True
    d = _parc_gen(int(x // PARC_CH), int(y // PARC_CH))
    for ox_, oy_, rr in d["obs_c"]:
        s_ = rr + r
        if (x - ox_) ** 2 + (y - oy_) ** 2 < s_ * s_:
            return True
    for bx, by, bw, bh in d["obs_r"]:
        if bx - r < x < bx + bw + r and by - r < y < by + bh + r:
            return True
    return False


# ---------- style « quartier néon » : décor de nuit dessiné une seule fois par zone, en 3 étapes pour ne jamais faire saccader le jeu ----------
_NEON = [(0, 230, 255), (255, 40, 200), (150, 90, 255), (255, 175, 50), (255, 60, 90)]
_PX_ROUTE, _PX_TROTT, _PX_BORD = (13, 17, 33), (34, 42, 70), (52, 64, 104)
_PX_TOITS = [((30, 38, 68), (60, 74, 120)), ((42, 34, 70), (86, 68, 132)), ((26, 50, 66), (52, 98, 126)),
             ((52, 36, 56), (112, 72, 114)), ((34, 44, 54), (74, 94, 110))]
_PX_FEN = [(255, 190, 70), (0, 220, 255), (255, 60, 200), (28, 36, 62), (28, 36, 62), (28, 36, 62), (28, 36, 62)]
_PX_CARROSS = [(100, 30, 78), (28, 74, 108), (70, 72, 90), (116, 64, 30), (40, 40, 60)]
_GLOW = {}
_TEX = {}


def _glow(couleur, rayon):
    """Tache de lumière (fondu radial) à ajouter sur le décor ; fabriquée une seule fois."""
    cle = (couleur, rayon)
    g = _GLOW.get(cle)
    if g is None:
        g = pygame.Surface((rayon * 2, rayon * 2))
        g.fill((0, 0, 0))
        n = 12
        for i in range(n):
            k = (((i + 1) / n) ** 2.2) * 0.7
            pygame.draw.circle(g, (int(couleur[0] * k), int(couleur[1] * k), int(couleur[2] * k)), (rayon, rayon), max(1, int(rayon * (1.0 - i / n))))
        _GLOW[cle] = g
    return g


def _px_halo(surf, x, y, couleur, rayon):
    surf.blit(_glow(couleur, rayon), (int(x - rayon), int(y - rayon)), special_flags=pygame.BLEND_RGB_ADD)


def _parc_texture(nom):
    t = _TEX.get(nom)
    if t is None:
        t = pygame.Surface((128, 128))
        rng = random.Random(nom)
        if nom == "pave":
            base, p1, p2, ligne = (19, 25, 43), (25, 33, 55), (14, 19, 34), (27, 35, 60)
        else:
            base, p1, p2, ligne = (13, 38, 40), (18, 52, 50), (9, 28, 32), None
        t.fill(base)
        for _ in range(70):
            pygame.draw.rect(t, p1 if rng.random() < 0.5 else p2, (rng.randint(0, 124), rng.randint(0, 124), rng.randint(2, 7), rng.randint(2, 7)))
        if ligne:
            pygame.draw.line(t, ligne, (0, 0), (127, 0), 1)
            pygame.draw.line(t, ligne, (0, 0), (0, 127), 1)
            pygame.draw.line(t, ligne, (0, 64), (127, 64), 1)
            pygame.draw.line(t, ligne, (64, 0), (64, 127), 1)
        _TEX[nom] = t
    return t


def _pe_terrain(cx, cy, d, w):
    """Étape 1 : sol, rues, trottoirs, places, eau, puis les pools de lumière posés sur le sol."""
    q = QUALITE["niveau"]
    surf = pygame.Surface((PARC_CH, PARC_CH))
    w["surf"] = surf
    dr = pygame.draw
    x0, y0 = cx * PARC_CH, cy * PARC_CH
    bio = d["biome"]
    ville = bio in (2, 3, 4)
    tex = _parc_texture("pave" if ville else "parc")
    for tx in range(0, PARC_CH, 128):
        for ty in range(0, PARC_CH, 128):
            surf.blit(tex, (tx, ty))
    for x, y, rx, ry, c in d["taches"]:
        col = ((23, 31, 53), (16, 22, 38))[c] if ville else ((19, 60, 56), (9, 32, 36))[c]
        dr.ellipse(surf, col, (x - x0 - rx, y - y0 - ry, rx * 2, ry * 2))
    lum = w["lum"]
    if ville:                                                            # rues de quartier le long des bords de la zone
        for r_ in ((0, 0, PARC_CH, 30), (0, PARC_CH - 30, PARC_CH, 30), (0, 0, 30, PARC_CH), (PARC_CH - 30, 0, 30, PARC_CH)):
            dr.rect(surf, _PX_ROUTE, r_)
        dr.line(surf, _PX_BORD, (0, 30), (PARC_CH, 30), 2)
        dr.line(surf, _PX_BORD, (0, PARC_CH - 31), (PARC_CH, PARC_CH - 31), 2)
        dr.line(surf, _PX_BORD, (30, 0), (30, PARC_CH), 2)
        dr.line(surf, _PX_BORD, (PARC_CH - 31, 0), (PARC_CH - 31, PARC_CH), 2)
        for t in range(10, PARC_CH, 56):
            dr.line(surf, (150, 128, 52), (t, 1), (t + 26, 1), 2)
            dr.line(surf, (150, 128, 52), (1, t), (1, t + 26), 2)
        if q >= 1:
            for (lx, ly), nc in zip(((15, 15), (PARC_CH - 15, 15), (15, PARC_CH - 15), (PARC_CH - 15, PARC_CH - 15)), (_NEON[(cx + cy) % 5], _NEON[(cx + cy + 2) % 5], _NEON[(cx + cy + 3) % 5], _NEON[(cx + cy + 1) % 5])):
                lum.append((lx, ly, nc, 70))
    kx = round((x0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS)
    ky = round((y0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS)
    ax = PARC_DEC + kx * PARC_PAS if 0 <= kx < PARC_NAXES and x0 - 80 < PARC_DEC + kx * PARC_PAS < x0 + PARC_CH + 80 else None
    ay = PARC_DEC + ky * PARC_PAS if 0 <= ky < PARC_NAXES and y0 - 80 < PARC_DEC + ky * PARC_PAS < y0 + PARC_CH + 80 else None
    w["avenues"] = (ax, ay)
    if ax is not None:                                                   # avenue verticale : trottoirs, chaussée, ligne jaune, lampadaires néon
        xc = ax - x0
        dr.rect(surf, _PX_TROTT, (xc - 75, 0, 150, PARC_CH))
        dr.rect(surf, _PX_ROUTE, (xc - 61, 0, 122, PARC_CH))
        dr.line(surf, (200, 160, 50), (xc - 2, 0), (xc - 2, PARC_CH), 2)
        dr.line(surf, (200, 160, 50), (xc + 2, 0), (xc + 2, PARC_CH), 2)
        dr.line(surf, (44, 56, 92), (xc - 58, 0), (xc - 58, PARC_CH), 1)
        dr.line(surf, (44, 56, 92), (xc + 58, 0), (xc + 58, PARC_CH), 1)
        if q >= 1:
            for gy in range((y0 // 220 + 1) * 220, y0 + PARC_CH, 220):
                lum.append((xc - 42, gy - y0, _NEON[0], 78))
                lum.append((xc + 42, gy - y0 + 110, _NEON[1], 78))
                w["lampes"].append((xc - 68, gy - y0, _NEON[0]))
                w["lampes"].append((xc + 68, gy - y0 + 110, _NEON[1]))
    if ay is not None:                                                   # avenue horizontale
        yc = ay - y0
        dr.rect(surf, _PX_TROTT, (0, yc - 75, PARC_CH, 150))
        dr.rect(surf, _PX_ROUTE, (0, yc - 61, PARC_CH, 122))
        dr.line(surf, (200, 160, 50), (0, yc - 2), (PARC_CH, yc - 2), 2)
        dr.line(surf, (200, 160, 50), (0, yc + 2), (PARC_CH, yc + 2), 2)
        dr.line(surf, (44, 56, 92), (0, yc - 58), (PARC_CH, yc - 58), 1)
        dr.line(surf, (44, 56, 92), (0, yc + 58), (PARC_CH, yc + 58), 1)
        if q >= 1:
            for gx in range((x0 // 220 + 1) * 220, x0 + PARC_CH, 220):
                lum.append((gx - x0, yc - 42, _NEON[0], 78))
                lum.append((gx - x0 + 110, yc + 42, _NEON[1], 78))
                w["lampes"].append((gx - x0, yc - 68, _NEON[0]))
                w["lampes"].append((gx - x0 + 110, yc + 68, _NEON[1]))
    if ax is not None and ay is not None:                                # carrefour : on efface les lignes du milieu et on trace les passages piétons
        xc, yc = ax - x0, ay - y0
        dr.rect(surf, _PX_ROUTE, (xc - 75, yc - 75, 150, 150))
        for i in range(10):
            dr.rect(surf, (140, 152, 186), (xc - 55 + i * 11, yc - 112, 7, 26))
            dr.rect(surf, (140, 152, 186), (xc - 55 + i * 11, yc + 86, 7, 26))
            dr.rect(surf, (140, 152, 186), (xc - 112, yc - 55 + i * 11, 26, 7))
            dr.rect(surf, (140, 152, 186), (xc + 86, yc - 55 + i * 11, 26, 7))
    pl = _parc_place_proche(x0 + PARC_CH // 2, y0 + PARC_CH // 2)
    if pl is not None:                                                   # place centrale : dalles sombres et anneaux néon
        nx, ny = min(max(pl[0], x0), x0 + PARC_CH), min(max(pl[1], y0), y0 + PARC_CH)
        if (nx - pl[0]) ** 2 + (ny - pl[1]) ** 2 < (PARC_R_PLACE + 6) ** 2:
            c = (int(pl[0] - x0), int(pl[1] - y0))
            dr.circle(surf, _PX_BORD, c, PARC_R_PLACE + 5)
            dr.circle(surf, (22, 28, 50), c, PARC_R_PLACE)
            for rr, col in ((PARC_R_PLACE - 22, (0, 140, 180)), (PARC_R_PLACE - 60, (140, 36, 140)), (PARC_R_PLACE - 98, (0, 110, 150))):
                dr.circle(surf, col, c, rr, 3)
    if d["fontaine"]:
        fx, fy, fr = d["fontaine"]
        c = (int(fx - x0), int(fy - y0))
        dr.circle(surf, (60, 70, 112), c, fr + 14)
        dr.circle(surf, (0, 150, 200), c, fr + 6)
        dr.circle(surf, (6, 30, 70), c, fr)
        dr.circle(surf, (10, 60, 120), c, int(fr * 0.62))
        dr.circle(surf, (210, 250, 255), c, 14)
        if q >= 1:
            lum.append((c[0], c[1], _NEON[0], 150))
    for ex, ey, rx, ry in d["etangs"]:                                   # canal / bassin : eau noire, bord néon, reflets
        e0, e1 = ex - x0, ey - y0
        dr.ellipse(surf, (0, 150, 200), (e0 - rx - 7, e1 - ry - 7, rx * 2 + 14, ry * 2 + 14))
        dr.ellipse(surf, (5, 22, 58), (e0 - rx, e1 - ry, rx * 2, ry * 2))
        dr.ellipse(surf, (9, 42, 96), (e0 - rx * 0.62, e1 - ry * 0.55, rx * 1.1, ry * 0.8))
        for k_, col in enumerate(((120, 30, 120), (0, 120, 150), (120, 30, 120))):
            dr.line(surf, col, (e0 - rx * 0.5 + k_ * rx * 0.4, e1 - ry * 0.3 + k_ * ry * 0.25), (e0 - rx * 0.2 + k_ * rx * 0.4, e1 - ry * 0.3 + k_ * ry * 0.25), 2)
        if q >= 1:
            lum.append((e0, e1, _NEON[(cx + cy) % 3], int(max(rx, ry) * 1.3)))
    # halos des enseignes des bâtiments (posés sur le sol : les toits viendront par-dessus)
    w["neon_b"] = []
    for i, (bx, by, bw, bh, ci) in enumerate(d["batiments"]):
        nc = _NEON[(bx // 7 + by // 5) % len(_NEON)] if ((bx * 31 + by * 17) % 100) < 70 else None
        w["neon_b"].append(nc)
        if nc is not None and q >= 1:
            lum.append((bx - x0 + bw / 2, by - y0 + bh / 2, nc, int(min(200, max(bw, bh) * 0.8 + 40))))
    if q >= 1:
        for lx, ly, nc, rr in lum:
            _px_halo(surf, lx, ly, nc, rr)


def _pe_batiment(surf, b, x0, y0, nc, q):
    bx, by, bw, bh, ci = b
    dr = pygame.draw
    rx, ry = bx - x0, by - y0
    rng = random.Random(bx * 31 + by * 17)
    mur = max(14, min(28, bh // 6))                                      # façade visible (mur sud) à l'intérieur de l'emprise : la collision ne change pas
    th = bh - mur
    c_toit, c_bord = _PX_TOITS[ci]
    dr.rect(surf, _PX_TROTT, (rx - 7, ry - 7, bw + 14, bh + 14))        # trottoir
    dr.rect(surf, (6, 8, 16), (rx + 9, ry + 13, bw, bh))                 # ombre portée
    dr.rect(surf, (11, 14, 28), (rx, ry + th, bw, mur))                  # façade
    dr.line(surf, (24, 30, 54), (rx, ry + th), (rx + bw, ry + th), 2)
    if q >= 1:
        wy = ry + th + mur // 2 - 3
        for wx in range(rx + 10, rx + bw - 12, 16):
            dr.rect(surf, rng.choice(_PX_FEN), (wx, wy, 8, 6))
    dr.rect(surf, c_bord, (rx, ry, bw, th))                              # toit
    dr.rect(surf, c_toit, (rx + 4, ry + 4, bw - 8, th - 8))
    dr.line(surf, c_bord, (rx + 8, ry + th // 2), (rx + bw - 8, ry + th // 2), 2)
    if q >= 1:
        for _ in range(rng.randint(2, 4)):                               # climatiseurs
            ux, uy = rx + rng.randint(12, max(13, bw - 44)), ry + rng.randint(10, max(11, th - 34))
            dr.rect(surf, (20, 24, 44), (ux + 3, uy + 4, 30, 20))
            dr.rect(surf, (70, 84, 124), (ux, uy, 30, 20))
            dr.rect(surf, (36, 44, 76), (ux + 4, uy + 4, 22, 12))
            for g_ in range(3):
                dr.line(surf, (90, 106, 150), (ux + 6, uy + 7 + g_ * 4), (ux + 24, uy + 7 + g_ * 4), 1)
        if bw >= 170 and th >= 110:                                      # local technique en relief (ombre, face, voyant rouge)
            ux, uy = rx + rng.randint(14, max(15, bw - 70)), ry + rng.randint(12, max(13, th - 50))
            dr.rect(surf, (14, 18, 34), (ux + 6, uy + 8, 52, 34))
            dr.rect(surf, c_bord, (ux, uy, 52, 34))
            dr.rect(surf, (c_toit[0] + 18, c_toit[1] + 18, c_toit[2] + 26), (ux + 3, uy + 3, 46, 28))
            dr.circle(surf, (255, 60, 90), (ux + 44, uy + 8), 3)
        for _ in range(rng.randint(1, 3)):                               # aérations rondes
            vx, vy = rx + rng.randint(14, max(15, bw - 14)), ry + rng.randint(12, max(13, th - 12))
            dr.circle(surf, (24, 30, 52), (vx + 2, vy + 3), 9)
            dr.circle(surf, (78, 92, 134), (vx, vy), 9)
            dr.circle(surf, (28, 34, 60), (vx, vy), 5)
        if bw >= 210 and th >= 120 and rng.random() < 0.6:               # panneaux solaires
            sx, sy = rx + bw - 96, ry + th - 62
            dr.rect(surf, (14, 30, 76), (sx, sy, 80, 44))
            for k_ in range(1, 4):
                dr.line(surf, (40, 74, 150), (sx + k_ * 20, sy), (sx + k_ * 20, sy + 44), 1)
            dr.line(surf, (40, 74, 150), (sx, sy + 22), (sx + 80, sy + 22), 1)
        if bw >= 270 and th >= 190 and rng.random() < 0.5:               # héliport
            hx, hy = rx + bw // 2, ry + th // 2
            dr.circle(surf, (50, 60, 98), (hx, hy), 42)
            dr.circle(surf, (0, 190, 230), (hx, hy), 42, 3)
            dr.line(surf, (0, 190, 230), (hx - 12, hy - 16), (hx - 12, hy + 16), 4)
            dr.line(surf, (0, 190, 230), (hx + 12, hy - 16), (hx + 12, hy + 16), 4)
            dr.line(surf, (0, 190, 230), (hx - 12, hy), (hx + 12, hy), 4)
    if nc is not None:                                                   # enseigne néon sur l'arête du toit
        dr.rect(surf, nc, (rx + 1, ry + 1, bw - 2, th - 2), 2)
        dr.line(surf, nc, (rx + 10, ry + th + 3), (rx + bw - 10, ry + th + 3), 3)


def _pe_objets(cx, cy, d, w):
    """Étape 2 : mobilier, rochers/caisses, bâtiments, arbres, voitures, lampadaires."""
    q = QUALITE["niveau"]
    surf, dr = w["surf"], pygame.draw
    x0, y0 = cx * PARC_CH, cy * PARC_CH
    bio = d["biome"]
    ville = bio in (2, 3, 4)
    rng = random.Random(cx * 1009 + cy * 9176)
    for bx, by, bw, bh in d["bancs"]:                                    # bancs lumineux
        dr.rect(surf, (54, 64, 104), (bx - x0, by - y0, bw, bh))
        dr.rect(surf, (0, 200, 230), (bx - x0 + 1, by - y0 + 1, max(2, bw - 2), max(2, bh - 2)), 1)
    for x, y, c in d["fleurs"]:
        dr.circle(surf, _NEON[c % len(_NEON)], (x - x0, y - y0), 3)
    for x, y, r in d["buissons"]:
        if ville:                                                        # grille d'aération lumineuse
            dr.circle(surf, (22, 28, 48), (x - x0, y - y0), r)
            dr.circle(surf, (0, 120, 160), (x - x0, y - y0), r, 2)
            dr.line(surf, (0, 120, 160), (x - x0 - r + 3, y - y0), (x - x0 + r - 3, y - y0), 1)
        else:
            dr.circle(surf, (6, 28, 32), (x - x0 + 3, y - y0 + 4), r)
            dr.circle(surf, (12, 54, 56), (x - x0, y - y0), r)
            dr.circle(surf, (26, 96, 92), (x - x0 - r // 3, y - y0 - r // 3), max(3, r // 3))
    for x, y, r in d["rochers"]:
        px_, py_ = x - x0, y - y0
        if bio == 4 and r >= 22:                                         # conteneur
            col = _PX_CARROSS[(x + y) % 4]
            dr.rect(surf, (6, 8, 16), (px_ - r * 1.1 + 6, py_ - r * 0.6 + 8, r * 2.2, r * 1.2))
            dr.rect(surf, col, (px_ - r * 1.1, py_ - r * 0.6, r * 2.2, r * 1.2))
            for k_ in range(1, 5):
                dr.line(surf, (min(255, col[0] + 50), min(255, col[1] + 50), min(255, col[2] + 50)), (px_ - r * 1.1 + k_ * r * 0.44, py_ - r * 0.6), (px_ - r * 1.1 + k_ * r * 0.44, py_ + r * 0.6), 1)
            dr.rect(surf, (200, 210, 230), (px_ - r * 1.1, py_ - r * 0.6, r * 2.2, r * 1.2), 1)
        elif bio == 4:                                                   # baril
            dr.circle(surf, (6, 8, 16), (px_ + 4, py_ + 5), r)
            dr.circle(surf, (200, 100, 30) if (x + y) % 2 else (0, 140, 170), (px_, py_), r)
            dr.circle(surf, (250, 190, 100), (px_, py_), max(3, r - 6), 2)
        else:                                                            # bloc de béton avec marque lumineuse
            dr.rect(surf, (6, 8, 16), (px_ - r + 5, py_ - r + 6, r * 2, r * 2))
            dr.rect(surf, (62, 72, 108), (px_ - r, py_ - r, r * 2, r * 2))
            dr.rect(surf, (88, 102, 148), (px_ - r + 3, py_ - r + 3, r * 2 - 6, r * 2 - 6), 2)
            dr.circle(surf, _NEON[(x + y) % 5], (px_ - r + 7, py_ - r + 7), 3)
    for i, b in enumerate(d["batiments"]):
        _pe_batiment(surf, b, x0, y0, w["neon_b"][i], q)
    for x, y, r in sorted(d["arbres"], key=lambda t: t[1]):
        px_, py_ = x - x0, y - y0
        if ville:
            dr.circle(surf, _PX_TROTT, (px_, py_), int(r * 0.55) + 6)    # bac
        dr.circle(surf, (4, 18, 24), (px_ + 8, py_ + 10), r)
        dr.circle(surf, (12, 58, 64), (px_, py_), r)
        dr.circle(surf, (20, 90, 96), (px_ - r // 6, py_ - r // 6), int(r * 0.72))
        dr.circle(surf, (56, 168, 158), (px_ - r // 3, py_ - r // 3), max(4, int(r * 0.3)))
        if (x * 13 + y * 7) % 100 < 24:                                  # arbres luminescents
            nc = _NEON[(x + y) % 3]
            for k_ in range(3):
                a = k_ * 2.1 + (x % 7)
                dr.circle(surf, nc, (int(px_ + math.cos(a) * r * 0.7), int(py_ + math.sin(a) * r * 0.7)), 2)
    if w["avenues"][0] is not None and w["avenues"][1] is None:          # voitures garées le long de l'avenue verticale
        xc = w["avenues"][0] - x0
        for _ in range(rng.randint(0, 2)):
            cy_, side = rng.randint(80, PARC_CH - 80), rng.choice((-1, 1))
            col = _PX_CARROSS[rng.randint(0, 4)]
            px_ = xc + side * 40
            dr.rect(surf, (6, 8, 16), (px_ - 11, cy_ - 26, 26, 54))
            dr.rect(surf, col, (px_ - 13, cy_ - 28, 26, 56))
            dr.rect(surf, (60, 100, 136), (px_ - 9, cy_ - 12, 18, 14))
            dr.rect(surf, (255, 240, 170), (px_ - 11, cy_ - 28, 6, 3))
            dr.rect(surf, (255, 240, 170), (px_ + 5, cy_ - 28, 6, 3))
            dr.rect(surf, (255, 50, 70), (px_ - 11, cy_ + 25, 6, 3))
            dr.rect(surf, (255, 50, 70), (px_ + 5, cy_ + 25, 6, 3))
    elif w["avenues"][1] is not None and w["avenues"][0] is None:        # ... et le long de l'avenue horizontale
        yc = w["avenues"][1] - y0
        for _ in range(rng.randint(0, 2)):
            cx_, side = rng.randint(80, PARC_CH - 80), rng.choice((-1, 1))
            col = _PX_CARROSS[rng.randint(0, 4)]
            py_ = yc + side * 40
            dr.rect(surf, (6, 8, 16), (cx_ - 26, py_ - 11, 54, 26))
            dr.rect(surf, col, (cx_ - 28, py_ - 13, 56, 26))
            dr.rect(surf, (60, 100, 136), (cx_ - 12, py_ - 9, 14, 18))
            dr.rect(surf, (255, 240, 170), (cx_ + 25, py_ - 11, 3, 6))
            dr.rect(surf, (255, 240, 170), (cx_ + 25, py_ + 5, 3, 6))
            dr.rect(surf, (255, 50, 70), (cx_ - 28, py_ - 11, 3, 6))
            dr.rect(surf, (255, 50, 70), (cx_ - 28, py_ + 5, 3, 6))
    for lx, ly, nc in w["lampes"]:                                       # lampadaires
        dr.circle(surf, (70, 82, 120), (lx, ly), 5)
        dr.circle(surf, nc, (lx, ly), 3)


def _pe_accents(cx, cy, d, w):
    """Étape 3 : petites lueurs néon sur les toits et les antennes, puis la zone est prête."""
    q = QUALITE["niveau"]
    surf = w["surf"]
    x0, y0 = cx * PARC_CH, cy * PARC_CH
    if q >= 1:
        for i, (bx, by, bw, bh, ci) in enumerate(d["batiments"]):
            nc = w["neon_b"][i]
            if nc is not None:
                _px_halo(surf, bx - x0 + bw / 2, by - y0 + 6, nc, 34)
                _px_halo(surf, bx - x0 + bw / 2, by - y0 + bh - 6, nc, 30)


def _parc_peindre_etape(cx, cy, w):
    """Fait avancer d'une étape la fabrication d'une zone (w : son état de fabrication)."""
    d = _parc_gen(cx, cy)
    if w["etape"] == 0:
        _pe_terrain(cx, cy, d, w)
    elif w["etape"] == 1:
        _pe_objets(cx, cy, d, w)
    else:
        _pe_accents(cx, cy, d, w)
    w["etape"] += 1


def _parc_peindre(cx, cy):
    """Fabrique une zone complète d'un coup (départ du jeu)."""
    w = {"etape": 0, "surf": None, "lum": [], "lampes": [], "avenues": (None, None), "neon_b": []}
    while w["etape"] < 3:
        _parc_peindre_etape(cx, cy, w)
    return w["surf"].convert()


def _parc_gerer(cam_x, cam_y, complet=False, marge=320):
    """Crée au plus une zone par image (la plus proche du joueur) et décharge les zones lointaines."""
    t0 = _time.perf_counter()
    c0x, c1x = max(0, int((cam_x - marge) // PARC_CH)), min(PARC_NC - 1, int((cam_x + LARGEUR + marge) // PARC_CH))
    c0y, c1y = max(0, int((cam_y - marge) // PARC_CH)), min(PARC_NC - 1, int((cam_y + HAUTEUR + marge) // PARC_CH))
    manquantes = [(cx, cy) for cx in range(c0x, c1x + 1) for cy in range(c0y, c1y + 1) if (cx, cy) not in PARC["surf"]]
    if manquantes:
        px, py = PARC["x"] / PARC_CH, PARC["y"] / PARC_CH
        manquantes.sort(key=lambda c: (c[0] + 0.5 - px) ** 2 + (c[1] + 0.5 - py) ** 2)
        cle = manquantes[0]
        w = PARC["wip"].get(cle)
        if w is None:
            w = PARC["wip"][cle] = {"etape": 0, "surf": None, "lum": [], "lampes": [], "avenues": (None, None), "neon_b": []}
        while True:                                                       # une étape par image (toutes d'un coup au départ du jeu)
            _parc_peindre_etape(cle[0], cle[1], w)
            if w["etape"] >= 3 or not complet:
                break
        if w["etape"] >= 3:
            PARC["surf"][cle] = w["surf"].convert()
            del PARC["wip"][cle]
        PARC["ms_gen"] = (_time.perf_counter() - t0) * 1000.0
    for cle in [c for c in PARC["surf"] if c[0] < c0x - 1 or c[0] > c1x + 1 or c[1] < c0y - 1 or c[1] > c1y + 1]:
        del PARC["surf"][cle]
        PARC["donnees"].pop(cle, None)
    for cle in [c for c in PARC["wip"] if c[0] < c0x - 1 or c[0] > c1x + 1 or c[1] < c0y - 1 or c[1] > c1y + 1]:
        del PARC["wip"][cle]
    pcx, pcy = int(PARC["x"] // PARC_CH), int(PARC["y"] // PARC_CH)
    for cle in [c for c in PARC["donnees"] if abs(c[0] - pcx) > 4 or abs(c[1] - pcy) > 4]:
        PARC["donnees"].pop(cle, None)


_PC_MINI = 168                                               # taille de la mini-carte


def _parc_mini_axes():
    mini, k = PARC["mini"], _PC_MINI / PARC_MONDE
    for i in range(PARC_NAXES):
        a = int((PARC_DEC + i * PARC_PAS) * k)
        pygame.draw.line(mini, (120, 110, 88), (a, 0), (a, _PC_MINI), 1)
        pygame.draw.line(mini, (120, 110, 88), (0, a), (_PC_MINI, a), 1)


def _parc_decouvrir(x, y):
    """La mini-carte ne montre que les régions déjà visitées : il faut explorer pour les découvrir."""
    rx, ry = int(x // (PARC_CH * PARC_REGION)), int(y // (PARC_CH * PARC_REGION))
    if (rx, ry) in PARC["vus"] or PARC["mini"] is None:
        return
    PARC["vus"].add((rx, ry))
    PARC["mini_ver"] = PARC.get("mini_ver", 0) + 1
    k, taille = _PC_MINI / PARC_MONDE, PARC_CH * PARC_REGION
    bio = _parc_biome(rx * PARC_REGION, ry * PARC_REGION)
    pygame.draw.rect(PARC["mini"], _PC_BIOME_COUL[bio], (int(rx * taille * k), int(ry * taille * k), int(taille * k) + 1, int(taille * k) + 1))
    _parc_mini_axes()


def parc_demarrer(seed=None, spawn_fn=None):
    PARC.update(actif=True, seed=seed or random.randint(1, 999999), face=1, donnees={}, surf={}, ms_gen=0.0, vus=set(), wip={})
    PARC["x"], PARC["y"] = float(PARC_DEC + 4 * PARC_PAS), float(PARC_DEC + 4 * PARC_PAS + 450)   # sous la place du milieu
    if spawn_fn is not None:
        PARC["x"], PARC["y"] = spawn_fn()
    cam_x, cam_y = PARC["x"] - LARGEUR // 2, PARC["y"] - HAUTEUR // 2
    for _ in range(4):                                       # quelques zones tout de suite (l'écran de chargement masque le délai)
        _parc_gerer(cam_x, cam_y, True)
    PARC["mini"] = pygame.Surface((_PC_MINI, _PC_MINI))
    PARC["mini"].fill((16, 30, 22))
    _parc_mini_axes()
    pygame.draw.rect(PARC["mini"], (230, 240, 230), (0, 0, _PC_MINI, _PC_MINI), 2)


def parc_liberer():
    PARC.update(actif=False, donnees={}, surf={}, mini=None, vus=set(), wip={})
    libre_reset()
    if SANTA["actif"]:                                      # mission Santa's Secret : on libère aussi son décor
        santa_liberer()


# ==================== PARC LIBRE : une ville vivante (voitures, passants, PNJ, conduite, objets cachés) ====================
# Le Parc n'est plus un simple terrain de test : c'est un mode libre où l'on se promène, on explore et on conduit.
# Tout ce qui vit (voitures, passants, PNJ, objets cachés) n'existe qu'autour du joueur : cela apparaît à l'approche
# et disparaît au loin, pour ne jamais surcharger le téléphone.
# La ville est toujours la même (son numéro est mémorisé) : les objets cachés trouvés restent trouvés.
LIBRE_FICHIER = "flex_parc_libre.json"
LIBRE_PX_M = 16.0                                   # 16 px = 1 mètre (vitesse affichée, distances des indices)
LIBRE_VMAX, LIBRE_VMAX_ARR = 7.6, -2.4              # vitesse max de la voiture du joueur (px par image) en avant / en arrière
LIBRE_CAP_TRAFIC, LIBRE_CAP_GARES = 12, 8
LIBRE_CAP_TROTTOIR, LIBRE_CAP_PROMENEURS = 12, 9
LIBRE_R_VOIT = 18                                   # rayon des 3 cercles de collision d'une voiture
LIBRE_RR, LIBRE_RT = 300.0, 40.0                    # rond-point : rayon de la voie, rayon des arcs d'entrée / sortie
LIBRE_BETA = math.asin((30.0 + LIBRE_RT) / (LIBRE_RR + LIBRE_RT))      # décalage d'entrée / sortie du rond-point
LIBRE_VOLANT_MAX = 2.0                              # le volant tourne de 115° de chaque côté
LIBRE = {"seed": 1, "trouves": set(), "voitures": [], "passants": [], "pnj": {}, "caches": {}, "zones": set(), "defs": {},
         "figs": {}, "voit": None, "msg": "", "msg_t": 0, "dial": None, "t": 0.0, "nid": 0, "cam": None,
         "e_prev": False, "act_t": -1000, "fx": [], "t_spawn": 0.0, "doigts": {}, "souris": None,
         "volant": 0.0, "volant_cible": 0.0, "gaz": 0.0, "frein": 0.0, "t_ar": 0.0,
         "totaux": {"p": 0, "c": 0}, "semaine": 0, "lieux": {}, "defs_l": {}, "file_msg": [], "hud_defis": [], "t_hud": 0.0, "t_sem": 0.0,
         "vue_delta": 0.0, "vue_d": 0.0, "tuiles_s": {}, "off": None, "off_q": 0, "ech_i": 2, "t_ech": 60, "bon_fps": 0, "budget_tuiles": 2,
         "buf": None}
LIBRE_ECHELLES = ((0.4, False), (0.5, False), (0.5, True), (0.6, True), (0.75, True))   # (résolution, lissage) du terrain quand la caméra tourne : baisse toute seule si le jeu ralentit

# (couleur de la carrosserie, couleur néon sous la voiture)
_LIBRE_COUL = [((190, 40, 120), (0, 230, 255)), ((30, 110, 170), (255, 40, 200)), ((104, 110, 132), (0, 230, 255)),
               ((200, 110, 40), (150, 90, 255)), ((36, 150, 112), (255, 175, 50)), ((120, 60, 190), (0, 230, 255))]
# (veste, cheveux)
_LIBRE_VETES = [((0, 170, 210), (30, 30, 50)), ((220, 60, 160), (240, 220, 120)), ((250, 170, 50), (60, 40, 30)),
                ((120, 90, 230), (20, 20, 30)), ((60, 190, 120), (90, 60, 40)), ((210, 70, 80), (200, 200, 210)),
                ((90, 110, 150), (40, 30, 20))]
# PNJ : (nom, tenue, répliques). {INDICE} est remplacé par la direction du trésor caché le plus proche.
_LIBRE_PNJ = [
    ("Néo le hacker", 3, ["Psst... Les puces de données brillent dans le noir. Approche-toi des recoins et tu les verras.", "{INDICE}"]),
    ("Mama Ramen", 1, ["Un ramen néon ? Désolée, la caisse est en panne. Comme tout ici !", "Il paraît qu'une lueur cyan traîne près des étangs et des rochers."]),
    ("Zed le livreur", 2, ["Je livre depuis 3 h du mat'. Les routes sont vides la nuit, fonce si tu as une voiture !", "Approche-toi d'une voiture et appuie sur la portière pour l'ouvrir."]),
    ("Vieux Kaito", 6, ["Avant, ici, c'était un vrai parc. Les arbres cachaient des secrets.", "Regarde derrière les bâtiments et au fond des bois. Les clés néon sont rares, elles se cachent bien."]),
    ("Mira", 1, ["J'ai trouvé une puce brillante hier ! Puis je l'ai perdue en jouant...", "{INDICE}"]),
    ("Agent Voss", 5, ["Circulez, il n'y a rien à voir. ...Roulez doucement quand même.", "Les clés néon ouvrent des choses importantes, paraît-il. Je n'ai rien dit."]),
    ("Rusty le mécano", 2, ["Une voiture, ça se conduit en douceur : accélère, tourne, freine.", "Le volant à gauche, les pédales à droite : gaz pour avancer, frein pour t'arrêter puis reculer."]),
    ("Lyra la cartographe", 4, ["Les routes sont tracées tous les 200 mètres environ. Les voitures font le tour des places en rond-point.", "{INDICE}"]),
    ("B-4R, barman androïde", 0, ["Je sers des cocktails sans alcool. Les humains cherchent tous des puces, non ?", "Les passants s'écartent quand tu roules vite. Sois prudent."]),
    ("Luna la chanteuse", 3, ["La ville chante en néon, ce soir.", "{INDICE}"]),
]


# ---------- sauvegarde : le numéro de la ville et les objets cachés déjà trouvés ----------
def _libre_chemin():
    return os.path.join(_DOSSIER_DONNEES or ".", LIBRE_FICHIER)


def _libre_semaine():
    """Numéro de la semaine en cours (celui des défis) : les puces et clés cachées changent de place chaque semaine."""
    try:
        return int(semaine_courante())
    except Exception:
        return 0


def libre_charger():
    """Lit la sauvegarde du parc libre. Retourne le numéro de la ville (toujours le même pour ce joueur)."""
    seed, trouves, totaux = 0, [], {"p": 0, "c": 0}
    try:
        with open(_libre_chemin(), "r", encoding="utf-8") as f:
            d = json.load(f)
        seed = int(d.get("seed", 0))
        trouves = [str(t) for t in d.get("trouves", [])]
        t = d.get("totaux", {})
        totaux = {"p": max(0, int(t.get("p", 0))), "c": max(0, int(t.get("c", 0)))}
    except Exception:
        pass
    if seed <= 0:
        seed = random.randint(1000, 999999)
    sem = _libre_semaine()
    garde = set()
    for k in trouves:
        parts = k.split(":")
        if k[:1] == "l" and len(parts) == 3:                              # lieu secret : découvert pour toujours
            garde.add(k)
        elif k[:1] in ("p", "c") and len(parts) == 3:                     # ancien format : on le compte juste dans le total
            totaux[k[0]] += 1
        elif k[:1] in ("p", "c") and len(parts) == 4 and parts[3] == str(sem):
            garde.add(k)                                                  # trouvé cette semaine (les autres semaines ont changé de place)
    LIBRE["seed"], LIBRE["trouves"], LIBRE["totaux"], LIBRE["semaine"] = seed, garde, totaux, sem
    libre_sauver()
    return seed


def libre_sauver():
    try:
        with open(_libre_chemin(), "w", encoding="utf-8") as f:
            json.dump({"seed": LIBRE["seed"], "trouves": sorted(LIBRE["trouves"]), "totaux": LIBRE["totaux"], "semaine": LIBRE["semaine"]}, f)
    except Exception as e:
        print("⚠️ Sauvegarde du parc libre impossible :", e)


def libre_reset():
    """Vide tout ce qui vit dans la ville (le numéro de la ville et les trouvailles sont conservés)."""
    LIBRE.update(voitures=[], passants=[], pnj={}, caches={}, zones=set(), defs={}, figs={}, lieux={}, defs_l={}, voit=None, msg="", msg_t=0,
                 dial=None, t=0.0, nid=0, cam=None, e_prev=False, act_t=-1000, fx=[], t_spawn=0.0, doigts={}, souris=None,
                 volant=0.0, volant_cible=0.0, gaz=0.0, frein=0.0, t_ar=0.0, file_msg=[], hud_defis=[], t_hud=0.0, t_sem=0.0, vue_delta=0.0, vue_d=0.0, tuiles_s={}, off=None, off_q=0, ech_i=2, t_ech=60,
                 bon_fps=0, budget_tuiles=2, buf=None)


def _libre_verif_semaine():
    """Au changement de semaine : de nouvelles puces et clés sont cachées ailleurs (les lieux secrets, eux, restent)."""
    sem = _libre_semaine()
    if sem != LIBRE["semaine"] and sem > 0:
        LIBRE["semaine"] = sem
        LIBRE["trouves"] = set(k for k in LIBRE["trouves"] if k[:1] == "l")
        LIBRE["defs"].clear()
        LIBRE["caches"].clear()
        LIBRE["zones"].clear()
        libre_sauver()
        _libre_message("NOUVELLE SEMAINE : DE NOUVELLES PUCES ET CLÉS SONT CACHÉES !", 4200, True)


def _libre_norm(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def _libre_vers(a, cible, pas):
    """Tourne l'angle a vers cible d'au plus 'pas' radians (rotation douce, jamais de demi-tour instantané)."""
    d = _libre_norm(cible - a)
    return _libre_norm(a + max(-pas, min(pas, d)))


def _libre_message(txt, ms=2800, file=False):
    """Affiche un message ; avec file=True il attend que le message en cours soit fini."""
    t = pygame.time.get_ticks()
    if file and t < LIBRE["msg_t"]:
        LIBRE["file_msg"].append((txt, ms))
        if len(LIBRE["file_msg"]) > 6:
            LIBRE["file_msg"].pop(0)
        return
    LIBRE["msg"], LIBRE["msg_t"] = txt, t + ms


# ---------- commandes tactiles : doigts posés sur les pédales ----------
def libre_evenement(event):
    """Suit les doigts (et la souris) pour savoir si une pédale est enfoncée ; le volant utilise le joystick habituel."""
    t = event.type
    if t in (pygame.FINGERDOWN, pygame.FINGERMOTION):
        LIBRE["doigts"][event.finger_id] = (event.x * LARGEUR, event.y * HAUTEUR)
    elif t == pygame.FINGERUP:
        LIBRE["doigts"].pop(event.finger_id, None)
    elif t == pygame.MOUSEBUTTONDOWN and event.button == 1 and not getattr(event, "touch", False):
        LIBRE["souris"] = pos_ev(event)
    elif t == pygame.MOUSEMOTION and LIBRE["souris"] is not None and not getattr(event, "touch", False):
        LIBRE["souris"] = pos_ev(event)
    elif t == pygame.MOUSEBUTTONUP and event.button == 1:
        LIBRE["souris"] = None


def _libre_pedales():
    """Rectangles tactiles des pédales : (frein, gaz), à droite de l'écran."""
    gaz = pygame.Rect(LARGEUR - 150, HAUTEUR - 300, 110, 230)
    frein = pygame.Rect(LARGEUR - 290, HAUTEUR - 240, 120, 170)
    return frein, gaz


# ---------- dessin des voitures (vue du dessus, dessinées par le code puis tournées) ----------
_LIBRE_BASE = {}
_LIBRE_SPR = {}


def _libre_base(i):
    b = _LIBRE_BASE.get(i)
    if b is not None:
        return b
    corps, neon = _LIBRE_COUL[i % len(_LIBRE_COUL)]
    sombre = tuple(int(c * 0.55) for c in corps)
    clair = tuple(min(255, int(c * 1.2) + 24) for c in corps)
    vitre = (16, 34, 64)
    s = pygame.Surface((96, 56), pygame.SRCALPHA)
    pygame.draw.rect(s, (neon[0], neon[1], neon[2], 40), (2, 4, 92, 48), border_radius=16)        # lueur néon sous la voiture
    pygame.draw.rect(s, (neon[0], neon[1], neon[2], 70), (5, 7, 86, 42), border_radius=14)
    pygame.draw.rect(s, sombre, (9, 10, 78, 36), border_radius=11)                                 # carrosserie
    pygame.draw.rect(s, corps, (10, 11, 76, 34), border_radius=10)
    pygame.draw.rect(s, clair, (62, 13, 23, 30), border_radius=8)                                  # capot (l'avant est à droite)
    pygame.draw.rect(s, sombre, (11, 14, 15, 28), border_radius=6)                                 # coffre
    pygame.draw.rect(s, vitre, (27, 13, 36, 30), border_radius=8)                                  # habitacle
    pygame.draw.rect(s, clair, (33, 17, 24, 22), border_radius=5)                                  # toit
    pygame.draw.line(s, neon, (35, 28), (55, 28), 2)
    pygame.draw.rect(s, (255, 244, 190), (84, 15, 4, 8), border_radius=2)                          # phares
    pygame.draw.rect(s, (255, 244, 190), (84, 33, 4, 8), border_radius=2)
    pygame.draw.rect(s, (255, 50, 70), (8, 15, 4, 8), border_radius=2)                             # feux arrière
    pygame.draw.rect(s, (255, 50, 70), (8, 33, 4, 8), border_radius=2)
    pygame.draw.rect(s, sombre, (58, 8, 6, 4), border_radius=2)                                    # rétroviseurs
    pygame.draw.rect(s, sombre, (58, 44, 6, 4), border_radius=2)
    _LIBRE_BASE[i] = s
    return s


def _libre_sprite(i, ang):
    """Voiture tournée par pas de 6° (chaque version est fabriquée une seule fois)."""
    b = int(round(math.degrees(ang) / 6.0)) % 60
    cle = (i, b)
    s = _LIBRE_SPR.get(cle)
    if s is None:
        if len(_LIBRE_SPR) > 420:
            _LIBRE_SPR.clear()
        s = pygame.transform.rotate(_libre_base(i), -b * 6.0)
        try:
            s = s.convert_alpha()
        except Exception:
            pass
        _LIBRE_SPR[cle] = s
    return s


# ---------- géométrie ----------
def _libre_cercles(c, ang=None):
    a = c["ang"] if ang is None else ang
    ca, sa = math.cos(a), math.sin(a)
    return ((c["x"] - ca * 22, c["y"] - sa * 22), (c["x"], c["y"]), (c["x"] + ca * 22, c["y"] + sa * 22))


def _libre_voiture_touche_decor(x, y, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    for d in (-22, 0, 22):
        if parc_bloque(x + ca * d, y + sa * d, 17):
            return True
    return False


def _libre_chevauche(c, x, y, ang):
    """Vrai si la voiture c, placée en (x, y), toucherait une autre voiture."""
    ca, sa = math.cos(ang), math.sin(ang)
    lim = (2 * LIBRE_R_VOIT - 4) ** 2
    for o in LIBRE["voitures"]:
        if o is c or abs(o["x"] - x) > 100 or abs(o["y"] - y) > 100:
            continue
        for d in (-22, 0, 22):
            ax, ay = x + ca * d, y + sa * d
            for bx, by in _libre_cercles(o):
                if (ax - bx) ** 2 + (ay - by) ** 2 < lim:
                    return True
    return False


def _libre_bloque_pieton(x, y, r=14):
    """Vrai si un piéton à (x, y) heurte une voiture."""
    lim = (LIBRE_R_VOIT + r) ** 2
    for c in LIBRE["voitures"]:
        if abs(c["x"] - x) > 80 or abs(c["y"] - y) > 80:
            continue
        for qx, qy in _libre_cercles(c):
            if (qx - x) ** 2 + (qy - y) ** 2 < lim:
                return True
    return False


def _libre_dans_place(x, y, marge=0):
    pl = _parc_place_proche(x, y)
    return pl is not None and (x - pl[0]) ** 2 + (y - pl[1]) ** 2 < (PARC_R_PLACE + marge) ** 2


def _libre_axe_k(v):
    return min(PARC_NAXES - 1, max(0, int(round((v - PARC_DEC) / PARC_PAS))))


def _libre_sur_route(x, y, marge=0):
    """Vrai si (x, y) est sur une chaussée (ou une place) : on n'y gare jamais une voiture."""
    m = 61 + marge
    return _parc_dist_axe(x) < m or _parc_dist_axe(y) < m or _libre_dans_place(x, y, marge)


def _libre_dmin():
    """Distance à partir de laquelle on est hors de l'écran (là où les choses apparaissent)."""
    return min(1700.0, math.hypot(LARGEUR, HAUTEUR) / 2 + 110)


def _libre_places_proches(px, py, rmax):
    out = []
    for i in (1, 4, 7):
        for j in (1, 4, 7):
            cx_, cy_ = PARC_DEC + i * PARC_PAS, PARC_DEC + j * PARC_PAS
            if abs(cx_ - px) < rmax and abs(cy_ - py) < rmax:
                out.append((cx_, cy_))
    return out


def _libre_point_route(px, py, dmin, dmax):
    """Un point sur une route, hors de l'écran mais près du joueur : (sens 'v'/'h', position de l'axe, x, y) ou None."""
    vs = [PARC_DEC + k * PARC_PAS for k in range(PARC_NAXES) if abs(PARC_DEC + k * PARC_PAS - px) < dmax]
    hs = [PARC_DEC + k * PARC_PAS for k in range(PARC_NAXES) if abs(PARC_DEC + k * PARC_PAS - py) < dmax]
    options = [("v", a) for a in vs] + [("h", a) for a in hs]
    if not options:
        return None
    for _ in range(8):
        o, a = random.choice(options)
        t = random.uniform(-dmax, dmax)
        x, y = (a, py + t) if o == "v" else (px + t, a)
        d = math.hypot(x - px, y - py)
        if dmin <= d <= dmax and 100 < x < PARC_MONDE - 100 and 100 < y < PARC_MONDE - 100:
            return o, a, x, y
    return None


# ---------- objets cachés (puces de données, clés néon) : toujours aux mêmes endroits pour une même ville ----------
def _libre_cache_defs(cx, cy):
    """Puce ou clé cachée dans la zone cette semaine (position et présence changent chaque semaine)."""
    cle = (cx, cy)
    d = LIBRE["defs"].get(cle)
    if d is not None:
        return d
    sem = LIBRE["semaine"]
    rng = random.Random((LIBRE["seed"] * 2654435761) ^ (cx * 40503) ^ (cy * 9973) ^ (sem * 104729) ^ 0x5bd1)
    d = []
    roll, roll_type = rng.random(), rng.random()
    cands = [(cx * PARC_CH + rng.randint(70, PARC_CH - 70), cy * PARC_CH + rng.randint(70, PARC_CH - 70)) for _ in range(10)]
    if roll < 0.15:
        typ = "cle" if roll_type < 0.2 else "puce"
        d.append({"type": typ, "cands": cands, "x": cands[0][0], "y": cands[0][1], "cle": "%s:%d:%d:%d" % (typ[0], cx, cy, sem)})
    LIBRE["defs"][cle] = d
    return d


# Lieux secrets : de petits endroits cachés, toujours aux mêmes places pour une même ville (environ 140 dans tout le Parc)
_LIBRE_LIEUX = {
    "grotte": ["La grotte des échos", "La grotte aux lucioles", "La caverne oubliée"],
    "bunker": ["Le bunker oublié", "L'abri numéro 7", "Le bunker des hackers"],
    "graffiti": ["Le mur des néons", "La fresque interdite", "Le graffiti vivant"],
    "jardin": ["Le jardin des lucioles", "La clairière secrète", "Le jardin suspendu"],
    "epave": ["L'épave fantôme", "La voiture du hacker", "L'épave en feu"],
    "monolithe": ["Le monolithe silencieux", "La pierre des données", "Le totem néon"],
}
_LIBRE_LIEUX_BIOME = {0: ("jardin", "monolithe", "bunker"), 1: ("grotte", "jardin", "epave"), 2: ("graffiti", "bunker", "epave"),
                      3: ("monolithe", "epave", "jardin"), 4: ("bunker", "epave", "graffiti")}
_LIBRE_LIEUX_COUL = {"grotte": (0, 235, 255), "bunker": (190, 100, 255), "graffiti": (255, 60, 200), "jardin": (255, 190, 80),
                     "epave": (255, 130, 40), "monolithe": (90, 255, 200)}


def _libre_lieu_def(cx, cy):
    """Lieu secret de la zone (ou None) : défini uniquement par le numéro de la ville, donc identique pour toute la vie du joueur."""
    cle = (cx, cy)
    if cle in LIBRE["defs_l"]:
        return LIBRE["defs_l"][cle]
    rng = random.Random((LIBRE["seed"] * 40503) ^ (cx * 7907) ^ (cy * 31013) ^ 0x1a7)
    roll, choix, nom_i, ang = rng.random(), rng.random(), rng.randrange(3), rng.uniform(0, 6.283)
    cands = [(cx * PARC_CH + rng.randint(110, PARC_CH - 110), cy * PARC_CH + rng.randint(110, PARC_CH - 110)) for _ in range(12)]
    d = None
    if roll < 0.065:
        types = _LIBRE_LIEUX_BIOME[_parc_biome(cx, cy)]
        typ = types[min(len(types) - 1, int(choix * len(types)))]
        d = {"type": typ, "nom": _LIBRE_LIEUX[typ][nom_i], "cands": cands, "x": cands[0][0], "y": cands[0][1], "ang": ang,
             "cle": "l:%d:%d" % (cx, cy)}
    LIBRE["defs_l"][cle] = d
    return d


def _libre_indice(x, y):
    """Phrase qui indique la direction et la distance de la trouvaille (puce, clé ou lieu secret) non trouvée la plus proche."""
    zx, zy = int(x // PARC_CH), int(y // PARC_CH)
    best = None
    for cx_ in range(max(0, zx - 6), min(PARC_NC - 1, zx + 6) + 1):
        for cy_ in range(max(0, zy - 6), min(PARC_NC - 1, zy + 6) + 1):
            cands = [dict(c, genre=c["type"]) for c in _libre_cache_defs(cx_, cy_)]
            lieu = _libre_lieu_def(cx_, cy_)
            if lieu is not None:
                cands.append(dict(lieu, genre="lieu"))
            for c in cands:
                if c["cle"] in LIBRE["trouves"]:
                    continue
                dd = math.hypot(c["x"] - x, c["y"] - y)
                if best is None or dd < best[0]:
                    best = (dd, c)
    if best is None:
        return "Plus rien de caché dans les environs... Il faut chercher plus loin."
    dd, c = best
    ang = math.atan2(c["y"] - y, c["x"] - x)
    dirs = ["l'est", "le sud-est", "le sud", "le sud-ouest", "l'ouest", "le nord-ouest", "le nord", "le nord-est"]
    k = int(round(ang / (math.pi / 4))) % 8
    m = max(50, int(round(dd / LIBRE_PX_M / 50.0)) * 50)
    quoi = {"puce": "une puce", "cle": "une clé néon", "lieu": "un lieu secret"}[c["genre"]]
    return "Mon scanner capte %s vers %s, à environ %d m." % (quoi, dirs[k], m)


def _libre_pnj_zone(cx, cy):
    """PNJ de la zone (ou None) : toujours le même à la même place pour une même ville."""
    rng = random.Random((LIBRE["seed"] * 1000003) ^ (cx * 7919) ^ (cy * 104729) ^ 0x2f1)
    d = _parc_gen(cx, cy)
    a1, rr = rng.uniform(0, 6.283), rng.uniform(190, 250)
    qx, qy = rng.randint(80, PARC_CH - 80), rng.randint(80, PARC_CH - 80)
    idx, roll, dirn = rng.randrange(len(_LIBRE_PNJ)), rng.random(), rng.uniform(0, 6.283)
    if d["fontaine"] is not None:                                       # il y a toujours quelqu'un sur une place
        x, y = d["fontaine"][0] + math.cos(a1) * rr, d["fontaine"][1] + math.sin(a1) * rr
    elif roll < (0.24 if d["biome"] == 2 else 0.12):
        x, y = cx * PARC_CH + qx, cy * PARC_CH + qy
    else:
        return None
    if parc_bloque(x, y, 14) or (d["fontaine"] is None and _libre_sur_route(x, y, 10)):
        return None
    return {"x": float(x), "y": float(y), "idx": idx, "ang": dirn, "parle": False}


def _libre_figs_zone(cx, cy):
    """Gens immobiles de la zone : assis sur les bancs, groupes devant la fontaine, au bord des étangs, devant les arbres..."""
    rng = random.Random((LIBRE["seed"] * 7919) ^ (cx * 15485863) ^ (cy * 32452843) ^ 0x71)
    d = _parc_gen(cx, cy)
    out = []

    def pers(x, y, ang, pose):
        if parc_bloque(x, y, 9) or (pose != "assis" and _libre_sur_route(x, y, 12) and d["fontaine"] is None):
            return
        out.append({"x": float(x), "y": float(y), "ang": ang, "pose": pose, "coul": rng.randrange(len(_LIBRE_VETES)),
                    "acc": rng.choice((0, 0, 1, 2)), "phase": rng.uniform(0, 6.28), "regard0": rng.uniform(-0.5, 0.5)})

    for bx, by, bw, bh in d["bancs"]:                                    # gens assis sur les bancs, face à l'allée
        if rng.random() < 0.55:
            x, y = bx + bw / 2.0, by + bh / 2.0
            if bw < bh:
                ax = PARC_DEC + _libre_axe_k(x) * PARC_PAS
                ang = 0.0 if ax > x else math.pi
            else:
                ay = PARC_DEC + _libre_axe_k(y) * PARC_PAS
                ang = math.pi / 2 if ay > y else -math.pi / 2
            pers(x, y, ang, "assis")
    if d["fontaine"] is not None:                                        # groupes debout autour de la fontaine
        fx, fy, _r = d["fontaine"]
        for _ in range(rng.randint(4, 8)):
            a, r = rng.uniform(0, 6.283), rng.uniform(112, 150)
            pers(fx + math.cos(a) * r, fy + math.sin(a) * r, a + math.pi + rng.uniform(-0.4, 0.4), "debout")
    for ex, ey, rx, ry in d["etangs"]:                                   # au bord de l'eau
        for _ in range(rng.randint(1, 2)):
            if rng.random() < 0.7:
                a = rng.uniform(0, 6.283)
                x, y = ex + math.cos(a) * (rx + 22), ey + math.sin(a) * (ry + 22)
                pers(x, y, math.atan2(ey - y, ex - x) + rng.uniform(-0.3, 0.3), "debout")
    if d["biome"] in (0, 1, 3) and d["arbres"] and rng.random() < 0.4:  # quelqu'un qui admire un arbre
        tx, ty, tr_ = rng.choice(d["arbres"])
        a = rng.uniform(0, 6.283)
        x, y = tx + math.cos(a) * (tr_ + 20), ty + math.sin(a) * (tr_ + 20)
        pers(x, y, math.atan2(ty - y, tx - x), "debout")
    if rng.random() < 0.14:                                              # deux personnes qui discutent
        x, y = cx * PARC_CH + rng.randint(90, PARC_CH - 90), cy * PARC_CH + rng.randint(90, PARC_CH - 90)
        a = rng.uniform(0, 6.283)
        pers(x, y, a + math.pi, "debout")
        pers(x + math.cos(a) * 26, y + math.sin(a) * 26, a, "debout")
    return out


def _libre_gerer_zones(pzx, pzy):
    """Fabrique PNJ, gens immobiles, objets cachés et lieux secrets des zones proches (2 zones par image au plus) et oublie ceux des zones lointaines."""
    rang = 3
    vus = LIBRE["zones"]
    manque = [(cx, cy) for cx in range(max(0, pzx - rang), min(PARC_NC - 1, pzx + rang) + 1)
              for cy in range(max(0, pzy - rang), min(PARC_NC - 1, pzy + rang) + 1) if (cx, cy) not in vus]
    manque.sort(key=lambda c: (c[0] - pzx) ** 2 + (c[1] - pzy) ** 2)
    for cx, cy in manque[:2]:
        vus.add((cx, cy))
        p = _libre_pnj_zone(cx, cy)
        if p is not None:
            LIBRE["pnj"][(cx, cy)] = p
        figs = _libre_figs_zone(cx, cy)
        if figs:
            LIBRE["figs"][(cx, cy)] = figs
        for ch in _libre_cache_defs(cx, cy):
            if ch["cle"] in LIBRE["trouves"]:
                continue
            pos = None
            for qx, qy in ch["cands"]:
                if not parc_bloque(qx, qy, 22):
                    pos = (qx, qy)
                    break
            if pos is not None:
                LIBRE["caches"][(cx, cy)] = {"type": ch["type"], "x": pos[0], "y": pos[1], "cle": ch["cle"]}
        lieu = _libre_lieu_def(cx, cy)
        if lieu is not None:
            for qx, qy in lieu["cands"]:
                if not parc_bloque(qx, qy, 45) and not _libre_sur_route(qx, qy, 70):
                    LIBRE["lieux"][(cx, cy)] = dict(lieu, x=qx, y=qy)
                    break
    for cle in [c for c in vus if abs(c[0] - pzx) > rang + 1 or abs(c[1] - pzy) > rang + 1]:
        vus.discard(cle)
        LIBRE["pnj"].pop(cle, None)
        LIBRE["figs"].pop(cle, None)
        LIBRE["caches"].pop(cle, None)
        LIBRE["lieux"].pop(cle, None)
    if len(LIBRE["defs"]) > 900:
        LIBRE["defs"].clear()
    if len(LIBRE["defs_l"]) > 3000:
        LIBRE["defs_l"].clear()


def _libre_defis(genre):
    """Fait avancer les défis de la semaine liés aux trouvailles et affiche la progression."""
    try:
        gagnes, suivi = defis_decouverte(genre)
    except Exception as e:
        print("⚠️ Défis de découverte :", e)
        return
    for texte, recomp in gagnes:
        _libre_message("DÉFI RÉUSSI : %s   +%d pièces" % (texte, recomp), 4200, True)
    if suivi and not gagnes:
        _libre_message(suivi, 2600, True)
    LIBRE["t_hud"] = 0.0


def _libre_ramasser(px, py):
    for cle, ch in list(LIBRE["caches"].items()):
        if (ch["x"] - px) ** 2 + (ch["y"] - py) ** 2 < 40 * 40:
            LIBRE["trouves"].add(ch["cle"])
            del LIBRE["caches"][cle]
            LIBRE["totaux"][ch["cle"][0]] += 1
            libre_sauver()
            LIBRE["fx"].append([ch["x"], ch["y"], pygame.time.get_ticks(), ch["type"]])
            nb = LIBRE["totaux"][ch["cle"][0]]
            _libre_message(("PUCE DE DONNÉES TROUVÉE !  (%d)" if ch["type"] == "puce" else "CLÉ NÉON TROUVÉE !  (%d)") % nb, 3000, True)
            _libre_defis(ch["type"])
    for cle, lieu in list(LIBRE["lieux"].items()):
        if lieu["cle"] in LIBRE["trouves"]:
            continue
        if (lieu["x"] - px) ** 2 + (lieu["y"] - py) ** 2 < 62 * 62:
            LIBRE["trouves"].add(lieu["cle"])
            libre_sauver()
            LIBRE["fx"].append([lieu["x"], lieu["y"], pygame.time.get_ticks(), "lieu"])
            nb = sum(1 for k in LIBRE["trouves"] if k[0] == "l")
            _libre_message("LIEU SECRET DÉCOUVERT : %s  (%d)" % (lieu["nom"].upper(), nb), 4200, True)
            _libre_defis("lieu")


# ---------- circulation : les voitures suivent les routes, tournent aux carrefours et font le tour des places en rond-point ----------
def _libre_nouvelle_voiture(x, y, ang, mode, coul=None, vmax=None):
    LIBRE["nid"] += 1
    return {"id": LIBRE["nid"], "x": float(x), "y": float(y), "ang": ang, "v": 0.0,
            "coul": random.randrange(len(_LIBRE_COUL)) if coul is None else coul, "mode": mode, "etat": "ligne",
            "axe": None, "sens": 1, "pos_axe": 0.0, "dec": None, "traj": None, "vmax": vmax or random.uniform(2.3, 3.5),
            "attente": 0.0, "demi": None, "abandon": False, "vx": 0.0, "vy": 0.0, "yaw": 0.0}


def _libre_cap(axe, sens):
    if axe == "h":
        return 0.0 if sens > 0 else math.pi
    return math.pi / 2 if sens > 0 else -math.pi / 2


def _rot(u, a):
    ca, sa = math.cos(a), math.sin(a)
    return (u[0] * ca - u[1] * sa, u[0] * sa + u[1] * ca)


def _libre_prochain_carrefour(c):
    """(i, j, distance jusqu'au centre) du prochain carrefour devant une voiture en ligne droite, ou None."""
    if c["axe"] == "h":
        j = _libre_axe_k(c["pos_axe"])
        t = (c["x"] - PARC_DEC) / PARC_PAS
        i = int(math.floor(t)) + 1 if c["sens"] > 0 else int(math.ceil(t)) - 1
        if not (0 <= i < PARC_NAXES):
            return None
        return i, j, (PARC_DEC + i * PARC_PAS - c["x"]) * c["sens"]
    i = _libre_axe_k(c["pos_axe"])
    t = (c["y"] - PARC_DEC) / PARC_PAS
    j = int(math.floor(t)) + 1 if c["sens"] > 0 else int(math.ceil(t)) - 1
    if not (0 <= j < PARC_NAXES):
        return None
    return i, j, (PARC_DEC + j * PARC_PAS - c["y"]) * c["sens"]


def _libre_arc(O, R, u0, sens, phi_max, h0):
    return {"O": O, "R": R, "u0": u0, "sens": sens, "phi": 0.0, "phi_max": phi_max, "h0": h0}


def _libre_decider(c, i, j, plaza):
    """La voiture arrive à un carrefour : tout droit, à droite ou à gauche (toujours vers une route qui mène quelque part)."""
    hx, hy = int(round(math.cos(c["ang"]))), int(round(math.sin(c["ang"])))
    N = PARC_NAXES
    choix = []
    if 0 <= i + hx < N and 0 <= j + hy < N:
        choix.append(("droit", 0.5))
    if 0 <= i - hy < N and 0 <= j + hx < N:
        choix.append(("droite", 0.27))
    if 0 <= i + hy < N and 0 <= j - hx < N:
        choix.append(("gauche", 0.23))
    c["dec"] = (i, j)
    if not choix:
        return
    r, tot = random.uniform(0, sum(w for _n, w in choix)), 0.0
    quoi = choix[-1][0]
    for n, w in choix:
        tot += w
        if r <= tot:
            quoi = n
            break
    Cx, Cy = PARC_DEC + i * PARC_PAS, PARC_DEC + j * PARC_PAS
    ang = c["ang"]
    hv, rv = (math.cos(ang), math.sin(ang)), (-math.sin(ang), math.cos(ang))
    if plaza:                                                            # rond-point : on entre toujours, on choisit la sortie
        psi_in = math.atan2(-hv[1], -hv[0])
        m_in = int(round(psi_in / (math.pi / 2))) % 4
        pas_sortie = {"droite": 1, "droit": 2, "gauche": 3}[quoi]
        m_out = (m_in - pas_sortie) % 4
        th_in = m_in * math.pi / 2 - LIBRE_BETA
        O = (Cx + (LIBRE_RR + LIBRE_RT) * math.cos(th_in), Cy + (LIBRE_RR + LIBRE_RT) * math.sin(th_in))
        arc = _libre_arc(O, LIBRE_RT, (rv[1] * -1.0 * -1.0 * -1.0, rv[0] * 1.0), 1, math.pi / 2 - LIBRE_BETA, ang)
        arc["u0"] = (math.sin(ang), -math.cos(ang))                      # = -rv
        E = (O[0] + LIBRE_RT * arc["u0"][0], O[1] + LIBRE_RT * arc["u0"][1])
        c["x"], c["y"] = E
        arc.update(C=(Cx, Cy), ij=(i, j), m_out=m_out, th_in=th_in)
        c["traj"], c["etat"] = arc, "entree"
        return
    if quoi == "droit":
        return
    if quoi == "droite":
        P = (Cx + 30 * rv[0] - 30 * hv[0], Cy + 30 * rv[1] - 30 * hv[1])
        R = 30.0
        O = (P[0] - R * hv[0] + R * rv[0], P[1] - R * hv[1] + R * rv[1])
        arc = _libre_arc(O, R, (-rv[0], -rv[1]), 1, math.pi / 2, ang)
    else:
        P = (Cx + 30 * rv[0] + 30 * hv[0], Cy + 30 * rv[1] + 30 * hv[1])
        R = 90.0
        O = (P[0] - R * hv[0] - R * rv[0], P[1] - R * hv[1] - R * rv[1])
        arc = _libre_arc(O, R, (rv[0], rv[1]), -1, math.pi / 2, ang)
    c["x"], c["y"] = O[0] + R * arc["u0"][0], O[1] + R * arc["u0"][1]
    arc.update(C=(Cx, Cy), ij=(i, j), m_out=None)
    c["traj"], c["etat"] = arc, "virage"


def _libre_fin_arc(c):
    """Fin d'un virage ou d'une sortie de rond-point : la voiture reprend sa voie sur la nouvelle route."""
    t = c["traj"]
    ang = _libre_norm(t["h0"] + t["sens"] * t["phi_max"])
    hx, hy = int(round(math.cos(ang))), int(round(math.sin(ang)))
    Cx, Cy = t["C"]
    if abs(hx) == 1:
        c["axe"], c["sens"], c["pos_axe"] = "h", hx, Cy
    else:
        c["axe"], c["sens"], c["pos_axe"] = "v", hy, Cx
    c["ang"], c["etat"], c["traj"], c["dec"] = _libre_cap(c["axe"], c["sens"]), "ligne", None, t["ij"]


def _libre_fin_entree(c):
    """Fin de l'arc d'entrée : la voiture est sur le rond-point."""
    t = c["traj"]
    Cx, Cy = t["C"]
    th = t["th_in"]
    th_out = t["m_out"] * math.pi / 2 + LIBRE_BETA
    c["th"], c["reste"] = th, (th - th_out) % (2 * math.pi)
    c["etat"] = "rond"
    c["x"], c["y"] = Cx + LIBRE_RR * math.cos(th), Cy + LIBRE_RR * math.sin(th)
    c["ang"] = th - math.pi / 2


def _libre_debut_sortie(c):
    t = c["traj"]
    Cx, Cy = t["C"]
    th = t["m_out"] * math.pi / 2 + LIBRE_BETA
    O = (Cx + (LIBRE_RR + LIBRE_RT) * math.cos(th), Cy + (LIBRE_RR + LIBRE_RT) * math.sin(th))
    arc = _libre_arc(O, LIBRE_RT, (-math.cos(th), -math.sin(th)), 1, math.pi / 2 - LIBRE_BETA, th - math.pi / 2)
    arc.update(C=(Cx, Cy), ij=t["ij"], m_out=t["m_out"])
    # la sortie finit sur la voie qui s'éloigne du rond-point dans la direction de m_out
    arc["h0"] = th - math.pi / 2
    c["traj"], c["etat"] = arc, "sortie"


def _libre_doit_ceder(c, i, j, plaza, dist, d_entree):
    """Priorité : on laisse passer ce qui est déjà dans le carrefour ou sur le rond-point."""
    if not (d_entree - 8 < dist < d_entree + 80):
        return False
    Cx, Cy = PARC_DEC + i * PARC_PAS, PARC_DEC + j * PARC_PAS
    for o in LIBRE["voitures"]:
        if o is c or o["mode"] == "gare":
            continue
        if plaza:
            if o.get("etat") in ("rond", "entree"):
                psi_in = math.atan2(-math.sin(c["ang"]), -math.cos(c["ang"]))
                m_in = int(round(psi_in / (math.pi / 2))) % 4
                th_in = m_in * math.pi / 2 - LIBRE_BETA
                th_o = o["th"] if o.get("etat") == "rond" else th_in
                if 0.0 < (th_o - th_in) % (2 * math.pi) < 0.9:
                    return True
        elif abs(o["x"] - Cx) < 95 and abs(o["y"] - Cy) < 95:
            if o["mode"] == "joueur" or o.get("etat") != "ligne" or o["axe"] != c["axe"]:
                if o["mode"] == "joueur" or math.hypot(o["x"] - Cx, o["y"] - Cy) < dist:
                    return True
    return False


def _libre_demi_tour(c):
    """Dernier recours (bouchon qui dure) : demi-tour sur place."""
    a0 = c["ang"]
    if c["axe"] == "v":
        x1, y1 = 2 * c["pos_axe"] - c["x"], c["y"]
    else:
        x1, y1 = c["x"], 2 * c["pos_axe"] - c["y"]
    a1 = _libre_norm(a0 + math.pi)
    if _libre_chevauche(c, x1, y1, a1):                                  # la voie d'en face n'est pas libre : on patiente encore
        c["attente"] = 300.0
        return
    c["demi"] = {"t": 0.0, "a0": a0, "a1": a1, "x0": c["x"], "y0": c["y"], "x1": x1, "y1": y1}


def _libre_libre_pour_voiture(x, y, ang, ecart):
    if _libre_dans_place(x, y, 50) or _libre_voiture_touche_decor(x, y, ang):
        return False
    for c in LIBRE["voitures"]:
        if abs(c["x"] - x) < ecart and abs(c["y"] - y) < ecart:
            return False
    return True


def _libre_spawn_trafic(px, py, dm):
    p = _libre_point_route(px, py, dm, dm + 450)
    if p is None:
        return
    o, a, x, y = p
    sens = random.choice((-1, 1))
    c = _libre_nouvelle_voiture(0, 0, 0.0, "trafic")
    c["axe"], c["sens"], c["pos_axe"] = o, sens, a
    c["x"], c["y"] = (a, y) if o == "v" else (x, a)
    if _libre_prochain_carrefour(c) is None:                             # la route finit là : on roule dans l'autre sens
        c["sens"] = sens = -sens
        if _libre_prochain_carrefour(c) is None:
            return
    ang = _libre_cap(o, sens)
    hx, hy = math.cos(ang), math.sin(ang)
    x, y = (a - 30 * hy, y) if o == "v" else (x, a + 30 * hx)          # voie de droite
    if not _libre_libre_pour_voiture(x, y, ang, 150):
        return
    c["x"], c["y"], c["ang"], c["v"] = x, y, ang, c["vmax"] * 0.9
    cf = _libre_prochain_carrefour(c)
    plaza = cf[0] % 3 == 1 and cf[1] % 3 == 1
    if cf[2] < (336.0 if plaza else 66.0):
        c["dec"] = (cf[0], cf[1])
    LIBRE["voitures"].append(c)


def _libre_spawn_gare(px, py, dm):
    """Voiture garée : toujours en dehors des chaussées, des carrefours et des places."""
    p = _libre_point_route(px, py, dm, dm + 400)
    if p is None:
        return
    o, a, x, y = p
    cote = random.choice((-1, 1))
    if o == "v":
        x, ang = a + cote * 90, random.choice((math.pi / 2, -math.pi / 2))
    else:
        y, ang = a + cote * 90, random.choice((0.0, math.pi))
    if _libre_sur_route(x, y, 24):
        return
    if _libre_libre_pour_voiture(x, y, ang, 110):
        LIBRE["voitures"].append(_libre_nouvelle_voiture(x, y, ang, "gare"))


def _libre_depart():
    """Deux voitures garées près du départ (hors de la route), pour que le joueur découvre tout de suite la conduite."""
    px, py = PARC["x"], PARC["y"]
    for dx_, dy_, ang, coul in ((90, -70, math.pi / 2, 0), (-90, 50, -math.pi / 2, 1)):
        x, y = px + dx_, py + dy_
        if not _libre_voiture_touche_decor(x, y, ang) and not _libre_sur_route(x, y, 24):
            LIBRE["voitures"].append(_libre_nouvelle_voiture(x, y, ang, "gare", coul=coul))
    _libre_message("BIENVENUE ! APPROCHE-TOI D'UNE VOITURE ET OUVRE LA PORTIÈRE", 3500)


def _libre_vitesse_cible(c, obst):
    """Vitesse voulue : on freine derrière tout ce qui est devant (voiture, piéton, joueur)."""
    hx, hy = math.cos(c["ang"]), math.sin(c["ang"])
    dev = 9999.0
    for ox, oy, w, oid in obst:
        if oid == c["id"]:
            continue
        rx, ry = ox - c["x"], oy - c["y"]
        along = rx * hx + ry * hy
        if along < 8 or along > 170:
            continue
        if abs(-rx * hy + ry * hx) < w and along < dev:
            dev = along
    vc = c["vmax"]
    if dev < 100:
        vc = 0.0
    elif dev < 170:
        vc = c["vmax"] * (dev - 100) / 70.0
    return vc, dev


def _libre_maj_voitures(f, px, py):
    cars = LIBRE["voitures"]
    obst = [(c["x"], c["y"], 34, c["id"]) for c in cars]
    obst += [(p["x"], p["y"], 24, 0) for p in LIBRE["passants"]]
    if LIBRE["voit"] is None:
        obst.append((px, py, 26, 0))
    for c in cars:
        if c["mode"] == "gare":
            if abs(c["v"]) > 0.05:                                       # une voiture laissée roule encore un peu
                c["v"] *= 0.9
                nx, ny = c["x"] + math.cos(c["ang"]) * c["v"] * f, c["y"] + math.sin(c["ang"]) * c["v"] * f
                if not _libre_voiture_touche_decor(nx, ny, c["ang"]):
                    c["x"], c["y"] = nx, ny
                else:
                    c["v"] = 0.0
            continue
        if c["mode"] != "trafic":
            continue
        if c["demi"] is not None:                                        # demi-tour en cours (rare)
            d = c["demi"]
            d["t"] += f
            k = min(1.0, d["t"] / 42.0)
            e = k * k * (3 - 2 * k)
            c["ang"] = d["a0"] + math.pi * e
            c["x"] = d["x0"] + (d["x1"] - d["x0"]) * e
            c["y"] = d["y0"] + (d["y1"] - d["y0"]) * e
            c["v"] = 0.0
            if k >= 1.0:
                c["ang"], c["demi"], c["attente"] = d["a1"], None, 0.0
                c["sens"], c["dec"] = -c["sens"], None
                if _libre_chevauche(c, c["x"], c["y"], c["ang"]):
                    c["mort"] = True
            continue
        vc, dev = _libre_vitesse_cible(c, obst)
        etat = c["etat"]
        cede = False
        if etat == "ligne":
            cf = _libre_prochain_carrefour(c)
            if cf is not None:
                i, j, dist = cf
                plaza = i % 3 == 1 and j % 3 == 1
                d_entree = 332.7 if plaza else 60.0
                if c["dec"] != (i, j):
                    if dist <= d_entree:
                        _libre_decider(c, i, j, plaza)
                        etat = c["etat"]
                    elif _libre_doit_ceder(c, i, j, plaza, dist, d_entree):
                        cede = True
                        vc = 0.0 if dist < d_entree + 40 else min(vc, 1.2)
        if etat in ("virage", "entree", "sortie"):
            t = c["traj"]
            vc = min(vc, 2.0 if t["sens"] > 0 else 2.4)
        elif etat == "rond":
            vc = min(vc, 2.7)
        if c["v"] < vc:
            c["v"] = min(vc, c["v"] + 0.05 * f)
        else:
            c["v"] = max(vc, c["v"] - 0.20 * f)
        if c["v"] < 0.15 and (dev < 100 or cede):
            c["attente"] += f
        else:
            c["attente"] = max(0.0, c["attente"] - f)
        if etat == "ligne":
            if c["attente"] > 520:
                _libre_demi_tour(c)
                continue
            hx, hy = math.cos(c["ang"]), math.sin(c["ang"])
            ax, ay = c["x"] + hx * 80, c["y"] + hy * 80
            if parc_bloque(ax, ay, 17):                                  # route barrée (bord du monde, obstacle)
                c["v"] = 0.0
                c["attente"] += f * 3
                continue
            nx, ny = c["x"] + hx * c["v"] * f, c["y"] + hy * c["v"] * f
            if c["v"] > 0 and _libre_chevauche(c, nx, ny, c["ang"]):
                c["v"] = 0.0
                continue
            c["x"], c["y"] = nx, ny
            if c["axe"] == "v":
                c["x"] += (c["pos_axe"] - 30 * hy - c["x"]) * 0.15
            else:
                c["y"] += (c["pos_axe"] + 30 * hx - c["y"]) * 0.15
        elif etat in ("virage", "entree", "sortie"):
            t = c["traj"]
            phi = t["phi"] + c["v"] * f / t["R"]
            u = _rot(t["u0"], t["sens"] * phi)
            nx, ny, na = t["O"][0] + t["R"] * u[0], t["O"][1] + t["R"] * u[1], t["h0"] + t["sens"] * phi
            if c["v"] > 0 and _libre_chevauche(c, nx, ny, na):
                c["v"] = 0.0
                continue
            t["phi"] = phi
            c["x"], c["y"], c["ang"] = nx, ny, na
            if phi >= t["phi_max"]:
                if etat == "entree":
                    _libre_fin_entree(c)
                else:
                    _libre_fin_arc(c)
        elif etat == "rond":
            Cx, Cy = c["traj"]["C"]
            dth = c["v"] * f / LIBRE_RR
            th = c["th"] - dth
            nx, ny, na = Cx + LIBRE_RR * math.cos(th), Cy + LIBRE_RR * math.sin(th), th - math.pi / 2
            if c["v"] > 0 and _libre_chevauche(c, nx, ny, na):
                c["v"] = 0.0
                continue
            c["th"], c["reste"] = th, c["reste"] - dth
            c["x"], c["y"], c["ang"] = nx, ny, na
            if c["reste"] <= 0:
                _libre_debut_sortie(c)


# ---------- conduite du joueur : volant, pédales, vraie physique de voiture ----------
def _libre_conduire(c, f, gaz, frein, volant):
    """gaz et frein de 0 à 1 ; volant de -1 (gauche) à 1 (droite).
    Conduite souple : le volant tourne progressivement, la voiture pivote en douceur, et elle glisse très légèrement dans les virages serrés à grande vitesse."""
    v = c["v"]
    if frein > 0.25:
        if v > 0.15:
            v = max(0.0, v - 0.30 * frein * f)
        elif LIBRE["t_ar"] > 28 or v < -0.05:                            # frein maintenu à l'arrêt : marche arrière
            v = max(LIBRE_VMAX_ARR, v - 0.05 * frein * f)
        else:
            v = 0.0
            LIBRE["t_ar"] += f
    else:
        LIBRE["t_ar"] = 0.0
    if gaz > 0.08 and frein <= 0.25:
        if v < 0:
            v = min(0.0, v + 0.26 * f)                                   # on casse la marche arrière avant de repartir
        else:
            v += 0.10 * gaz * f * (1.0 - v / (LIBRE_VMAX + 0.8))
    elif frein <= 0.25:
        v *= max(0.0, 1.0 - 0.010 * f)                                   # frein moteur
        if abs(v) < 0.02:
            v = 0.0
    v = max(LIBRE_VMAX_ARR, min(LIBRE_VMAX, v))
    deja = _libre_voiture_touche_decor(c["x"], c["y"], c["ang"])         # déjà coincée : on laisse sortir
    # rotation : le braquage diminue avec la vitesse et la voiture pivote progressivement (jamais d'un coup)
    braq = volant * 0.62 / (1.0 + (abs(v) / 3.6) ** 2)
    yaw_cible = (v * math.tan(braq) / 46.0) if abs(v) > 0.03 else 0.0
    c["yaw"] += (yaw_cible - c["yaw"]) * min(1.0, 0.20 * f)
    if abs(c["yaw"]) > 1e-4:
        na = c["ang"] + c["yaw"] * f
        if deja or not _libre_voiture_touche_decor(c["x"], c["y"], na):
            c["ang"] = na
        else:
            c["yaw"] = 0.0
    # adhérence : la vitesse réelle rejoint le cap en douceur
    hx, hy = math.cos(c["ang"]), math.sin(c["ang"])
    grip = 0.36 - 0.20 * min(1.0, abs(v) / LIBRE_VMAX) * min(1.0, abs(volant) * 1.4)
    k = min(1.0, grip * f)
    c["vx"] += (hx * v - c["vx"]) * k
    c["vy"] += (hy * v - c["vy"]) * k
    dx, dy = c["vx"] * f, c["vy"] * f
    if deja or not _libre_voiture_touche_decor(c["x"] + dx, c["y"] + dy, c["ang"]):
        c["x"] += dx
        c["y"] += dy
    elif not _libre_voiture_touche_decor(c["x"] + dx, c["y"], c["ang"]):    # on longe l'obstacle au lieu de s'arrêter net
        c["x"] += dx
        c["vy"] *= 0.3
        v *= 0.93
    elif not _libre_voiture_touche_decor(c["x"], c["y"] + dy, c["ang"]):
        c["y"] += dy
        c["vx"] *= 0.3
        v *= 0.93
    else:
        c["vx"] *= -0.25
        c["vy"] *= -0.25
        v = -v * 0.25                                                    # choc : petit rebond
    for o in LIBRE["voitures"]:                                          # choc avec une autre voiture
        if o is c or abs(o["x"] - c["x"]) > 100 or abs(o["y"] - c["y"]) > 100:
            continue
        touche = False
        for ax, ay in _libre_cercles(c):
            for bx, by in _libre_cercles(o):
                ddx, ddy = ax - bx, ay - by
                lim = 2 * LIBRE_R_VOIT
                if ddx * ddx + ddy * ddy < lim * lim:
                    d = math.sqrt(ddx * ddx + ddy * ddy) or 0.01
                    nx_, ny_ = c["x"] + ddx / d * (lim - d) * 0.6, c["y"] + ddy / d * (lim - d) * 0.6
                    if not _libre_voiture_touche_decor(nx_, ny_, c["ang"]):
                        c["x"], c["y"] = nx_, ny_
                    touche = True
        if touche:
            v *= 0.88
            c["vx"] *= 0.88
            c["vy"] *= 0.88
    c["v"] = v


def _libre_commandes_conduite(f):
    """Lit volant (doigt sur le volant, clavier ou manette) et pédales ; retourne (gaz, frein, volant)."""
    cible, toucher = None, False
    if joystick_actif:
        vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
        if math.hypot(vx, vy) > 18:
            a = _libre_norm(math.atan2(vy, vx) + math.pi / 2)            # 0 = volant droit, vers le haut
            cible = max(-1.0, min(1.0, a / LIBRE_VOLANT_MAX))
        else:
            cible = LIBRE["volant_cible"]
        toucher = True
    im = _in_deplacement()
    gaz_t = frein_t = 0.0
    if im is not None:
        cible, toucher = im[0], True
        gaz_t, frein_t = max(0.0, -im[1]), max(0.0, im[1])
    if cible is None or abs(cible) < 0.03:
        cible = 0.0                                                      # zone morte : la voiture roule bien droit
    LIBRE["volant_cible"] = cible
    pas = (0.085 if toucher else 0.05) * f                               # le volant tourne à vitesse limitée : plus de coups secs
    LIBRE["volant"] += max(-pas, min(pas, cible - LIBRE["volant"]))
    frein_r, gaz_r = _libre_pedales()
    pts = list(LIBRE["doigts"].values()) + ([LIBRE["souris"]] if LIBRE["souris"] is not None else [])
    if any(gaz_r.inflate(30, 30).collidepoint(p) for p in pts):
        gaz_t = 1.0
    if any(frein_r.inflate(30, 30).collidepoint(p) for p in pts):
        frein_t = 1.0
    LIBRE["gaz"] += (gaz_t - LIBRE["gaz"]) * min(1.0, 0.18 * f)
    LIBRE["frein"] += (frein_t - LIBRE["frein"]) * min(1.0, 0.40 * f)
    return LIBRE["gaz"], LIBRE["frein"], LIBRE["volant"]


def _libre_cible(px, py):
    """Ce qu'on peut faire d'ici : (distance, 'voiture' ou 'pnj', objet) pour l'élément le plus proche, ou None."""
    best = None
    for c in LIBRE["voitures"]:
        if c["mode"] == "joueur" or abs(c["v"]) > 4.2:
            continue
        d = min(math.hypot(qx - px, qy - py) for qx, qy in _libre_cercles(c))
        if d < 74 and (best is None or d < best[0]):
            best = (d, "voiture", c)
    for k, p in LIBRE["pnj"].items():
        d = math.hypot(p["x"] - px, p["y"] - py)
        if d < 72 and (best is None or d < best[0]):
            best = (d, "pnj", k)
    return best


def _libre_entrer(c):
    if c["mode"] == "trafic":                                            # le conducteur descend et s'éloigne tranquillement
        ca, sa = math.cos(c["ang"]), math.sin(c["ang"])
        for cote in (1, -1):
            x, y = c["x"] - sa * cote * 46, c["y"] + ca * cote * 46
            if not parc_bloque(x, y, 10):
                p = _libre_nouveau_passant(x, y, math.atan2(ca * cote, -sa * cote), "promeneur")
                p["ecart"] = 40.0
                LIBRE["passants"].append(p)
                break
    c["mode"], c["etat"], c["demi"], c["traj"] = "joueur", "ligne", None, None
    c["axe"], c["abandon"] = None, False
    c["yaw"], c["vx"], c["vy"] = 0.0, math.cos(c["ang"]) * c["v"], math.sin(c["ang"]) * c["v"]
    LIBRE["voit"], LIBRE["dial"] = c, None
    LIBRE["volant"] = LIBRE["volant_cible"] = LIBRE["gaz"] = LIBRE["frein"] = LIBRE["t_ar"] = 0.0
    _libre_message("EN VOITURE !  VOLANT À GAUCHE, PÉDALES À DROITE", 3800)


def _libre_sortir():
    c = LIBRE["voit"]
    if c is None:
        return
    if abs(c["v"]) > 2.4:
        _libre_message("RALENTIS POUR DESCENDRE")
        return
    ca, sa = math.cos(c["ang"]), math.sin(c["ang"])
    for dist, cote in ((52, 1), (52, -1), (60, 1), (60, -1)):
        x, y = c["x"] - sa * cote * dist, c["y"] + ca * cote * dist
        if not parc_bloque(x, y, 14) and not _libre_bloque_pieton(x, y, 14):
            PARC["x"], PARC["y"] = x, y
            PARC["face"] = 1 if -sa * cote >= 0 else 0
            c["mode"], c["abandon"] = "gare", True
            LIBRE["voit"] = None
            return
    x, y = c["x"] - ca * 68, c["y"] - sa * 68
    if not parc_bloque(x, y, 14) and not _libre_bloque_pieton(x, y, 14):
        PARC["x"], PARC["y"] = x, y
        c["mode"], c["abandon"] = "gare", True
        LIBRE["voit"] = None
        return
    _libre_message("PAS DE PLACE POUR DESCENDRE")


# ---------- passants : marche naturelle, pauses, promenades ----------
def _libre_nouveau_passant(x, y, ang, kind, axe=None, pos_axe=0.0, off=0.0, cx=0.0, cy=0.0):
    LIBRE["nid"] += 1
    return {"id": LIBRE["nid"], "x": float(x), "y": float(y), "ang": ang, "ang_cible": ang, "kind": kind, "axe": axe,
            "pos_axe": pos_axe, "off": off, "cx": cx, "cy": cy, "v": random.uniform(0.42, 0.66), "pause": 0.0, "ecart": 0.0,
            "coul": random.randrange(len(_LIBRE_VETES)), "acc": random.choice((0, 0, 1, 2)), "phase": random.uniform(0, 6.28),
            "regard0": random.uniform(-0.5, 0.5), "but": None}


def _libre_spawn_passant(px, py, dm):
    n_trot = sum(1 for p in LIBRE["passants"] if p["kind"] == "trottoir")
    n_prom = sum(1 for p in LIBRE["passants"] if p["kind"] != "trottoir")
    if n_prom < LIBRE_CAP_PROMENEURS and random.random() < 0.55:        # promeneurs : dans les parcs, les bois, au bord de l'eau
        for _ in range(6):
            a, r = random.uniform(0, 6.283), random.uniform(dm, dm + 450)
            x, y = px + math.cos(a) * r, py + math.sin(a) * r
            if not (100 < x < PARC_MONDE - 100 and 100 < y < PARC_MONDE - 100):
                continue
            if _parc_biome(int(x // PARC_CH), int(y // PARC_CH)) in (0, 1, 3) and not parc_bloque(x, y, 10) and not _libre_sur_route(x, y, 20):
                LIBRE["passants"].append(_libre_nouveau_passant(x, y, random.uniform(0, 6.283), "promeneur"))
                return
        return
    if n_trot >= LIBRE_CAP_TROTTOIR:
        return
    p = _libre_point_route(px, py, dm, dm + 450)
    if p is None:
        return
    o, a, x, y = p
    off = random.choice((-1, 1)) * random.uniform(66, 98)
    s = random.choice((-1, 1))
    if o == "v":
        x, ang = a + off, (math.pi / 2 if s > 0 else -math.pi / 2)
    else:
        y, ang = a + off, (0.0 if s > 0 else math.pi)
    if not parc_bloque(x, y, 10) and not _libre_dans_place(x, y, 0):
        LIBRE["passants"].append(_libre_nouveau_passant(x, y, ang, "trottoir", axe=o, pos_axe=a, off=off))


def _libre_choisir_but(p):
    """Un but de promenade à 100-280 px, en évitant les obstacles ; retourne False si rien de libre."""
    for _ in range(6):
        a, d = random.uniform(0, 6.283), random.uniform(100, 280)
        x, y = p["x"] + math.cos(a) * d, p["y"] + math.sin(a) * d
        if parc_bloque(x, y, 10) or _libre_sur_route(x, y, 20):
            continue
        ok = True
        for k in range(1, 5):                                            # le chemin doit être dégagé
            if parc_bloque(p["x"] + (x - p["x"]) * k / 5.0, p["y"] + (y - p["y"]) * k / 5.0, 9):
                ok = False
                break
        if ok:
            p["but"] = (x, y)
            return True
    p["but"] = None
    return False


def _libre_maj_passant(p, f, cars):
    # une voiture rapide passe tout près : on s'écarte d'un pas vif, sans paniquer
    if p["ecart"] <= 0:
        for c in cars:
            if abs(c["v"]) < 2.4:
                continue
            dx, dy = p["x"] - c["x"], p["y"] - c["y"]
            if dx * dx + dy * dy < 85 * 85:
                p["ecart"], p["pause"] = 28.0, 0.0
                p["ang_cible"] = math.atan2(dy, dx) + random.uniform(-0.5, 0.5)
                break
    vit = 0.0
    if p["ecart"] > 0:
        p["ecart"] -= f
        vit = 1.3
        p["ang"] = _libre_vers(p["ang"], p["ang_cible"], 0.25 * f)
        if p["ecart"] <= 0:
            if p["kind"] == "trottoir":
                if p["axe"] == "v":
                    p["ang_cible"] = math.pi / 2 if math.sin(p["ang"]) >= 0 else -math.pi / 2
                else:
                    p["ang_cible"] = 0.0 if math.cos(p["ang"]) >= 0 else math.pi
            else:
                p["but"] = None
    elif p["pause"] > 0:
        p["pause"] -= f                                                  # il s'arrête : regarde autour de lui
    else:
        vit = p["v"]
        if random.random() < 0.0011 * f:
            p["pause"] = random.uniform(120, 420)
        if p["kind"] == "trottoir":
            if p["axe"] == "v":
                p["x"] += (p["pos_axe"] + p["off"] - p["x"]) * 0.02 * f
            else:
                p["y"] += (p["pos_axe"] + p["off"] - p["y"]) * 0.02 * f
        else:                                                            # promeneur : va d'un but à l'autre
            if p["but"] is None and not _libre_choisir_but(p):
                p["pause"] = random.uniform(60, 160)
            if p["but"] is not None:
                bx, by = p["but"]
                if math.hypot(bx - p["x"], by - p["y"]) < 14:
                    p["but"] = None
                    p["pause"] = random.uniform(150, 480)               # arrivé : il admire le paysage
                else:
                    p["ang_cible"] = math.atan2(by - p["y"], bx - p["x"])
        p["ang"] = _libre_vers(p["ang"], p["ang_cible"], 0.07 * f)
    if vit > 0:
        nx, ny = p["x"] + math.cos(p["ang"]) * vit * f, p["y"] + math.sin(p["ang"]) * vit * f
        if not parc_bloque(nx, ny, 9) and not _libre_bloque_pieton(nx, ny, 8):
            p["x"], p["y"] = nx, ny
        else:                                                            # obstacle : il se détourne en douceur
            p["ang_cible"] = p["ang"] + (math.pi if p["kind"] == "trottoir" else random.choice((-1, 1)) * (1.2 + random.random()))
            p["but"] = None
            p["pause"] = random.uniform(0, 40)
        p["phase"] += 0.34 * vit * f


def _libre_separer_passants():
    """Les passants ne se marchent pas dessus."""
    ps = LIBRE["passants"]
    for a in range(len(ps)):
        for b in range(a + 1, len(ps)):
            dx, dy = ps[b]["x"] - ps[a]["x"], ps[b]["y"] - ps[a]["y"]
            d2 = dx * dx + dy * dy
            if d2 < 14 * 14 and d2 > 0.01:
                d = math.sqrt(d2)
                k = (14 - d) * 0.25 / d
                ps[a]["x"] -= dx * k
                ps[a]["y"] -= dy * k
                ps[b]["x"] += dx * k
                ps[b]["y"] += dy * k


def _libre_maj_monde(f, px, py):
    """Apparitions et disparitions autour du joueur, puis mouvement des voitures et des passants."""
    dm = _libre_dmin()
    LIBRE["t_spawn"] -= f
    cars = LIBRE["voitures"]
    if LIBRE["t_spawn"] <= 0:
        LIBRE["t_spawn"] = 14.0
        if sum(1 for c in cars if c["mode"] == "trafic") < LIBRE_CAP_TRAFIC:
            _libre_spawn_trafic(px, py, dm)
        if random.random() < 0.5 and sum(1 for c in cars if c["mode"] == "gare") < LIBRE_CAP_GARES:
            _libre_spawn_gare(px, py, dm)
        if len(LIBRE["passants"]) < LIBRE_CAP_TROTTOIR + LIBRE_CAP_PROMENEURS:
            _libre_spawn_passant(px, py, dm)
    for c in list(cars):                                                 # ce qui est loin disparaît
        if c["mode"] == "joueur":
            continue
        d = math.hypot(c["x"] - px, c["y"] - py)
        lim = min(2300.0, dm + (900 if c["mode"] == "trafic" else 1300))
        if c["abandon"] and _libre_sur_route(c["x"], c["y"], 20):        # une voiture laissée sur la route finit par être enlevée
            lim = dm + 40
        if d > lim or c.get("mort") or (c["mode"] == "trafic" and c["attente"] > 1500 and d > dm):
            cars.remove(c)
    for p in list(LIBRE["passants"]):
        if math.hypot(p["x"] - px, p["y"] - py) > min(2300.0, dm + 700):
            LIBRE["passants"].remove(p)
    _libre_maj_voitures(f, px, py)
    for p in LIBRE["passants"]:
        _libre_maj_passant(p, f, cars)
    _libre_separer_passants()


# ---------- caméra du dessus : elle suit la voiture et tourne avec elle (le haut de l'écran = devant la voiture) ----------
def _libre_vue(voit, f):
    """Position et rotation de la caméra. À pied elle est droite ; en voiture elle tourne doucement pour que la voiture regarde toujours vers le haut."""
    px, py = PARC["x"], PARC["y"]
    if voit is not None:
        cible, cible_d = _libre_norm(-math.pi / 2 - voit["ang"]), HAUTEUR * 0.17      # la voiture est un peu sous le centre : on voit mieux devant
    else:
        cible, cible_d = 0.0, 0.0
    k = min(1.0, (0.13 if voit is not None else 0.10) * f)
    LIBRE["vue_delta"] = _libre_norm(LIBRE["vue_delta"] + _libre_norm(cible - LIBRE["vue_delta"]) * k)
    LIBRE["vue_d"] += (cible_d - LIBRE["vue_d"]) * min(1.0, 0.08 * f)
    dl, d = LIBRE["vue_delta"], LIBRE["vue_d"]
    cx, cy = px - d * math.sin(dl), py - d * math.cos(dl)
    if abs(dl) < 0.004 and d < 0.5:                                      # à pied : on ne montre jamais le vide au bord du monde
        cx = min(max(cx, LARGEUR / 2.0), PARC_MONDE - LARGEUR / 2.0)
        cy = min(max(cy, HAUTEUR / 2.0), PARC_MONDE - HAUTEUR / 2.0)
    return {"cx": cx, "cy": cy, "delta": dl, "cd": math.cos(dl), "sd": math.sin(dl)}


def _vue_pos(v, x, y):
    """Où se trouve le point du monde (x, y) à l'écran, selon la rotation de la caméra."""
    rx, ry = x - v["cx"], y - v["cy"]
    return int(LARGEUR / 2.0 + rx * v["cd"] - ry * v["sd"]), int(HAUTEUR / 2.0 + rx * v["sd"] + ry * v["cd"])


def _libre_tuile_s(cx, cy, tuile, taille):
    """Tuile réduite (mise en mémoire) pour dessiner le terrain tourné à moindre coût."""
    cache = LIBRE["tuiles_s"]
    t = cache.get((cx, cy))
    if t is not None and t.get_width() == taille:
        return t
    if LIBRE["budget_tuiles"] > 0:
        LIBRE["budget_tuiles"] -= 1
        t = pygame.transform.smoothscale(tuile, (taille, taille))
        cache[(cx, cy)] = t
        return t
    return pygame.transform.scale(tuile, (taille, taille))


def _libre_terrain(v):
    """Dessine le terrain : tout droit à pied ; tourné (dans une surface réduite puis agrandie) quand la caméra suit la voiture."""
    if abs(v["delta"]) < 0.004:
        cam_x, cam_y = int(round(v["cx"] - LARGEUR / 2.0)), int(round(v["cy"] - HAUTEUR / 2.0))
        for cx in range(max(0, cam_x // PARC_CH), min(PARC_NC - 1, (cam_x + LARGEUR) // PARC_CH) + 1):
            for cy in range(max(0, cam_y // PARC_CH), min(PARC_NC - 1, (cam_y + HAUTEUR) // PARC_CH) + 1):
                surf = PARC["surf"].get((cx, cy))
                px, py = cx * PARC_CH - cam_x, cy * PARC_CH - cam_y
                if surf is not None:
                    ecran.blit(surf, (px, py))
                else:
                    ecran.fill(_PC_HERBE, (px, py, PARC_CH, PARC_CH))
        return
    LIBRE["t_ech"] -= 1
    if LIBRE["t_ech"] <= 0:                                              # la résolution s'adapte à la puissance du téléphone
        LIBRE["t_ech"] = 60
        fps = clock.get_fps()
        if 0 < fps < 42 and LIBRE["ech_i"] > 0:
            LIBRE["ech_i"] -= 1
            LIBRE["bon_fps"] = 0
        elif fps >= 57:
            LIBRE["bon_fps"] += 1
            if LIBRE["bon_fps"] >= 3 and LIBRE["ech_i"] < len(LIBRE_ECHELLES) - 1:
                LIBRE["ech_i"] += 1
                LIBRE["bon_fps"] = 0
        else:
            LIBRE["bon_fps"] = 0
    s, lisse = LIBRE_ECHELLES[LIBRE["ech_i"]]
    Q = int(math.hypot(LARGEUR * s, HAUTEUR * s)) + 4
    ts = int(math.ceil(PARC_CH * s))
    if LIBRE["off"] is None or LIBRE["off_q"] != Q or LIBRE["tuiles_s"].get("s") != s:
        LIBRE["off"] = pygame.Surface((Q, Q)).convert()
        LIBRE["off_q"] = Q
        LIBRE["tuiles_s"] = {"s": s}
    LIBRE["budget_tuiles"] = 2
    off = LIBRE["off"]
    demi = Q / (2.0 * s)                                                 # demi-côté du carré du monde dessiné, en pixels du monde
    wx0, wy0 = v["cx"] - demi, v["cy"] - demi
    if wx0 < 0 or wy0 < 0 or wx0 + 2 * demi > PARC_MONDE or wy0 + 2 * demi > PARC_MONDE:
        off.fill((10, 12, 26))                                           # (le fond ne sert qu'aux bords du monde)
    for cx in range(max(0, int(wx0 // PARC_CH)), min(PARC_NC - 1, int((wx0 + 2 * demi) // PARC_CH)) + 1):
        for cy in range(max(0, int(wy0 // PARC_CH)), min(PARC_NC - 1, int((wy0 + 2 * demi) // PARC_CH)) + 1):
            surf = PARC["surf"].get((cx, cy))
            px, py = int(round((cx * PARC_CH - wx0) * s)), int(round((cy * PARC_CH - wy0) * s))
            if surf is not None:
                off.blit(_libre_tuile_s(cx, cy, surf, ts), (px, py))
            else:
                off.fill(_PC_HERBE, (px, py, ts, ts))
    if LIBRE["t"] % 180 < 1.5:                                           # on libère les tuiles réduites des zones oubliées
        for k in [k for k in LIBRE["tuiles_s"] if k != "s" and k not in PARC["surf"]]:
            del LIBRE["tuiles_s"][k]
    rot = pygame.transform.rotate(off, -math.degrees(v["delta"]))
    cw, ch = int(round(LARGEUR * s)), int(round(HAUTEUR * s))
    r = pygame.Rect(0, 0, cw, ch)
    r.center = rot.get_rect().center
    r.clamp_ip(rot.get_rect())
    seg = rot.subsurface(r)
    if LIBRE["buf"] is None or LIBRE["buf"].get_size() != (LARGEUR, HAUTEUR):
        LIBRE["buf"] = pygame.Surface((LARGEUR, HAUTEUR)).convert()
    if lisse:
        pygame.transform.smoothscale(seg, (LARGEUR, HAUTEUR), LIBRE["buf"])
    else:
        pygame.transform.scale(seg, (LARGEUR, HAUTEUR), LIBRE["buf"])
    ecran.blit(LIBRE["buf"], (0, 0))


# ---------- dessin ----------
def _libre_dessiner_pieton(sx, sy, ang, coul, phase, marche, pnj=False, pose="debout", acc=0, regard=0.0):
    veste, cheveux = _LIBRE_VETES[coul % len(_LIBRE_VETES)]
    hx, hy = math.cos(ang), math.sin(ang)
    qx, qy = -hy, hx
    k = 1.25 if pnj else 1.0
    pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 10, sy + 2, 20, 9))
    if pose == "assis":                                                  # assis : jambes pliées vers l'avant, dos au banc
        for sg in (1, -1):
            gx, gy = sx + qx * 4 * sg, sy + qy * 4 * sg
            pygame.draw.line(ecran, (28, 30, 46), (int(gx + hx * 2), int(gy + hy * 2)), (int(gx + hx * 12), int(gy + hy * 12)), 5)
            pygame.draw.circle(ecran, (20, 22, 34), (int(gx + hx * 14), int(gy + hy * 14)), 3)
        a = (int(sx - qx * 6 - hx), int(sy - qy * 6 - hy))
        b = (int(sx + qx * 6 - hx), int(sy + qy * 6 - hy))
        pygame.draw.line(ecran, veste, a, b, 8)
        pygame.draw.circle(ecran, veste, a, 4)
        pygame.draw.circle(ecran, veste, b, 4)
    else:
        sw = math.sin(phase) * 4 if marche else 0.0
        for sg in (1, -1):                                               # pieds
            pygame.draw.circle(ecran, (24, 26, 40), (int(sx + hx * sw * sg + qx * 3 * sg), int(sy + hy * sw * sg + qy * 3 * sg)), 3)
        a = (int(sx - qx * 7 * k), int(sy - qy * 7 * k))
        b = (int(sx + qx * 7 * k), int(sy + qy * 7 * k))
        pygame.draw.line(ecran, veste, a, b, int(8 * k))
        pygame.draw.circle(ecran, veste, a, int(4 * k))
        pygame.draw.circle(ecran, veste, b, int(4 * k))
        if marche:                                                       # les bras se balancent en sens contraire des jambes
            pygame.draw.circle(ecran, (232, 190, 160), (int(a[0] - hx * sw * 0.7), int(a[1] - hy * sw * 0.7)), 2)
            pygame.draw.circle(ecran, (232, 190, 160), (int(b[0] + hx * sw * 0.7), int(b[1] + hy * sw * 0.7)), 2)
    if acc == 1:                                                         # sac à dos
        pygame.draw.circle(ecran, (40, 44, 64), (int(sx - hx * 6), int(sy - hy * 6)), 5)
    pygame.draw.circle(ecran, cheveux, (int(sx), int(sy)), int(5 * k) + (2 if acc == 2 else 1))
    fa = ang + regard
    pygame.draw.circle(ecran, (232, 190, 160), (int(sx + math.cos(fa) * 2), int(sy + math.sin(fa) * 2)), 3)


def _libre_wrap(texte, police, largeur):
    mots, lignes, cur = tr(texte).split(" "), [], ""
    for m in mots:
        t = (cur + " " + m).strip()
        if police.size(t)[0] <= largeur:
            cur = t
        else:
            if cur:
                lignes.append(cur)
            cur = m
    if cur:
        lignes.append(cur)
    return lignes


def _ico_portiere(cx, cy, col, sortir=False):
    """Icône d'une portière de voiture (vue de côté) : contour, vitre, poignée."""
    P = pygame.draw
    P.polygon(ecran, col, [(cx + x, cy + y) for x, y in ((-15, 17), (-15, -3), (-8, -15), (10, -15), (16, -7), (16, 17))], 3)
    P.polygon(ecran, col, [(cx + x, cy + y) for x, y in ((-9, -4), (-5, -11), (8, -11), (11, -4))], 2)
    P.line(ecran, col, (cx + 2, cy + 4), (cx + 10, cy + 4), 4)
    if sortir:                                                           # flèche : on sort
        P.line(ecran, col, (cx - 24, cy + 25), (cx - 6, cy + 25), 3)
        P.polygon(ecran, col, [(cx - 6, cy + 20), (cx + 2, cy + 25), (cx - 6, cy + 30)])


def _ico_parler(cx, cy, col):
    P = pygame.draw
    P.ellipse(ecran, col, (cx - 17, cy - 15, 34, 24), 3)
    P.polygon(ecran, col, [(cx - 8, cy + 8), (cx - 13, cy + 19), (cx + 2, cy + 9)])
    for k in (-8, 0, 8):
        P.circle(ecran, col, (cx + k, cy - 3), 2)


def _libre_bouton_action(cx, cy, r, couleur, dessin, label):
    dessiner_halo(cx, cy, r + 24, couleur, 0.55, 2)
    pygame.draw.circle(ecran, (10, 10, 20), (cx, cy), r)
    pygame.draw.circle(ecran, couleur, (cx, cy), r, 3)
    dessin(cx, cy - 4, couleur)
    t = rendu_texte(police_petite, label, True, couleur)
    ecran.blit(t, (cx - t.get_width() // 2, cy + r + 8))


def _libre_dessiner_lieu(l, sx, sy, t_ms, d, trouve, delta=0.0):
    """Lieu secret : il ne se devine que de près (lueur discrète de loin) ; une fois découvert, il reste visible avec son nom."""
    typ = l["type"]
    col = _LIBRE_LIEUX_COUL[typ]
    if d < 420:
        lv = 1 + min(2, int((1.0 - d / 420.0) * 3))
        _px_halo(ecran, sx, sy, tuple(int(c * lv / 4) for c in col), 40 + 20 * (lv - 1))
    if d >= 270 and not trouve:
        return
    pulse = 0.5 + 0.5 * math.sin(t_ms / 450.0 + l["x"])
    if typ == "grotte":
        pygame.draw.ellipse(ecran, (8, 10, 18), (sx - 34, sy - 20, 68, 44))
        pygame.draw.ellipse(ecran, (64, 70, 90), (sx - 34, sy - 20, 68, 44), 5)
        pygame.draw.ellipse(ecran, col, (sx - 16, sy - 5, 32, 18), 2)
        for k in range(6):
            a = k * math.pi / 3 + 0.4
            pygame.draw.circle(ecran, (86, 92, 114), (int(sx + math.cos(a) * 34), int(sy + math.sin(a) * 21)), 5)
    elif typ == "bunker":
        pygame.draw.rect(ecran, (34, 38, 54), (sx - 30, sy - 22, 60, 44), border_radius=8)
        pygame.draw.rect(ecran, (96, 102, 128), (sx - 30, sy - 22, 60, 44), 3, border_radius=8)
        pygame.draw.line(ecran, (96, 102, 128), (sx - 30, sy), (sx + 30, sy), 3)
        pygame.draw.line(ecran, (96, 102, 128), (sx, sy - 22), (sx, sy + 22), 3)
        pygame.draw.circle(ecran, col, (sx, sy), 5 + int(3 * pulse))
    elif typ == "graffiti":
        pygame.draw.rect(ecran, (16, 14, 28), (sx - 36, sy - 26, 72, 52), border_radius=6)
        pygame.draw.lines(ecran, col, False, [(sx - 28, sy + 14), (sx - 14, sy - 16), (sx, sy + 12), (sx + 14, sy - 14), (sx + 28, sy + 10)], 4)
        pygame.draw.line(ecran, (255, 230, 70), (sx - 26, sy - 20), (sx + 26, sy - 20), 3)
        pygame.draw.circle(ecran, (255, 230, 70), (sx + 22, sy + 14), 4)
    elif typ == "jardin":
        for k in range(10):
            a = k * math.pi / 5 + t_ms / 3000.0
            pygame.draw.circle(ecran, (255, 120, 190) if k % 2 else (255, 214, 90), (int(sx + math.cos(a) * 30), int(sy + math.sin(a) * 30)), 5)
        pygame.draw.circle(ecran, (255, 255, 200), (sx, sy), 4 + int(3 * pulse))
    elif typ == "epave":
        s_ = _libre_sprite(2, l["ang"] + delta)
        ecran.blit(s_, (sx - s_.get_width() // 2, sy - s_.get_height() // 2))
        for k in range(3):
            fx_ = sx - 8 + k * 9 + int(3 * math.sin(t_ms / 120.0 + k * 2))
            fy_ = sy - 6 - int(8 * ((t_ms / 300.0 + k * 0.37) % 1.0))
            pygame.draw.circle(ecran, (255, 160 - 40 * k, 40), (fx_, fy_), 4 - k)
    else:
        pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 18, sy + 22, 36, 12))
        pygame.draw.rect(ecran, (22, 26, 40), (sx - 12, sy - 32, 24, 60), border_radius=4)
        pygame.draw.rect(ecran, col, (sx - 12, sy - 32, 24, 60), 2, border_radius=4)
        for k in range(3):
            pygame.draw.line(ecran, col, (sx - 6, sy - 20 + k * 16), (sx + 6, sy - 20 + k * 16 + (4 if k % 2 else -4)), 2)
    if trouve:
        t = rendu_texte(police_petite, l["nom"], True, (255, 220, 90))
        if d < 330:
            ecran.blit(t, (sx - t.get_width() // 2, sy - 52))
        pygame.draw.polygon(ecran, (255, 220, 90), [(sx, sy - 70), (sx + 5, sy - 62), (sx, sy - 54), (sx - 5, sy - 62)]) if d >= 330 else None


def _libre_volant_surface(r):
    """Volant dessiné une seule fois (en grande taille puis réduit pour des bords lisses) : jante cuir surpiquée, trois branches, moyeu FLEX."""
    cle = ("volant", r)
    b = _LIBRE_BASE.get(cle)
    if b is not None:
        return b
    S = 2
    R = r * S
    n = 2 * R + 28 * S
    surf = pygame.Surface((n, n), pygame.SRCALPHA)
    c0 = n // 2
    rw = int(R * 0.17)                                                   # épaisseur de la jante
    for i in range(10):                                                  # ombre douce
        pygame.draw.circle(surf, (0, 0, 0, 14), (c0 + 3 * S, c0 + 6 * S), R + (10 - i) * S)
    for i in range(rw):                                                  # jante : ombrage cylindrique
        t = i / float(max(1, rw - 1))
        g = int(24 + 62 * max(0.0, 1.0 - abs(t - 0.42) * 2.0))
        pygame.draw.circle(surf, (g, g + 2, g + 11), (c0, c0), R - i, S + 1)
    pygame.draw.arc(surf, (150, 160, 185, 170), (c0 - R + rw // 3, c0 - R + rw // 3, 2 * (R - rw // 3), 2 * (R - rw // 3)),
                    math.radians(105), math.radians(170), max(2, S * 2))   # reflet
    pygame.draw.circle(surf, (0, 205, 240), (c0, c0), R - rw + S, max(2, S))   # liseré néon intérieur
    for base in (0.0, math.pi):                                          # prises en main à 3 h et 9 h
        pygame.draw.arc(surf, (12, 14, 20), (c0 - R, c0 - R, 2 * R, 2 * R), -base - 0.34, -base + 0.34, rw + S)
        for k in range(-4, 5):
            a = base + k * 0.075
            pygame.draw.line(surf, (46, 50, 62), (c0 + math.cos(a) * (R - 2), c0 + math.sin(a) * (R - 2)),
                             (c0 + math.cos(a) * (R - rw + 2), c0 + math.sin(a) * (R - rw + 2)), max(1, S // 2))
    for k in range(96):                                                  # surpiqûres
        a = k * 2 * math.pi / 96.0
        pygame.draw.circle(surf, (176, 182, 202), (int(c0 + math.cos(a) * (R - rw * 0.5)), int(c0 + math.sin(a) * (R - rw * 0.5))), max(1, S // 2))
    pygame.draw.rect(surf, (236, 40, 72), (c0 - 3 * S, c0 - R, 6 * S, rw))                 # repère du haut
    pygame.draw.rect(surf, (255, 255, 255), (c0 - 1 * S, c0 - R, 2 * S, rw))
    for da in (0.0, math.pi / 2, math.pi):                               # trois branches : droite, bas, gauche
        ux, uy = math.cos(da), math.sin(da)
        qx, qy = -uy, ux
        w0, w1 = R * 0.15, R * 0.075
        r0, r1 = R * 0.2, R - rw + 2 * S
        pts = [(c0 + ux * r0 + qx * w0, c0 + uy * r0 + qy * w0), (c0 + ux * r1 + qx * w1, c0 + uy * r1 + qy * w1),
               (c0 + ux * r1 - qx * w1, c0 + uy * r1 - qy * w1), (c0 + ux * r0 - qx * w0, c0 + uy * r0 - qy * w0)]
        pygame.draw.polygon(surf, (44, 48, 62), pts)
        pygame.draw.polygon(surf, (100, 106, 130), pts, max(2, S))
        pygame.draw.line(surf, (178, 186, 208), (c0 + ux * r0, c0 + uy * r0), (c0 + ux * (r1 - 4 * S), c0 + uy * (r1 - 4 * S)), S * 2)
        pygame.draw.line(surf, (0, 205, 240), (c0 + ux * r0 + qx * w0 * 0.75, c0 + uy * r0 + qy * w0 * 0.75),
                         (c0 + ux * r1 + qx * w1 * 0.75, c0 + uy * r1 + qy * w1 * 0.75), max(1, S // 2 + 1))
    for da, col in ((0.0, (0, 255, 128)), (math.pi, (255, 60, 100))):    # boutons sur les branches
        pygame.draw.circle(surf, col, (int(c0 + math.cos(da) * R * 0.56), int(c0 + math.sin(da) * R * 0.56)), int(R * 0.055))
    hub = int(R * 0.30)                                                  # moyeu avec l'emblème FLEX
    pygame.draw.circle(surf, (22, 24, 34), (c0, c0), hub)
    pygame.draw.circle(surf, (160, 166, 186), (c0, c0), hub, S * 3)
    pygame.draw.circle(surf, (0, 205, 240), (c0, c0), hub - S * 4, max(2, S))
    try:
        t = pygame.font.SysFont(None, int(R * 0.34), bold=True).render("FLEX", True, (0, 225, 255))
        surf.blit(t, (c0 - t.get_width() // 2, c0 - t.get_height() // 2))
    except Exception:
        pass
    final = pygame.transform.smoothscale(surf, (n // S, n // S))
    _LIBRE_BASE[cle] = final
    return final


def _libre_dessiner_volant(cx, cy, r, angle):
    """Vrai volant à l'écran : il tourne avec le doigt ; on voit la main posée dessus."""
    dessiner_halo(cx, cy, r + 26, CYAN_NEON, 0.28, 2)
    pas = int(round(math.degrees(angle) / 5.0))                          # le volant tourné est mémorisé par pas de 5°
    cle = ("volant_rot", r, pas)
    rot = _LIBRE_BASE.get(cle)
    if rot is None:
        if len(_LIBRE_BASE) > 400:
            _LIBRE_BASE.clear()
        rot = pygame.transform.rotozoom(_libre_volant_surface(r), -pas * 5.0, 1.0)
        _LIBRE_BASE[cle] = rot
    ecran.blit(rot, (cx - rot.get_width() // 2, cy - rot.get_height() // 2))
    if joystick_actif:                                                   # la « main » du joueur sur la jante
        vx, vy = manette_x - cx, manette_y - cy
        d = math.hypot(vx, vy)
        if d > 1:
            m = min(d, r * 0.9)
            hx, hy = int(cx + vx / d * m), int(cy + vy / d * m)
            pygame.draw.circle(ecran, (255, 255, 255), (hx, hy), 17, 3)
            pygame.draw.circle(ecran, (0, 205, 240), (hx, hy), 9)


def _libre_dessiner_pedale(rect, couleur, enfoncee, label, fleche):
    r = rect.copy()
    if enfoncee:
        r.y += 6
        r.height -= 6
    dessiner_halo(r.centerx, r.centery, max(r.width, r.height) // 2 + 20, couleur, 0.5 if enfoncee else 0.2, 2)
    pygame.draw.rect(ecran, (14, 16, 30), r, border_radius=14)
    pygame.draw.rect(ecran, couleur, r, 4 if enfoncee else 2, border_radius=14)
    for k in range(1, 6):                                                # stries antidérapantes
        y = r.y + 16 + k * (r.height - 40) // 6
        pygame.draw.line(ecran, eclaircir(couleur, 0.15) if enfoncee else (52, 58, 86), (r.x + 14, y), (r.right - 14, y), 3)
    if fleche:
        pygame.draw.polygon(ecran, couleur, [(r.centerx, r.y + 12), (r.centerx - 12, r.y + 30), (r.centerx + 12, r.y + 30)])
    t = rendu_texte(police_petite, label, True, couleur)
    ecran.blit(t, (r.centerx - t.get_width() // 2, r.bottom - 28))


def jouer_libre():
    """Parc libre : on se promène, on explore, on parle aux PNJ, on ouvre une voiture et on conduit."""
    f = min(2.5, max(0.4, clock.get_time() / 16.667))
    t_ms = pygame.time.get_ticks()
    LIBRE["t"] += f
    cles = pygame.key.get_pressed()
    if (clic_detecte and rect_bouton_pause.collidepoint(clic_x, clic_y)) or cles[pygame.K_ESCAPE]:
        parc_liberer()
        lancer_transition(("etat", ETAT_MENU))
        return
    voit = LIBRE["voit"]
    BX, BY, BR = LARGEUR - 130, (HAUTEUR - 380 if voit is not None else HAUTEUR - 150), 56
    cible = _libre_cible(PARC["x"], PARC["y"]) if voit is None else None
    # ----- action : ouvrir / descendre / parler
    agir = bool(clic_detecte and math.hypot(clic_x - BX, clic_y - BY) <= BR + 16)
    if cles[pygame.K_e] and not LIBRE["e_prev"]:
        agir = True
    LIBRE["e_prev"] = bool(cles[pygame.K_e])
    ed = IN.get("edges")
    if ed and ed[0] and _in_contexte() == "jeu":
        agir = True
    if agir and t_ms - LIBRE["act_t"] < 400:
        agir = False
    if agir:
        LIBRE["act_t"] = t_ms
        if voit is not None:
            _libre_sortir()
        elif cible is not None:
            if cible[1] == "voiture":
                _libre_entrer(cible[2])
            else:
                _libre_parler(cible[2])
        voit = LIBRE["voit"]
    # ----- déplacement
    if voit is not None:
        gaz, frein, volant = _libre_commandes_conduite(f)
        _libre_conduire(voit, f, gaz, frein, volant)
        PARC["x"], PARC["y"] = voit["x"], voit["y"]
    else:
        dx = dy = 0.0
        vit = joueur_vitesse * _facteur_vitesse() * f
        if joystick_actif:
            vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
            dist = math.hypot(vx, vy)
            if dist > CTRL["dz"]:
                dx, dy = vx / dist * vit, vy / dist * vit
                if vx < -15:
                    PARC["face"] = 0
                elif vx > 15:
                    PARC["face"] = 1
        im = _in_deplacement()
        if im is not None:
            dx, dy = im[0] * vit, im[1] * vit
            if im[0] < -0.2:
                PARC["face"] = 0
            elif im[0] > 0.2:
                PARC["face"] = 1
        if dx != 0 and not parc_bloque(PARC["x"] + dx, PARC["y"]) and not _libre_bloque_pieton(PARC["x"] + dx, PARC["y"]):
            PARC["x"] += dx
        if dy != 0 and not parc_bloque(PARC["x"], PARC["y"] + dy) and not _libre_bloque_pieton(PARC["x"], PARC["y"] + dy):
            PARC["y"] += dy
    vue = _libre_vue(voit, f)
    delta = vue["delta"]
    tourne = abs(delta) > 0.004 or LIBRE["vue_d"] > 0.5
    _parc_gerer(int(vue["cx"] - LARGEUR / 2.0), int(vue["cy"] - HAUTEUR / 2.0), False, 430 if tourne else 320)
    _parc_decouvrir(PARC["x"], PARC["y"])
    LIBRE["t_sem"] -= f
    if LIBRE["t_sem"] <= 0:
        LIBRE["t_sem"] = 600.0
        _libre_verif_semaine()
    _libre_gerer_zones(int(PARC["x"] // PARC_CH), int(PARC["y"] // PARC_CH))
    _libre_maj_monde(f, PARC["x"], PARC["y"])
    _libre_ramasser(PARC["x"], PARC["y"])
    LIBRE["t_hud"] -= f
    if LIBRE["t_hud"] <= 0:
        LIBRE["t_hud"] = 90.0
        try:
            dd = defis_verifier()
            LIBRE["hud_defis"] = [(texte_defi(x), dd["progres"].get(x["id"], 0), x["cible"]) for x in dd["liste"]
                                  if x["type"] in DEFIS_EXPLO and x["id"] not in dd["valides"]]
        except Exception:
            LIBRE["hud_defis"] = []
    # ----- terrain
    _libre_terrain(vue)
    # ----- objets cachés : ils scintillent quand on s'approche
    for ch in LIBRE["caches"].values():
        sx, sy = _vue_pos(vue, ch["x"], ch["y"])
        if sx < -80 or sx > LARGEUR + 80 or sy < -80 or sy > HAUTEUR + 80:
            continue
        d = math.hypot(ch["x"] - PARC["x"], ch["y"] - PARC["y"])
        if d > 320:
            continue
        coul = (0, 235, 255) if ch["type"] == "puce" else (255, 200, 60)
        lv = 1 + min(2, int((1.0 - d / 320.0) * 3))
        _px_halo(ecran, sx, sy, tuple(int(c * lv / 3) for c in coul), 30 + 14 * (lv - 1))
        if d < 200:
            r = 7 + int(2 * math.sin(t_ms / 180.0))
            rot = t_ms / 400.0
            pts = [(sx + math.cos(rot + k * math.pi / 2) * r, sy + math.sin(rot + k * math.pi / 2) * r) for k in range(4)]
            pygame.draw.polygon(ecran, coul, pts)
            pygame.draw.polygon(ecran, BLANC_NEON, pts, 2)
    # ----- lieux secrets
    for lieu in LIBRE["lieux"].values():
        sx, sy = _vue_pos(vue, lieu["x"], lieu["y"])
        if sx < -100 or sx > LARGEUR + 100 or sy < -100 or sy > HAUTEUR + 100:
            continue
        _libre_dessiner_lieu(lieu, sx, sy, t_ms, math.hypot(lieu["x"] - PARC["x"], lieu["y"] - PARC["y"]), lieu["cle"] in LIBRE["trouves"], delta)
    # ----- gens assis, debout, qui discutent ou admirent le paysage
    for liste in LIBRE["figs"].values():
        for g in liste:
            sx, sy = _vue_pos(vue, g["x"], g["y"])
            if -30 < sx < LARGEUR + 30 and -30 < sy < HAUTEUR + 30:
                regard = g["regard0"] + 0.35 * math.sin(t_ms / 900.0 + g["phase"])
                _libre_dessiner_pieton(sx, sy, g["ang"] + delta, g["coul"], 0.0, False, False, g["pose"], g["acc"], regard)
    # ----- voitures
    visibles = []
    for c in LIBRE["voitures"]:
        sx, sy = _vue_pos(vue, c["x"], c["y"])
        if sx < -100 or sx > LARGEUR + 100 or sy < -100 or sy > HAUTEUR + 100:
            continue
        s = _libre_sprite(c["coul"], c["ang"] + delta)
        ecran.blit(s, (sx - s.get_width() // 2, sy - s.get_height() // 2))
        visibles.append((c, sx, sy))
    # ----- passants et PNJ
    for p in LIBRE["passants"]:
        sx, sy = _vue_pos(vue, p["x"], p["y"])
        if -30 < sx < LARGEUR + 30 and -30 < sy < HAUTEUR + 30:
            immobile = p["pause"] > 0 and p["ecart"] <= 0
            regard = (p["regard0"] + 0.6 * math.sin(t_ms / 700.0 + p["phase"])) if immobile else 0.0
            _libre_dessiner_pieton(sx, sy, p["ang"] + delta, p["coul"], p["phase"], not immobile, False, "debout", p["acc"], regard)
    for k, p in LIBRE["pnj"].items():
        sx, sy = _vue_pos(vue, p["x"], p["y"])
        if not (-60 < sx < LARGEUR + 60 and -80 < sy < HAUTEUR + 60):
            continue
        d = math.hypot(p["x"] - PARC["x"], p["y"] - PARC["y"])
        if d < 220:                                                      # le PNJ se tourne vers le joueur
            p["ang"] = _libre_vers(p["ang"], math.atan2(PARC["y"] - p["y"], PARC["x"] - p["x"]), 0.08)
        nom, vest, _l = _LIBRE_PNJ[p["idx"]]
        _libre_dessiner_pieton(sx, sy, p["ang"] + delta, vest, 0.0, False, True)
        bob = int(3 * math.sin(t_ms / 260.0 + k[0]))
        col = (120, 120, 140) if p["parle"] else JAUNE_CYBER
        pygame.draw.polygon(ecran, col, [(sx, sy - 30 + bob), (sx + 6, sy - 24 + bob), (sx, sy - 18 + bob), (sx - 6, sy - 24 + bob)])
        if d < 150:
            tn = rendu_texte(police_petite, nom, True, BLANC_NEON)
            ecran.blit(tn, (sx - tn.get_width() // 2, sy - 52))
    # ----- le joueur à pied
    if voit is None:
        jsx, jsy = _vue_pos(vue, PARC["x"], PARC["y"])
        pygame.draw.ellipse(ecran, (2, 4, 12), (jsx - 18, jsy + 8, 36, 14))
        if MODE_GRAPHIQUE == "REALISTE":
            img = img_joueur_droite if PARC["face"] else img_joueur_gauche
            ecran.blit(img, (jsx - img.get_width() // 2, jsy - img.get_height() // 2))
        else:
            pygame.draw.rect(ecran, VERT_FLUO, (jsx - 16, jsy - 16, 32, 32))
    # ----- phares et feux arrière
    for c, sx, sy in visibles:
        hx, hy = math.cos(c["ang"] + delta), math.sin(c["ang"] + delta)
        _px_halo(ecran, sx + hx * 70, sy + hy * 70, (150, 138, 100), 54)
        _px_halo(ecran, sx - hx * 44, sy - hy * 44, (110, 10, 24), 26)
    # ----- éclat quand on trouve un objet caché
    for e in list(LIBRE["fx"]):
        k = (t_ms - e[2]) / 800.0
        if k >= 1.0:
            LIBRE["fx"].remove(e)
            continue
        coul = {"puce": (0, 235, 255), "cle": (255, 200, 60), "lieu": (255, 80, 210)}.get(e[3], (255, 200, 60))
        pygame.draw.circle(ecran, tuple(int(c * (1 - k)) for c in coul), _vue_pos(vue, e[0], e[1]), int(14 + 90 * k), 3)
    # ----- bulle de dialogue
    d = LIBRE["dial"]
    if d is not None:
        p = LIBRE["pnj"].get(d["k"])
        if p is None or t_ms - d["t"] > 9000 or math.hypot(p["x"] - PARC["x"], p["y"] - PARC["y"]) > 170:
            LIBRE["dial"] = None
        else:
            nom, _v, _l = _LIBRE_PNJ[p["idx"]]
            lignes = _libre_wrap(d["txt"], police_petite, 340)
            w = max([police_petite.size(l)[0] for l in lignes] + [police_petite.size(tr(nom))[0]]) + 28
            h = 34 + 24 * len(lignes) + 8
            psx, psy = _vue_pos(vue, p["x"], p["y"])
            bx = int(min(max(psx - w // 2, 10), LARGEUR - w - 10))
            by = int(max(10, psy - 64 - h))
            pygame.draw.rect(ecran, (8, 10, 22), (bx, by, w, h), border_radius=12)
            pygame.draw.rect(ecran, CYAN_NEON, (bx, by, w, h), 2, border_radius=12)
            ecran.blit(rendu_texte(police_petite, nom, True, JAUNE_CYBER), (bx + 14, by + 8))
            for i, l in enumerate(lignes):
                ecran.blit(rendu_texte(police_petite, l, True, BLANC_NEON), (bx + 14, by + 34 + 24 * i))
    # ----- mini-carte, compteurs
    mx0 = 24 if rect_bouton_pause.centerx > LARGEUR // 2 else LARGEUR - _PC_MINI - 24
    if PARC["mini"] is not None:
        ecran.blit(PARC["mini"], (mx0, 24))
        kk = _PC_MINI / PARC_MONDE
        for cle_t in LIBRE["trouves"]:                                   # lieux secrets découverts : petites étoiles sur la carte
            if cle_t[0] == "l":
                _l, zx_, zy_ = cle_t.split(":")
                lieu_ = _libre_lieu_def(int(zx_), int(zy_))
                if lieu_ is not None:
                    pygame.draw.circle(ecran, (255, 220, 60), (mx0 + int(lieu_["x"] * kk), 24 + int(lieu_["y"] * kk)), 3)
        mpx, mpy = mx0 + int(PARC["x"] * kk), 24 + int(PARC["y"] * kk)
        pygame.draw.circle(ecran, ROUGE_ALERTE, (mpx, mpy), 4)
        if voit is not None:                                             # petit trait : le sens de la voiture sur la carte
            pygame.draw.line(ecran, ROUGE_ALERTE, (mpx, mpy), (mpx + int(math.cos(voit["ang"]) * 11), mpy + int(math.sin(voit["ang"]) * 11)), 2)
    n_l = sum(1 for k in LIBRE["trouves"] if k[0] == "l")
    th = rendu_texte(police_petite, "PUCES : %d   CLÉS : %d   LIEUX : %d" % (LIBRE["totaux"]["p"], LIBRE["totaux"]["c"], n_l), True, CYAN_NEON)
    ecran.blit(th, (mx0, 24 + _PC_MINI + 8))
    for i_d, (txt_d, p_d, c_d) in enumerate(LIBRE["hud_defis"][:2]):    # défis de découverte en cours
        tdf = rendu_texte(police_petite, "DÉFI  %s : %d/%d" % (txt_d, p_d, c_d), True, JAUNE_CYBER)
        ecran.blit(tdf, (mx0, 24 + _PC_MINI + 34 + i_d * 24))
    # ----- commandes : joystick à pied ; volant et pédales en voiture
    bouton_neon(rect_bouton_pause, ROUGE_ALERTE, "X", police_bouton)
    if voit is not None:
        _libre_dessiner_volant(JOY_CENTRE_X, JOY_CENTRE_Y, int(JOY_RAYON_SOCLE * 1.32), LIBRE["volant"] * LIBRE_VOLANT_MAX)
        frein_r, gaz_r = _libre_pedales()
        _libre_dessiner_pedale(frein_r, ROUGE_ALERTE, LIBRE["frein"] > 0.3, "FREIN", False)
        _libre_dessiner_pedale(gaz_r, VERT_FLUO, LIBRE["gaz"] > 0.3, "GAZ", True)
        _libre_bouton_action(BX, BY, BR, ORANGE_MEC, lambda x, y, c: _ico_portiere(x, y, c, True), "SORTIR")
        kmh = int(abs(voit["v"]) * 60 / LIBRE_PX_M * 3.6)
        marche = "R" if (voit["v"] < -0.05 or LIBRE["t_ar"] > 28) else "D"
        tv = rendu_texte(police_bouton, "%s   %d KM/H" % (marche, kmh), True, ORANGE_MEC if marche == "R" else CYAN_NEON)
        ecran.blit(tv, (LARGEUR // 2 - tv.get_width() // 2, HAUTEUR - 82))
    else:
        ecran.blit(SURF_SOCLE_JOY, (JOY_CENTRE_X - JOY_RAYON_SOCLE - 6, JOY_CENTRE_Y - JOY_RAYON_SOCLE - 6))
        pygame.draw.circle(ecran, VERT_FLUO, (JOY_CENTRE_X, JOY_CENTRE_Y), JOY_RAYON_SOCLE, 4)
        pygame.draw.circle(ecran, (0, 120, 190), (int(manette_x), int(manette_y)), JOY_RAYON_MANETTE)
        pygame.draw.circle(ecran, CYAN_NEON, (int(manette_x), int(manette_y)), max(2, JOY_RAYON_MANETTE - 4))
        if cible is not None:
            if cible[1] == "voiture":
                _libre_bouton_action(BX, BY, BR, VERT_FLUO, lambda x, y, c: _ico_portiere(x, y, c), "OUVRIR")
            else:
                _libre_bouton_action(BX, BY, BR, JAUNE_CYBER, _ico_parler, "PARLER")
    # ----- message
    if t_ms >= LIBRE["msg_t"] and LIBRE["file_msg"]:
        txt_f, ms_f = LIBRE["file_msg"].pop(0)
        LIBRE["msg"], LIBRE["msg_t"] = txt_f, t_ms + ms_f
    if LIBRE["msg"] and t_ms < LIBRE["msg_t"]:
        tm = rendu_texte(police_jeu, LIBRE["msg"], True, BLANC_NEON)
        r = tm.get_rect(center=(LARGEUR // 2, HAUTEUR - 130 if voit is not None else 90)).inflate(40, 16)
        pygame.draw.rect(ecran, (8, 10, 22), r, border_radius=12)
        pygame.draw.rect(ecran, CYAN_NEON, r, 2, border_radius=12)
        ecran.blit(tm, tm.get_rect(center=r.center))
    bio = _PC_BIOMES[_parc_biome(int(PARC["x"] // PARC_CH), int(PARC["y"] // PARC_CH))]
    info = rendu_texte(police_petite, bio.upper(), True, BLANC_NEON)
    ecran.blit(info, (LARGEUR // 2 - info.get_width() // 2, HAUTEUR - 36))


def _libre_parler(k):
    p = LIBRE["pnj"].get(k)
    if p is None:
        return
    lignes = _LIBRE_PNJ[p["idx"]][2]
    d = LIBRE["dial"]
    if d is not None and d["k"] == k:
        d["i"] += 1
        if d["i"] >= len(lignes):
            LIBRE["dial"] = None
            return
    else:
        LIBRE["dial"] = {"k": k, "i": 0}
    p["parle"] = True
    d = LIBRE["dial"]
    txt = lignes[d["i"]]
    if "{INDICE}" in txt:
        txt = txt.replace("{INDICE}", _libre_indice(PARC["x"], PARC["y"]))
    d["txt"], d["t"] = txt, pygame.time.get_ticks()


def jouer_parc():
    """Boucle du parc : arène et Santa ont leur propre jeu ; sinon c'est le parc libre (promenade, PNJ, conduite)."""
    if not PARC["actif"]:
        return
    if SANTA["actif"]:
        jouer_santa()
        return
    if ARENE["actif"]:
        jouer_arene()
        return
    jouer_libre()


# ==================== SANTA'S SECRET : mission spéciale de Noël (ÉTAPE 1 : l'environnement seulement) ====================
# Pas encore de gardes, de drones, de cadeaux ni de victoire : on peut seulement se promener dans le quartier puis dans la propriété.
# Le décor n'est pas une image : il est dessiné par le code, par morceaux de 512 px créés au fur et à mesure (comme le Parc),
# donc il reste net, léger, et la caméra suit le joueur.
SANTA_TEST_LOCAL = False           # False = verrouillée pour tout le monde sauf ton compte (version à publier). Mets True SEULEMENT sur ton PC pour tester sans compte Google.
SANTA_ADMIN_EMAIL = "flexplayg647@gmail.com"      # sur le web, la mission est jouable en avance seulement avec ce compte Google (les autres voient le message du 25 décembre)
SANTA_VITESSE = 1.15               # vitesse du joueur dans la mission (1.0 = comme le Parc ; la carte est grande, donc un peu plus vif)
SANTA_OUVERTURE = 1798153200     # 25 décembre 2026, 00h00 heure de Paris (= 24 décembre 23h00 UTC)
SANTA = {"actif": False, "zone": "quartier", "x": 0.0, "y": 0.0, "face": 1, "surf": {}, "neige": [], "toast_t": -99.0, "cd": 0.0, "modal": False}
SA_CH = 512                        # taille d'un morceau de décor (px)
SA_T = 64                          # taille d'une case (px)
_SA_ZONES = {}
_SA_POLICES = {}
# couches de dessin (du dessous au dessus)
_L_SOL, _L_SOL2, _L_SURF, _L_MARQ, _L_OMBRE, _L_OBJ, _L_HAUT, _L_LUM, _L_TXT = range(9)
# palette de nuit
_SA_NEIGE, _SA_NEIGE_CL, _SA_NEIGE_OM = (112, 132, 182), (134, 154, 204), (92, 110, 160)
_SA_OMBRE = (14, 18, 38)
_SA_ROUTE, _SA_TROTT = (30, 34, 54), (78, 86, 120)
_SA_OR, _SA_MUR, _SA_MUR_H = (222, 170, 70), (52, 30, 20), (98, 62, 38)
_SA_AMPOULES = [(255, 70, 80), (255, 214, 90), (90, 230, 130), (100, 170, 255)]
_SA_FACADES = [((78, 54, 62), (150, 166, 206)), ((52, 70, 92), (146, 164, 208)), ((84, 70, 48), (152, 168, 208)),
               ((56, 84, 70), (148, 166, 206)), ((86, 52, 84), (150, 164, 210))]


_SA_ADMIN = {"t": -99.0, "v": False}


def _santa_est_admin():
    """Vrai si le compte Google connecté (version web) est celui de FlexPlay. Résultat gardé 2 s pour ne pas interroger la page à chaque image."""
    if not IS_WEB:
        return False
    maintenant = _time.time()
    if maintenant - _SA_ADMIN["t"] > 2.0:
        _SA_ADMIN["t"] = maintenant
        try:
            _SA_ADMIN["v"] = bool(_pfs.window.flexAuth.estAdmin())
        except Exception:
            _SA_ADMIN["v"] = False
    return _SA_ADMIN["v"]


def santa_ouverte_au_public():
    return heure_serveur_s() >= SANTA_OUVERTURE


def santa_disponible():
    """Ouverte pour tout le monde à partir du 25 décembre ; avant, seulement pour toi (compte admin sur le web, ou version Pygame locale)."""
    return santa_ouverte_au_public() or _santa_est_admin() or (SANTA_TEST_LOCAL and not IS_WEB)


# ---------- le décor est une liste de petites formes, rangées par morceau de 512 px ----------
def _sa_zone(nom, cols, rows, fond):
    w, h = cols * SA_T, rows * SA_T
    return {"nom": nom, "cols": cols, "rows": rows, "w": w, "h": h, "fond": fond,
            "nc": (w + SA_CH - 1) // SA_CH, "nr": (h + SA_CH - 1) // SA_CH,
            "bucket": {}, "rects": [], "circs": [], "hash": {}, "spawn": (200.0, 200.0), "sorties": [], "grille": None}


def _sa_add(z, couche, bb, op):
    x0, y0, x1, y1 = bb
    for a in range(max(0, int(x0 // SA_CH)), min(z["nc"] - 1, int(x1 // SA_CH)) + 1):
        for b in range(max(0, int(y0 // SA_CH)), min(z["nr"] - 1, int(y1 // SA_CH)) + 1):
            z["bucket"].setdefault((a, b), []).append((couche, op))


def _sa_r(z, c, col, x, y, w, h, rad=0):
    _sa_add(z, c, (x, y, x + w, y + h), ("r", col, x, y, w, h, rad))


def _sa_e(z, c, col, x, y, w, h):
    _sa_add(z, c, (x, y, x + w, y + h), ("e", col, x, y, w, h))


def _sa_c(z, c, col, cx, cy, r, ep=0):
    _sa_add(z, c, (cx - r, cy - r, cx + r, cy + r), ("c", col, cx, cy, r, ep))


def _sa_p(z, c, col, pts):
    _sa_add(z, c, (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)), ("p", col, pts))


def _sa_l(z, c, col, x0, y0, x1, y1, ep=2):
    _sa_add(z, c, (min(x0, x1) - ep, min(y0, y1) - ep, max(x0, x1) + ep, max(y0, y1) + ep), ("l", col, x0, y0, x1, y1, ep))


_SA_RAYONS = (50, 80, 120, 170, 230, 300)


def _sa_g(z, col, cx, cy, rad):
    rad = min(_SA_RAYONS, key=lambda v: abs(v - rad))                       # tailles et couleurs regroupées : peu de surfaces de lumière différentes
    col = tuple(min(255, (int(v) // 24) * 24) for v in col)
    _sa_add(z, _L_LUM, (cx - rad, cy - rad, cx + rad, cy + rad), ("g", col, cx, cy, rad))


def _sa_t(z, col, cx, cy, txt, taille):
    _sa_add(z, _L_TXT, (cx - 400, cy - 40, cx + 400, cy + 40), ("t", col, cx, cy, txt, taille))


def _sa_solide_r(z, x, y, w, h):
    z["rects"].append((x, y, x + w, y + h))


def _sa_solide_c(z, x, y, r):
    z["circs"].append((x, y, r))


_SA_LUEURS = {}
_SA_LUEURS_G = {}


def _sa_lueur(couleur, rayon):
    """Tache de lumière douce (fondu radial en plus de pas que celle du Parc, pour éviter les anneaux visibles).
    Les grandes lueurs sont dessinées en demi-taille puis agrandies en douceur ; le résultat est gardé (16 au maximum)."""
    cle = (couleur, rayon)
    g = _SA_LUEURS_G.get(cle) if rayon > 160 else _SA_LUEURS.get(cle)
    if g is None:
        r = rayon // 2 if rayon > 160 else rayon
        g = pygame.Surface((r * 2, r * 2))
        g.fill((0, 0, 0))
        n = min(34, max(12, r // 4))
        for i in range(n):
            k = (((i + 1) / n) ** 2.4) * 0.8
            pygame.draw.circle(g, (int(couleur[0] * k), int(couleur[1] * k), int(couleur[2] * k)), (r, r), max(1, int(r * (1.0 - i / n))))
        if rayon > 160:
            g = pygame.transform.smoothscale(g, (rayon * 2, rayon * 2))
            if len(_SA_LUEURS_G) >= 16:
                _SA_LUEURS_G.pop(next(iter(_SA_LUEURS_G)))
            _SA_LUEURS_G[cle] = g
        else:
            _SA_LUEURS[cle] = g
    return g


def _sa_trace(s, ox, oy, op):
    k = op[0]
    if k == "r":
        _, col, x, y, w, h, rad = op
        rc = (int(x - ox), int(y - oy), max(1, int(w)), max(1, int(h)))
        if rad:
            pygame.draw.rect(s, col, rc, 0, border_radius=int(rad))
        else:
            pygame.draw.rect(s, col, rc)
    elif k == "e":
        _, col, x, y, w, h = op
        pygame.draw.ellipse(s, col, (int(x - ox), int(y - oy), max(2, int(w)), max(2, int(h))))
    elif k == "c":
        _, col, cx, cy, r, ep = op
        pygame.draw.circle(s, col, (int(cx - ox), int(cy - oy)), max(1, int(r)), int(ep))
    elif k == "p":
        pygame.draw.polygon(s, op[1], [(int(px - ox), int(py - oy)) for px, py in op[2]])
    elif k == "l":
        _, col, x0, y0, x1, y1, ep = op
        pygame.draw.line(s, col, (int(x0 - ox), int(y0 - oy)), (int(x1 - ox), int(y1 - oy)), max(1, int(ep)))
    elif k == "g":
        _, col, cx, cy, rad = op
        s.blit(_sa_lueur(col, rad), (int(cx - ox) - rad, int(cy - oy) - rad), special_flags=pygame.BLEND_RGB_ADD)
    elif k == "t":
        _, col, cx, cy, txt, taille = op
        f = _SA_POLICES.get(taille)
        if f is None:
            f = _SA_POLICES[taille] = pygame.font.SysFont(None, taille)
        img = f.render(txt, True, col)
        s.blit(img, (int(cx - ox) - img.get_width() // 2, int(cy - oy) - img.get_height() // 2))


def _sa_bake(z, cx, cy):
    s = pygame.Surface((SA_CH, SA_CH))
    s.fill(z["fond"])
    ox, oy = cx * SA_CH, cy * SA_CH
    for _c, op in sorted(z["bucket"].get((cx, cy), []), key=lambda t: t[0]):
        _sa_trace(s, ox, oy, op)
    return s.convert()


def _sa_gerer(z, cam_x, cam_y, complet=False):
    """Fabrique les morceaux de décor visibles (1 par image au maximum, tous d'un coup sous l'écran de chargement) et libère les lointains."""
    c0x, c1x = max(0, int((cam_x - 300) // SA_CH)), min(z["nc"] - 1, int((cam_x + LARGEUR + 300) // SA_CH))     # 300 px d'avance : le décor est prêt avant d'apparaître
    c0y, c1y = max(0, int((cam_y - 300) // SA_CH)), min(z["nr"] - 1, int((cam_y + HAUTEUR + 300) // SA_CH))
    manque = [(a, b) for a in range(c0x, c1x + 1) for b in range(c0y, c1y + 1) if (a, b) not in SANTA["surf"]]
    if manque:
        px, py = SANTA["x"] / SA_CH, SANTA["y"] / SA_CH
        manque.sort(key=lambda c: (c[0] + 0.5 - px) ** 2 + (c[1] + 0.5 - py) ** 2)
        for cle in (manque if complet else manque[:1]):
            SANTA["surf"][cle] = _sa_bake(z, cle[0], cle[1])
    for cle in [c for c in SANTA["surf"] if c[0] < c0x - 1 or c[0] > c1x + 1 or c[1] < c0y - 1 or c[1] > c1y + 1]:
        del SANTA["surf"][cle]


# ---------- collisions : grille de recherche (cases de 256 px) ----------
def _sa_indexer(z):
    h, G = {}, 256
    for (x0, y0, x1, y1) in z["rects"]:
        for a in range(int((x0 - 30) // G), int((x1 + 30) // G) + 1):
            for b in range(int((y0 - 30) // G), int((y1 + 30) // G) + 1):
                h.setdefault((a, b), []).append((0, x0, y0, x1, y1))
    for (x, y, r) in z["circs"]:
        for a in range(int((x - r - 30) // G), int((x + r + 30) // G) + 1):
            for b in range(int((y - r - 30) // G), int((y + r + 30) // G) + 1):
                h.setdefault((a, b), []).append((1, x, y, r, 0))
    z["hash"] = h


def _sa_bloque(z, x, y, r=18):
    if x < 40 or y < 40 or x > z["w"] - 40 or y > z["h"] - 40:
        return True
    for k, a, b, c, d in z["hash"].get((int(x // 256), int(y // 256)), ()):
        if k == 0:
            if a - r < x < c + r and b - r < y < d + r:
                return True
        else:
            s = c + r
            if (x - a) ** 2 + (y - b) ** 2 < s * s:
                return True
    return False


def _sa_dehors(z, x, y):
    """Vrai si le joueur est dehors (la neige tombe) ; dans la maison, il n'y a pas de neige."""
    g = z["grille"]
    if g is None:
        return True
    c, r = int(x // SA_T), int(y // SA_T)
    if 0 <= r < z["rows"] and 0 <= c < z["cols"]:
        return g[r][c] == 0
    return True


# ---------- éléments de décor réutilisables ----------
def _sa_sapin(z, x, y, s=1.0, deco=True, solide=True, rng=None):
    r = 34 * s
    g = z["grille"]
    dedans = g is not None and 0 <= int(y // SA_T) < z["rows"] and 0 <= int(x // SA_T) < z["cols"] and g[int(y // SA_T)][int(x // SA_T)] != 0
    _sa_e(z, _L_OMBRE, _SA_OMBRE if dedans else (78, 92, 138), x - r * 0.95, y + r * 0.2, r * 1.9, r * 0.8)
    for base, larg, col in ((0.5, 0.98, (18, 78, 46)), (0.0, 0.8, (26, 98, 56)), (-0.5, 0.6, (36, 118, 66))):
        by = y + r * base
        ay = by - r * 0.95
        _sa_p(z, _L_HAUT, col, [(x, ay), (x - r * larg, by), (x + r * larg, by)])
        _sa_p(z, _L_HAUT, (176, 192, 232), [(x, ay), (x - r * larg * 0.42, ay + (by - ay) * 0.4), (x + r * larg * 0.42, ay + (by - ay) * 0.4)])
    if deco and rng is not None:
        for i in range(5):
            ox, oy = rng.uniform(-0.45, 0.45) * r, rng.uniform(-0.55, 0.4) * r
            col = _SA_AMPOULES[i % 4]
            _sa_c(z, _L_HAUT, col, x + ox, y + oy, max(2, 3 * s))
        _sa_g(z, (120, 80, 50), x, y - r * 0.2, int(r * 1.8))
    if solide:
        _sa_solide_c(z, x, y + r * 0.45, r * 0.42)


def _sa_lampe(z, x, y, col=(255, 196, 110), rayon=170):
    _sa_c(z, _L_HAUT, (58, 54, 70), x, y, 6)
    _sa_c(z, _L_HAUT, (255, 222, 150), x, y - 10, 7)
    _sa_g(z, col, x, y - 4, rayon)
    _sa_solide_c(z, x, y, 9)


def _sa_guirlande(z, x0, y0, x1, y1, pas=22, flechir=6, lum=3):
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) // pas))
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + flechir * 4 * t * (1 - t)))
    for i in range(n):
        _sa_l(z, _L_HAUT, (30, 22, 18), pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 2)
    for i, (px, py) in enumerate(pts):
        _sa_c(z, _L_HAUT, _SA_AMPOULES[i % 4], px, py, 4)
        if i % lum == 0:
            _sa_g(z, tuple(int(v * 0.55) for v in _SA_AMPOULES[i % 4]), px, py, 26)


def _sa_cadeau(z, x, y, w, h, col, solide=False):
    _sa_r(z, _L_OBJ, col, x, y, w, h)
    _sa_r(z, _L_OBJ, (20, 16, 24), x, y + h - 3, w, 3)
    rub = (255, 214, 90) if col != (214, 166, 40) else (200, 40, 50)
    _sa_r(z, _L_OBJ, rub, x + w / 2 - 3, y, 6, h)
    _sa_r(z, _L_OBJ, rub, x, y + h / 2 - 3, w, 6)
    _sa_c(z, _L_OBJ, rub, x + w / 2 - 6, y - 2, 5)
    _sa_c(z, _L_OBJ, rub, x + w / 2 + 6, y - 2, 5)
    if solide:
        _sa_solide_r(z, x, y, w, h)


_SA_CADEAUX = [(200, 40, 50), (30, 120, 70), (40, 90, 180), (214, 166, 40), (150, 60, 160), (225, 225, 232)]


def _sa_tas_cadeaux(z, rng, cx, cy, n, etale=70, solide=True):
    for i in range(n):
        w = rng.randint(30, 46)
        h = rng.randint(26, 40)
        gx = cx + rng.uniform(-etale, etale)
        gy = cy + rng.uniform(-etale * 0.6, etale * 0.6)
        _sa_cadeau(z, gx - w / 2, gy - h / 2, w, h, rng.choice(_SA_CADEAUX))
    if solide:
        _sa_solide_r(z, cx - etale * 0.45, cy - etale * 0.3, etale * 0.9, etale * 0.6)      # seul le cœur du tas est un obstacle


def _sa_grand_sapin(z, x, y, s, rng):
    """Grand sapin décoré (hall de la maison, place du quartier), avec des cadeaux au pied."""
    r = 120 * s
    _sa_e(z, _L_OMBRE, _SA_OMBRE, x - r * 1.0, y + r * 0.45, r * 2.0, r * 0.7)
    for base, larg, col in ((0.75, 1.0, (18, 78, 46)), (0.1, 0.8, (26, 98, 56)), (-0.5, 0.6, (36, 118, 66))):
        by = y + r * base
        ay = by - r * 1.1
        _sa_p(z, _L_HAUT, col, [(x, ay), (x - r * larg, by), (x + r * larg, by)])
        _sa_l(z, _L_HAUT, (120, 190, 130), x, ay, x - r * larg, by, 3)
        _sa_p(z, _L_HAUT, (176, 192, 232), [(x, ay), (x - r * larg * 0.3, ay + (by - ay) * 0.3), (x + r * larg * 0.3, ay + (by - ay) * 0.3)])
    for k in range(4):
        yb = y - r * 0.9 + k * r * 0.5
        _sa_l(z, _L_HAUT, (255, 214, 100), x - r * (0.2 + 0.2 * k), yb, x, yb + 24 * s, 4)
        _sa_l(z, _L_HAUT, (255, 214, 100), x, yb + 24 * s, x + r * (0.2 + 0.2 * k), yb, 4)
    for i in range(34):
        oy = rng.uniform(-r * 1.0, r * 0.7)
        demi = max(8, (oy + r * 1.1) * 0.5)
        _sa_c(z, _L_HAUT, rng.choice(_SA_AMPOULES + [(240, 240, 250)]), x + rng.uniform(-demi, demi) * 0.9, y + oy, 5 * s)
    _sa_p(z, _L_HAUT, (255, 214, 90), [(x + 16 * math.sin(math.radians(i * 72 + (36 if i % 2 else 0))) * (1 if i % 2 == 0 else 0.45),
                                       y - r * 1.2 - 16 * math.cos(math.radians(i * 72 + (36 if i % 2 else 0))) * (1 if i % 2 == 0 else 0.45)) for i in range(10)])
    _sa_g(z, (255, 214, 120), x, y - r * 1.2, 90)
    _sa_g(z, (170, 110, 60), x, y, int(r * 2.3))
    _sa_tas_cadeaux(z, rng, x, y + r * 0.62, 9, etale=r * 0.85, solide=False)
    _sa_solide_c(z, x, y + r * 0.45, r * 0.75)


def _sa_batiment(z, rng, c0, r0, c1, r1, st=0, enseigne=None, neon=None, lumiere=True):
    T = SA_T
    x, y, w, h = c0 * T, r0 * T, (c1 - c0) * T, (r1 - r0) * T
    corps, neige = _SA_FACADES[st % len(_SA_FACADES)]
    fh = max(120, int(h * 0.4))
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 14, y + 16, w, h)
    _sa_r(z, _L_OBJ, tuple(int(v * 0.8) for v in corps), x, y, w, h - fh + 6)
    _sa_r(z, _L_OBJ, neige, x + 8, y + 8, w - 16, h - fh - 6, 16)
    _sa_r(z, _L_OBJ, (118, 136, 184), x + 8, y + h - fh - 14, w - 16, 10)
    for i in range(int(w // 90)):
        _sa_r(z, _L_OBJ, (150, 168, 212), x + 30 + i * 90, y + 22, 40, h - fh - 40, 10)
    _sa_r(z, _L_OBJ, corps, x, y + h - fh, w, fh)
    _sa_r(z, _L_OBJ, (28, 22, 30), x, y + h - 8, w, 8)
    _sa_r(z, _L_OBJ, _SA_OR, x, y + h - fh, w, 5)
    rangs = 1 if fh < 170 else 2
    n = max(2, int((w - 20) // 56))
    pas = (w - 20) / n
    for rg in range(rangs):
        wy = y + h - fh + 18 + rg * 58
        for i in range(n):
            wx = x + 10 + pas * (i + 0.5) - 14
            if (rg == 1 and i == n // 2):
                continue
            allume = lumiere and rng.random() < 0.65
            _sa_r(z, _L_OBJ, (255, 198, 96) if allume else (24, 32, 60), wx, wy, 28, 36)
            _sa_r(z, _L_OBJ, (20, 14, 20), wx + 13, wy, 2, 36)
            if allume:
                _sa_g(z, (150, 100, 40), wx + 14, wy + 18, 70)
    px = x + w / 2 - 22
    _sa_r(z, _L_OBJ, (100, 34, 38), px, y + h - 66, 44, 58, 6)
    _sa_c(z, _L_OBJ, (30, 110, 56), px + 22, y + h - 40, 11, 3)
    _sa_c(z, _L_OBJ, (220, 40, 50), px + 22, y + h - 30, 4)
    _sa_guirlande(z, x + 6, y + h - fh - 4, x + w - 6, y + h - fh - 4, 24, 8, 4)
    if enseigne:
        _sa_r(z, _L_TXT, (150, 24, 36), x + w / 2 - 160, y + h - fh - 52, 320, 40, 8)
        _sa_t(z, (255, 240, 220), x + w / 2, y + h - fh - 32, enseigne, 30)
    if neon:
        _sa_t(z, neon[0], x + w / 2, y + (h - fh) * 0.40, neon[1], 90)
        _sa_t(z, neon[2], x + w / 2, y + (h - fh) * 0.40 + 70, neon[3], 52)
        _sa_g(z, neon[0], x + w / 2, y + (h - fh) * 0.45, 240)
        _sa_g(z, neon[2], x + w / 2, y + (h - fh) * 0.45 + 40, 170)
    _sa_solide_r(z, x, y, w, h)



def _sa_libre(x, y, interdits, marge=44):
    for (a, b, c, d) in interdits:
        if a - marge < x < c + marge and b - marge < y < d + marge:
            return False
    return True


def _sa_semer_sapins(z, rng, zone, n, interdits, echelle=(0.9, 1.35)):
    x0, y0, x1, y1 = zone
    for _ in range(n * 6):
        if n <= 0:
            break
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if _sa_libre(x, y, interdits):
            _sa_sapin(z, x, y, rng.uniform(*echelle), rng.random() < 0.5, True, rng)
            interdits.append((x - 30, y - 30, x + 30, y + 30))
            n -= 1


def _sa_bonhomme(z, x, y):
    _sa_e(z, _L_OMBRE, _SA_OMBRE, x - 24, y + 8, 48, 18)
    _sa_c(z, _L_HAUT, (200, 212, 240), x, y, 19)
    _sa_c(z, _L_HAUT, (214, 224, 248), x, y - 24, 14)
    _sa_c(z, _L_HAUT, (20, 20, 30), x - 5, y - 27, 2)
    _sa_c(z, _L_HAUT, (20, 20, 30), x + 5, y - 27, 2)
    _sa_p(z, _L_HAUT, (240, 120, 30), [(x, y - 23), (x + 14, y - 21), (x, y - 19)])
    _sa_r(z, _L_HAUT, (200, 36, 50), x - 14, y - 15, 28, 6, 3)
    _sa_solide_c(z, x, y - 4, 20)


def _sa_etal(z, x, y, w, h):
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 8, y + 10, w, h)
    _sa_r(z, _L_OBJ, (96, 56, 40), x, y + h * 0.45, w, h * 0.55)
    for i in range(int(w // 18)):
        _sa_r(z, _L_HAUT, (200, 40, 50) if i % 2 == 0 else (236, 236, 240), x + i * 18, y, 18, h * 0.5)
    _sa_r(z, _L_HAUT, (150, 166, 206), x - 4, y - 6, w + 8, 8, 4)
    for i in range(3):
        _sa_c(z, _L_HAUT, _SA_AMPOULES[i], x + w * (0.2 + 0.3 * i), y + h * 0.62, 5)
    _sa_g(z, (200, 130, 60), x + w / 2, y + h * 0.6, 110)
    _sa_solide_r(z, x, y, w, h)


def _sa_build_quartier():
    z = _sa_zone("quartier", 84, 28, _SA_NEIGE)
    T = SA_T
    W, H = z["w"], z["h"]
    rng = random.Random(2026)
    for _ in range(300):
        w = rng.uniform(70, 240)
        _sa_e(z, _L_SOL, rng.choice((_SA_NEIGE_CL, _SA_NEIGE_OM)), rng.uniform(0, W), rng.uniform(0, H), w, w * rng.uniform(0.25, 0.5))
    # trottoirs puis routes
    _sa_r(z, _L_SOL2, _SA_TROTT, 0, 11 * T, 66.3 * T, 6 * T)
    _sa_r(z, _L_SOL2, _SA_TROTT, 13 * T, 0, 6 * T, H)
    _sa_r(z, _L_SOL2, _SA_TROTT, 37 * T, 0, 6 * T, H)
    _sa_r(z, _L_SURF, _SA_ROUTE, 0, 12 * T, 66.3 * T, 4 * T)
    _sa_r(z, _L_SURF, _SA_ROUTE, 14 * T, 0, 4 * T, H)
    _sa_r(z, _L_SURF, _SA_ROUTE, 38 * T, 0, 4 * T, H)
    # marquages : ligne centrale pointillée + chevrons jaunes qui montrent le chemin
    for i in range(0, 65 * T, 110):
        _sa_r(z, _L_MARQ, (210, 180, 80), i, 14 * T - 3, 60, 6)
    for j in range(0, H, 110):
        _sa_r(z, _L_MARQ, (210, 180, 80), 16 * T - 3, j, 6, 60)
        _sa_r(z, _L_MARQ, (210, 180, 80), 40 * T - 3, j, 6, 60)
    for cx in (5, 9, 21, 25, 29, 33, 45, 49, 53, 57, 61):
        x, y = cx * T, 13 * T
        for dx in (0, 16):
            _sa_l(z, _L_MARQ, (250, 184, 40), x + dx - 8, y - 14, x + dx + 8, y, 7)
            _sa_l(z, _L_MARQ, (250, 184, 40), x + dx + 8, y, x + dx - 8, y + 14, 7)
        _sa_g(z, (120, 80, 10), x + 8, y, 46)
    # passages piétons au croisement
    for k in range(7):
        _sa_r(z, _L_MARQ, (190, 196, 214), 14 * T + k * 36 + 6, 11 * T + 8, 20, 50)
        _sa_r(z, _L_MARQ, (190, 196, 214), 38 * T + k * 36 + 6, 11 * T + 8, 20, 50)
    # ----- bâtiments (nord et sud de l'avenue) -----
    interdits = [(0, 11 * T, 66 * T, 17 * T), (13 * T, 0, 19 * T, H), (37 * T, 0, 43 * T, H)]
    lots = [(2, 3, 10, 10, 1, None, ("FLEX", "CYBERPUNK")), (19, 3, 25, 10, 0, "CAFÉ DU PÔLE", None), (26, 5, 31, 10, 2, "CADEAUX", None),
            (32, 2, 36, 10, 3, None, None), (56, 3, 63, 10, 4, "BOUTIQUE", None),
            (2, 18, 8, 25, 2, "PÂTISSERIE", None), (9, 19, 12, 25, 0, None, None),
            (44, 18, 48, 25, 1, None, None), (49, 18, 54, 25, 3, "LIBRAIRIE", None), (55, 18, 62, 25, 4, None, None)]
    for (c0, r0, c1, r1, st, ens, neo) in lots:
        if neo:
            _sa_batiment(z, rng, c0, r0, c1, r1, 4, None, ((255, 0, 180), neo[0], (0, 235, 255), neo[1]))
        else:
            _sa_batiment(z, rng, c0, r0, c1, r1, st, ens)
        interdits.append((c0 * T, r0 * T, c1 * T, r1 * T))
    # ----- patinoire -----
    _sa_r(z, _L_SOL2, (150, 100, 66), 43 * T + 10, 1 * T + 10, 12 * T - 20, 8 * T - 20, 14)
    _sa_r(z, _L_SURF, (84, 140, 188), 43 * T + 26, 1 * T + 26, 12 * T - 52, 8 * T - 52, 10)
    for i in range(9):
        _sa_l(z, _L_MARQ, (170, 210, 236), 44 * T + i * 70, 2 * T + 20 + (i % 3) * 90, 44 * T + i * 70 + 90, 2 * T + 60 + (i % 3) * 90, 3)
    _sa_g(z, (30, 70, 110), 49 * T, 5 * T, 330)
    interdits.append((43 * T, 1 * T, 55 * T, 9 * T))
    # ----- place du marché (sud, entre les deux rues) -----
    _sa_r(z, _L_SOL2, (64, 72, 108), 19 * T, 17 * T, 18 * T, 11 * T, 20)
    _sa_c(z, _L_SURF, (82, 92, 134), 28 * T, 22.5 * T, 4.3 * T)
    _sa_c(z, _L_SURF, (64, 72, 108), 28 * T, 22.5 * T, 3.6 * T)
    _sa_grand_sapin(z, 28 * T, 22.2 * T, 1.1, rng)
    for (ex, ey) in ((20.4, 18.2), (20.4, 22.2), (34.0, 18.2), (34.0, 22.2)):
        _sa_etal(z, ex * T, ey * T, 2.2 * T, 1.5 * T)
    _sa_bonhomme(z, 23.5 * T, 26.2 * T)
    _sa_bonhomme(z, 32.5 * T, 26.2 * T)
    interdits.append((19 * T, 17 * T, 37 * T, 28 * T))
    # lampadaires le long de l'avenue et des rues
    for cx in range(2, 64, 6):
        _sa_lampe(z, cx * T, 11.5 * T)
        _sa_lampe(z, (cx + 3) * T, 16.5 * T)
    for rj in (3, 8, 20, 25):
        _sa_lampe(z, 13.5 * T, rj * T)
        _sa_lampe(z, 18.5 * T, rj * T)
        _sa_lampe(z, 37.5 * T, rj * T)
        _sa_lampe(z, 42.5 * T, rj * T)
    # ----- départ -----
    z["spawn"] = (3.5 * T, 13.5 * T)
    _sa_c(z, _L_MARQ, (30, 180, 90), 3.5 * T, 13.5 * T, 26, 4)
    _sa_c(z, _L_MARQ, (30, 180, 90), 3.5 * T, 13.5 * T, 14, 0)
    _sa_r(z, _L_TXT, (20, 120, 60), 3.5 * T - 150, 12.0 * T - 20, 300, 38, 10)
    _sa_t(z, (255, 255, 255), 3.5 * T, 12.0 * T - 1, "Point de départ de la mission", 26)
    # ----- la propriété du Père Noël (est du quartier) : clôture, portail, manoir au loin -----
    fx = 64 * T
    for (a, b) in ((0, 11.4 * T), (16.6 * T, H)):
        _sa_r(z, _L_OBJ, (96, 66, 44), fx - 6, a, 12, b - a)
        for k in range(int((b - a) // 24)):
            _sa_r(z, _L_OBJ, (130, 92, 60), fx - 10, a + k * 24 + 4, 20, 8)
        _sa_solide_r(z, fx - 8, a, 16, b - a)
    _sa_guirlande(z, fx, 0, fx, 11.4 * T, 30, 0, 3)
    _sa_guirlande(z, fx, 16.6 * T, fx, H, 30, 0, 3)
    for py in (11.5 * T, 16.5 * T):
        _sa_r(z, _L_OMBRE, _SA_OMBRE, fx - 20, py - 10, 52, 52)
        _sa_r(z, _L_HAUT, (104, 94, 112), fx - 24, py - 28, 48, 56, 6)
        _sa_r(z, _L_HAUT, (150, 138, 160), fx - 24, py - 28, 48, 10, 4)
        _sa_r(z, _L_HAUT, (200, 40, 50), fx - 12, py - 6, 24, 20, 4)
        _sa_c(z, _L_HAUT, (255, 226, 150), fx, py - 38, 9)
        _sa_g(z, (200, 150, 80), fx, py - 38, 110)
    _sa_r(z, _L_TXT, (140, 22, 34), fx - 230, 9.5 * T - 8, 460, 70, 12)
    _sa_t(z, (255, 240, 220), fx, 9.5 * T + 8, "ENTRÉE DE LA PROPRIÉTÉ", 32)
    _sa_t(z, (255, 214, 110), fx, 9.5 * T + 40, "DU PÈRE NOËL", 32)
    _sa_c(z, _L_HAUT, (30, 110, 56), fx, 11.0 * T, 18, 4)
    _sa_c(z, _L_HAUT, (220, 40, 50), fx, 11.0 * T + 14, 6)
    # la propriété derrière le portail (on ne va pas plus loin ici : le portail mène à la maison)
    _sa_batiment(z, rng, 69, 1, 82, 10, 1, None, None)
    _sa_solide_r(z, 66.3 * T, 0, W - 66.3 * T, H)
    z["sorties"].append({"rect": (65.2 * T, 12.2 * T, 66.2 * T, 15.8 * T), "vers": "maison", "arrivee": "depart"})
    z["spawn_retour"] = (63.0 * T, 13.8 * T)
    _sa_semer_sapins(z, rng, (0, 0, 64 * T, H), 70, interdits + [(64 * T, 0, W, H)])
    _sa_semer_sapins(z, rng, (66.5 * T, 0, W, H), 70, [(68.6 * T, 0, 82.4 * T, 10.6 * T), (64 * T, 12 * T, 70 * T, 16 * T)], (1.1, 1.6))
    return z


# ---------- la maison du Père Noël ----------
_SA_SOLS = {"bois": ((112, 76, 48), "bois"), "bois_f": ((84, 56, 36), "bois"), "paille": ((128, 104, 60), "bois"),
            "bleu": ((38, 58, 100), "carreau"), "clair": ((108, 106, 100), "carreau"), "vert": ((26, 66, 48), "carreau"),
            "tech": ((24, 32, 58), "carreau"), "pierre": ((78, 74, 90), "pierre"), "seuil": ((92, 62, 40), "bois")}


def _sa_sol_case(z, c, r, nom):
    base, genre = _SA_SOLS[nom]
    T = SA_T
    x, y = c * T, r * T
    v = ((c * 7 + r * 13) % 5 - 2) * 3
    col = tuple(max(0, min(255, k + v)) for k in base)
    ombre = tuple(int(k * 0.7) for k in col)
    _sa_r(z, _L_SOL2, col, x, y, T, T)
    if genre == "bois":
        _sa_r(z, _L_SOL2, ombre, x, y + 21, T, 2)
        _sa_r(z, _L_SOL2, ombre, x, y + 42, T, 2)
        _sa_r(z, _L_SOL2, ombre, x + (20 if (r + c) % 2 else 44), y + 21 * ((c + r) % 3), 2, 21)
    elif genre == "carreau":
        _sa_r(z, _L_SOL2, ombre, x, y, T, 2)
        _sa_r(z, _L_SOL2, ombre, x, y, 2, T)
    else:
        _sa_r(z, _L_SOL2, ombre, x, y, T, 2)
        _sa_r(z, _L_SOL2, ombre, x, y, 2, T)
        _sa_r(z, _L_SOL2, ombre, x + 28, y + 28, 8, 8)


def _sa_mur_case(z, g, c, r):
    T = SA_T
    x, y = c * T, r * T

    def vide(cc, rr):
        return not (0 <= rr < z["rows"] and 0 <= cc < z["cols"] and g[rr][cc] == 2)
    _sa_r(z, _L_OBJ, _SA_MUR, x, y, T, T)
    if vide(c, r - 1):
        _sa_r(z, _L_OBJ, _SA_MUR_H, x, y, T, 10)
    if vide(c - 1, r):
        _sa_r(z, _L_OBJ, _SA_MUR_H, x, y, 6, T)
    if vide(c + 1, r):
        _sa_r(z, _L_OBJ, _SA_MUR_H, x + T - 6, y, 6, T)
    if vide(c, r + 1):
        _sa_r(z, _L_OBJ, _SA_OR, x, y + T - 9, T, 5)
        _sa_r(z, _L_OBJ, (20, 12, 8), x, y + T - 4, T, 4)
        if r + 1 < z["rows"] and g[r + 1][c] != 0:
            _sa_r(z, _L_OMBRE, (8, 6, 12), x, y + T, T, 16)


def _sa_tapis(z, c0, r0, c1, r1, col, bord=_SA_OR):
    T = SA_T
    _sa_r(z, _L_SURF, bord, c0 * T, r0 * T, (c1 - c0) * T, (r1 - r0) * T, 10)
    _sa_r(z, _L_SURF, col, c0 * T + 6, r0 * T + 6, (c1 - c0) * T - 12, (r1 - r0) * T - 12, 8)
    _sa_r(z, _L_SURF, tuple(min(255, int(k * 1.25)) for k in col), c0 * T + 16, r0 * T + 16, (c1 - c0) * T - 32, (r1 - r0) * T - 32, 6)


def _sa_table(z, c, r, w, h, nappe=None, assiettes=0):
    T = SA_T
    x, y, ww, hh = c * T, r * T, w * T, h * T
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 8, y + 10, ww, hh, 12)
    _sa_r(z, _L_OBJ, (136, 92, 58), x, y, ww, hh, 12)
    _sa_r(z, _L_OBJ, nappe or (104, 68, 40), x + 6, y + 6, ww - 12, hh - 12, 8)
    for i in range(assiettes):
        px = x + ww * (i + 0.5) / assiettes
        _sa_c(z, _L_OBJ, (236, 236, 242), px, y + hh * 0.3, 11)
        _sa_c(z, _L_OBJ, (236, 236, 242), px, y + hh * 0.72, 11)
    _sa_solide_r(z, x, y, ww, hh)


def _sa_chaises(z, c, r, w, h):
    T = SA_T
    for i in range(int(w * 2)):
        px = c * T + 18 + i * 32
        _sa_r(z, _L_OBJ, (80, 52, 32), px, r * T - 30, 26, 24, 6)
        _sa_r(z, _L_OBJ, (80, 52, 32), px, (r + h) * T + 6, 26, 24, 6)


def _sa_canape(z, c, r, w, h, col=(150, 30, 40)):
    T = SA_T
    x, y, ww, hh = c * T, r * T, w * T, h * T
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 6, y + 8, ww, hh, 14)
    _sa_r(z, _L_OBJ, tuple(int(k * 0.7) for k in col), x, y, ww, hh, 14)
    _sa_r(z, _L_OBJ, col, x + 6, y + 6, ww - 12, hh - 12, 12)
    n = max(1, int(ww // 70))
    for i in range(n):
        _sa_r(z, _L_OBJ, tuple(min(255, int(k * 1.3)) for k in col), x + 12 + i * (ww - 24) / n, y + hh * 0.3, (ww - 24) / n - 6, hh * 0.55, 10)
    _sa_solide_r(z, x, y, ww, hh)


def _sa_etagere(z, rng, x, y, w):
    _sa_r(z, _L_OBJ, (74, 46, 28), x, y, w, 44)
    _sa_r(z, _L_OBJ, (34, 20, 14), x + 4, y + 4, w - 8, 36)
    bx = x + 6
    while bx < x + w - 14:
        bw = rng.randint(7, 12)
        bh = rng.randint(22, 34)
        _sa_r(z, _L_OBJ, rng.choice([(180, 50, 50), (50, 110, 170), (210, 170, 60), (70, 140, 90), (140, 70, 160)]), bx, y + 38 - bh, bw, bh)
        bx += bw + 2
    _sa_solide_r(z, x, y, w, 44)


def _sa_fontaine(z, x, y, r):
    _sa_e(z, _L_OMBRE, _SA_OMBRE, x - r, y - r * 0.6, r * 2 + 12, r * 1.6)
    _sa_c(z, _L_OBJ, (96, 90, 108), x, y, r)
    _sa_c(z, _L_OBJ, (160, 154, 172), x, y, r, 5)
    _sa_c(z, _L_OBJ, (30, 104, 186), x, y, r * 0.8)
    _sa_c(z, _L_OBJ, (80, 160, 230), x, y, r * 0.5, 3)
    _sa_c(z, _L_HAUT, (190, 230, 255), x, y, r * 0.16)
    _sa_g(z, (30, 120, 190), x, y, int(r * 2.6))
    _sa_solide_c(z, x, y, r)


def _sa_lit_pere_noel(z, x, y):
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 10, y + 12, 256, 192, 16)
    _sa_r(z, _L_OBJ, (92, 58, 34), x, y, 256, 192, 16)
    _sa_r(z, _L_OBJ, (240, 236, 230), x + 10, y + 10, 236, 172, 12)
    for px in (x + 24, x + 140):
        _sa_r(z, _L_OBJ, (255, 255, 255), px, y + 22, 92, 50, 14)
        _sa_r(z, _L_OBJ, (200, 202, 214), px, y + 66, 92, 6, 3)
    _sa_r(z, _L_OBJ, (190, 35, 45), x + 10, y + 92, 236, 90, 10)
    _sa_r(z, _L_OBJ, (250, 250, 250), x + 10, y + 84, 236, 16, 8)
    _sa_r(z, _L_OBJ, _SA_OR, x + 10, y + 160, 236, 6)
    for k in range(6):
        _sa_p(z, _L_OBJ, (150, 22, 34), [(x + 30 + k * 36, y + 120), (x + 48 + k * 36, y + 104), (x + 66 + k * 36, y + 120), (x + 48 + k * 36, y + 136)])
    hx, hy = x + 128, y + 62
    _sa_c(z, _L_OBJ, (242, 200, 165), hx, hy, 26)
    _sa_e(z, _L_OBJ, (200, 35, 45), hx - 30, hy - 40, 60, 36)
    _sa_c(z, _L_OBJ, (255, 255, 255), hx + 32, hy - 36, 10)
    _sa_r(z, _L_OBJ, (250, 250, 250), hx - 28, hy - 8, 56, 12, 6)
    _sa_e(z, _L_OBJ, (255, 255, 255), hx - 32, hy + 8, 64, 48)
    _sa_l(z, _L_OBJ, (70, 46, 36), hx - 12, hy - 2, hx - 4, hy - 2, 3)
    _sa_l(z, _L_OBJ, (70, 46, 36), hx + 4, hy - 2, hx + 12, hy - 2, 3)
    _sa_solide_r(z, x, y, 256, 192)
    _sa_g(z, (120, 150, 255), x + 150, y + 30, 150)


def _sa_traineau(z, x, y):
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 10, y + 14, 256, 120, 40)
    _sa_l(z, _L_OBJ, (190, 192, 204), x - 10, y + 128, x + 260, y + 128, 7)
    _sa_l(z, _L_OBJ, (190, 192, 204), x - 10, y + 128, x - 24, y + 100, 6)
    _sa_r(z, _L_OBJ, (190, 35, 45), x, y, 250, 112, 44)
    _sa_r(z, _L_OBJ, (140, 22, 34), x + 22, y + 20, 206, 70, 30)
    _sa_r(z, _L_OBJ, _SA_OR, x, y, 250, 9, 4)
    _sa_r(z, _L_OBJ, _SA_OR, x + 4, y + 100, 242, 8, 4)
    for k in range(4):
        _sa_c(z, _L_OBJ, _SA_AMPOULES[k], x + 40 + k * 56, y + 56, 8)
    _sa_g(z, (200, 120, 60), x + 125, y + 56, 190)
    _sa_solide_r(z, x, y, 250, 130)


def _sa_renne(z, x, y):
    _sa_e(z, _L_OMBRE, _SA_OMBRE, x - 40, y + 14, 80, 30)
    _sa_e(z, _L_OBJ, (120, 76, 46), x - 40, y - 22, 80, 46)
    _sa_c(z, _L_OBJ, (136, 88, 54), x + 46, y - 14, 17)
    _sa_c(z, _L_OBJ, (230, 40, 50), x + 62, y - 12, 6)
    for dx in (-12, 12):
        _sa_l(z, _L_OBJ, (200, 176, 130), x + 44 + dx, y - 28, x + 38 + dx * 2, y - 56, 4)
        _sa_l(z, _L_OBJ, (200, 176, 130), x + 38 + dx * 2, y - 56, x + 28 + dx * 2, y - 66, 3)
    _sa_solide_c(z, x, y, 36)


def _sa_ecran(z, x, y, w, h, col=(0, 235, 255)):
    _sa_r(z, _L_OBJ, (20, 24, 40), x, y, w, h, 4)
    _sa_r(z, _L_OBJ, tuple(int(k * 0.5) for k in col), x + 4, y + 4, w - 8, h - 8, 3)
    for i in range(3):
        _sa_r(z, _L_OBJ, col, x + 8, y + 9 + i * 8, (w - 16) * (0.4 + 0.2 * i), 3)
    _sa_g(z, tuple(int(k * 0.45) for k in col), x + w / 2, y + h, 90)


# ---------- la maison du Père Noël (grande propriété : jardin gardé + manoir de 31 pièces) ----------
_SA_CB = [18, 30, 42, 50, 62, 70, 82, 94]          # colonnes des murs
_SA_RB = [7, 15, 21, 25, 31, 38]                   # rangées des murs
# (nom, colonne gauche, colonne droite, rangée haut, rangée bas, sol, thème)
_SA_PIECES = [
    ("Atelier des lutins", 0, 1, 0, 1, "bois_f", "atelier"), ("Salle des jouets", 1, 2, 0, 1, "bois", "jouets"),
    ("Bibliothèque", 2, 3, 0, 1, "bois_f", "biblio"), ("Salon d'hiver", 3, 4, 0, 1, "bois", "salon"),
    ("Garde-robe", 4, 5, 0, 1, "bois", "garderobe"), ("Chambre du Père Noël", 5, 6, 0, 1, "bois", "suite"),
    ("Salle des cadeaux", 6, 7, 0, 1, "bois_f", "coffre"),
    ("Laboratoire", 0, 1, 1, 2, "bleu", "labo"), ("Salle à manger", 1, 2, 1, 2, "bois", "manger"),
    ("Salon de la cheminée", 2, 3, 1, 2, "bois_f", "cheminee"), ("Grande galerie", 3, 4, 1, 2, "bois", "galerie"),
    ("Chambre d'amis", 4, 5, 1, 2, "bois", "chambre"), ("Antichambre", 5, 6, 1, 2, "bois", "antichambre"),
    ("Salle de sécurité", 6, 7, 1, 2, "tech", "securite"),
    ("Couloir ouest", 0, 2, 2, 3, "bois_f", "couloir"), ("Grand couloir", 2, 5, 2, 3, "bois_f", "couloir"), ("Couloir est", 5, 7, 2, 3, "bois_f", "couloir"),
    ("Cuisine", 0, 1, 3, 4, "clair", "cuisine"), ("Cellier", 1, 2, 3, 4, "bois_f", "cellier"), ("Petit salon", 2, 3, 3, 4, "bois", "repos"),
    ("Grand hall", 3, 4, 3, 4, "bois", "hall"), ("Salle de jeux", 4, 5, 3, 4, "vert", "jeux"), ("Gymnase", 5, 6, 3, 4, "clair", "gym"),
    ("Salle technique", 6, 7, 3, 4, "tech", "tech"),
    ("Chambre bleue", 0, 1, 4, 5, "bleu", "chambre"), ("Bureau", 1, 2, 4, 5, "bois_f", "bureau"), ("Vestiaire", 2, 3, 4, 5, "pierre", "vestiaire"),
    ("Vestibule d'entrée", 3, 4, 4, 5, "pierre", "vestibule"), ("Salle des trophées", 4, 5, 4, 5, "pierre", "trophees"),
    ("Serre intérieure", 5, 6, 4, 5, "vert", "serre"), ("Salle de repos", 6, 7, 4, 5, "bois", "repos")]
# portes verticales (mur n°, bande, décalage) et horizontales (mur n°, colonne, décalage) : on peut contourner, se perdre, mais tout est relié
_SA_PORTES_V = [(1, 0, 2), (2, 0, 4), (3, 0, 2), (4, 0, 4), (5, 0, 2), (6, 0, 3),
                (1, 1, 1), (2, 1, 2), (3, 1, 1), (4, 1, 2), (5, 1, 1), (6, 1, 2),
                (2, 2, 0), (5, 2, 1),
                (1, 3, 1), (2, 3, 2), (3, 3, 1), (4, 3, 2), (5, 3, 1), (6, 3, 2),
                (1, 4, 2), (2, 4, 1), (3, 4, 2), (4, 4, 2), (5, 4, 1), (6, 4, 3)]
_SA_PORTES_H = [(1, 0, 4), (1, 1, 5), (1, 2, 2), (1, 3, 4), (1, 5, 4), (1, 6, 5),
                (2, 0, 3), (2, 1, 6), (2, 2, 2), (2, 3, 4), (2, 4, 2), (2, 5, 4), (2, 6, 6),
                (3, 0, 6), (3, 1, 3), (3, 2, 3), (3, 3, 2), (3, 4, 3), (3, 5, 5), (3, 6, 2),
                (4, 0, 2), (4, 1, 7), (4, 2, 2), (4, 3, 2), (4, 3, 6), (4, 4, 3), (4, 5, 4), (4, 6, 6)]


def _sa_haie(z, c, r, w, h):
    T = SA_T
    x, y, ww, hh = c * T, r * T, w * T, h * T
    _sa_r(z, _L_OMBRE, (60, 74, 112), x + 6, y + 12, ww, hh, 18)
    _sa_r(z, _L_OBJ, (20, 70, 44), x, y, ww, hh, 18)
    _sa_r(z, _L_OBJ, (34, 100, 60), x + 4, y + 2, ww - 8, hh * 0.5, 14)
    _sa_r(z, _L_OBJ, (170, 186, 228), x + 8, y + 2, ww - 16, 10, 5)
    for i in range(int(max(ww, hh) // 70)):
        px, py = (x + 40 + i * 70, y + hh / 2) if ww >= hh else (x + ww / 2, y + 40 + i * 70)
        _sa_c(z, _L_OBJ, _SA_AMPOULES[i % 4], px, py, 4)
    _sa_solide_r(z, x, y, ww, hh)


def _sa_tour(z, x, y):
    _sa_r(z, _L_OMBRE, (60, 74, 112), x - 38, y - 24, 90, 90, 12)
    _sa_r(z, _L_OBJ, (96, 90, 108), x - 40, y - 40, 80, 80, 10)
    _sa_r(z, _L_OBJ, (130, 124, 144), x - 40, y - 40, 80, 14, 6)
    _sa_p(z, _L_HAUT, (140, 34, 46), [(x, y - 92), (x - 52, y - 26), (x + 52, y - 26)])
    _sa_p(z, _L_HAUT, (178, 192, 232), [(x, y - 92), (x - 22, y - 62), (x + 22, y - 62)])
    _sa_r(z, _L_OBJ, (255, 214, 140), x - 9, y - 12, 18, 24, 4)
    _sa_g(z, (255, 214, 150), x, y - 10, 230)
    _sa_solide_r(z, x - 40, y - 40, 80, 80)


def _sa_cabane(z, c, r, w, h):
    T = SA_T
    x, y, ww, hh = c * T, r * T, w * T, h * T
    _sa_r(z, _L_OMBRE, (60, 74, 112), x + 8, y + 12, ww, hh, 8)
    _sa_r(z, _L_OBJ, (96, 66, 44), x, y, ww, hh, 8)
    _sa_r(z, _L_OBJ, (178, 192, 232), x - 6, y - 8, ww + 12, hh * 0.5, 10)
    _sa_r(z, _L_OBJ, (255, 198, 96), x + 14, y + hh * 0.62, 26, 24)
    _sa_r(z, _L_OBJ, (100, 34, 38), x + ww - 46, y + hh * 0.55, 30, hh * 0.45, 4)
    _sa_g(z, (255, 190, 100), x + 27, y + hh * 0.7, 120)
    _sa_solide_r(z, x, y, ww, hh)


def _sa_statue(z, x, y):
    _sa_e(z, _L_OMBRE, (60, 74, 112), x - 22, y + 4, 44, 16)
    _sa_r(z, _L_OBJ, (120, 114, 132), x - 18, y - 6, 36, 26, 4)
    _sa_c(z, _L_OBJ, (170, 166, 182), x, y - 22, 14)
    _sa_r(z, _L_OBJ, (150, 146, 162), x - 10, y - 12, 20, 12, 3)
    _sa_solide_c(z, x, y, 22)


def _sa_build_maison():
    z = _sa_zone("maison", 112, 68, _SA_NEIGE)
    T = SA_T
    W, H = z["w"], z["h"]
    rng = random.Random(1225)
    cols, rows = z["cols"], z["rows"]
    for _ in range(420):
        w = rng.uniform(70, 260)
        _sa_e(z, _L_SOL, rng.choice((_SA_NEIGE_CL, _SA_NEIGE_OM)), rng.uniform(0, W), rng.uniform(0, H), w, w * rng.uniform(0.25, 0.5))
    # ----- plan de la maison : 0 = dehors, 1 = sol, 2 = mur -----
    g = [[0] * cols for _ in range(rows)]
    sols = [[None] * cols for _ in range(rows)]
    pieces = []
    for (nom, i0, i1, j0, j1, sol, theme) in _SA_PIECES:
        c0, c1, r0, r1 = _SA_CB[i0], _SA_CB[i1] + 1, _SA_RB[j0], _SA_RB[j1] + 1
        pieces.append((nom, c0, r0, c1, r1, sol, theme))
        for r in range(r0, r1):
            for c in range(c0, c1):
                if g[r][c] == 0:
                    g[r][c] = 2
    for (nom, c0, r0, c1, r1, sol, theme) in pieces:
        for r in range(r0 + 1, r1 - 1):
            for c in range(c0 + 1, c1 - 1):
                g[r][c] = 1
                sols[r][c] = sol
    portes = [(_SA_CB[b], _SA_RB[j] + 1 + k, 1, 2) for (b, j, k) in _SA_PORTES_V]
    portes += [(_SA_CB[i] + 1 + k, _SA_RB[m], 2, 1) for (m, i, k) in _SA_PORTES_H]
    portes.append((_SA_CB[3] + 4, _SA_RB[5], 4, 1))                     # la grande porte d'entrée
    portes.append((_SA_CB[7], _SA_RB[2] + 2, 1, 2))                     # la porte de secours (fermée jusqu'au dernier cadeau)
    for (c0, r0, w, h) in portes:
        for r in range(r0, r0 + h):
            for c in range(c0, c0 + w):
                g[r][c] = 1
                sols[r][c] = "seuil"
    z["grille"] = g
    z["pieces"] = [(p[0], p[1], p[2], p[3], p[4]) for p in pieces]
    for r in range(rows):
        for c in range(cols):
            if g[r][c] == 1:
                _sa_sol_case(z, c, r, sols[r][c])
    for r in range(rows):
        for c in range(cols):
            if g[r][c] == 2:
                _sa_mur_case(z, g, c, r)
        c = 0
        while c < cols:
            if g[r][c] == 2:
                c2 = c
                while c2 < cols and g[r][c2] == 2:
                    c2 += 1
                _sa_solide_r(z, c * T, r * T, (c2 - c) * T, T)
                c = c2
            else:
                c += 1
    # ----- fin de la mission : porte de secours et traîneau garé dans le jardin est -----
    dc, dr = _SA_CB[7], _SA_RB[2] + 2
    z["porte_secours"] = {"rect": (dc * T, dr * T, (dc + 1) * T, (dr + 2) * T), "ouverte": False}
    z["rects"].append(z["porte_secours"]["rect"])
    trx, try_ = 99.0 * T, 20.2 * T
    z["traineau"] = {"x": trx, "y": try_, "zone": (trx - 90, try_ - 60, trx + 470, try_ + 260)}
    _sa_solide_r(z, trx + 30, try_ + 112, 300, 96)
    for (rx_, ry_) in ((trx + 400, try_ + 160), (trx + 520, try_ + 150)):
        _sa_solide_c(z, rx_, ry_, 34)
    z["respawn_fuite"] = (92.5 * T, 23.5 * T)
    # ----- le grand jardin gardé -----
    gx0, gx1, gy0, gy1 = 3 * T, 109 * T, 2 * T, 64 * T
    _sa_r(z, _L_SOL2, (84, 78, 96), 54 * T, 39 * T, 4 * T, 25 * T)
    _sa_r(z, _L_SURF, (140, 32, 46), 55 * T, 39 * T, 2 * T, 25 * T)
    _sa_r(z, _L_SURF, _SA_OR, 55 * T, 39 * T, 5, 25 * T)
    _sa_r(z, _L_SURF, _SA_OR, 57 * T - 5, 39 * T, 5, 25 * T)
    _sa_c(z, _L_SOL2, (84, 78, 96), 56 * T, 52 * T, 9 * T)
    _sa_c(z, _L_SOL2, (70, 66, 86), 56 * T, 52 * T, 8.2 * T)
    _sa_fontaine(z, 56 * T, 52 * T, 2.6 * T)
    for (sx, sy) in ((49, 47), (63, 47), (49, 57), (63, 57)):
        _sa_statue(z, sx * T, sy * T)
    for ly in (41, 45, 49, 58, 61):
        _sa_lampe(z, 53.3 * T, ly * T)
        _sa_lampe(z, 58.7 * T, ly * T)
    for (px, py) in ((53 * T, 38.4 * T), (59 * T, 38.4 * T)):                 # lanternes du perron
        _sa_r(z, _L_OMBRE, _SA_OMBRE, px - 14, py - 8, 36, 46)
        _sa_r(z, _L_HAUT, (104, 94, 112), px - 14, py - 26, 28, 50, 5)
        _sa_c(z, _L_HAUT, (255, 226, 150), px, py - 32, 8)
        _sa_g(z, (255, 190, 100), px, py - 32, 170)
    haies = [(8, 42, 14, 1), (26, 42, 12, 1), (74, 42, 12, 1), (90, 42, 14, 1), (8, 50, 10, 1), (94, 50, 10, 1), (22, 56, 16, 1), (74, 56, 16, 1),
             (22, 44, 1, 6), (90, 44, 1, 6), (40, 47, 1, 6), (72, 47, 1, 6), (30, 40, 8, 1), (74, 40, 8, 1), (12, 58, 8, 1), (92, 58, 8, 1)]
    for (c, r, w, h) in haies:
        _sa_haie(z, c, r, w, h)
    tours = [(51, 61), (61, 61), (14, 60), (98, 60), (10, 46), (102, 46), (30, 47), (82, 47), (46, 41), (66, 41)]
    for (c, r) in tours:
        _sa_tour(z, c * T, r * T)
    for (c, r, w, h) in ((34, 51, 3, 3), (75, 51, 3, 3), (12, 53, 3, 3), (97, 53, 3, 3)):
        _sa_cabane(z, c, r, w, h)
    for (bc0, br0, bc1, br1, st, ens) in ((5, 11, 15, 19, 3, "SERRE"), (5, 24, 15, 32, 2, "GARAGE"), (97, 11, 107, 19, 1, "ÉCURIES"), (97, 24, 107, 32, 4, "ATELIER")):
        _sa_batiment(z, rng, bc0, br0, bc1, br1, st, ens)
    for (sx, sy) in ((48, 60), (64, 60), (40, 40), (72, 40), (12, 38), (100, 38), (28, 61), (84, 61)):
        _sa_bonhomme(z, sx * T, sy * T)
    # ----- la très grande clôture -----
    for (a, b, yy) in ((gx0, gx1, gy0), (gx0, 54 * T, gy1), (58 * T, gx1, gy1)):
        _sa_r(z, _L_OBJ, (96, 66, 44), a, yy - 6, b - a, 12)
        for k in range(int((b - a) // 32)):
            _sa_r(z, _L_OBJ, (130, 92, 60), a + k * 32 + 8, yy - 20, 12, 30)
        _sa_solide_r(z, a, yy - 8, b - a, 16)
    for xx in (gx0, gx1):
        _sa_r(z, _L_OBJ, (96, 66, 44), xx - 6, gy0, 12, gy1 - gy0)
        for k in range(int((gy1 - gy0) // 32)):
            _sa_r(z, _L_OBJ, (130, 92, 60), xx - 12, gy0 + k * 32 + 8, 24, 12)
        _sa_solide_r(z, xx - 8, gy0, 16, gy1 - gy0)
    for sx in range(int(gx0), int(gx1) - 300, 320):
        _sa_guirlande(z, sx, gy0 - 14, sx + 320, gy0 - 14, 24, 10, 6)
    for sx in range(int(gx0), int(54 * T) - 300, 320):
        _sa_guirlande(z, sx, gy1 - 14, sx + 320, gy1 - 14, 24, 10, 6)
    for sx in range(int(58 * T), int(gx1) - 300, 320):
        _sa_guirlande(z, sx, gy1 - 14, sx + 320, gy1 - 14, 24, 10, 6)
    for (px, py) in ((gx0, gy0), (gx1, gy0), (gx0, gy1), (gx1, gy1), (54 * T, gy1), (58 * T, gy1)):
        _sa_r(z, _L_OMBRE, _SA_OMBRE, px - 18, py - 8, 52, 52)
        _sa_r(z, _L_HAUT, (104, 94, 112), px - 22, py - 38, 44, 58, 6)
        _sa_r(z, _L_HAUT, (150, 138, 160), px - 22, py - 38, 44, 10, 4)
        _sa_c(z, _L_HAUT, (255, 226, 150), px, py - 48, 9)
        _sa_g(z, (255, 190, 100), px, py - 48, 170)
    _sa_c(z, _L_HAUT, (30, 110, 56), 56 * T, gy1 - 40, 22, 4)
    _sa_c(z, _L_HAUT, (220, 40, 50), 56 * T, gy1 - 22, 7)
    # ----- arbres du jardin et de la forêt autour -----
    inter = [(94.2 * T, 18.5 * T, 108 * T, 25 * T), (18 * T, 7 * T, 95 * T, 39 * T), (53 * T, 39 * T, 59 * T, H), (46 * T, 43 * T, 66 * T, 61 * T), (4 * T, 9 * T, 17 * T, 34 * T), (96 * T, 9 * T, 108 * T, 34 * T)]
    for (c, r, w, h) in haies:
        inter.append((c * T, r * T, (c + w) * T, (r + h) * T))
    for (c, r) in tours:
        inter.append((c * T - 50, r * T - 100, c * T + 50, r * T + 50))
    for (c, r, w, h) in ((34, 51, 3, 3), (75, 51, 3, 3), (12, 53, 3, 3), (97, 53, 3, 3)):
        inter.append((c * T, r * T, (c + w) * T, (r + h) * T))
    for (sx, sy) in ((48, 60), (64, 60), (40, 40), (72, 40), (12, 38), (100, 38), (28, 61), (84, 61)):
        inter.append((sx * T - 30, sy * T - 40, sx * T + 30, sy * T + 20))
    _sa_semer_sapins(z, rng, (4 * T, 3 * T, 108 * T, 7 * T), 26, inter)
    _sa_semer_sapins(z, rng, (4 * T, 7 * T, 18 * T, 62 * T), 40, inter)
    _sa_semer_sapins(z, rng, (95 * T, 7 * T, 108 * T, 62 * T), 40, inter)
    _sa_semer_sapins(z, rng, (18 * T, 39 * T, 95 * T, 63 * T), 70, inter)
    ext = [(0, 1.7 * T, 110 * T, 66 * T), (53 * T, 63 * T, 59 * T, H)]
    _sa_semer_sapins(z, rng, (0, 0, W, 1.2 * T), 30, ext, (1.0, 1.5))
    _sa_semer_sapins(z, rng, (0, 0, 2.2 * T, H), 40, ext, (1.0, 1.5))
    _sa_semer_sapins(z, rng, (109.8 * T, 0, W, H), 40, ext, (1.0, 1.5))
    _sa_semer_sapins(z, rng, (0, 65 * T, 53 * T, H), 18, ext, (1.0, 1.5))
    _sa_semer_sapins(z, rng, (59 * T, 65 * T, W, H), 18, ext, (1.0, 1.5))
    # ----- les pièces (meubles) : jamais dans le passage des portes -----
    mask = set()                                                            # une case libre autour de chaque porte : le passage est toujours assuré
    for (c0, r0, w, h) in portes:
        for dc in range(-1, w + 1):
            for dr in range(-1, h + 1):
                mask.add((c0 + dc, r0 + dr))
    for (nom, c0, r0, c1, r1, sol, theme) in pieces:
        _sa_decor_piece(z, rng, mask, theme, c0 + 1, r0 + 1, c1 - 1, r1 - 1)
    z["spawn"] = (56 * T, 62.2 * T)
    z["sorties"].append({"rect": (54 * T, 64.0 * T, 58 * T, 65.6 * T), "vers": "quartier", "arrivee": "retour"})
    return z


# ---------- décoration des pièces, par thème (les meubles évitent toujours les portes) ----------
def _sa_lit(z, x, y, col):
    _sa_r(z, _L_OMBRE, _SA_OMBRE, x + 8, y + 10, 154, 192, 12)
    _sa_r(z, _L_OBJ, (92, 58, 34), x, y, 154, 192, 12)
    _sa_r(z, _L_OBJ, (236, 232, 226), x + 8, y + 8, 138, 176, 8)
    _sa_r(z, _L_OBJ, (255, 255, 255), x + 18, y + 16, 118, 40, 10)
    _sa_r(z, _L_OBJ, col, x + 8, y + 70, 138, 114, 8)
    _sa_r(z, _L_OBJ, _SA_OR, x + 8, y + 170, 138, 5)
    _sa_solide_r(z, x, y, 154, 192)


def _sa_decor_piece(z, rng, mask, theme, ix0, iy0, ix1, iy1):
    T = SA_T
    w, h = ix1 - ix0, iy1 - iy0
    cx, cy = (ix0 + ix1) / 2.0, (iy0 + iy1) / 2.0
    ROUGE, VERT, BLEU = (128, 26, 38), (26, 84, 56), (40, 70, 140)

    def ok(c0, r0, c1, r1):
        for c in range(int(c0), int(math.ceil(c1))):
            for r in range(int(r0), int(math.ceil(r1))):
                if (c, r) in mask:
                    return False
        return True

    def etageres(larg=2):
        for c in range(int(ix0), int(ix1) - larg + 1, larg):
            if ok(c, iy0, c + larg, iy0 + 1):
                _sa_etagere(z, rng, c * T + 4, iy0 * T + 4, larg * T - 8)

    def rangee(couleur, haut=70, larg=2, ligne=True):
        for c in range(int(ix0), int(ix1) - larg + 1, larg):
            if ok(c, iy0, c + larg, iy0 + 1):
                _sa_r(z, _L_OBJ, couleur, c * T + 6, iy0 * T + 4, larg * T - 12, haut, 6)
                if ligne:
                    _sa_r(z, _L_OBJ, _SA_OR, c * T + larg * T / 2 - 2, iy0 * T + 4, 3, haut)
                _sa_solide_r(z, c * T + 6, iy0 * T + 4, larg * T - 12, haut)

    def ecrans(n, col=(0, 235, 255)):
        for i in range(n):
            c = ix0 + 0.6 + i * 2.2
            if c + 1.4 < ix1 and ok(c, iy0, c + 1.4, iy0 + 1):
                _sa_ecran(z, c * T, iy0 * T + 6, 78, 50, col if i % 3 != 1 else (255, 40, 200))
                _sa_solide_r(z, c * T, iy0 * T + 6, 78, 50)

    def sapins_coins(s=0.7):
        for (x, y) in ((ix0 + 0.7, iy1 - 0.7), (ix1 - 0.7, iy1 - 0.7)):
            if ok(x - 0.6, y - 0.6, x + 0.6, y + 0.6):
                _sa_sapin(z, x * T, y * T, s, True, True, rng)

    def lampes_coins():
        for (x, y) in ((ix0 + 0.5, iy0 + 0.6), (ix1 - 0.5, iy0 + 0.6), (ix0 + 0.5, iy1 - 0.5), (ix1 - 0.5, iy1 - 0.5)):
            if ok(x - 0.5, y - 0.5, x + 0.5, y + 0.5):
                _sa_lampe(z, x * T, y * T, (255, 196, 110), 120)

    def table_centre(tw, th, nappe=None, ass=0, chaises=True):
        if tw > w - 1 or th > h - 1:
            return
        for ddx, ddy in ((0, 0), (-2, 0), (2, 0), (-3, 0), (3, 0), (0, -0.5), (0, 0.5), (-2, 0.5), (2, -0.5), (-3, 0.5), (3, -0.5)):
            c, r = cx - tw / 2.0 + ddx, cy - th / 2.0 + ddy
            if c < ix0 + 0.3 or c + tw > ix1 - 0.3 or r < iy0 + 0.2 or r + th > iy1 - 0.2:
                continue
            if ok(c, r, c + tw, r + th):
                _sa_table(z, c, r, tw, th, nappe, ass)
                if chaises and th + 1.4 < h:
                    _sa_chaises(z, c, r, tw, th)
                return

    def tapis(wd, hd, col):
        wd, hd = min(wd, w - 0.6), min(hd, h - 0.6)
        _sa_tapis(z, cx - wd / 2, cy - hd / 2, cx + wd / 2, cy + hd / 2, col)

    def canape(c, r, tw, th, col=(150, 30, 40)):
        for ddx, ddy in ((0, 0), (-2, 0), (2, 0), (-3, 0), (3, 0), (0, 0.6), (0, -0.6), (-2, 0.6), (2, -0.6)):
            a, b = c + ddx, r + ddy
            if a < ix0 or a + tw > ix1 or b < iy0 or b + th > iy1:
                continue
            if ok(a, b, a + tw, b + th):
                _sa_canape(z, a, b, tw, th, col)
                return

    def tas(c, r, n, etale=42):
        if ok(c - 1, r - 1, c + 1, r + 1):
            _sa_tas_cadeaux(z, rng, c * T, r * T, n, etale)

    cold = theme in ("labo", "securite", "tech")
    vert = theme in ("jeux", "serre")
    col_amb = (0, 110, 150) if cold else ((50, 130, 90) if vert else (150, 108, 64))
    if theme == "couloir":
        for x in range(int(ix0) + 4, int(ix1) - 2, 9):
            _sa_g(z, (150, 108, 64), x * T, cy * T, 170)
    else:
        _sa_g(z, col_amb, cx * T, cy * T, min(300, max(w, h) * T * 0.6))

    if theme == "atelier":
        etageres()
        table_centre(4, 1.6, (60, 90, 60))
        tas(ix0 + 1.6, iy1 - 1.3, 5)
    elif theme == "jouets":
        etageres()
        tapis(6, 3, BLEU)
        tas(ix0 + 1.5, iy1 - 1.3, 7)
        tas(ix1 - 1.5, iy1 - 1.3, 6)
        sapins_coins()
    elif theme == "biblio":
        etageres()
        tapis(6, 3, BLEU)
        table_centre(3, 1.4, (70, 50, 90))
    elif theme in ("salon", "cheminee"):
        tapis(6, 3.4, VERT)
        if ok(cx - 1.3, iy0, cx + 1.3, iy0 + 1):
            _sa_r(z, _L_OBJ, (66, 60, 68), (cx - 1.3) * T, iy0 * T + 6, 2.6 * T, 56)
            _sa_r(z, _L_OBJ, (20, 12, 10), (cx - 1.0) * T, iy0 * T + 22, 2.0 * T, 38)
            _sa_solide_r(z, (cx - 1.3) * T, iy0 * T + 6, 2.6 * T, 56)
            _sa_g(z, (200, 100, 40), cx * T, (iy0 + 1.2) * T, 170)
        canape(cx - 1.8, cy - 0.2, 3.6, 1.0)
        canape(cx - 1.8, cy + 1.2, 3.6, 0.9)
        sapins_coins()
    elif theme == "garderobe":
        rangee((88, 56, 34), 78)
        tapis(5, 2.4, (90, 30, 60))
    elif theme == "labo":
        ecrans(4)
        _sa_c(z, _L_OBJ, (30, 50, 96), cx * T, cy * T + 20, 70)
        _sa_c(z, _L_OBJ, (0, 200, 235), cx * T, cy * T + 20, 70, 4)
        _sa_c(z, _L_OBJ, (0, 235, 255), cx * T, cy * T + 20, 20)
        _sa_solide_c(z, cx * T, cy * T + 20, 70)
        _sa_g(z, (0, 150, 180), cx * T, cy * T + 20, 230)
    elif theme == "manger":
        tapis(7, 3, ROUGE)
        table_centre(5.4, 1.8, (150, 36, 44), 6)
    elif theme == "galerie":
        for c in range(int(ix0) + 1, int(ix1) - 2, 3):
            _sa_r(z, _L_OBJ, _SA_OR, c * T, iy0 * T + 4, 78, 50, 4)
            _sa_r(z, _L_OBJ, rng.choice([(60, 90, 150), (150, 60, 60), (60, 120, 80), (140, 110, 60)]), c * T + 6, iy0 * T + 10, 66, 38, 3)
        tapis(w - 1.6, 1.8, ROUGE)
        for x in (ix0 + 1.0, ix1 - 1.0):
            if ok(x - 0.7, cy - 0.7, x + 0.7, cy + 0.7):
                _sa_statue(z, x * T, (cy + 0.2) * T)
    elif theme == "chambre":
        if ok(ix0 + 0.4, iy0 + 0.4, ix0 + 3.0, iy0 + 3.6):
            _sa_lit(z, (ix0 + 0.5) * T, (iy0 + 0.5) * T, (60, 90, 170) if rng.random() < 0.5 else (170, 60, 90))
        if ok(ix1 - 2.2, iy0, ix1, iy0 + 1.6):
            _sa_r(z, _L_OBJ, (88, 56, 34), (ix1 - 2.1) * T, iy0 * T + 4, 2.0 * T, 84, 6)
            _sa_r(z, _L_OBJ, _SA_OR, (ix1 - 1.1) * T, iy0 * T + 4, 3, 84)
            _sa_solide_r(z, (ix1 - 2.1) * T, iy0 * T + 4, 2.0 * T, 84)
        tapis(4, 2.6, (90, 40, 70))
    elif theme == "antichambre":
        tapis(w - 3, h - 1.6, (90, 30, 60))
        canape(cx - 3.2, cy - 0.6, 1.3, 1.3, (110, 40, 70))
        canape(cx + 1.9, cy - 0.6, 1.3, 1.3, (110, 40, 70))
        sapins_coins(0.8)
        lampes_coins()
    elif theme == "securite":
        ecrans(5)
        table_centre(3.4, 1.0, (40, 46, 70), 0, False)
    elif theme == "couloir":
        _sa_tapis(z, ix0 + 1, cy - 0.45, ix1 - 1, cy + 0.45, ROUGE)
        for x in range(int(ix0) + 4, int(ix1) - 2, 9):
            if ok(x - 0.5, iy0, x + 0.5, iy0 + 1):
                _sa_lampe(z, x * T, (iy0 + 0.4) * T, (255, 196, 110), 120)
        for x in range(int(ix0) + 8, int(ix1) - 3, 9):
            if ok(x - 0.5, iy0, x + 1.5, iy0 + 1):
                _sa_r(z, _L_OBJ, _SA_OR, x * T, iy0 * T + 6, 70, 46, 4)
                _sa_r(z, _L_OBJ, rng.choice([(60, 90, 150), (150, 60, 60), (60, 120, 80)]), x * T + 6, iy0 * T + 12, 58, 34, 3)
    elif theme == "cuisine":
        for c in range(int(ix0), int(ix1) - 1, 2):
            if ok(c, iy0, c + 2, iy0 + 1):
                _sa_r(z, _L_OBJ, (150, 156, 164), c * T + 4, iy0 * T + 6, 2 * T - 8, 58)
                _sa_r(z, _L_OBJ, (60, 66, 76), c * T + 40, iy0 * T + 16, 40, 30)
                _sa_solide_r(z, c * T + 4, iy0 * T + 6, 2 * T - 8, 58)
        table_centre(3.4, 1.3, (214, 200, 170), 0, False)
    elif theme == "cellier":
        etageres()
        for _ in range(8):
            c, r = rng.uniform(ix0 + 0.5, ix1 - 1.5), rng.uniform(iy0 + 1.2, iy1 - 1.5)
            if ok(c - 0.2, r - 0.2, c + 1.1, r + 1.0):
                _sa_r(z, _L_OBJ, (120, 84, 50), c * T, r * T, 50, 44, 4)
                _sa_r(z, _L_OBJ, (80, 54, 30), c * T, r * T + 18, 50, 4)
                _sa_solide_r(z, c * T, r * T, 50, 44)
    elif theme == "repos":
        tapis(6, 3.4, VERT)
        canape(cx - 1.8, cy - 1.6, 3.6, 1.0, (60, 70, 130))
        canape(cx - 1.8, cy + 0.8, 3.6, 0.9, (60, 70, 130))
        sapins_coins()
    elif theme == "hall":
        tapis(w - 1.5, h - 0.8, ROUGE)
        _sa_grand_sapin(z, cx * T, (cy - 0.2) * T, 0.8, rng)
        lampes_coins()
        sapins_coins(0.8)
    elif theme == "jeux":
        tapis(6.4, 3.6, VERT)
        if ok(cx - 1.8, cy - 1.0, cx + 1.8, cy + 1.0) and w > 5 and h > 4.4:
            _sa_r(z, _L_OBJ, (96, 60, 36), (cx - 1.8) * T, (cy - 1.0) * T, 3.6 * T, 2.0 * T, 12)
            _sa_r(z, _L_OBJ, (20, 110, 70), (cx - 1.8) * T + 10, (cy - 1.0) * T + 10, 3.6 * T - 20, 2.0 * T - 20, 8)
            for (bx, by, col) in ((-0.6, -0.2, (230, 40, 50)), (0.0, 0.2, (240, 240, 250)), (0.6, -0.3, (250, 210, 40))):
                _sa_c(z, _L_OBJ, col, (cx + bx) * T, (cy + by) * T, 8)
            _sa_solide_r(z, (cx - 1.8) * T, (cy - 1.0) * T, 3.6 * T, 2.0 * T)
        canape(cx - 1.8, iy1 - 0.95, 3.6, 0.8)
    elif theme == "gym":
        for i in range(4):
            c = ix0 + 0.6 + i * 1.8
            if c + 1.2 < ix1 and ok(c, iy0, c + 1.3, iy0 + 1.6):
                _sa_r(z, _L_OBJ, (96, 100, 110), c * T, iy0 * T + 6, 70, 100, 6)
                _sa_r(z, _L_OBJ, (30, 34, 44), c * T + 8, iy0 * T + 16, 54, 40, 4)
                _sa_solide_r(z, c * T, iy0 * T + 6, 70, 100)
        if ok(cx - 1.5, iy1 - 1.4, cx + 1.5, iy1 - 0.6):
            _sa_r(z, _L_OBJ, (140, 144, 156), (cx - 1.5) * T, (iy1 - 1.3) * T, 3.0 * T, 40, 6)
            _sa_solide_r(z, (cx - 1.5) * T, (iy1 - 1.3) * T, 3.0 * T, 40)
    elif theme == "tech":
        ecrans(3)
        table_centre(3.4, 1.0, (40, 46, 70), 0, False)
        if ok(ix1 - 1.8, cy - 0.5, ix1, cy + 1.5):
            for i in range(2):
                _sa_r(z, _L_OBJ, (40, 46, 70), (ix1 - 1.7) * T, (cy - 0.4 + i * 1.0) * T, 80, 52, 6)
                _sa_c(z, _L_OBJ, (0, 235, 255) if i else (255, 40, 200), (ix1 - 1.7) * T + 14, (cy - 0.4 + i * 1.0) * T + 14, 3)
                _sa_solide_r(z, (ix1 - 1.7) * T, (cy - 0.4 + i * 1.0) * T, 80, 52)
    elif theme == "bureau":
        etageres()
        if ok(cx - 1.2, cy - 0.5, cx + 1.2, cy + 1.2):
            _sa_table(z, cx - 1.2, cy - 0.5, 2.4, 1.0)
        canape(ix1 - 1.1, iy0 + 1.6, 0.9, 2.2, (60, 70, 130))
        tapis(4.4, 2.6, (40, 40, 80))
    elif theme == "vestiaire":
        rangee((96, 100, 110), 74)
        if ok(cx - 1.5, cy, cx + 1.5, cy + 1.0):
            _sa_r(z, _L_OBJ, (110, 84, 56), (cx - 1.5) * T, cy * T, 3.0 * T, 36, 6)
            _sa_solide_r(z, (cx - 1.5) * T, cy * T, 3.0 * T, 36)
    elif theme == "vestibule":
        _sa_tapis(z, cx - 1.2, iy0 + 0.4, cx + 1.2, iy1, ROUGE)
        lampes_coins()
        sapins_coins(0.8)
    elif theme == "trophees":
        for c in range(int(ix0) + 1, int(ix1) - 2, 3):
            if ok(c, iy0, c + 1.6, iy0 + 1):
                _sa_r(z, _L_OBJ, (80, 100, 140), c * T, iy0 * T + 6, 100, 56, 6)
                _sa_r(z, _L_OBJ, _SA_OR, c * T + 30, iy0 * T + 18, 40, 34, 4)
                _sa_g(z, (255, 214, 120), c * T + 50, iy0 * T + 34, 80)
                _sa_solide_r(z, c * T, iy0 * T + 6, 100, 56)
        if ok(cx - 0.8, cy - 0.3, cx + 0.8, cy + 1.3):
            _sa_statue(z, cx * T, (cy + 0.7) * T)
    elif theme == "serre":
        for _ in range(11):
            c, r = rng.uniform(ix0 + 0.7, ix1 - 0.7), rng.uniform(iy0 + 0.9, iy1 - 0.7)
            if ok(c - 0.6, r - 0.6, c + 0.6, r + 0.6) and abs(c - cx) + abs(r - cy) > 2.2:
                _sa_sapin(z, c * T, r * T, 0.6, True, True, rng)
        _sa_fontaine(z, cx * T, cy * T, 55)
    elif theme == "suite":
        _sa_tapis(z, ix0 + 1.0, iy0 + 0.4, ix1 - 1.0, iy1 - 0.8, ROUGE)
        _sa_lit_pere_noel(z, (cx - 2.0) * T, (iy0 + 1.3) * T)
        z["santa_pos"] = (cx * T, (iy0 + 2.8) * T)
        for nx in (cx - 3.0, cx + 2.1):
            _sa_r(z, _L_OBJ, (100, 64, 38), nx * T, (iy0 + 1.5) * T, 56, 48, 8)
            _sa_c(z, _L_OBJ, (255, 222, 140), nx * T + 28, (iy0 + 1.5) * T + 24, 12)
            _sa_g(z, (230, 170, 90), nx * T + 28, (iy0 + 1.5) * T + 24, 170)
            _sa_solide_r(z, nx * T, (iy0 + 1.5) * T, 56, 48)
        etageres()
        if ok(ix1 - 2.2, iy1 - 2.2, ix1, iy1):
            _sa_r(z, _L_OBJ, (88, 56, 34), (ix1 - 2.0) * T, (iy1 - 1.6) * T, 100, 90, 8)
            _sa_solide_r(z, (ix1 - 2.0) * T, (iy1 - 1.6) * T, 100, 90)
        sapins_coins(0.8)
    elif theme == "coffre":
        _sa_tapis(z, ix0 + 1.2, iy0 + 1.0, ix1 - 1.2, iy1 - 1.2, VERT)
        etageres()
        _sa_tas_cadeaux(z, rng, cx * T, (cy - 0.2) * T, 26, 120)
        _sa_g(z, (255, 214, 120), cx * T, (cy - 0.2) * T, 230)
        sapins_coins(0.8)
    if theme not in ("couloir", "hall", "vestibule", "antichambre"):
        lampes_coins()


# ---------- fonctionnement : entrée dans la mission, déplacement, caméra, affichage ----------
def _sa_zone_obtenir(nom):
    z = _SA_ZONES.get(nom)
    if z is None:
        z = _sa_build_quartier() if nom == "quartier" else _sa_build_maison()
        _sa_indexer(z)
        _SA_ZONES[nom] = z
    return z


def santa_changer_zone(nom, arrivee="depart"):
    z = _sa_zone_obtenir(nom)
    SANTA["zone"] = nom
    SANTA["surf"] = {}
    SANTA["x"], SANTA["y"] = z["spawn_retour"] if (arrivee == "retour" and "spawn_retour" in z) else z["spawn"]
    SANTA["cd"] = _time.time() + 1.5                       # on laisse un instant avant de pouvoir reprendre un portail
    cam_x = min(max(SANTA["x"] - LARGEUR // 2, 0), max(0, z["w"] - LARGEUR))
    cam_y = min(max(SANTA["y"] - HAUTEUR // 2, 0), max(0, z["h"] - HAUTEUR))
    _sa_gerer(z, cam_x, cam_y, True)
    santa_mission_zone(z)                                  # ennemis et cadeaux de cette zone


def santa_demarrer():
    PARC["actif"] = True                                   # on réutilise l'état « parc » : mêmes commandes, même joystick
    SANTA["actif"] = True
    SANTA["face"] = 1
    SANTA["neige"] = [[random.uniform(0, LARGEUR), random.uniform(0, HAUTEUR), random.uniform(60, 150), random.uniform(-25, 10), random.choice((1, 1, 2, 2, 3))] for _ in range(70)]
    santa_mission_reset()
    try:
        _appliquer_skin()                                  # le skin de la mission, s'il est porté, se voit dès le départ
    except Exception:
        pass
    _sm_musique_debut()                                    # « We Wish You a Merry Christmas » pendant toute la mission
    santa_changer_zone("quartier")


def santa_liberer():
    SANTA.update(actif=False, surf={}, neige=[])
    SM.clear()
    _SM_SPR.clear()
    _sm_musique_fin()                                      # la playlist de Noël reprend
    _SA_ZONES.clear()
    _SA_LUEURS.clear()
    _SA_LUEURS_G.clear()
    _SA_HUD.clear()


_SA_HUD = {}


def _sa_hud_texte(cle, police, texte, couleur):
    """Les textes de l'interface sont dessinés une seule fois puis réutilisés (écrire du texte à chaque image coûte cher sur téléphone)."""
    t = _SA_HUD.get(cle)
    if t is None:
        t = _SA_HUD[cle] = rendu_texte(police, texte, True, couleur)
    return t


def _sa_minicarte(z, pw, ph):
    m = _SA_HUD.get(("mini", z["nom"]))
    if m is None:
        m = pygame.Surface((pw, ph))
        m.fill((12, 16, 30))
        if z.get("pieces"):
            for (_n, c0, r0, c1, r1) in z["pieces"]:
                pygame.draw.rect(m, (74, 54, 46), (int(c0 * pw / z["cols"]), int(r0 * ph / z["rows"]), int((c1 - c0) * pw / z["cols"]) + 1, int((r1 - r0) * ph / z["rows"]) + 1))
            pygame.draw.rect(m, (60, 80, 60), (int(3 * pw / z["cols"]), int(2 * ph / z["rows"]), int(106 * pw / z["cols"]), int(62 * ph / z["rows"])), 1)
        else:
            pygame.draw.rect(m, (44, 48, 76), (0, int(12 * ph / z["rows"]), pw, max(2, int(4 * ph / z["rows"]))))
        for so in z["sorties"]:
            pygame.draw.circle(m, JAUNE_CYBER, (int((so["rect"][0] + so["rect"][2]) / 2 * pw / z["w"]), int((so["rect"][1] + so["rect"][3]) / 2 * ph / z["h"])), 4)
        pygame.draw.rect(m, (110, 130, 190), (0, 0, pw, ph), 2)
        _SA_HUD[("mini", z["nom"])] = m
    return m


# ==================== MISSION SANTA'S SECRET : gardes, drones, cadeaux, Père Noël (pas encore de récompenses ni de fin) ====================
SM_PV = 100
SM_DEGATS = 12                     # dégâts d'un tir du joueur
SM_CADENCE = 0.18                  # secondes entre deux tirs
SM_V_BALLE = 1050.0
SM_PORTEE = 950.0
SM_LOCK = 1100.0                   # portée du verrouillage automatique (bouton VISER)
SM_PIECES_CADEAUX = ["Atelier des lutins", "Salle des jouets", "Salle à manger", "Bureau", "Salle de jeux", "Salle des cadeaux"]
# pv, vitesse de patrouille / de poursuite (px/s), portée et demi-angle de vue, cadence de tir, dégâts, vitesse du tir, rayon
_SM_TYPES = {"garde": {"pv": 60, "v_pat": 95.0, "v_chasse": 215.0, "vue": 400.0, "demi": 0.72, "cad": 0.85, "deg": 9, "vb": 640.0, "r": 22},
             "drone": {"pv": 36, "v_pat": 135.0, "v_chasse": 290.0, "vue": 480.0, "demi": 0.62, "cad": 0.55, "deg": 6, "vb": 720.0, "r": 20}}
_SM_NC = 48                        # taille d'une case de la grille de déplacement des ennemis
SM = {}
_SM_SONS = {}
_SM_ZZZ = {}


def santa_mission_reset():
    SM.clear()
    SM.update(pv=float(SM_PV), mort_t=-9.0, tir=False, viser=False, id_tir=None, id_viser=None, id_aim=None, aim_actif=False, aim_kx=0.0, aim_ky=0.0,
              aim_ang=0.0, aim_utilise=False, dirx=1.0, diry=0.0, t_tir=0.0, balles=[], balles_e=[], fx=[], ennemis=[], cadeaux=[], nb_cadeaux=0,
              kills=0, flow={}, flow_t=-9.0, flow_cell=None, degat_t=-9.0, alerte=0.0, bruit=0.0, santa_reveille=False, ronfle_t=1.0, zz_t=-9.0,
              reveil_t=-9.0, lock=None, msg="", msg_t=-9.0, nav=None, nice=True, tous=False, t_alarme=-9.0, n_ennemis=0,
              phase="fouille", shake_t=-9.0, flash_t=-9.0, cine=None, fin=None, confirm=False, t_debut=None, cam=(0, 0), t_tr=-9.0)


def _sm_msg(txt, duree=5.0):
    SM["msg"], SM["msg_t"], SM["msg_d"] = txt, _time.time(), duree


# ---------- sons de la mission (chargés une seule fois, volume = réglage des effets) ----------
def _sm_son(nom):
    if not SON_ACTIF:
        return None
    s = _SM_SONS.get(nom)
    if s is None:
        try:
            s = _SM_SONS[nom] = pygame.mixer.Sound(_asset("sm_" + nom + (".ogg" if IS_WEB else ".mp3")))
        except Exception as e:
            print(f"⚠️ Son de mission « {nom} » indisponible : {e}")
            s = _SM_SONS[nom] = False
    return s or None


def _sm_jouer(nom, vol=1.0):
    s = _sm_son(nom)
    if s is not None and vol > 0.02:
        try:
            ch = s.play()
            if ch is not None:
                ch.set_volume(min(1.0, vol * PARAMS["vol_effets"] / 10.0))
        except Exception:
            pass


def _sm_tir_son(x, y, vol=0.5):
    """Tir entendu avec un volume qui baisse avec la distance au joueur."""
    if not SON_ACTIF:
        return
    d = math.hypot(x - SANTA["x"], y - SANTA["y"])
    v = vol * max(0.0, 1.0 - d / 1100.0)
    if v > 0.03:
        try:
            ch = son_tir.play()
            if ch is not None:
                ch.set_volume(min(1.0, v * PARAMS["vol_effets"] / 10.0))
        except Exception:
            pass


# ---------- musique de la mission : « We Wish You a Merry Christmas » en boucle, la playlist reprend à la sortie ----------
def _sm_musique_debut():
    global musique_lancee
    if not MUSIQUE_ACTIVE:
        return
    try:
        pygame.mixer.music.load(_asset("noel_mission_we_wish_you" + (".ogg" if IS_WEB else ".mp3")))
        pygame.mixer.music.play(-1)
        _NOEL["joue"] = False                            # la playlist de Noël est suspendue pendant la mission
        musique_lancee = True
        appliquer_audio()
    except Exception as e:
        print(f"⚠️ Musique de la mission : {e}")


def _sm_musique_fin():
    global musique_lancee
    if not MUSIQUE_ACTIVE:
        return
    try:
        musique_ambiance_charger()
        if musique_lancee:
            musique_demarrer()
        appliquer_audio()
    except Exception as e:
        print(f"⚠️ Retour de la musique : {e}")


# ---------- grille de déplacement (pour que les ennemis contournent les murs) ----------
def _sm_nav_construire(z):
    cols, rows = z["w"] // _SM_NC + 1, z["h"] // _SM_NC + 1
    nav = bytearray(cols * rows)
    for r in range(rows):
        y = r * _SM_NC + _SM_NC // 2
        for c in range(cols):
            if not _sa_bloque(z, c * _SM_NC + _SM_NC // 2, y, 20):
                nav[r * cols + c] = 1
    return (cols, rows, nav)


def _sm_atteignables(nav, x, y):
    cols, rows, tab = nav
    dep = int(y // _SM_NC) * cols + int(x // _SM_NC)
    vu = bytearray(cols * rows)
    if not tab[dep]:
        return vu
    vu[dep] = 1
    pile = [dep]
    while pile:
        i = pile.pop()
        c, r = i % cols, i // cols
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc, nr = c + dc, r + dr
            if 0 <= nc < cols and 0 <= nr < rows:
                j = nr * cols + nc
                if tab[j] and not vu[j]:
                    vu[j] = 1
                    pile.append(j)
    return vu


def _sm_flow(z, px, py):
    """Distances (en cases) depuis le joueur, dans un rayon limité : les poursuivants suivent la pente."""
    cols, rows, tab = SM["nav"]
    c0, r0 = int(px // _SM_NC), int(py // _SM_NC)
    if not (0 <= c0 < cols and 0 <= r0 < rows):
        return {}
    dep = r0 * cols + c0
    if not tab[dep]:
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            nc, nr = c0 + dc, r0 + dr
            if 0 <= nc < cols and 0 <= nr < rows and tab[nr * cols + nc]:
                dep = nr * cols + nc
                break
        else:
            return {}
    dist = {dep: 0}
    file = [dep]
    k = 0
    while k < len(file):
        i = file[k]
        k += 1
        d = dist[i]
        if d >= 30:
            continue
        c, r = i % cols, i // cols
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            nc, nr = c + dc, r + dr
            if 0 <= nc < cols and 0 <= nr < rows:
                j = nr * cols + nc
                if j not in dist and tab[j]:
                    if dc != 0 and dr != 0 and not (tab[r * cols + nc] and tab[nr * cols + c]):
                        continue                              # pas de diagonale à travers un angle de mur
                    dist[j] = d + 1
                    file.append(j)
    return dist


def _sm_los(z, x0, y0, x1, y1):
    d = math.hypot(x1 - x0, y1 - y0)
    n = int(d // 40)
    for i in range(1, n + 1):
        t = i * 40.0 / d
        if _sa_bloque(z, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 2):
            return False
    return True


def _sm_angle_vers(a, cible, k):
    diff = (cible - a + math.pi) % (2 * math.pi) - math.pi
    return a + diff * min(1.0, k)


# ---------- création des ennemis, des cadeaux ----------
def _sm_point_libre(z, rng, c0, r0, c1, r1, atteignables, r=26, essais=80):
    cols = SM["nav"][0]
    for _ in range(essais):
        x, y = rng.uniform(c0 * SA_T, c1 * SA_T), rng.uniform(r0 * SA_T, r1 * SA_T)
        if not _sa_bloque(z, x, y, r) and atteignables[int(y // _SM_NC) * cols + int(x // _SM_NC)] and math.hypot(x - z["spawn"][0], y - z["spawn"][1]) > 950:
            return (x, y)                                  # jamais trop près de l'entrée : le joueur a le temps de s'organiser
    return None


def _sm_route(z, rng, x, y, atteignables, n=3, portee=420):
    """Itinéraire de patrouille : quelques points libres, chacun visible depuis le précédent."""
    pts = [(x, y)]
    cols = SM["nav"][0]
    for _ in range(n - 1):
        for _e in range(40):
            a, d = rng.uniform(0, 6.283), rng.uniform(160, portee)
            nx, ny = pts[-1][0] + math.cos(a) * d, pts[-1][1] + math.sin(a) * d
            if 0 < nx < z["w"] and 0 < ny < z["h"] and not _sa_bloque(z, nx, ny, 26) and atteignables[int(ny // _SM_NC) * cols + int(nx // _SM_NC)] \
                    and _sm_los(z, pts[-1][0], pts[-1][1], nx, ny):
                pts.append((nx, ny))
                break
    if len(pts) < 2:
        pts.append((x + 1.0, y))
    return pts


def _sm_ennemi(k, x, y, wp, i, skin=None):
    T = _SM_TYPES[k]
    return {"k": k, "x": float(x), "y": float(y), "a": random.uniform(0, 6.283), "pv": float(T["pv"]), "etat": "patrouille", "wp": wp, "iw": 0,
            "cible": None, "t_etat": 0.0, "t_tir": random.uniform(0.3, 0.9), "t_vue": random.uniform(0, 0.15), "vu": False, "skin": skin, "id": i,
            "phase": random.uniform(0, 6.283), "pause": 0.0, "stuck": 0.0, "t_perdu": 0.0, "mort": False, "sens": 1}


def _sm_creer_ennemis(z, rng, atteignables):
    T = SA_T
    liste = []

    def ajouter(k, c0, r0, c1, r1, skin=None, n=1, portee=420):
        for _ in range(n):
            p = _sm_point_libre(z, rng, c0, r0, c1, r1, atteignables, 28)
            if p is None:
                continue
            liste.append(_sm_ennemi(k, p[0], p[1], _sm_route(z, rng, p[0], p[1], atteignables, 3 if k == "garde" else 4, portee), len(liste), skin))
    # ----- le jardin (les gardes et les drones qui défendent la propriété)
    for (c0, r0, c1, r1) in ((30, 48, 44, 58), (68, 48, 82, 58), (46, 44, 66, 49), (14, 44, 28, 56), (84, 44, 98, 56), (8, 33, 24, 41), (88, 33, 104, 41),
                             (20, 55, 38, 62), (74, 55, 92, 62), (42, 40, 52, 44), (60, 40, 70, 44), (6, 20, 16, 34)):
        ajouter("garde", c0, r0, c1, r1, "fantassin_polaire", 1, 460)
    for (c0, r0, c1, r1) in ((24, 46, 40, 56), (72, 46, 88, 56), (48, 41, 64, 47), (6, 36, 18, 50), (94, 36, 106, 50), (50, 52, 62, 60)):
        ajouter("drone", c0, r0, c1, r1, None, 1, 620)
    # ----- la maison : un garde par pièce importante, des drones dans les couloirs
    pieces = {p[0]: p for p in z["pieces"]}
    for nom, skin in (("Grand hall", "mercenaire_rouge"), ("Salle à manger", "fantassin_polaire"), ("Salon de la cheminée", "fantassin_polaire"),
                      ("Cuisine", "fantassin_polaire"), ("Salle de jeux", "mercenaire_rouge"), ("Gymnase", "fantassin_polaire"),
                      ("Salle technique", "tireur_delite"), ("Bureau", "fantassin_polaire"), ("Chambre bleue", "fantassin_polaire"),
                      ("Laboratoire", "tireur_delite"), ("Atelier des lutins", "fantassin_polaire"), ("Salle des jouets", "fantassin_polaire"),
                      ("Antichambre", "mercenaire_rouge"), ("Salle de sécurité", "tireur_delite"), ("Grande galerie", "fantassin_polaire"),
                      ("Salle des trophées", "mercenaire_rouge"), ("Petit salon", "fantassin_polaire")):
        p = pieces.get(nom)
        if p:
            ajouter("garde", p[1] + 1, p[2] + 1, p[3] - 1, p[4] - 1, skin, 1, 300)
    for nom, n in (("Couloir ouest", 1), ("Grand couloir", 2), ("Couloir est", 1)):
        p = pieces.get(nom)
        if p:
            for _ in range(n):
                y = (p[2] + p[4]) / 2.0
                ajouter("drone", p[1] + 3, y - 0.8, p[3] - 3, y + 0.8, None, 1, 900)
    p = pieces.get("Salle des cadeaux")                                    # le trésor est gardé par un garde d'élite
    if p:
        ajouter("garde", p[1] + 1, p[2] + 1, p[3] - 1, p[4] - 1, "commandant_dore", 1, 260)
    return liste


def _sm_creer_cadeaux(z, rng, atteignables):
    liste = []
    pieces = {p[0]: p for p in z["pieces"]}
    for nom in SM_PIECES_CADEAUX:
        p = pieces.get(nom)
        if not p:
            continue
        pt = _sm_point_libre(z, rng, p[1] + 1, p[2] + 1, p[3] - 1, p[4] - 1, atteignables, 40, 200)
        if pt:
            liste.append({"x": pt[0], "y": pt[1], "pris": False, "salle": nom, "col": rng.choice(_SA_CADEAUX)})
    return liste


def santa_mission_zone(z):
    """À l'entrée d'une zone : dans la propriété, on place les ennemis et les cadeaux ; dans le quartier, il n'y a personne."""
    SM["ennemis"], SM["cadeaux"], SM["balles"], SM["balles_e"], SM["fx"], SM["flow"], SM["flow_cell"] = [], [], [], [], [], {}, None
    if z["nom"] != "maison":
        SM["nav"] = None
        return
    SM["nav"] = _sm_nav_construire(z)
    rng = random.Random(2512)
    atteignables = _sm_atteignables(SM["nav"], z["spawn"][0], z["spawn"][1])
    if not SM.get("deja_cree"):
        SM["ennemis_init"] = _sm_creer_ennemis(z, rng, atteignables)
        SM["cadeaux_init"] = _sm_creer_cadeaux(z, rng, atteignables)
        SM["deja_cree"] = True
    SM["ennemis"] = SM["ennemis_init"]
    SM["cadeaux"] = SM["cadeaux_init"]
    SM["n_ennemis"] = len(SM["ennemis"])
    if SM["t_debut"] is None:
        SM["t_debut"] = _time.time()
    if SM["phase"] == "fouille":
        _sm_msg("Trouve les %d cadeaux cachés dans la maison du Père Noël" % len(SM["cadeaux"]), 7.0)


# ---------- intelligence des ennemis ----------
def _sm_bouger(z, e, tx, ty, vit, dt, orienter=True):
    dx, dy = tx - e["x"], ty - e["y"]
    d = math.hypot(dx, dy)
    if d < 2.0:
        return False
    k = min(vit * dt, d) / d
    mx, my = dx * k, dy * k
    r = _SM_TYPES[e["k"]]["r"] - 6
    ok = False
    if not _sa_bloque(z, e["x"] + mx, e["y"], r):
        e["x"] += mx
        ok = True
    if not _sa_bloque(z, e["x"], e["y"] + my, r):
        e["y"] += my
        ok = True
    if ok and orienter:
        e["a"] = _sm_angle_vers(e["a"], math.atan2(dy, dx), 9.0 * dt)
    return ok


def _sm_vers_joueur(z, e, px, py, vit, dt):
    """Poursuite : on suit la pente de la carte des distances (contourne les murs), sinon tout droit."""
    flow = SM["flow"]
    cols, rows, tab = SM["nav"]
    c, r = int(e["x"] // _SM_NC), int(e["y"] // _SM_NC)
    d0 = flow.get(r * cols + c)
    if d0 is None or math.hypot(px - e["x"], py - e["y"]) < 140:
        return _sm_bouger(z, e, px, py, vit, dt)
    meilleur, bd = None, d0
    for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
        j = (r + dr) * cols + (c + dc)
        dj = flow.get(j)
        if dj is not None and dj < bd:
            bd, meilleur = dj, (c + dc, r + dr)
    if meilleur is None:
        return _sm_bouger(z, e, px, py, vit, dt)
    return _sm_bouger(z, e, meilleur[0] * _SM_NC + _SM_NC / 2.0, meilleur[1] * _SM_NC + _SM_NC / 2.0, vit, dt)


def _sm_voit(z, e, px, py):
    T = _SM_TYPES[e["k"]]
    dx, dy = px - e["x"], py - e["y"]
    d = math.hypot(dx, dy)
    if d > T["vue"]:
        return False
    if d > 130:                                                      # tout près, on remarque le joueur même de dos
        diff = abs((math.atan2(dy, dx) - e["a"] + math.pi) % (2 * math.pi) - math.pi)
        if diff > T["demi"]:
            return False
    return _sm_los(z, e["x"], e["y"], px, py)


def _sm_alerter(e, x, y, rayon=950.0):
    """Un ennemi donne l'alerte : les autres, à portée, viennent vérifier."""
    for o in SM["ennemis"]:
        if o is e or o["mort"] or o["etat"] == "alerte":
            continue
        if math.hypot(o["x"] - e["x"], o["y"] - e["y"]) <= rayon:
            o["etat"], o["cible"], o["t_etat"], o["stuck"] = "enquete", (x, y), 8.0, 0.0


def _sm_bruit(x, y, rayon=820.0):
    """Un coup de feu s'entend : les ennemis proches viennent voir d'où ça vient."""
    for o in SM["ennemis"]:
        if o["mort"] or o["etat"] == "alerte":
            continue
        if math.hypot(o["x"] - x, o["y"] - y) <= rayon:
            o["etat"], o["cible"], o["t_etat"], o["stuck"] = "enquete", (x, y), 8.0, 0.0


def _sm_reprendre_patrouille(z, e):
    """Après une poursuite : nouvelle patrouille à partir de l'endroit où l'ennemi se trouve."""
    rng = random.Random(int(e["x"]) * 31 + int(e["y"]))
    if SM["nav"] is not None:
        cols = SM["nav"][0]
        att = bytearray(b"\x01") * (len(SM["nav"][2]))
        e["wp"] = _sm_route(z, rng, e["x"], e["y"], att, 3 if e["k"] == "garde" else 4, 420 if e["k"] == "garde" else 620)
    e["iw"], e["etat"], e["vu"], e["stuck"], e["pause"] = 0, "patrouille", False, 0.0, 0.0


def _sm_tirer_ennemi(e, px, py):
    T = _SM_TYPES[e["k"]]
    a = math.atan2(py - e["y"], px - e["x"]) + random.uniform(-0.12, 0.12)
    SM["balles_e"].append([e["x"] + math.cos(a) * 26, e["y"] + math.sin(a) * 26, math.cos(a) * T["vb"], math.sin(a) * T["vb"], 1.5, T["deg"]])
    _sm_tir_son(e["x"], e["y"], 0.35)


def _sm_ia(z, e, dt, px, py, joueur_vivant):
    T = _SM_TYPES[e["k"]]
    e["t_vue"] -= dt
    if e["t_vue"] <= 0:
        e["t_vue"] = 0.12 + random.random() * 0.06
        e["vu"] = joueur_vivant and _sm_voit(z, e, px, py)
        if e["vu"]:
            if e["etat"] != "alerte":
                _sm_alerter(e, px, py)
            e["etat"], e["cible"], e["t_perdu"] = "alerte", (px, py), 0.0
    et = e["etat"]
    if et == "alerte":
        d = math.hypot(px - e["x"], py - e["y"])
        if e["vu"]:
            e["a"] = _sm_angle_vers(e["a"], math.atan2(py - e["y"], px - e["x"]), 10.0 * dt)
            if d > (250 if e["k"] == "garde" else 280):
                _sm_vers_joueur(z, e, px, py, T["v_chasse"], dt)
            else:                                                     # à bonne distance : on tourne autour pour viser
                perp = e["a"] + 1.5708 * e["sens"]
                if not _sm_bouger(z, e, e["x"] + math.cos(perp) * 40, e["y"] + math.sin(perp) * 40, T["v_chasse"] * 0.5, dt, False):
                    e["sens"] = -e["sens"]
            e["t_tir"] -= dt
            if e["t_tir"] <= 0 and d < T["vue"] * 1.15:
                e["t_tir"] = T["cad"] * random.uniform(0.85, 1.25)
                _sm_tirer_ennemi(e, px, py)
        else:
            e["t_perdu"] += dt
            if e["t_perdu"] < 6.0 and joueur_vivant:
                if not _sm_vers_joueur(z, e, px, py, T["v_chasse"] * 0.9, dt):
                    e["stuck"] += dt
            else:
                e["etat"], e["t_etat"] = "recherche", 3.0
    elif et in ("enquete", "recherche"):
        e["t_etat"] -= dt
        if et == "enquete" and e["cible"] is not None:
            bouge = _sm_bouger(z, e, e["cible"][0], e["cible"][1], T["v_chasse"] * 0.7, dt)
            if not bouge or math.hypot(e["cible"][0] - e["x"], e["cible"][1] - e["y"]) < 40:
                e["etat"], e["t_etat"] = "recherche", 3.0
        else:
            e["a"] += 1.6 * dt * e["sens"]                           # il regarde autour de lui
            if e["t_etat"] <= 0:
                _sm_reprendre_patrouille(z, e)
    else:
        if e["pause"] > 0:
            e["pause"] -= dt
            e["a"] += 0.9 * dt * math.sin(e["phase"] + _time.time() * 1.7)
            return
        wp = e["wp"][e["iw"] % len(e["wp"])]
        if not _sm_bouger(z, e, wp[0], wp[1], T["v_pat"], dt):
            e["stuck"] += dt
        else:
            e["stuck"] = 0.0
        if math.hypot(wp[0] - e["x"], wp[1] - e["y"]) < 30:
            e["iw"] += 1
            e["pause"] = random.uniform(0.8, 2.0) if e["k"] == "garde" else 0.2
        if e["stuck"] > 1.2:
            _sm_reprendre_patrouille(z, e)


# ---------- Père Noël ----------
def _sm_reveiller_pere_noel(z, scenario=False):
    """scenario=True : réveil prévu par l'histoire (dernier cadeau) ; sinon c'est le bruit qui l'a réveillé (et le « Nice List » est perdu)."""
    now = _time.time()
    SM["santa_reveille"], SM["alerte"], SM["reveil_t"], SM["shake_t"] = True, max(SM["alerte"], 30.0), now, now + 0.7
    if not scenario:
        SM["nice"] = False
        _sm_msg("LE PÈRE NOËL S'EST RÉVEILLÉ ! TOUS LES GARDES SONT ALERTÉS !", 6.0)
        _sm_jouer("alarme", 1.0)
    for e in SM["ennemis"]:
        if not e["mort"]:
            e["etat"], e["cible"], e["t_perdu"], e["vu"] = "alerte", (SANTA["x"], SANTA["y"]), 0.0, False


def _sm_santa_maj(z, dt):
    sp = z.get("santa_pos")
    if not sp:
        return
    SM["bruit"] = max(0.0, SM["bruit"] - 7.0 * dt)
    if SM["santa_reveille"]:
        return
    if SM["bruit"] >= 100.0:
        _sm_reveiller_pere_noel(z)
        return
    SM["ronfle_t"] -= dt
    if SM["ronfle_t"] <= 0:
        SM["ronfle_t"], SM["zz_t"] = 4.0, _time.time()
        d = math.hypot(SANTA["x"] - sp[0], SANTA["y"] - sp[1])
        _sm_jouer("ronflement", 0.9 * max(0.0, 1.0 - d / 1500.0))


# ---------- tir du joueur, tirs ennemis, dégâts ----------
def _sm_verrouiller(z):
    x, y = SANTA["x"], SANTA["y"]
    meilleur = None
    for e in SM["ennemis"]:
        if e["mort"]:
            continue
        d2 = (e["x"] - x) ** 2 + (e["y"] - y) ** 2
        if d2 <= SM_LOCK ** 2 and (meilleur is None or d2 < meilleur[0]) and _sm_los(z, x, y, e["x"], e["y"]):
            meilleur = (d2, e)
    SM["lock"] = meilleur[1]["id"] if meilleur else None
    return meilleur[1] if meilleur else None


def _sm_mort_ennemi(e, now):
    e["mort"] = True
    SM["kills"] += 1
    SM["fx"].append([e["x"], e["y"], now, (255, 170, 60), 46 if e["k"] == "drone" else 34])
    if SON_ACTIF:
        try:
            ch = son_explosion.play()
            if ch is not None:
                ch.set_volume(0.5 * PARAMS["vol_effets"] / 10.0)
        except Exception:
            pass


def _sm_joueur_mort(z, now):
    SM["pv"], SM["mort_t"] = 0.0, now


def _sm_reapparaitre(z):
    SM["pv"], SM["mort_t"] = float(SM_PV), -9.0
    SM["balles_e"], SM["balles"] = [], []
    fuite = SM["phase"] == "fuite"
    SANTA["x"], SANTA["y"] = z["respawn_fuite"] if fuite else z["spawn"]       # pendant la fuite, on réapparaît près de la porte de secours
    for e in SM["ennemis"]:
        if not e["mort"] and e["etat"] != "patrouille":
            _sm_reprendre_patrouille(z, e)
    if not fuite:
        SM["alerte"] = 0.0
    _sm_msg("Tu as été éliminé ! Retour près de la porte de secours." if fuite else "Tu as été repéré ! Retour à l'entrée de la propriété.", 4.0)


def santa_mission_maj(z, dt, now):
    """Tout ce qui vit dans la propriété : ennemis, tirs, cadeaux, Père Noël."""
    px, py = SANTA["x"], SANTA["y"]
    if SM["phase"] in ("cine", "fin"):
        return
    vivant = SM["mort_t"] < 0
    # --- mort et retour à l'entrée
    if not vivant:
        if now - SM["mort_t"] > 2.6:
            _sm_reapparaitre(z)
        return
    SM["alerte"] = max(0.0, SM["alerte"] - dt)
    if now - SM["degat_t"] > 6.0 and SM["pv"] < SM_PV:                  # le joueur récupère doucement s'il n'est pas touché
        SM["pv"] = min(float(SM_PV), SM["pv"] + 4.0 * dt)
    # --- carte des distances pour les poursuivants (recalculée deux fois par seconde)
    if SM["nav"] is not None and (now - SM["flow_t"] > 0.5) and any(e["etat"] == "alerte" and not e["mort"] for e in SM["ennemis"]):
        SM["flow_t"] = now                                              # (seulement quand quelqu'un poursuit le joueur : sinon aucun calcul)
        SM["flow"] = _sm_flow(z, px, py)
    # --- ennemis proches : simulation complète ; lointains : au repos
    for e in SM["ennemis"]:
        if e["mort"]:
            continue
        if (e["x"] - px) ** 2 + (e["y"] - py) ** 2 < 2300.0 ** 2:
            _sm_ia(z, e, dt, px, py, True)
    _sm_santa_maj(z, dt)
    # --- cadeaux
    for g in SM["cadeaux"]:
        if not g["pris"] and (g["x"] - px) ** 2 + (g["y"] - py) ** 2 < 46.0 ** 2:
            g["pris"] = True
            SM["nb_cadeaux"] += 1
            SM["fx"].append([g["x"], g["y"], now, (255, 220, 110), 50])
            _sm_jouer("cadeau", 0.9)
            if SM["nb_cadeaux"] >= len(SM["cadeaux"]):
                SM["tous"] = True
                _sm_declencher_fuite(z, now)                                  # le Père Noël se réveille : il faut fuir !
            else:
                _sm_msg("Cadeau récupéré (%s) : %d / %d" % (g["salle"], SM["nb_cadeaux"], len(SM["cadeaux"])), 4.0)
    # --- le traîneau (seulement pendant la fuite)
    tr = z.get("traineau")
    if tr:
        a, b, c, d = tr["zone"]
        if a <= px <= c and b <= py <= d:
            if SM["phase"] == "fuite":
                _sm_demarrer_cine(z, now)
                return
            if now - SM["t_tr"] > 4.0:
                SM["t_tr"] = now
                _sm_msg("Il te faut d'abord les %d cadeaux !" % len(SM["cadeaux"]), 3.0)
    # --- tir du joueur
    SM["t_tir"] -= dt
    ang = SM["aim_ang"] if SM["aim_utilise"] else math.atan2(SM["diry"], SM["dirx"])
    verrou = _sm_verrouiller(z) if (SM["viser"]) else None
    if verrou is not None:
        t = min(0.6, math.hypot(verrou["x"] - px, verrou["y"] - py) / SM_V_BALLE)
        ang = math.atan2(verrou["y"] - py, verrou["x"] - px)
    elif not SM["viser"]:
        SM["lock"] = None
    SM["ang"] = ang
    SANTA["face"] = 1 if math.cos(ang) >= 0 else 0
    veut = (SM["tir"] or (IN["src"] in ("pad", "key") and _in_tir()))
    if veut and SM["t_tir"] <= 0:
        SM["t_tir"] = SM_CADENCE
        a = ang + random.uniform(-0.012, 0.012) if SM["viser"] else ang + random.uniform(-0.07, 0.07)
        SM["balles"].append([px + math.cos(a) * 26, py + math.sin(a) * 26, math.cos(a) * SM_V_BALLE, math.sin(a) * SM_V_BALLE, SM_PORTEE / SM_V_BALLE])
        try:
            if SON_ACTIF:
                son_tir.play()
        except Exception:
            pass
        _sm_bruit(px, py)
        sp = z.get("santa_pos")
        if sp and not SM["santa_reveille"] and math.hypot(px - sp[0], py - sp[1]) < 700:
            SM["bruit"] += 18.0                                           # un coup de feu près du lit : le Père Noël s'agite
    # --- avancée des tirs du joueur
    restantes = []
    for b in SM["balles"]:
        b[4] -= dt
        if b[4] <= 0:
            continue
        n = int(SM_V_BALLE * dt / 14.0) + 1
        sx_, sy_ = b[2] * dt / n, b[3] * dt / n
        fini = False
        for _ in range(n):
            b[0] += sx_
            b[1] += sy_
            if _sa_bloque(z, b[0], b[1], 2):
                SM["fx"].append([b[0], b[1], now, (255, 220, 120), 14])
                fini = True
                break
            for e in SM["ennemis"]:
                if e["mort"]:
                    continue
                if (b[0] - e["x"]) ** 2 + (b[1] - e["y"]) ** 2 < (_SM_TYPES[e["k"]]["r"] + 4) ** 2:
                    SM["fx"].append([b[0], b[1], now, ROUGE_ALERTE, 18])
                    e["pv"] -= SM_DEGATS
                    if e["etat"] != "alerte":
                        e["etat"], e["cible"], e["t_perdu"] = "alerte", (px, py), 0.0
                        _sm_alerter(e, px, py)
                    if e["pv"] <= 0:
                        _sm_mort_ennemi(e, now)
                    fini = True
                    break
            if fini:
                break
        if not fini:
            restantes.append(b)
    SM["balles"] = restantes
    # --- tirs ennemis
    restantes = []
    for b in SM["balles_e"]:
        b[4] -= dt
        if b[4] <= 0:
            continue
        n = int(math.hypot(b[2], b[3]) * dt / 14.0) + 1
        sx_, sy_ = b[2] * dt / n, b[3] * dt / n
        fini = False
        for _ in range(n):
            b[0] += sx_
            b[1] += sy_
            if _sa_bloque(z, b[0], b[1], 2):
                SM["fx"].append([b[0], b[1], now, (255, 150, 90), 12])
                fini = True
                break
            if (b[0] - px) ** 2 + (b[1] - py) ** 2 < 22.0 ** 2:
                SM["pv"] -= b[5]
                SM["degat_t"] = now
                SM["fx"].append([b[0], b[1], now, ROUGE_ALERTE, 20])
                if SM["pv"] <= 0:
                    _sm_joueur_mort(z, now)
                fini = True
                break
        if not fini:
            restantes.append(b)
    SM["balles_e"] = restantes
    SM["fx"] = [f for f in SM["fx"] if now - f[2] < 0.5]


# ---------- commandes tactiles de la mission (stick de visée à droite, VISER en haut à gauche, TIR en haut à droite) ----------
def _sm_placer_aim(x, y):
    aim = _arene_geo()[0]
    vx, vy = x - aim[0], y - aim[1]
    dist = math.hypot(vx, vy)
    if dist > JOY_RAYON_SOCLE:
        vx, vy = vx / dist * JOY_RAYON_SOCLE, vy / dist * JOY_RAYON_SOCLE
    SM["aim_kx"], SM["aim_ky"] = vx, vy
    if dist > 12:
        SM["aim_ang"], SM["aim_utilise"] = math.atan2(vy, vx), True


def santa_evenement(event):
    if not SM or SANTA["zone"] != "maison" or SM.get("phase") in ("cine", "fin") or SM.get("confirm") or SM.get("pause"):
        return
    if event.type not in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
        return
    x, y = event.x * LARGEUR, event.y * HAUTEUR
    fid = event.finger_id
    aim, viser, tir = _arene_geo()
    if event.type == pygame.FINGERDOWN:
        if SM["id_tir"] is None and math.hypot(x - tir[0], y - tir[1]) <= _AR_RBTN + 28:
            SM["id_tir"], SM["tir"] = fid, True
        elif SM["id_viser"] is None and math.hypot(x - viser[0], y - viser[1]) <= _AR_RBTN + 28:
            SM["id_viser"], SM["viser"] = fid, True
        elif SM["id_aim"] is None and math.hypot(x - aim[0], y - aim[1]) <= JOY_RAYON_SOCLE + 45:
            SM["id_aim"], SM["aim_actif"] = fid, True
            _sm_placer_aim(x, y)
    elif event.type == pygame.FINGERMOTION:
        if fid == SM["id_aim"]:
            _sm_placer_aim(x, y)
    else:
        if fid == SM["id_tir"]:
            SM["id_tir"], SM["tir"] = None, False
        if fid == SM["id_viser"]:
            SM["id_viser"], SM["viser"] = None, False
        if fid == SM["id_aim"]:
            SM["id_aim"], SM["aim_actif"], SM["aim_kx"], SM["aim_ky"] = None, False, 0.0, 0.0


# ---------- affichage de la mission ----------
def _sm_hors_ecran(sx, sy, marge=120):
    return sx < -marge or sx > LARGEUR + marge or sy < -marge or sy > HAUTEUR + marge


def _sm_dessiner_cadeau(g, ox, oy, now):
    sx, sy = int(g["x"] + ox), int(g["y"] + oy)
    if _sm_hors_ecran(sx, sy):
        return
    bob = int(math.sin(now * 3.0 + g["x"]) * 3)
    ecran.blit(_glow((130, 96, 24), 80), (sx - 80, sy - 80), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.ellipse(ecran, (6, 8, 16), (sx - 18, sy + 10, 36, 12))
    y0 = sy - 14 + bob
    pygame.draw.rect(ecran, g["col"], (sx - 18, y0, 36, 28), 0, border_radius=3)
    pygame.draw.rect(ecran, (255, 214, 90), (sx - 3, y0, 6, 28))
    pygame.draw.rect(ecran, (255, 214, 90), (sx - 18, y0 + 11, 36, 6))
    pygame.draw.circle(ecran, (255, 214, 90), (sx - 6, y0 - 3), 5)
    pygame.draw.circle(ecran, (255, 214, 90), (sx + 6, y0 - 3), 5)
    if int(now * 3 + g["y"]) % 3 == 0:                                      # petit scintillement
        pygame.draw.line(ecran, (255, 255, 220), (sx + 20, y0 - 8), (sx + 20, y0 + 2), 2)
        pygame.draw.line(ecran, (255, 255, 220), (sx + 15, y0 - 3), (sx + 25, y0 - 3), 2)


def _sm_dessiner_cone(e, ox, oy):
    T = _SM_TYPES[e["k"]]
    sx, sy = int(e["x"] + ox), int(e["y"] + oy)
    et = e["etat"]
    col = (255, 70, 70) if et == "alerte" else ((255, 170, 60) if et in ("enquete", "recherche") else (255, 232, 130))
    R = T["vue"] * 0.92
    a0, a1 = e["a"] - T["demi"], e["a"] + T["demi"]
    p0 = (sx + math.cos(a0) * R, sy + math.sin(a0) * R)
    p1 = (sx + math.cos(a1) * R, sy + math.sin(a1) * R)
    pygame.draw.line(ecran, col, (sx, sy), (int(p0[0]), int(p0[1])), 2)
    pygame.draw.line(ecran, col, (sx, sy), (int(p1[0]), int(p1[1])), 2)
    pts = [(int(sx + math.cos(a0 + (a1 - a0) * i / 6.0) * R), int(sy + math.sin(a0 + (a1 - a0) * i / 6.0) * R)) for i in range(7)]
    pygame.draw.lines(ecran, col, False, pts, 2)
    ecran.blit(_glow((70, 20, 20) if et == "alerte" else (64, 58, 22), 120), (int(sx + math.cos(e["a"]) * R * 0.55) - 120, int(sy + math.sin(e["a"]) * R * 0.55) - 120),
               special_flags=pygame.BLEND_RGB_ADD)


def _sm_dessiner_drone(e, sx, sy, now):
    alerte = e["etat"] == "alerte"
    hov = int(math.sin(now * 5.0 + e["phase"]) * 3)
    dessiner_halo(sx, sy + hov, 44, ROUGE_ALERTE if alerte else CYAN_NEON, 0.35)
    pygame.draw.ellipse(ecran, (4, 6, 14), (sx - 18, sy + 22, 36, 10))
    y = sy + hov
    for k in range(4):
        a = 0.785 + k * 1.5708
        rx, ry = int(sx + math.cos(a) * 21), int(y + math.sin(a) * 21)
        pygame.draw.line(ecran, (60, 70, 84), (sx, y), (rx, ry), 3)
        pygame.draw.circle(ecran, (40, 48, 62), (rx, ry), 9)
        ang = now * 30.0 + k
        pygame.draw.line(ecran, (170, 190, 210), (int(rx - math.cos(ang) * 9), int(ry - math.sin(ang) * 9)), (int(rx + math.cos(ang) * 9), int(ry + math.sin(ang) * 9)), 2)
    pygame.draw.circle(ecran, (30, 38, 50), (sx, y), 14)
    pygame.draw.circle(ecran, (96, 110, 130), (sx, y), 14, 2)
    pygame.draw.circle(ecran, (255, 60, 60) if alerte else (0, 235, 255), (int(sx + math.cos(e["a"]) * 6), int(y + math.sin(e["a"]) * 6)), 5)


def _sm_dessiner_garde(e, sx, sy):
    alerte = e["etat"] == "alerte"
    col = ROUGE_ALERTE if alerte else ((255, 170, 60) if e["etat"] in ("enquete", "recherche") else (255, 220, 100))
    dessiner_halo(sx, sy, 42, col, 0.35)
    pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 18, sy + 8, 36, 14))
    if MODE_GRAPHIQUE == "REALISTE":
        spr = _mp_sprites(e["skin"] or "")
        img = spr[0] if math.cos(e["a"]) >= 0 else spr[1]
        ecran.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2))
    else:
        pygame.draw.rect(ecran, col, (sx - 16, sy - 16, 32, 32))


def santa_mission_dessiner(z, cam_x, cam_y, now):
    ox, oy = -cam_x, -cam_y
    SM["cam"] = (cam_x, cam_y)
    _sm_dessiner_traineau_gare(z, ox, oy)                                   # le traîneau garé près des écuries
    _sm_dessiner_porte_secours(z, ox, oy, now)                              # la porte de secours (fermée, puis ouverte)
    for g in SM["cadeaux"]:
        if not g["pris"]:
            _sm_dessiner_cadeau(g, ox, oy, now)
    # Père Noël : « Zzz » qui montent à chaque ronflement ; réveillé : bulle d'alerte
    sp = z.get("santa_pos")
    if sp:
        sx, sy = int(sp[0] + ox), int(sp[1] + oy)
        if not _sm_hors_ecran(sx, sy, 260):
            if not SM["santa_reveille"]:
                age = now - SM["zz_t"]
                if 0 <= age < 2.4:
                    for k, (lettre, taille) in enumerate((("z", 30), ("Z", 40), ("Z", 54))):
                        t0 = age - k * 0.35
                        if t0 < 0:
                            continue
                        img = _SM_ZZZ.get(taille)
                        if img is None:
                            img = _SM_ZZZ[taille] = pygame.font.SysFont(None, taille).render(lettre, True, (200, 222, 255))
                        ecran.blit(img, (sx + 120 + int(t0 * 18) + k * 10, sy - 90 - int(t0 * 38)))
            else:
                _sm_dessiner_pere_noel_reveille(z, ox, oy, now)
                age = now - SM["reveil_t"]
                if age < 6.0:
                    img = _SA_HUD.get("hohoho")
                    if img is None:
                        img = _SA_HUD["hohoho"] = _sm_police(72).render("HO HO HO !!!", True, (255, 60, 60))
                    sec = int(math.sin(now * 25.0) * 4) if age < 1.5 else 0
                    pygame.draw.rect(ecran, (255, 255, 255), (sx - img.get_width() // 2 - 14 + sec, sy - 200, img.get_width() + 28, img.get_height() + 16), 0, border_radius=14)
                    ecran.blit(img, (sx - img.get_width() // 2 + sec, sy - 192))
    # ennemis : champ de vision, puis corps
    proches = [e for e in SM["ennemis"] if not e["mort"] and not _sm_hors_ecran(int(e["x"] + ox), int(e["y"] + oy), 520)]
    for e in proches:
        _sm_dessiner_cone(e, ox, oy)
    for e in proches:
        sx, sy = int(e["x"] + ox), int(e["y"] + oy)
        if e["k"] == "drone":
            _sm_dessiner_drone(e, sx, sy, now)
        else:
            _sm_dessiner_garde(e, sx, sy)
        if e["pv"] < _SM_TYPES[e["k"]]["pv"]:
            h = max(0.0, e["pv"] / _SM_TYPES[e["k"]]["pv"])
            pygame.draw.rect(ecran, (40, 10, 14), (sx - 22, sy - 44, 44, 5))
            pygame.draw.rect(ecran, (60, 220, 90) if h > 0.4 else ROUGE_ALERTE, (sx - 22, sy - 44, int(44 * h), 5))
        sig = "!" if e["etat"] == "alerte" else ("?" if e["etat"] in ("enquete", "recherche") else "")
        if sig:
            img = _SA_HUD.get(("sig", sig))
            if img is None:
                img = _SA_HUD[("sig", sig)] = police_jeu.render(sig, True, ROUGE_ALERTE if sig == "!" else JAUNE_CYBER)
            ecran.blit(img, (sx - img.get_width() // 2, sy - 74))
    # tirs et impacts
    for b in SM["balles"]:
        bx, by = int(b[0] + ox), int(b[1] + oy)
        if not _sm_hors_ecran(bx, by, 40):
            pygame.draw.line(ecran, (255, 236, 150), (bx, by), (int(bx - b[2] * 0.022), int(by - b[3] * 0.022)), 3)
    for b in SM["balles_e"]:
        bx, by = int(b[0] + ox), int(b[1] + oy)
        if not _sm_hors_ecran(bx, by, 40):
            ecran.blit(_glow((140, 50, 20), 36), (bx - 36, by - 36), special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.circle(ecran, (255, 140, 70), (bx, by), 5)
    for f in SM["fx"]:
        age = (now - f[2]) / 0.5
        fx_, fy_ = int(f[0] + ox), int(f[1] + oy)
        if not _sm_hors_ecran(fx_, fy_, 80):
            pygame.draw.circle(ecran, melange(f[3], (0, 0, 0), min(1.0, age)), (fx_, fy_), max(2, int(f[4] * (0.35 + age))), 3)


def _sm_dessiner_commandes():
    aim, viser, tir = _arene_geo()
    ecran.blit(SURF_SOCLE_JOY, (aim[0] - JOY_RAYON_SOCLE - 6, aim[1] - JOY_RAYON_SOCLE - 6))
    DRAW.circle(ecran, ROUGE_ALERTE, aim, JOY_RAYON_SOCLE, 4)
    kx, ky = int(aim[0] + SM["aim_kx"]), int(aim[1] + SM["aim_ky"])
    DRAW.circle(ecran, (170, 30, 40), (kx, ky), JOY_RAYON_MANETTE)
    DRAW.circle(ecran, (255, 120, 120), (kx, ky), max(2, JOY_RAYON_MANETTE - 4))
    for pos, lab, col, actif in ((viser, "AUTO" if SM["lock"] is not None else "VISER", (0, 170, 255), SM["viser"]), (tir, "TIR", ROUGE_ALERTE, SM["tir"])):
        if actif:
            DRAW.circle(ecran, (col[0] // 2, col[1] // 2, col[2] // 2), pos, _AR_RBTN)
        DRAW.circle(ecran, col, pos, _AR_RBTN, 4)
        t = _sa_hud_texte(("btn", lab), police_petite, lab, BLANC_NEON)
        ecran.blit(t, (pos[0] - t.get_width() // 2, pos[1] - t.get_height() // 2))


def santa_mission_hud(z, now):
    """Vie, cadeaux, objectif, messages, sommeil du Père Noël, alerte."""
    cx = LARGEUR // 2
    maison = z["nom"] == "maison"
    if maison:
        pv = max(0.0, SM["pv"]) / SM_PV
        pygame.draw.rect(ecran, (14, 18, 36), (cx - 150, 90, 300, 22), 0, border_radius=8)
        if pv > 0.02:
            pygame.draw.rect(ecran, (60, 220, 90) if pv > 0.4 else ROUGE_ALERTE, (cx - 146, 94, max(4, int(292 * pv)), 14), 0, border_radius=6)
        pygame.draw.rect(ecran, BLANC_NEON, (cx - 150, 90, 300, 22), 2, border_radius=8)
        n = SM["nb_cadeaux"]
        tot = max(1, len(SM["cadeaux"]))
        t = _sa_hud_texte(("cad", n, tot), police_jeu, "CADEAUX  %d / %d" % (n, tot), JAUNE_CYBER)
        ecran.blit(t, (cx - t.get_width() // 2, 118))
        if SM["kills"]:
            k = _sa_hud_texte(("kills", SM["kills"]), police_petite, "ENNEMIS ÉLIMINÉS : %d" % SM["kills"], BLANC_NEON)
            ecran.blit(k, (cx - k.get_width() // 2, 150))
    obj = ("Rejoins la propriété du Père Noël (portail à l'est)" if not maison else
           ("FUIS ! Sors par la porte de secours et rejoins le traîneau, à l'est du jardin" if SM["phase"] == "fuite" else "Trouve les cadeaux cachés dans les pièces de la maison"))
    o = _sa_hud_texte(("obj", obj), police_petite, obj, BLANC_NEON)
    ecran.blit(o, (cx - o.get_width() // 2, 62))
    if now - SM["msg_t"] < SM.get("msg_d", 5.0) and SM["msg"]:
        m = _sa_hud_texte(("msg", SM["msg"]), police_jeu, SM["msg"], BLANC_NEON)
        r = pygame.Rect(cx - m.get_width() // 2 - 20, HAUTEUR - 160, m.get_width() + 40, m.get_height() + 22)
        pygame.draw.rect(ecran, (14, 18, 36), r, 0, border_radius=14)
        pygame.draw.rect(ecran, JAUNE_CYBER, r, 2, border_radius=14)
        ecran.blit(m, (r.x + 20, r.y + 11))
    if not maison:
        return
    if SM["phase"] == "fuite":                                              # flèche vers la porte de secours, puis vers le traîneau
        p = z["porte_secours"]["rect"]
        tr = z["traineau"]
        if SANTA["x"] < p[2] + 40:
            _sm_fleche(z, (p[0] + p[2]) / 2.0, (p[1] + p[3]) / 2.0, "SORTIE")
        else:
            _sm_fleche(z, tr["x"] + 190, tr["y"] + 140, "TRAÎNEAU")
    if now < SM["flash_t"]:
        v = int(200 * (SM["flash_t"] - now) / 0.45)
        ecran.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    sp = z.get("santa_pos")
    if sp and not SM["santa_reveille"] and (SM["bruit"] > 4 or math.hypot(SANTA["x"] - sp[0], SANTA["y"] - sp[1]) < 700):
        pygame.draw.rect(ecran, (14, 18, 36), (cx - 110, HAUTEUR - 56, 220, 14), 0, border_radius=6)
        pygame.draw.rect(ecran, (255, 190, 60) if SM["bruit"] < 70 else ROUGE_ALERTE, (cx - 108, HAUTEUR - 54, max(4, int(216 * min(1.0, SM["bruit"] / 100.0))), 10), 0, border_radius=5)
        s = _sa_hud_texte("sommeil", police_petite, "SOMMEIL DU PÈRE NOËL", BLANC_NEON)
        ecran.blit(s, (cx - s.get_width() // 2, HAUTEUR - 80))
    if SM["alerte"] > 0 and int(now * 4) % 2 == 0:
        a = _sa_hud_texte("alerte", police_jeu, "ALERTE !", ROUGE_ALERTE)
        ecran.blit(a, (cx - a.get_width() // 2, 180))
        pygame.draw.rect(ecran, ROUGE_ALERTE, (0, 0, LARGEUR, HAUTEUR), 6)
    if now - SM["degat_t"] < 0.22:
        ecran.fill((70, 0, 0), special_flags=pygame.BLEND_RGB_ADD)
    if SM["mort_t"] >= 0:
        ecran.fill((90, 0, 0), special_flags=pygame.BLEND_RGB_ADD)
        d = _sa_hud_texte("mort", police_jeu, "ÉLIMINÉ — retour à l'entrée de la propriété...", BLANC_NEON)
        ecran.blit(d, (cx - d.get_width() // 2, HAUTEUR // 2 - 20))
    _sm_dessiner_commandes()


# ==================== FIN DE LA MISSION : réveil, fuite, traîneau, cinématique, « MISSION ACCOMPLIE » ====================
# (les récompenses ne sont pas encore branchées : voir santa_mission_recompenses)
_SM_SPR = {}
_SM_FIN_FONTS = {}


def _sm_police(taille):
    f = _SM_FIN_FONTS.get(taille)
    if f is None:
        f = _SM_FIN_FONTS[taille] = pygame.font.SysFont(None, taille)
    return f


def santa_mission_recompenses(stats):
    """Donne les récompenses (5 000 pièces + skin « Commando du Père Noël »), une seule fois par compte."""
    SM["recomp"] = santa_recompenses_donner()


# ---------- le déclenchement de la fuite (dernier cadeau ramassé) ----------
def _sm_ouvrir_porte(z):
    p = z.get("porte_secours")
    if not p or p["ouverte"]:
        return
    p["ouverte"] = True
    if p["rect"] in z["rects"]:
        z["rects"].remove(p["rect"])
    _sa_indexer(z)
    cols, rows, tab = SM["nav"]
    c0, r0 = int(p["rect"][0] // _SM_NC), int(p["rect"][1] // _SM_NC)
    for r in range(r0 - 3, r0 + 6):                                   # la grille de déplacement des ennemis apprend que la porte est ouverte
        for c in range(c0 - 3, c0 + 4):
            if 0 <= c < cols and 0 <= r < rows:
                tab[r * cols + c] = 0 if _sa_bloque(z, c * _SM_NC + _SM_NC // 2, r * _SM_NC + _SM_NC // 2, 20) else 1


def _sm_renforts(z):
    """Des gardes et des drones supplémentaires arrivent dans le jardin est, autour du traîneau."""
    p = z["porte_secours"]["rect"]
    att = _sm_atteignables(SM["nav"], p[2] + 60, (p[1] + p[3]) / 2.0)
    rng = random.Random(777)
    cible = (p[2] + 60, (p[1] + p[3]) / 2.0)
    T = SA_T
    for (k, c0, r0, c1, r1, skin, n) in (("garde", 97, 17, 108, 23.5, "mercenaire_rouge", 3), ("drone", 97, 17, 108, 23.5, None, 1),
                                         ("garde", 96, 34, 108, 46, "commandant_dore", 3), ("drone", 96, 34, 108, 46, None, 1),
                                         ("garde", 96, 5, 108, 10, "tireur_delite", 2), ("garde", 103, 19, 108, 23.5, "mercenaire_rouge", 1)):
        for _ in range(n):
            pt = _sm_point_libre(z, rng, c0, r0, c1, r1, att, 28)
            if pt is None:
                continue
            e = _sm_ennemi(k, pt[0], pt[1], _sm_route(z, rng, pt[0], pt[1], att, 3, 500), len(SM["ennemis"]), skin)
            e["etat"], e["cible"], e["t_etat"] = "enquete", cible, 14.0       # ils viennent vérifier la porte de secours
            SM["ennemis"].append(e)


def _sm_declencher_fuite(z, now):
    SM["phase"], SM["alerte"] = "fuite", 9999.0
    if not SM["santa_reveille"]:
        _sm_reveiller_pere_noel(z, True)                                # réveil brusque (le « Nice List » reste valable)
    SM["shake_t"], SM["flash_t"], SM["reveil_t"] = now + 0.9, now + 0.45, now
    _sm_ouvrir_porte(z)
    _sm_renforts(z)
    _sm_msg("FUIS ! Sors par la porte de secours et rejoins le traîneau à l'est du jardin !", 9.0)
    _sm_jouer("alarme", 1.0)


# ---------- le traîneau : sprite dessiné par le code (garé, ou chargé avec ton personnage et les cadeaux) ----------
def _sm_sprite_traineau(charge, gal=0):
    cle = (charge, gal)
    s = _SM_SPR.get(cle)
    if s is not None:
        return s
    s = _SM_SPR[cle] = pygame.Surface((640, 270), pygame.SRCALPHA)
    pg = pygame.draw
    OR, ROUGE = (222, 170, 70), (190, 35, 45)
    pg.line(s, (200, 204, 216), (30, 214), (340, 214), 8)                                  # patins
    pg.line(s, (200, 204, 216), (340, 214), (366, 190), 7)
    pg.line(s, (200, 204, 216), (366, 190), (368, 166), 6)
    pg.rect(s, ROUGE, (40, 112, 290, 94), 0, border_radius=42)                              # corps
    pg.rect(s, (140, 22, 34), (68, 130, 234, 58), 0, border_radius=26)
    pg.rect(s, OR, (40, 112, 290, 9), 0, border_radius=4)
    pg.rect(s, OR, (46, 196, 278, 8), 0, border_radius=4)
    pg.rect(s, ROUGE, (24, 82, 56, 70), 0, border_radius=14)                                # dossier
    pg.rect(s, OR, (24, 82, 56, 8), 0, border_radius=4)
    for k in range(6):
        pg.circle(s, _NOEL_AMPOULES[k % 4], (74 + k * 44, 130), 6)
    if charge:
        for i, g in enumerate(SM.get("cadeaux") or [{"col": c} for c in _SA_CADEAUX]):       # les cadeaux du braquage dans le traîneau
            x, y = 92 + (i % 3) * 66, 100 - (i // 3) * 30
            pg.rect(s, g["col"], (x, y, 46, 36), 0, border_radius=4)
            pg.rect(s, (255, 214, 90), (x + 20, y, 7, 36))
            pg.rect(s, (255, 214, 90), (x, y + 14, 46, 7))
            pg.circle(s, (255, 214, 90), (x + 14, y - 3), 6)
            pg.circle(s, (255, 214, 90), (x + 32, y - 3), 6)
        img = img_joueur_droite
        s.blit(img, (250 - img.get_width() // 2, 70 - img.get_height() // 2))
    for (rx, ry) in ((400, 160), (520, 150)):                                               # rennes (face à droite)
        pg.line(s, (110, 80, 50), (330, 160), (rx - 30, ry), 3)
        for j, dx in enumerate((-26, -10, 12, 28)):
            haut = 16 if (j + gal) % 2 == 0 else -4
            pg.line(s, (90, 58, 34), (rx + dx, ry + 14), (rx + dx + (10 if gal else -6), ry + 36 + haut // 2), 6)
        pg.ellipse(s, (120, 76, 46), (rx - 42, ry - 24, 84, 48))
        pg.circle(s, (136, 88, 54), (rx + 50, ry - 16), 18)
        pg.circle(s, (230, 40, 50), (rx + 66, ry - 12), 7)
        pg.line(s, (200, 176, 130), (rx + 44, ry - 30), (rx + 36, ry - 62), 4)
        pg.line(s, (200, 176, 130), (rx + 54, ry - 30), (rx + 62, ry - 62), 4)
        pg.line(s, (200, 176, 130), (rx + 36, ry - 62), (rx + 24, ry - 74), 3)
        pg.line(s, (200, 176, 130), (rx + 62, ry - 62), (rx + 74, ry - 74), 3)
    return s


def _sm_dessiner_traineau_gare(z, ox, oy):
    tr = z.get("traineau")
    if not tr:
        return
    sx, sy = int(tr["x"] + ox), int(tr["y"] + oy)
    if _sm_hors_ecran(sx + 300, sy + 100, 520):
        return
    pygame.draw.ellipse(ecran, (4, 6, 14), (sx + 20, sy + 190, 330, 40))
    pygame.draw.ellipse(ecran, (4, 6, 14), (sx + 360, sy + 170, 220, 34))
    ecran.blit(_sm_sprite_traineau(False), (sx, sy))
    if SM.get("phase") == "fuite":
        ecran.blit(_glow((110, 90, 24), 230), (sx + 190 - 230, sy + 140 - 230), special_flags=pygame.BLEND_RGB_ADD)
        if int(_time.time() * 3) % 2 == 0:
            t = _sa_hud_texte("tr_marque", police_jeu, "TRAÎNEAU", JAUNE_CYBER)
            ecran.blit(t, (sx + 190 - t.get_width() // 2, sy - 40))


def _sm_dessiner_porte_secours(z, ox, oy, now):
    p = z.get("porte_secours")
    if not p:
        return
    x0, y0, x1, y1 = p["rect"]
    sx, sy = int(x0 + ox), int(y0 + oy)
    if _sm_hors_ecran(sx, sy, 160):
        return
    if not p["ouverte"]:
        pygame.draw.rect(ecran, (78, 84, 98), (sx + 4, sy + 4, int(x1 - x0) - 8, int(y1 - y0) - 8), 0, border_radius=4)
        pygame.draw.rect(ecran, (150, 156, 170), (sx + 4, sy + 4, int(x1 - x0) - 8, int(y1 - y0) - 8), 3, border_radius=4)
        pygame.draw.rect(ecran, (190, 40, 50), (sx + 20, sy + 52, 24, 24), 0, border_radius=4)
    else:
        ecran.blit(_glow((20, 110, 50) if int(now * 3) % 2 == 0 else (10, 60, 30), 120), (sx + 32 - 120, sy + 64 - 120), special_flags=pygame.BLEND_RGB_ADD)
        t = _sa_hud_texte("porte_sortie", police_petite, "SORTIE", (120, 255, 150))
        ecran.blit(t, (sx + 32 - t.get_width() // 2, sy - 22))


def _sm_dessiner_pere_noel_reveille(z, ox, oy, now):
    sp = z.get("santa_pos")
    if not sp or not SM["santa_reveille"]:
        return
    sx, sy = int(sp[0] + ox), int(sp[1] + oy)
    if _sm_hors_ecran(sx, sy, 200):
        return
    pg = pygame.draw
    sec = math.sin(now * 14.0) * 3.0 if now - SM["reveil_t"] < 3.0 else 0.0                    # il s'agite quelques secondes
    pg.rect(ecran, (190, 35, 45), (sx - 36, sy - 74 + int(sec), 72, 64), 0, border_radius=14)    # torse assis dans le lit
    pg.circle(ecran, (242, 200, 165), (sx, sy - 88 + int(sec)), 28)                            # tête
    pg.ellipse(ecran, (255, 255, 255), (sx - 30, sy - 80 + int(sec), 60, 50))                  # barbe
    pg.ellipse(ecran, (200, 35, 45), (sx - 32, sy - 124 + int(sec), 64, 38))                   # bonnet
    pg.circle(ecran, (255, 255, 255), (sx + 34, sy - 112 + int(sec)), 10)
    for dx in (-10, 10):
        pg.circle(ecran, (255, 255, 255), (sx + dx, sy - 92 + int(sec)), 7)                    # yeux grands ouverts
        pg.circle(ecran, (20, 20, 30), (sx + dx, sy - 92 + int(sec)), 3)
    pg.ellipse(ecran, (60, 10, 14), (sx - 8, sy - 74 + int(sec), 16, 14))                      # bouche ouverte : « HO ! »
    pg.line(ecran, (190, 35, 45), (sx - 36, sy - 60), (sx - 60, sy - 96 - int(sec)), 9)        # bras levés
    pg.line(ecran, (190, 35, 45), (sx + 36, sy - 60), (sx + 60, sy - 96 + int(sec)), 9)


# ---------- flèche vers l'objectif (porte de secours, puis traîneau) ----------
def _sm_fleche(z, tx, ty, etiquette):
    ox, oy = SM.get("cam", (0, 0))
    sx, sy = tx - ox, ty - oy
    if 80 < sx < LARGEUR - 80 and 80 < sy < HAUTEUR - 80:
        return
    cx, cy = LARGEUR / 2.0, HAUTEUR / 2.0
    a = math.atan2(sy - cy, sx - cx)
    rx, ry = LARGEUR * 0.40, HAUTEUR * 0.38
    px, py = cx + math.cos(a) * rx, cy + math.sin(a) * ry
    pts = [(px + math.cos(a) * 26, py + math.sin(a) * 26), (px + math.cos(a + 2.5) * 22, py + math.sin(a + 2.5) * 22), (px + math.cos(a - 2.5) * 22, py + math.sin(a - 2.5) * 22)]
    pygame.draw.polygon(ecran, JAUNE_CYBER if int(_time.time() * 3) % 2 == 0 else ROUGE_ALERTE, [(int(x), int(y)) for x, y in pts])
    d = int(math.hypot(tx - SANTA["x"], ty - SANTA["y"]) / 50)
    t = _sa_hud_texte(("fl", etiquette, d), police_petite, "%s  %d m" % (etiquette, d), BLANC_NEON)
    ecran.blit(t, (int(px - t.get_width() / 2), int(py + (30 if py < cy else -44))))


# ---------- cinématique : le traîneau décolle ----------
CINE_DUREE = 11.5


def _sm_demarrer_cine(z, now):
    tr = z["traineau"]
    SM["phase"] = "cine"
    SM["t_fin"] = now
    SM["balles"], SM["balles_e"], SM["fx"] = [], [], []
    veil = pygame.Surface((LARGEUR, HAUTEUR))
    veil.fill((6, 8, 26))
    rng = random.Random(4)
    SM["cine"] = {"t0": now, "x": tr["x"], "y": tr["y"], "part": [], "tirs": [], "veil": veil, "etoiles": [(rng.uniform(0, LARGEUR), rng.uniform(0, HAUTEUR * 0.8), rng.uniform(0, 6.28), rng.choice((1, 2, 2, 3))) for _ in range(110)],
                  "cam": None, "p0": (SANTA["x"], SANTA["y"]), "last": now}


def _sm_cine_position(c, t):
    """Position au sol (gx, gy) et altitude du traîneau à l'instant t de la cinématique."""
    gx, gy, alt = c["x"], c["y"], 0.0
    if t >= 1.8:
        u = min(t, 3.6) - 1.8                                           # il prend de la vitesse au sol
        gx += 0.5 * 70.0 * u * u
    if t >= 3.6:
        u = t - 3.6                                                     # puis il décolle : il monte vers le ciel, un peu vers la droite
        gx += 0.5 * 70.0 * 1.8 ** 2 + 30.0 * u
        alt = 25.0 * u + 70.0 * u * u
    return gx, gy, alt


def _sm_cine_jouer(z, now):
    c = SM["cine"]
    t = now - c["t0"]
    dt = min(0.05, max(0.001, clock.get_time() / 1000.0))
    if t > 3.0 and clic_detecte:
        t = CINE_DUREE + 1
    if pygame.key.get_pressed()[pygame.K_ESCAPE]:
        t = CINE_DUREE + 1
    if t >= CINE_DUREE:
        SM["phase"] = "fin"
        SM["fin"] = {"t0": now}
        santa_mission_recompenses({"cadeaux": SM["nb_cadeaux"], "temps": SM["t_fin"] - (SM.get("t_debut") or SM["t_fin"]), "kills": SM["kills"], "nice": SM["nice"]})
        return
    gx, gy, alt = _sm_cine_position(c, t)
    # caméra : sur le traîneau jusqu'au décollage, puis elle reste en place (il s'envole)
    if t < 3.6 or c["cam"] is None:
        cx_ = gx + 190
        cam_x = int(min(max(cx_ - LARGEUR // 2, 0), max(0, z["w"] - LARGEUR)))
        cam_y = int(min(max(gy + 100 - HAUTEUR // 2, 0), max(0, z["h"] - HAUTEUR)))
        if t >= 3.4:
            c["cam"] = (cam_x, cam_y)
    else:
        cam_x = c["cam"][0]
        cam_y = int(max(0, c["cam"][1] - 0.6 * alt))                    # la caméra monte avec lui (jusqu'en haut de la carte)
    _sa_gerer(z, cam_x, cam_y, True)
    for a in range(max(0, cam_x // SA_CH), min(z["nc"] - 1, (cam_x + LARGEUR) // SA_CH) + 1):
        for b in range(max(0, cam_y // SA_CH), min(z["nr"] - 1, (cam_y + HAUTEUR) // SA_CH) + 1):
            surf = SANTA["surf"].get((a, b))
            if surf is not None:
                ecran.blit(surf, (a * SA_CH - cam_x, b * SA_CH - cam_y))
            else:
                ecran.fill(z["fond"], (a * SA_CH - cam_x, b * SA_CH - cam_y, SA_CH, SA_CH))
    ox, oy = -cam_x, -cam_y
    # les gardes et les drones restent au sol : on les voit, immobiles, tirer vers le ciel
    for e in SM["ennemis"]:
        if e["mort"]:
            continue
        sx, sy = int(e["x"] + ox), int(e["y"] + oy)
        if _sm_hors_ecran(sx, sy, 100):
            continue
        if e["k"] == "drone":
            _sm_dessiner_drone(e, sx, sy, now)
        else:
            _sm_dessiner_garde(e, sx, sy)
        if t > 3.2 and t < 7.0 and int(now * 6 + e["id"]) % 4 == 0:
            sxs, sys_ = int(gx + 190 + ox), int(gy + 100 + oy - alt)
            a = math.atan2(sys_ - sy, sxs - sx)
            pygame.draw.line(ecran, (255, 150, 80), (sx, sy), (int(sx + math.cos(a) * 120), int(sy + math.sin(a) * 120)), 3)
    # le traîneau
    gal = int(now * 8) % 2 if t > 1.8 else 0
    spr = _sm_sprite_traineau(True, gal)
    sx, sy = int(gx + ox), int(gy + oy)
    if alt <= 0.0:
        pygame.draw.ellipse(ecran, (4, 6, 14), (sx + 20, sy + 190, 330, 40))
        pygame.draw.ellipse(ecran, (4, 6, 14), (sx + 360, sy + 170, 220, 34))
        if t > 1.8:                                                     # poudreuse soulevée par les patins
            for _ in range(3):
                c["part"].append([gx + random.uniform(20, 300), gy + 214, random.uniform(-50, 50), random.uniform(-90, -20), 0.0])
        ecran.blit(spr, (sx, sy))
    else:
        u = max(0.0, (t - 3.6) / 4.6)
        echelle = max(0.2, 1.0 - 0.8 * min(1.0, u))
        ombre = max(0.2, 1.0 - alt / 900.0)
        pygame.draw.ellipse(ecran, (4, 6, 14), (int(sx + 20), int(sy + 190), int(330 * ombre), int(40 * ombre)))
        img = pygame.transform.rotozoom(spr, min(16.0, 5.0 + u * 14.0), echelle)
        px, py = sx + 320 * (1 - echelle) * 0.5, sy - alt
        ecran.blit(img, (int(px), int(py + 135 * (1 - echelle))))
        c["part"].append([gx + 20, gy - alt + 150, random.uniform(-60, -10), random.uniform(10, 60), 0.0])
        ecran.blit(_glow((120, 96, 30), 130), (int(px + 160 * echelle) - 130, int(py + 135) - 130), special_flags=pygame.BLEND_RGB_ADD)
    restantes = []
    for p in c["part"]:
        p[4] += dt
        if p[4] < 1.3:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            restantes.append(p)
            pt = (int(p[0] + ox), int(p[1] + oy))
            if p[1] < gy + 200 and alt > 0:
                pygame.draw.circle(ecran, melange((255, 220, 110), (0, 0, 0), min(1.0, p[4] / 1.3)), pt, max(1, int(5 * (1 - p[4] / 1.3))))
            else:
                pygame.draw.circle(ecran, (226, 234, 250), pt, max(1, int(7 * (1 - p[4] / 1.3))))
    c["part"] = restantes[-160:]
    # la nuit tombe sur la propriété pendant que le traîneau s'éloigne
    nuit = max(0.0, min(1.0, (t - 4.2) / 4.0))
    if nuit > 0:
        c["veil"].set_alpha(int(215 * nuit))
        ecran.blit(c["veil"], (0, 0))
        for (x, y, ph, tail) in c["etoiles"]:
            if nuit > 0.3 and math.sin(now * 3 + ph) > -0.3:
                pygame.draw.circle(ecran, (235, 240, 255), (int(x), int(y)), tail)
        if t > 6.0:
            ecran.blit(_glow((70, 76, 110), 230), (int(LARGEUR * 0.82) - 230, int(HAUTEUR * 0.2) - 230), special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.circle(ecran, (236, 238, 220), (int(LARGEUR * 0.82), int(HAUTEUR * 0.2)), 46)
        if alt > 0:                                                     # le traîneau reste visible au-dessus du voile
            u = max(0.0, (t - 3.6) / 4.6)
            echelle = max(0.2, 1.0 - 0.8 * min(1.0, u))
            img = pygame.transform.rotozoom(spr, min(16.0, 5.0 + u * 14.0), echelle)
            px, py = sx + 320 * (1 - echelle) * 0.5, sy - alt
            ecran.blit(img, (int(px), int(py + 135 * (1 - echelle))))
    if t > 8.0:
        txt = _sa_hud_texte("joyeux_noel", _sm_police(92), "JOYEUX NOËL !", (255, 226, 140))
        al = min(1.0, (t - 8.0) / 1.2)
        txt2 = txt.copy()
        txt2.set_alpha(int(255 * al))
        ecran.blit(txt2, (LARGEUR // 2 - txt.get_width() // 2, int(HAUTEUR * 0.42)))
    if t > 3.0:
        sk = _sa_hud_texte("skip", police_petite, "Touche l'écran pour passer", (170, 180, 210))
        ecran.blit(sk, (LARGEUR // 2 - sk.get_width() // 2, HAUTEUR - 40))


# ---------- écran de fin : « MISSION ACCOMPLIE » ----------
# ==================== RÉCOMPENSES DE LA MISSION : 5 000 pièces + skin « Commando du Père Noël » (une seule fois par compte) ====================
SANTA_PIECES = 5000
SKIN_NOEL_ID = "noel_mission"                     # identifiant du skin (envoyé aux autres joueurs en multijoueur)
SKIN_NOEL_NOM = "Commando du Père Noël"
_SKIN_NOEL = {"img": None, "grand": None}


def _skin_noel_img():
    """Sprite du skin de la mission (fichier skin_noel_mission.png, 160×160) réduit à la taille des autres personnages."""
    if _SKIN_NOEL["img"] is None:
        brut = pygame.image.load(_asset("skin_noel_mission.png")).convert_alpha()
        _SKIN_NOEL["grand"] = brut
        _SKIN_NOEL["img"] = pygame.transform.smoothscale(brut, (TAILLE_PERSO, TAILLE_PERSO))
    return _SKIN_NOEL["img"]


def skin_noel_porte():
    return bool(BOUTIQUE.get("skin_noel") and BOUTIQUE.get("skin_noel_actif"))


def _skin_noel_publier(porte):
    """Informe la page web (donc les autres joueurs en multijoueur) du skin porté."""
    if not IS_WEB:
        return
    try:
        _pfs.window.flexSkinMission = SKIN_NOEL_ID if porte else ""
    except Exception:
        pass


def skin_noel_basculer():
    if not BOUTIQUE.get("skin_noel"):
        return
    BOUTIQUE["skin_noel_actif"] = not BOUTIQUE.get("skin_noel_actif")
    sauvegarder_boutique()
    _appliquer_skin()


def santa_recompenses_donner():
    """Donne les récompenses UNE SEULE FOIS : 5 000 pièces + le skin (porté tout de suite). Enregistré dans la sauvegarde (signée) du joueur,
    donc aussi dans sa sauvegarde en ligne. À renforcer plus tard avec une vérification côté serveur (Worker)."""
    if BOUTIQUE.get("santa_fait"):
        return {"pieces": 0, "skin_nouveau": False, "deja": True}
    BOUTIQUE["santa_fait"] = True
    BOUTIQUE["pieces"] += SANTA_PIECES
    nouveau = not BOUTIQUE.get("skin_noel")
    BOUTIQUE["skin_noel"], BOUTIQUE["skin_noel_actif"] = True, True
    sauvegarder_boutique()
    _appliquer_skin()
    return {"pieces": SANTA_PIECES, "skin_nouveau": nouveau, "deja": False}


# ---------- menu : une fois la mission accomplie, l'icône SANTA ouvre cette fenêtre (plus de rejouer) ----------
def _santa_test_outils():
    return _santa_est_admin() or (SANTA_TEST_LOCAL and not IS_WEB)


def _santa_modal_rects():
    k = _sm_k()
    cx, cy = LARGEUR // 2, HAUTEUR // 2
    cles = ("skin", "rejouer", "reinit", "fermer") if _santa_test_outils() else ("skin", "fermer")
    pas, bh = int(70 * k), int(58 * k)
    haut = int(250 * k) + len(cles) * pas
    p = pygame.Rect(cx - int(380 * k), max(6, cy - haut // 2), int(760 * k), haut)
    b, y = {}, p.y + int(226 * k)
    for cle in cles:
        b[cle] = pygame.Rect(cx - int(300 * k), y, int(600 * k), bh)
        y += pas
    return p, b


def dessiner_modal_santa():
    if not SANTA.get("modal"):
        return
    k = _sm_k()
    p, b = _santa_modal_rects()
    veil = _SA_HUD.get("veil_modal")
    if veil is None or veil.get_size() != (LARGEUR, HAUTEUR):
        veil = _SA_HUD["veil_modal"] = pygame.Surface((LARGEUR, HAUTEUR))
        veil.fill((0, 0, 0))
        veil.set_alpha(160)
    ecran.blit(veil, (0, 0))
    pygame.draw.rect(ecran, (14, 18, 40), p, 0, border_radius=int(22 * k))
    pygame.draw.rect(ecran, ROUGE_ALERTE, p, 3, border_radius=int(22 * k))
    t = _sa_hud_texte(("md_t", int(k * 100)), _sm_police(int(66 * k)), "MISSION ACCOMPLIE", (255, 226, 140))
    ecran.blit(t, (p.centerx - t.get_width() // 2, p.y + int(22 * k)))
    taille = int(130 * k)
    try:
        _skin_noel_img()
        ecran.blit(pygame.transform.smoothscale(_SKIN_NOEL["grand"], (taille, taille)), (p.x + int(50 * k), p.y + int(88 * k)))
    except Exception:
        pass
    portee = bool(BOUTIQUE.get("skin_noel_actif"))
    l1 = _sa_hud_texte("md_1", police_jeu, "Tu as volé les cadeaux du Père Noël !", BLANC_NEON)
    l2 = _sa_hud_texte("md_2", police_petite, "Skin « %s »" % SKIN_NOEL_NOM, (255, 214, 120))
    l3 = _sa_hud_texte(("md_3", portee), police_petite, "Tu le portes actuellement." if portee else "Tu ne le portes pas pour le moment.", (190, 200, 230))
    xt = p.x + int(50 * k) + taille + int(24 * k)
    ecran.blit(l1, (xt, p.y + int(96 * k)))
    ecran.blit(l2, (xt, p.y + int(140 * k)))
    ecran.blit(l3, (xt, p.y + int(170 * k)))
    nom = {"skin": "RETIRER LE SKIN" if portee else "PORTER LE SKIN", "fermer": "FERMER", "rejouer": "REJOUER (TEST)", "reinit": "RÉINITIALISER (TEST)"}
    col = {"skin": VERT_FLUO, "fermer": ROUGE_ALERTE, "rejouer": CYAN_NEON, "reinit": JAUNE_CYBER}
    for cle, r in b.items():
        bouton_neon(r, col[cle], nom[cle], police_bouton)


def _santa_modal_clic(x, y):
    p, b = _santa_modal_rects()
    if b["fermer"].collidepoint(x, y) or not p.collidepoint(x, y):
        SANTA["modal"] = False
    elif b["skin"].collidepoint(x, y):
        skin_noel_basculer()
    elif "rejouer" in b and b["rejouer"].collidepoint(x, y):
        SANTA["modal"] = False
        lancer_transition(("santa",))
    elif "reinit" in b and b["reinit"].collidepoint(x, y):
        BOUTIQUE["santa_fait"], BOUTIQUE["skin_noel"], BOUTIQUE["skin_noel_actif"] = False, False, False
        sauvegarder_boutique()
        _appliquer_skin()
        SANTA["modal"] = False


def _sm_fin_jouer(z, now):
    """Écran « MISSION ACCOMPLIE » (s'adapte à la taille de l'écran) : statistiques, récompenses, skin, MENU PRINCIPAL."""
    k = _sm_k()
    f = SM["fin"]
    t = now - f["t0"]
    c = SM["cine"]
    r_ = SM.get("recomp") or {"pieces": 0, "skin_nouveau": False, "deja": True}
    ecran.fill((6, 8, 26))
    for (x, y, ph, tail) in c["etoiles"]:
        if math.sin(now * 3 + ph) > -0.3:
            pygame.draw.circle(ecran, (235, 240, 255), (int(x), int(y)), tail)
    ecran.blit(_glow((70, 76, 110), 230), (int(LARGEUR * 0.82) - 230, int(HAUTEUR * 0.2) - 230), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.circle(ecran, (236, 238, 220), (int(LARGEUR * 0.82), int(HAUTEUR * 0.2)), 46)
    dt = min(0.07, clock.get_time() / 1000.0)
    for fl in SANTA["neige"]:                                           # la neige continue de tomber
        fl[1] += fl[2] * dt
        fl[0] += fl[3] * dt
        if fl[1] > HAUTEUR + 4:
            fl[1], fl[0] = -4.0, random.uniform(0, LARGEUR)
        ecran.fill((236, 243, 255), (int(fl[0]), int(fl[1]), fl[4], fl[4]))
    al = min(1.0, t / 0.8)
    pw, ph = int(min(LARGEUR - 24, 920 * k)), int(min(HAUTEUR - 16, 790 * k))
    px, py = LARGEUR // 2 - pw // 2, max(8, HAUTEUR // 2 - ph // 2) + int((1 - al) * 30)
    pygame.draw.rect(ecran, (14, 18, 40), (px, py, pw, ph), 0, border_radius=int(24 * k))
    pygame.draw.rect(ecran, ROUGE_ALERTE, (px, py, pw, ph), 4, border_radius=int(24 * k))
    for i in range(int(pw // 36)):                                      # guirlande en haut du panneau
        pygame.draw.circle(ecran, _NOEL_AMPOULES[i % 4], (px + 24 + i * 36, py + 12 + int(math.sin(i * 0.9) * 4)), 6)
    kk = int(k * 100)
    titre = _sa_hud_texte(("fin_titre", kk), _sm_police(int(96 * k)), "MISSION ACCOMPLIE", (255, 226, 140))
    ecran.blit(titre, (LARGEUR // 2 - titre.get_width() // 2, py + int(34 * k)))
    noel = _sa_hud_texte(("fin_noel", kk), _sm_police(int(58 * k)), "Joyeux Noël à toi !", (255, 110, 120))
    ecran.blit(noel, (LARGEUR // 2 - noel.get_width() // 2, py + int(108 * k)))
    temps = int((SM["t_fin"] - (SM.get("t_debut") or SM["t_fin"])))
    lignes = ["Cadeaux volés : %d / %d" % (SM["nb_cadeaux"], max(1, len(SM["cadeaux"]))), "Temps : %d min %02d s" % (temps // 60, temps % 60),
              "Ennemis éliminés : %d" % SM["kills"]]
    y = py + int(170 * k)
    for l in lignes:
        s = _sa_hud_texte(("fin_l", l), police_jeu, l, BLANC_NEON)
        ecran.blit(s, (LARGEUR // 2 - s.get_width() // 2, y))
        y += int(42 * k)
    if SM["nice"]:
        s = _sa_hud_texte("fin_nice", police_petite, "NICE LIST : tu n'as pas réveillé le Père Noël avant la fin !", (120, 255, 150))
        ecran.blit(s, (LARGEUR // 2 - s.get_width() // 2, y + 2))
    # ----- récompenses
    y0 = py + int(352 * k)
    pygame.draw.line(ecran, (70, 82, 140), (px + 40, y0 - 10), (px + pw - 40, y0 - 10), 2)
    if t > 1.0:
        if not f.get("son"):
            f["son"] = True
            if not r_["deja"]:
                _sm_jouer("cadeau", 1.0)
        taille = int(160 * k)
        try:
            _skin_noel_img()
            ecran.blit(pygame.transform.smoothscale(_SKIN_NOEL["grand"], (taille, taille)), (px + int(60 * k), y0 + int(8 * k)))
        except Exception:
            pass
        xt = px + int(60 * k) + taille + int(30 * k)
        if r_["deja"]:
            s = _sa_hud_texte("fin_deja", police_jeu, "Récompenses déjà reçues", (190, 200, 230))
            ecran.blit(s, (xt, y0 + int(60 * k)))
        else:
            n = int(r_["pieces"] * min(1.0, (t - 1.0) / 1.6))
            s = _sm_police(int(62 * k)).render(tr("+ %s PIÈCES" % "{:,}".format(n).replace(",", " ")), True, (255, 214, 90))
            ecran.blit(s, (xt, y0 + int(2 * k)))
            tot = _sa_hud_texte(("fin_tot", BOUTIQUE["pieces"]), police_petite, "Tu as maintenant %s pièces" % "{:,}".format(BOUTIQUE["pieces"]).replace(",", " "), (200, 210, 235))
            ecran.blit(tot, (xt, y0 + int(66 * k)))
            if r_["skin_nouveau"]:
                a = _sa_hud_texte("fin_sk1", police_jeu, "SKIN DÉBLOQUÉ !", (120, 255, 150))
                b = _sa_hud_texte("fin_sk2", police_jeu, "« %s »" % SKIN_NOEL_NOM, BLANC_NEON)
                ecran.blit(a, (xt, y0 + int(106 * k)))
                ecran.blit(b, (xt, y0 + int(146 * k)))
    # ----- boutons : porter le skin / MENU PRINCIPAL (toujours visibles, en bas du panneau)
    portee = bool(BOUTIQUE.get("skin_noel_actif"))
    bh = int(62 * k)
    ry = py + ph - bh - int(22 * k)
    bw = int(min(400 * k, (pw - 120) / 2))
    if BOUTIQUE.get("skin_noel"):
        r_skin = pygame.Rect(px + 40, ry, bw, bh)
        r_menu = pygame.Rect(px + pw - 40 - bw, ry, bw, bh)
        bouton_neon(r_skin, CYAN_NEON, "SKIN PORTÉ : OUI" if portee else "SKIN PORTÉ : NON", police_bouton)
    else:
        r_skin = None
        r_menu = pygame.Rect(LARGEUR // 2 - bw // 2, ry, bw, bh)
    bouton_neon(r_menu, VERT_FLUO, "MENU PRINCIPAL", police_bouton)
    if t > 0.6 and clic_detecte:
        if r_skin is not None and r_skin.collidepoint(clic_x, clic_y):
            skin_noel_basculer()
        elif r_menu.collidepoint(clic_x, clic_y):
            parc_liberer()
            lancer_transition(("etat", ETAT_MENU))
    elif t > 0.6 and pygame.key.get_pressed()[pygame.K_ESCAPE]:
        parc_liberer()
        lancer_transition(("etat", ETAT_MENU))


# ---------- confirmation quand on veut quitter la propriété sans avoir tous les cadeaux ----------
def _sm_dialogue_sortie(z, now):
    cx = LARGEUR // 2
    r = pygame.Rect(cx - 380, HAUTEUR // 2 - 150, 760, 300)
    pygame.draw.rect(ecran, (14, 18, 40), r, 0, border_radius=20)
    pygame.draw.rect(ecran, JAUNE_CYBER, r, 3, border_radius=20)
    t1 = _sa_hud_texte("conf1", police_jeu, "Retourner au quartier ?", BLANC_NEON)
    t2 = _sa_hud_texte("conf2", police_petite, "Il te manque encore des cadeaux : la mission n'est pas terminée.", (200, 210, 235))
    ecran.blit(t1, (cx - t1.get_width() // 2, r.y + 34))
    ecran.blit(t2, (cx - t2.get_width() // 2, r.y + 92))
    oui = pygame.Rect(cx - 340, r.y + 170, 320, 64)
    non = pygame.Rect(cx + 20, r.y + 170, 320, 64)
    bouton_neon(oui, ROUGE_ALERTE, "OUI, SORTIR", police_bouton)
    bouton_neon(non, VERT_FLUO, "NON, CONTINUER", police_bouton)
    if clic_detecte:
        if oui.collidepoint(clic_x, clic_y):
            SM["confirm"] = False
            SANTA["cd"] = now + 6.0
            lancer_transition(("santa_zone", "quartier", "retour"))
        elif non.collidepoint(clic_x, clic_y):
            SM["confirm"] = False
            SANTA["y"] -= 170
            SANTA["cd"] = now + 1.0


# ==================== MENU PAUSE DE LA MISSION + écrans adaptés à la taille de l'écran ====================
def _sm_k():
    """Facteur d'échelle de l'interface de la mission : 1.0 sur un grand écran, plus petit sur un téléphone (rien ne sort de l'écran)."""
    return min(1.0, HAUTEUR / 820.0)


def _sm_decaler_temps(d):
    """Après une pause de d secondes, tous les chronomètres de la mission reprennent là où ils s'étaient arrêtés."""
    for cle in ("degat_t", "msg_t", "t_tr", "zz_t", "reveil_t", "shake_t", "flash_t", "t_debut", "flow_t"):
        if SM.get(cle) is not None and SM[cle] > 0:
            SM[cle] += d
    if SM.get("mort_t", -9.0) >= 0:
        SM["mort_t"] += d
    SANTA["cd"] += d
    for f in SM.get("fx", []):
        f[2] += d


def _sm_pause_ouvrir(now):
    SM["pause"], SM["pause_t"], SM["pause_conf"] = True, now, False
    SM["tir"], SM["viser"], SM["id_tir"], SM["id_viser"], SM["id_aim"], SM["aim_actif"] = False, False, None, None, None, False
    SM["aim_kx"], SM["aim_ky"] = 0.0, 0.0


def _sm_pause_reprendre(now):
    SM["pause"] = False
    _sm_decaler_temps(max(0.0, now - SM["pause_t"]))


def _sm_pause_dessiner(z, now):
    """Fenêtre PAUSE : Reprendre, Paramètres, Quitter la mission (avec confirmation). Le jeu est figé derrière."""
    k = _sm_k()
    veil = _SA_HUD.get("veil_pause")
    if veil is None or veil.get_size() != (LARGEUR, HAUTEUR):
        veil = _SA_HUD["veil_pause"] = pygame.Surface((LARGEUR, HAUTEUR))
        veil.fill((0, 0, 0))
        veil.set_alpha(150)
    ecran.blit(veil, (0, 0))
    cx = LARGEUR // 2
    ph = int(470 * k)
    p = pygame.Rect(cx - int(330 * k), HAUTEUR // 2 - ph // 2, int(660 * k), ph)
    pygame.draw.rect(ecran, (14, 18, 40), p, 0, border_radius=int(22 * k))
    pygame.draw.rect(ecran, ROUGE_ALERTE, p, 3, border_radius=int(22 * k))
    bw, bh, pas = int(520 * k), int(62 * k), int(78 * k)
    if SM.get("pause_conf"):
        t1 = _sa_hud_texte(("pz1", int(k * 100)), _sm_police(int(54 * k)), "QUITTER LA MISSION ?", (255, 226, 140))
        t2 = _sa_hud_texte(("pz2", int(k * 100)), police_petite, "Ta progression dans cette mission sera perdue.", (200, 210, 235))
        ecran.blit(t1, (cx - t1.get_width() // 2, p.y + int(40 * k)))
        ecran.blit(t2, (cx - t2.get_width() // 2, p.y + int(118 * k)))
        oui = pygame.Rect(cx - bw // 2, p.y + int(200 * k), bw, bh)
        non = pygame.Rect(cx - bw // 2, p.y + int(200 * k) + pas, bw, bh)
        bouton_neon(oui, ROUGE_ALERTE, "OUI, QUITTER", police_bouton)
        bouton_neon(non, VERT_FLUO, "NON, CONTINUER", police_bouton)
        if clic_detecte and now - SM["pause_t0"] > 0.25:
            if oui.collidepoint(clic_x, clic_y):
                parc_liberer()
                lancer_transition(("etat", ETAT_MENU))
            elif non.collidepoint(clic_x, clic_y):
                SM["pause_conf"], SM["pause_t0"] = False, now
        return
    t = _sa_hud_texte(("pz0", int(k * 100)), _sm_police(int(72 * k)), "PAUSE", (255, 226, 140))
    ecran.blit(t, (cx - t.get_width() // 2, p.y + int(30 * k)))
    b1 = pygame.Rect(cx - bw // 2, p.y + int(124 * k), bw, bh)
    b2 = pygame.Rect(cx - bw // 2, p.y + int(124 * k) + pas, bw, bh)
    b3 = pygame.Rect(cx - bw // 2, p.y + int(124 * k) + 2 * pas, bw, bh)
    bouton_neon(b1, VERT_FLUO, "REPRENDRE", police_bouton)
    bouton_neon(b2, VIOLET_CYBER, "PARAMÈTRES", police_bouton)
    bouton_neon(b3, ROUGE_ALERTE, "QUITTER LA MISSION", police_bouton)
    if clic_detecte and now - SM["pause_t0"] > 0.25:
        if b1.collidepoint(clic_x, clic_y):
            _sm_pause_reprendre(now)
        elif b2.collidepoint(clic_x, clic_y):
            SM["pause_t0"] = now
            lancer_transition(("params", ETAT_PARC))                    # les réglages s'ouvrent ; en les fermant on revient ici
        elif b3.collidepoint(clic_x, clic_y):
            SM["pause_conf"], SM["pause_t0"] = True, now


def jouer_santa():
    z = _SA_ZONES.get(SANTA["zone"])
    now = _time.time()
    phase = SM.get("phase", "fouille")
    if z is not None and phase == "cine":                               # cinématique : le traîneau s'envole
        _sm_cine_jouer(z, now)
        return
    if z is not None and phase == "fin":                                # écran « MISSION ACCOMPLIE »
        _sm_fin_jouer(z, now)
        return
    if z is None:
        parc_liberer()
        lancer_transition(("etat", ETAT_MENU))
        return
    if not SM.get("pause") and not SM.get("confirm") and ((clic_detecte and rect_bouton_pause.collidepoint(clic_x, clic_y)) or pygame.key.get_pressed()[pygame.K_ESCAPE]):
        _sm_pause_ouvrir(now)                                           # le bouton « II » (ou Échap) ouvre le menu pause
        SM["pause_t0"] = now
    dt = min(0.05, max(0.001, clock.get_time() / 1000.0))
    maison = z["nom"] == "maison"
    vivant = SM.get("mort_t", -9.0) < 0 and not SM.get("confirm") and not SM.get("pause")
    # le déplacement suit le TEMPS (et non le nombre d'images) : même vitesse à 30 ou à 60 images par seconde
    f = min(2.6, max(0.5, clock.get_time() / 16.667))
    dx = dy = 0.0
    vit = joueur_vitesse * _facteur_vitesse() * SANTA_VITESSE * f
    if joystick_actif and vivant:
        vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
        dist = math.hypot(vx, vy)
        if dist > CTRL["dz"]:
            dx, dy = vx / dist * vit, vy / dist * vit
            if vx < -15:
                SANTA["face"] = 0
            elif vx > 15:
                SANTA["face"] = 1
    im = _in_deplacement() if vivant else None
    if im is not None:
        dx, dy = im[0] * vit, im[1] * vit
        if im[0] < -0.2:
            SANTA["face"] = 0
        elif im[0] > 0.2:
            SANTA["face"] = 1
    if maison and (dx or dy):
        h = math.hypot(dx, dy)
        SM["dirx"], SM["diry"] = dx / h, dy / h
    n = max(1, int(math.ceil(max(abs(dx), abs(dy)) / 7.0)))           # petits pas : on ne traverse jamais un mur, même si une image est longue
    px_, py_ = dx / n, dy / n
    for _ in range(n):
        if px_ != 0 and not _sa_bloque(z, SANTA["x"] + px_, SANTA["y"]):
            SANTA["x"] += px_
        if py_ != 0 and not _sa_bloque(z, SANTA["x"], SANTA["y"] + py_):
            SANTA["y"] += py_
    # portails (quartier <-> propriété)
    if vivant and not TRANS["actif"] and now > SANTA["cd"]:
        for so in z["sorties"]:
            a, b, c, d = so["rect"]
            if a <= SANTA["x"] <= c and b <= SANTA["y"] <= d:
                if maison and so["vers"] == "quartier":
                    if SM["phase"] == "fuite":                          # pendant la fuite, la grille est verrouillée
                        SANTA["cd"] = now + 2.0
                        SANTA["y"] -= 160
                        _sm_msg("La grille est verrouillée ! Fuis par le traîneau, à l'est du jardin.", 4.0)
                    else:                                               # sinon on demande confirmation avant de quitter la propriété
                        SM["confirm"] = True
                        SANTA["cd"] = now + 0.5
                    break
                SANTA["cd"] = now + 6.0
                lancer_transition(("santa_zone", so["vers"], so["arrivee"]))
                break
    if maison and not SM.get("confirm") and not SM.get("pause"):
        santa_mission_maj(z, dt, now)                                   # ennemis, tirs, cadeaux, Père Noël
        if SM["phase"] == "cine":                                       # le joueur vient de monter dans le traîneau
            _sm_cine_jouer(z, now)
            return
    cam_x = int(min(max(SANTA["x"] - LARGEUR // 2, 0), max(0, z["w"] - LARGEUR)))
    cam_y = int(min(max(SANTA["y"] - HAUTEUR // 2, 0), max(0, z["h"] - HAUTEUR)))
    if maison and now < SM.get("shake_t", -9.0):                        # secousse (réveil du Père Noël)
        amp = 14.0 * (SM["shake_t"] - now) / 0.9
        cam_x += int(random.uniform(-amp, amp))
        cam_y += int(random.uniform(-amp, amp))
    _sa_gerer(z, cam_x, cam_y)
    for a in range(max(0, cam_x // SA_CH), min(z["nc"] - 1, (cam_x + LARGEUR) // SA_CH) + 1):
        for b in range(max(0, cam_y // SA_CH), min(z["nr"] - 1, (cam_y + HAUTEUR) // SA_CH) + 1):
            surf = SANTA["surf"].get((a, b))
            if surf is not None:
                ecran.blit(surf, (a * SA_CH - cam_x, b * SA_CH - cam_y))
            else:
                ecran.fill(z["fond"], (a * SA_CH - cam_x, b * SA_CH - cam_y, SA_CH, SA_CH))
    if maison:
        santa_mission_dessiner(z, cam_x, cam_y, now)                    # cadeaux, Père Noël, ennemis, tirs
    sx, sy = int(SANTA["x"] - cam_x), int(SANTA["y"] - cam_y)
    pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 18, sy + 8, 36, 14))
    if MODE_GRAPHIQUE == "REALISTE":
        img = img_joueur_droite if SANTA["face"] else img_joueur_gauche
        ecran.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2))
    else:
        pygame.draw.rect(ecran, VERT_FLUO, (sx - 16, sy - 16, 32, 32))
    # neige qui tombe (seulement dehors)
    if _sa_dehors(z, SANTA["x"], SANTA["y"]):
        for fl in SANTA["neige"]:
            fl[1] += fl[2] * dt
            fl[0] += fl[3] * dt
            if fl[1] > HAUTEUR + 4:
                fl[1], fl[0] = -4.0, random.uniform(0, LARGEUR)
            if fl[0] < -4:
                fl[0] = LARGEUR + 4.0
            ecran.fill((236, 243, 255), (int(fl[0]), int(fl[1]), fl[4], fl[4]))
    # interface : titre, plan, joystick, bouton de sortie
    titre = "LE QUARTIER" if SANTA["zone"] == "quartier" else "LA PROPRIÉTÉ DU PÈRE NOËL"
    t1 = _sa_hud_texte(("titre", SANTA["zone"]), police_jeu, "SANTA'S SECRET  •  " + titre, BLANC_NEON)
    fond_t = pygame.Rect(LARGEUR // 2 - t1.get_width() // 2 - 18, 14, t1.get_width() + 36, t1.get_height() + 14)
    pygame.draw.rect(ecran, (14, 18, 36), fond_t, 0, border_radius=12)
    pygame.draw.rect(ecran, ROUGE_ALERTE, fond_t, 2, border_radius=12)
    ecran.blit(t1, (fond_t.x + 18, fond_t.y + 7))
    pw = 230
    ph = int(pw * z["h"] / z["w"])
    mx0 = 24 if rect_bouton_pause.centerx > LARGEUR // 2 else LARGEUR - pw - 24
    ecran.blit(_sa_minicarte(z, pw, ph), (mx0, 24))
    if maison:                                                          # le plan montre les ennemis proches (points rouges)
        for e in SM["ennemis"]:
            if not e["mort"] and (e["x"] - SANTA["x"]) ** 2 + (e["y"] - SANTA["y"]) ** 2 < 1500.0 ** 2:
                pygame.draw.circle(ecran, ROUGE_ALERTE if e["etat"] == "alerte" else (255, 150, 60), (int(mx0 + e["x"] * pw / z["w"]), int(24 + e["y"] * ph / z["h"])), 2)
    pygame.draw.circle(ecran, VERT_FLUO, (int(mx0 + SANTA["x"] * pw / z["w"]), int(24 + SANTA["y"] * ph / z["h"])), 4)
    ecran.blit(SURF_SOCLE_JOY, (JOY_CENTRE_X - JOY_RAYON_SOCLE - 6, JOY_CENTRE_Y - JOY_RAYON_SOCLE - 6))
    DRAW.circle(ecran, VERT_FLUO, (JOY_CENTRE_X, JOY_CENTRE_Y), JOY_RAYON_SOCLE, 4)
    DRAW.circle(ecran, (0, 120, 190), (int(manette_x), int(manette_y)), JOY_RAYON_MANETTE)
    DRAW.circle(ecran, CYAN_NEON, (int(manette_x), int(manette_y)), max(2, JOY_RAYON_MANETTE - 4))
    bouton_neon(rect_bouton_pause, ROUGE_ALERTE, "II", police_bouton)
    santa_mission_hud(z, now)
    if maison and SM.get("confirm"):
        _sm_dialogue_sortie(z, now)
    if SM.get("pause"):
        _sm_pause_dessiner(z, now)


# ---------- icône du menu (visible dès maintenant ; verrouillée avant le 25 décembre) ----------
def dessiner_icone_santa():
    if not BOUTIQUE.get("skin_noel"):      # saison terminée : icône gardée seulement pour porter/retirer le skin gagné
        return
    cx, cy = rect_icone_santa.center
    dessiner_halo(cx, cy, 60, ROUGE_ALERTE, 0.45, 2)
    DRAW.circle(ecran, GRIS_HACKER, (cx, cy), 35)
    DRAW.circle(ecran, ROUGE_ALERTE, (cx, cy), 35, 3)
    DRAW.polygon(ecran, (30, 160, 80), [(cx, cy - 24), (cx - 13, cy - 6), (cx + 13, cy - 6)])
    DRAW.polygon(ecran, (30, 160, 80), [(cx, cy - 14), (cx - 17, cy + 8), (cx + 17, cy + 8)])
    DRAW.rect(ecran, (120, 80, 44), (cx - 3, cy + 8, 6, 7))
    DRAW.circle(ecran, JAUNE_CYBER, (cx, cy - 25), 4)
    DRAW.circle(ecran, ROUGE_ALERTE, (cx - 6, cy - 2), 3)
    DRAW.circle(ecran, JAUNE_CYBER, (cx + 7, cy + 3), 3)
    if BOUTIQUE.get("santa_fait"):                                                 # mission accomplie : pastille verte avec une coche
        DRAW.circle(ecran, (30, 170, 80), (cx + 22, cy + 22), 13)
        DRAW.line(ecran, (255, 255, 255), (cx + 15, cy + 22), (cx + 20, cy + 28), 4)
        DRAW.line(ecran, (255, 255, 255), (cx + 20, cy + 28), (cx + 30, cy + 16), 4)
    elif not santa_disponible():                                                   # cadenas
        DRAW.rect(ecran, (240, 245, 255), (cx + 8, cy + 8, 22, 17), 0, border_radius=3)
        DRAW.arc(ecran, (240, 245, 255), (cx + 11, cy - 1, 16, 18), 0, math.pi, 3)
        DRAW.circle(ecran, (20, 25, 35), (cx + 19, cy + 16), 3)
    elif not santa_ouverte_au_public():                                              # accès en avance (toi seulement) : pastille TEST
        pastille = rendu_texte(police_petite, "TEST", True, (20, 25, 35))
        DRAW.rect(ecran, JAUNE_CYBER, (cx - 24, cy - 40, 48, 18), 0, border_radius=6)
        ecran.blit(pastille, (cx - pastille.get_width() // 2, cy - 40 + 9 - pastille.get_height() // 2))
    t_sa = rendu_texte(police_petite, "SANTA", True, ROUGE_ALERTE)
    ecran.blit(t_sa, (cx - t_sa.get_width() // 2, rect_icone_santa.bottom + 6))


def dessiner_toast_santa():
    """Message affiché quelques secondes quand on touche l'icône verrouillée."""
    if _time.time() - SANTA["toast_t"] > 4.0:
        return
    l1 = rendu_texte(police_jeu, "Mission spéciale : SANTA'S SECRET", True, BLANC_NEON)
    l2 = rendu_texte(police_petite, "Disponible à partir du 25 décembre", True, JAUNE_CYBER)
    w = max(l1.get_width(), l2.get_width()) + 60
    r = pygame.Rect(LARGEUR // 2 - w // 2, HAUTEUR - 230, w, 100)
    pygame.draw.rect(ecran, (14, 18, 36), r, 0, border_radius=16)
    pygame.draw.rect(ecran, ROUGE_ALERTE, r, 3, border_radius=16)
    ecran.blit(l1, (r.centerx - l1.get_width() // 2, r.y + 16))
    ecran.blit(l2, (r.centerx - l2.get_width() // 2, r.y + 60))


# ==================== ARÈNE EN LIGNE : combat entre joueurs dans le Parc (visée manuelle L2 / R2) ====================
ARENE_PV = 100                     # points de vie
ARENE_DEGATS = 12                  # dégâts d'un tir qui touche
ARENE_PORTEE = 950.0               # portée d'un tir (px)
ARENE_V_BALLE = 1050.0             # vitesse d'un tir (px par seconde : identique sur tous les téléphones)
ARENE_CADENCE = 0.18               # secondes entre deux tirs
ARENE_R_JOUEUR = 20                # rayon de touche d'un joueur
ARENE_LOCK = 1200.0                # distance maximale du verrouillage automatique (bouton L)
ARENE_R0 = 21800                   # rayon de la zone au départ : le cercle contient TOUTE la carte, coins compris (demi-diagonale = 21 720 px)
# phases de la zone : (secondes de calme, secondes d'alerte rouge, secondes de rétrécissement, rayon visé, dégâts par seconde hors zone)
# la zone se referme sur toute l'étendue de la carte, par étapes, en restant toujours plus lente qu'un joueur qui court (environ 390 px/s)
ARENE_PHASES = [(90, 10, 80, 13500, 1.0), (60, 10, 70, 8500, 2.0), (50, 10, 60, 5000, 3.0), (40, 10, 50, 2800, 5.0),
                (35, 10, 45, 1400, 7.0), (30, 10, 40, 700, 9.0), (25, 10, 35, 300, 11.0), (20, 10, 30, 120, 13.0)]
ARENE_DPS_FINAL = 15.0             # dégâts par seconde hors de la dernière zone
_AR_RBTN = 48                      # rayon des boutons L2 / R2
_AR_RADAR_R = 66                   # rayon du radar rond (coin bas gauche)
_AR_TS = 40                        # taille (px) d'une zone sur le radar
ARENE = {"actif": False, "phase": "lobby", "debut": 0, "off": 0, "n0": 0, "hp": ARENE_PV, "mort": False, "rang": 0, "kills": 0,
         "balles": [], "balles_d": [], "t_tir": 0.0, "viser": False, "tir": False, "aim_actif": False, "aim_ang": 0.0,
         "aim_utilise": False, "aim_kx": 0.0, "aim_ky": 0.0, "id_aim": None, "id_viser": None, "id_tir": None, "lisse": {},
         "fx": [], "t_last": 0.0, "degat_t": -9.0, "cam_dx": 0.0, "cam_dy": 0.0, "dirx": 1.0, "diry": 0.0, "fin": "",
         "hits": {}, "vivants_vu": {}, "f_vu": {}, "voile": None, "rouge": None, "t_combat": 0.0, "centre": (0, 0),
         "plan": [], "strips": [], "radar_zone": None, "carte_zone": None,
         "bots": [], "bots_idx": {}, "balles_bot": [], "pvel": [0.0, 0.0], "xp_fait": False, "skill_base": 0.12, "t_ajust": 0.0,
         "manche": 0, "endAt": 0, "spectateur": False, "bots_ok": False, "t_fin0": 0.0, "fin_envoye": False, "t_next": 0.0,
         "carte": False, "carte_rect": None, "k_m": False, "menu": None, "k_esc": False, "radar": None, "radar_masque": None, "carte_surf": None,
         "carte_t": 0, "decouv": set(), "thumbs": {}, "lock": None, "vel": {}, "carte_cache": None, "carte_ver": -1, "carte_taille": 0}


def _arene_centre(seed):
    r = random.Random(int(seed) * 31 + 7)
    return r.randint(5, 42) * PARC_CH + PARC_CH // 2, r.randint(5, 42) * PARC_CH + PARC_CH // 2


def _arene_spawn(seed, uid, zone=None):
    """Point de départ d'un joueur : tiré au hasard sur TOUTE la carte (ou dans la zone encore ouverte si on arrive en cours de manche)."""
    r = random.Random(f"{seed}:{uid}")
    for _ in range(200):
        x, y = r.randint(2000, PARC_MONDE - 2000), r.randint(2000, PARC_MONDE - 2000)
        if zone is not None and math.hypot(x - zone["c"][0], y - zone["c"][1]) > zone["r"] * 0.9:
            continue
        if not parc_bloque(x, y, 26):
            return float(x), float(y)
    if zone is not None:
        return float(min(max(zone["c"][0], 2000), PARC_MONDE - 2000)), float(min(max(zone["c"][1], 2000), PARC_MONDE - 2000))
    return float(PARC_MONDE // 2), float(PARC_MONDE // 2 + 450)


def arene_demarrer():
    """Entrée dans la manche en cours de la salle unique : au départ, ou en cours de manche tant que la zone est grande ; sinon on attend la suivante."""
    j = _mp_js()
    try:
        rid, seed, debut, fin_at, off = int(j.round), int(j.seed), int(j.startAt), int(j.endAt), int(j.offset)
    except Exception:
        rid, seed, debut, fin_at, off = 0, MP["seed"] or 1, 0, 0, 0
    maintenant = int(_time.time() * 1000) + off
    if debut <= 0:
        debut = maintenant + 8000
    seed = seed or 1
    MP["seed"] = seed
    try:
        if j is not None:
            j.exit()                                                   # on quitte la manche précédente avant de rejoindre la nouvelle
    except Exception:
        pass
    plan = _arene_zone_plan(seed)
    ARENE["plan"] = plan
    t = (maintenant - debut) / 1000.0
    attente = fin_at > 0 or t > plan[2]["t_fin"]                      # manche déjà finie, ou zone trop petite pour arriver maintenant
    zone = _arene_zone_etat(t)
    if attente:
        spawn = lambda: (float(zone["c"][0]), float(zone["c"][1]))
    else:
        spawn = lambda: _arene_spawn(seed, MP["uid"], zone if t >= 0 else None)
    parc_demarrer(seed=seed, spawn_fn=spawn)
    ARENE.update(actif=True, phase="lobby" if t < 0 else "combat", debut=debut, off=off, n0=0, hp=ARENE_PV, mort=False, rang=0, kills=0,
                 balles=[], balles_d=[], t_tir=0.0, viser=False, tir=False, aim_actif=False, aim_ang=0.0, aim_utilise=False, aim_kx=0.0,
                 aim_ky=0.0, id_aim=None, id_viser=None, id_tir=None, lisse={}, fx=[], t_last=_time.perf_counter(), degat_t=-9.0,
                 cam_dx=0.0, cam_dy=0.0, dirx=1.0, diry=0.0, fin="", hits={}, vivants_vu={}, f_vu={},
                 t_combat=_time.perf_counter() if t >= 0 else 0.0, centre=_arene_centre(seed), carte=False,
                 carte_rect=pygame.Rect(0, 0, 0, 0), k_m=False, menu=None, k_esc=False, plan=plan, bots=[], bots_idx={}, balles_bot=[],
                 pvel=[0.0, 0.0], xp_fait=False, t_ajust=0.0, lock=None, vel={}, carte_cache=None, carte_ver=-1, carte_taille=0,
                 manche=rid, endAt=fin_at, spectateur=attente, bots_ok=False, t_fin0=0.0, fin_envoye=False, t_next=0.0)
    ARENE["voile"] = pygame.Surface((LARGEUR, HAUTEUR), pygame.SRCALPHA)
    ARENE["voile"].fill((0, 0, 0, 150))
    ARENE["rouge"] = pygame.Surface((LARGEUR, HAUTEUR), pygame.SRCALPHA)
    ARENE["rouge"].fill((255, 0, 0, 60))
    MP.update(f=0, fa=0.0, ver=-1, autres=[], n=1, rtt=0, tick=0)
    _arene_surfaces_init()
    if not attente:
        try:
            if j is not None:
                j.enter()
        except Exception:
            pass


def _arene_suivi_manche(j, now_srv, t_now):
    """Suit la manche partagée : nouvelle manche détectée, fin annoncée, et manche suivante lancée quand le compte à rebours est terminé."""
    A = ARENE
    if j is None:
        return
    try:
        rid, fin_at = int(j.round), int(j.endAt)
    except Exception:
        return
    A["endAt"] = fin_at
    if rid > 0 and rid != A["manche"]:
        if not TRANS["actif"]:
            lancer_transition(("arene",))                              # nouvelle manche : nouvelle carte pour tout le monde
        return
    if fin_at > 0 and now_srv >= fin_at and t_now - A["t_next"] > 1.0:
        A["t_next"] = t_now
        try:
            j.nextRound(A["manche"])
        except Exception:
            pass


def _arene_fin_manche(j, now_srv, t_now):
    """Annonce la fin de la manche : dernier joueur en vie, joueur seul éliminé ou vainqueur de ses bots, ou durée maximale."""
    A = ARENE
    if A["phase"] != "combat" or j is None or A["fin_envoye"] or A["endAt"] > 0 or not A["bots_ok"]:
        return
    participants = max(1, MP["n"])
    vivants_h = (0 if A["mort"] else 1) + sum(1 for o in MP["autres"] if int(o.get("h", 100)) > 0)
    t = (now_srv - A["debut"]) / 1000.0
    fini = (participants >= 2 and vivants_h <= 1) or (participants == 1 and (A["mort"] or A["fin"] == "victoire")) or t > A["plan"][-1]["t_fin"] + 60
    if not fini:
        A["t_fin0"] = 0.0
        return
    if A["t_fin0"] == 0.0:
        A["t_fin0"] = t_now
    elif t_now - A["t_fin0"] > 3.0:
        A["fin_envoye"] = True
        try:
            j.endRound(A["manche"])
        except Exception:
            pass


def _arene_spectateur(t_now):
    """Manche déjà trop avancée : on attend la suivante, qu'on rejoint automatiquement (le drone pour regarder viendra ensuite)."""
    A = ARENE
    j = _mp_js()
    now_srv = int(_time.time() * 1000) + A["off"]
    esc = bool(pygame.key.get_pressed()[pygame.K_ESCAPE])
    if (clic_detecte and (rect_bouton_quitter_defaite.collidepoint(clic_x, clic_y) or rect_bouton_pause.collidepoint(clic_x, clic_y))) or (esc and not A["k_esc"]):
        A["k_esc"] = esc
        _arene_quitter()
        return
    A["k_esc"] = esc
    _arene_suivi_manche(j, now_srv, t_now)
    zone = _arene_zone_etat((now_srv - A["debut"]) / 1000.0)
    PARC["x"], PARC["y"] = float(zone["c"][0]), float(zone["c"][1])
    cam_x = int(min(max(PARC["x"] - LARGEUR // 2, 0), PARC_MONDE - LARGEUR))
    cam_y = int(min(max(PARC["y"] - HAUTEUR // 2, 0), PARC_MONDE - HAUTEUR))
    _parc_gerer(cam_x, cam_y)
    for cx in range(max(0, cam_x // PARC_CH), min(PARC_NC - 1, (cam_x + LARGEUR) // PARC_CH) + 1):
        for cy in range(max(0, cam_y // PARC_CH), min(PARC_NC - 1, (cam_y + HAUTEUR) // PARC_CH) + 1):
            surf = PARC["surf"].get((cx, cy))
            px, py = cx * PARC_CH - cam_x, cy * PARC_CH - cam_y
            if surf is not None:
                ecran.blit(surf, (px, py))
            else:
                ecran.fill(_PC_HERBE, (px, py, PARC_CH, PARC_CH))
    ecran.blit(A["voile"], (0, 0))
    dessiner_titre_glitch("MANCHE EN COURS", police_titre, LARGEUR // 2, int(HAUTEUR * 0.24))
    if A["endAt"] > 0:
        txt = f"PROCHAINE MANCHE DANS {max(0, int(math.ceil((A['endAt'] - now_srv) / 1000.0)))}"
    else:
        txt = "Tu rejoindras automatiquement la prochaine manche" + "." * (1 + (pygame.time.get_ticks() // 500) % 3)
    t = rendu_texte(police_jeu, txt, True, JAUNE_CYBER)
    ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR // 2 - 40))
    bouton_neon(rect_bouton_quitter_defaite, ROUGE_ALERTE, "QUITTER", police_bouton)


def _arene_quitter():
    ARENE.update(actif=False, id_aim=None, id_viser=None, id_tir=None, voile=None, rouge=None)
    mp_quitter()
    parc_liberer()
    lancer_transition(("etat", ETAT_MENU))


def _arene_geo():
    """Position des commandes tactiles : stick de visée (droite), L2 VISER au-dessus du stick gauche, R2 TIR au-dessus du stick droit."""
    aim = (LARGEUR - 230, HAUTEUR - 190)
    viser = (72, 76)                                         # L : coin haut gauche
    tir = (LARGEUR - 72, 76)                                 # R : coin haut droit
    return aim, viser, tir


def _arene_placer_aim(x, y):
    A = ARENE
    aim = _arene_geo()[0]
    vx, vy = x - aim[0], y - aim[1]
    dist = math.hypot(vx, vy)
    if dist > JOY_RAYON_SOCLE:
        vx, vy = vx / dist * JOY_RAYON_SOCLE, vy / dist * JOY_RAYON_SOCLE
    A["aim_kx"], A["aim_ky"] = vx, vy
    if dist > 12:
        A["aim_ang"], A["aim_utilise"] = math.atan2(vy, vx), True


def arene_evenement(event):
    """Multi-toucher : stick de visée, L2 (viser) et R2 (tirer). Le stick gauche garde son code habituel."""
    A = ARENE
    if event.type not in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
        return
    x, y = event.x * LARGEUR, event.y * HAUTEUR
    fid = event.finger_id
    if A["menu"] is not None and event.type == pygame.FINGERDOWN:
        return                                               # menu pause ouvert : les commandes ne réagissent pas
    aim, viser, tir = _arene_geo()
    if event.type == pygame.FINGERDOWN:
        if A["id_tir"] is None and math.hypot(x - tir[0], y - tir[1]) <= _AR_RBTN + 28:
            A["id_tir"], A["tir"] = fid, True
        elif A["id_viser"] is None and math.hypot(x - viser[0], y - viser[1]) <= _AR_RBTN + 28:
            A["id_viser"], A["viser"] = fid, True
        elif A["id_aim"] is None and math.hypot(x - aim[0], y - aim[1]) <= JOY_RAYON_SOCLE + 45:
            A["id_aim"], A["aim_actif"] = fid, True
            _arene_placer_aim(x, y)
    elif event.type == pygame.FINGERMOTION:
        if fid == A["id_aim"]:
            _arene_placer_aim(x, y)
    else:
        if fid == A["id_tir"]:
            A["id_tir"], A["tir"] = None, False
        if fid == A["id_viser"]:
            A["id_viser"], A["viser"] = None, False
        if fid == A["id_aim"]:
            A["id_aim"], A["aim_actif"], A["aim_kx"], A["aim_ky"] = None, False, 0.0, 0.0


# ==================== BOTS : adversaires simulés sur ton téléphone (personne d'autre ne les voit) ====================
BOTS_PROCHE = 1800.0               # moins de 1 800 px du joueur : simulation détaillée ; plus loin : simulation très légère
BOT_VIT = 390.0                    # vitesse de référence (px par seconde) = celle du joueur
_BOT_NOMS = ["Kira77", "ShadowK", "NeoWolf", "Zed_X", "Lyra", "Vortex", "Mako", "Blaze22", "Nyx", "HexOne", "Ronin", "Sparky", "Echo9",
             "Drako", "Jinx", "Kaito", "Toxic", "Raven", "Pixel", "Onyx", "Rex_99", "Vega", "Cobra", "Falco", "Storm", "Ghost47", "Titan",
             "Viper", "Luna", "Axel", "Nova", "Ryker", "Zeno", "Bolt", "Mira", "Orion", "Kobra", "Dash", "Frost", "Wraith"]
_XP_MEM = {}


def _xp_lire():
    """Expérience du joueur en Arène (gardée sur l'appareil)."""
    d = {"parties": 0, "kills": 0, "victoires": 0, "top3": 0, "recents": []}
    try:
        if IS_WEB:
            txt = _pfs.window.localStorage.getItem("flex_arene_xp")
            if txt:
                d.update(json.loads(str(txt)))
        else:
            d.update(_XP_MEM)
    except Exception:
        pass
    return d


def _xp_ecrire(d):
    try:
        if IS_WEB:
            _pfs.window.localStorage.setItem("flex_arene_xp", json.dumps(d))
        else:
            _XP_MEM.update(d)
    except Exception:
        pass


def _arene_skill_base():
    """Niveau des bots (0 = très faibles, 1 = redoutables) : monte avec l'expérience du joueur, s'ajuste selon ses derniers résultats."""
    d = _xp_lire()
    xp = d["parties"] * 10 + d["kills"] * 4 + d["victoires"] * 50 + d["top3"] * 15
    try:
        xp += min(250, 8 * int(niveau_max_atteint))                      # l'avancée dans le mode Solo compte aussi
    except Exception:
        pass
    base = 0.12 + 0.83 * (1.0 - math.exp(-xp / 900.0))
    r = d["recents"][-6:]
    if r:
        base += (0.5 - sum(r) / len(r)) * 0.3                           # il gagne souvent : un peu plus dur ; il perd tôt : un peu plus facile
    return min(0.9, max(0.08, base))


def _arene_xp_enregistrer(rang, n0, kills, victoire):
    if n0 < 2:
        return
    d = _xp_lire()
    d["parties"] += 1
    d["kills"] += int(kills)
    d["victoires"] += 1 if victoire else 0
    d["top3"] += 1 if rang <= 3 else 0
    d["recents"] = (d["recents"] + [(rang - 1) / max(1, n0 - 1)])[-8:]
    _xp_ecrire(d)


def _bot_nouveau(i, rng, skill, x, y):
    return {"id": f"bot:{i}", "p": rng.choice(_BOT_NOMS) + (str(rng.randint(2, 99)) if rng.random() < 0.4 else ""), "s": rng.choice(SKIN_IDS),
            "x": float(x), "y": float(y), "a": rng.random() * 6.2832, "hp": 100.0, "vivant": True, "skill": skill, "wp": None, "t_wp": 0.0,
            "cible": None, "los": False, "react": 0.0, "t_tir": rng.random() * 0.5, "t_perc": rng.random() * 0.25, "t_esq": 0.0,
            "t_dodge": 0.0, "dodge": (0.0, 0.0), "strafe": 1.0, "t_strafe": 1.0, "stuck": 0.0, "t_ia": 0.0, "fuite_wp": None,
            "side": rng.choice((1.0, -1.0)), "t_detour": 0.0, "detour_a": 0.0, "t_prog": 0.0, "pos_prog": (float(x), float(y)), "t_steer": 0.0, "steer_off": 0.0}


def _bots_creer():
    """Au départ du combat : seul, 13 bots ; ils disparaissent à mesure que des joueurs sont connectés (aucun à partir de 6 joueurs)."""
    A = ARENE
    n = max(0, 16 - 3 * max(1, MP["n"]))
    base = _arene_skill_base()
    A["skill_base"], A["bots"], A["balles_bot"] = base, [], []
    rng = random.Random(f"{MP['seed']}:{MP['uid']}:bots:{pygame.time.get_ticks()}")
    for i in range(n):
        x = y = PARC_MONDE // 2
        for _ in range(60):
            x, y = rng.randint(2000, PARC_MONDE - 2000), rng.randint(2000, PARC_MONDE - 2000)
            if math.hypot(x - PARC["x"], y - PARC["y"]) >= 2500 and not parc_bloque(x, y, 26):
                break
        A["bots"].append(_bot_nouveau(i, rng, min(0.98, max(0.05, base + rng.uniform(-0.15, 0.15))), x, y))
    A["bots_idx"] = {b["id"]: b for b in A["bots"]}


def _bots_cibles():
    return [(b["id"], b["x"], b["y"], {"p": b["p"], "s": b["s"], "a": b["a"], "h": int(b["hp"])}) for b in ARENE["bots"] if b["vivant"]]


def _bot_toucher(bid, degats):
    """Un tir du joueur touche un bot."""
    A = ARENE
    b = A["bots_idx"].get(bid)
    if b is None or not b["vivant"]:
        return
    b["hp"] -= degats
    if b["cible"] is None:
        b["cible"], b["react"] = "j", 0.25 + 0.5 * (1.0 - b["skill"])      # touché : il riposte
    if b["hp"] <= 0:
        b["vivant"] = False
        A["kills"] += 1
        A["fx"].append([b["x"], b["y"], pygame.time.get_ticks() / 1000.0, (255, 180, 60)])


def _bot_los(x0, y0, x1, y1):
    d = math.hypot(x1 - x0, y1 - y0)
    for i in range(1, int(d // 60) + 1):
        t = i * 60.0 / d
        if parc_bloque(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 3):
            return False
    return True


def _bot_deplacer(b, dx, dy):
    ok = False
    if not parc_bloque(b["x"] + dx, b["y"], 16):
        b["x"] += dx
        ok = True
    if not parc_bloque(b["x"], b["y"] + dy, 16):
        b["y"] += dy
        ok = True
    return ok


def _bot_liberer(b):
    """Un bot qui se retrouve dans un obstacle en est sorti."""
    for r in (30, 60, 90, 130):
        for k in range(8):
            x, y = b["x"] + math.cos(k * 0.785) * r, b["y"] + math.sin(k * 0.785) * r
            if not parc_bloque(x, y, 16):
                b["x"], b["y"] = x, y
                return


def _bot_nouveau_wp(b, zone):
    """Destination suivante : dans la zone (ou la prochaine zone) ; 35 % du temps vers le joueur, pour qu'il y ait de l'action."""
    px, py = PARC["x"], PARC["y"]
    for _ in range(6):
        if random.random() < 0.35:
            a, d = random.random() * 6.2832, 3000.0 * math.sqrt(random.random())
            x, y = px + math.cos(a) * d, py + math.sin(a) * d
        else:
            if zone["cible"] is not None and random.random() < 0.5:
                (cx, cy), r = zone["cible"][0], zone["cible"][1] * 0.85
            else:
                (cx, cy), r = zone["c"], zone["r"] * 0.85
            a, d = random.random() * 6.2832, r * math.sqrt(random.random())
            x, y = cx + math.cos(a) * d, cy + math.sin(a) * d
        x, y = min(max(x, 800.0), PARC_MONDE - 800.0), min(max(y, 800.0), PARC_MONDE - 800.0)
        if math.hypot(x - zone["c"][0], y - zone["c"][1]) < zone["r"] * 0.95:
            break
    b["wp"], b["t_wp"] = (x, y), 0.0


def _bot_hors_zone(b, zone):
    """Vrai si le bot doit rejoindre la zone : dehors, ou trop près du bord quand elle se referme."""
    if math.hypot(b["x"] - zone["c"][0], b["y"] - zone["c"][1]) > zone["r"] - 250:
        return True
    if zone["etat"] in ("alerte", "retrecit") and zone["cible"] is not None:
        return math.hypot(b["x"] - zone["cible"][0][0], b["y"] - zone["cible"][0][1]) > zone["cible"][1] - 250
    return False


def _bot_ia_loin(b, dt, zone):
    """Bot loin du joueur : un pas léger 4 fois par seconde (une seule vérification d'obstacle), aucune balle."""
    b["t_ia"] += dt
    if b["t_ia"] < 0.25:
        return
    pas, b["t_ia"] = b["t_ia"], 0.0
    if _bot_hors_zone(b, zone):
        if b["fuite_wp"] is None:
            cx, cy = zone["cible"][0] if zone["cible"] is not None else zone["c"]
            r = (zone["cible"][1] if zone["cible"] is not None else zone["r"]) * 0.5
            a, d = random.random() * 6.2832, r * math.sqrt(random.random())
            b["fuite_wp"] = (cx + math.cos(a) * d, cy + math.sin(a) * d)
        wp = b["fuite_wp"]
    else:
        b["fuite_wp"] = None
        if b["wp"] is None or math.hypot(b["wp"][0] - b["x"], b["wp"][1] - b["y"]) < 200:
            _bot_nouveau_wp(b, zone)
        wp = b["wp"]
    dx, dy = wp[0] - b["x"], wp[1] - b["y"]
    d = math.hypot(dx, dy) or 1.0
    v = BOT_VIT * (0.70 + 0.25 * b["skill"]) * pas
    nx, ny = b["x"] + dx / d * v, b["y"] + dy / d * v
    b["a"] = math.atan2(dy, dx)
    if not parc_bloque(nx, ny, 16):
        b["x"], b["y"] = nx, ny
    else:
        b["fuite_wp"] = None
        _bot_nouveau_wp(b, zone)                                         # bloqué : on change de destination


def _bot_ia_proche(b, dt, t_now, zone, bots_vivants):
    """Bot proche du joueur : perception, combat (déplacement latéral), esquive, tir, fuite de la zone."""
    A = ARENE
    sk = b["skill"]
    px, py = PARC["x"], PARC["y"]
    joueur_vivant = not A["mort"] and not A["fin"]
    # ---- perception (4 fois par seconde)
    b["t_perc"] -= dt
    if b["t_perc"] <= 0:
        b["t_perc"] = 0.25
        vue = (800.0 + 100.0 * sk) ** 2
        meilleur = None
        if joueur_vivant:
            d2 = ((px - b["x"]) ** 2 + (py - b["y"]) ** 2) * 0.64          # il préfère le joueur
            if d2 < vue:
                meilleur = (d2, "j", px, py)
        for o in bots_vivants:
            if o is not b:
                d2 = (o["x"] - b["x"]) ** 2 + (o["y"] - b["y"]) ** 2
                if d2 < vue and (meilleur is None or d2 < meilleur[0]):
                    meilleur = (d2, o["id"], o["x"], o["y"])
        if meilleur is not None and _bot_los(b["x"], b["y"], meilleur[2], meilleur[3]):
            if b["cible"] != meilleur[1]:
                b["react"] = 0.95 - 0.7 * sk                              # temps de réaction : bien plus court pour un bot fort
            b["cible"], b["los"] = meilleur[1], True
        else:
            b["cible"], b["los"] = None, False
    cible_pos = None
    if b["cible"] == "j" and joueur_vivant:
        cible_pos = (px, py, A["pvel"][0], A["pvel"][1])
    elif b["cible"] not in (None, "j"):
        o = A["bots_idx"].get(b["cible"])
        if o is not None and o["vivant"]:
            vv = A["vel"].get(o["id"], (0.0, 0.0))
            cible_pos = (o["x"], o["y"], vv[0], vv[1])
    if cible_pos is None:
        b["cible"], b["los"] = None, False
    # ---- esquive : un tir qui arrive sur lui
    b["t_esq"] -= dt
    b["t_dodge"] -= dt
    if b["t_esq"] <= 0:
        b["t_esq"] = 0.12
        if random.random() < 0.15 + 0.8 * sk:
            menaces = A["balles"] + A["balles_bot"]
            for bl in menaces:
                rx, ry = b["x"] - bl[0], b["y"] - bl[1]
                if rx * rx + ry * ry > 320 ** 2 or (len(bl) > 5 and bl[5] == b["id"]):
                    continue
                v2 = bl[2] * bl[2] + bl[3] * bl[3]
                t_star = (rx * bl[2] + ry * bl[3]) / v2 if v2 else -1.0
                if 0.0 < t_star < 0.5 and math.hypot(rx - bl[2] * t_star, ry - bl[3] * t_star) < 50:
                    nxp, nyp = -bl[3], bl[2]
                    if nxp * rx + nyp * ry < 0:
                        nxp, nyp = -nxp, -nyp
                    nn = math.hypot(nxp, nyp) or 1.0
                    b["dodge"], b["t_dodge"] = (nxp / nn, nyp / nn), 0.3
                    break
    # ---- direction
    vit = BOT_VIT * (0.70 + 0.25 * sk) * dt
    dx = dy = 0.0
    if b["t_dodge"] > 0:
        dx, dy = b["dodge"][0] * 1.25, b["dodge"][1] * 1.25
    elif _bot_hors_zone(b, zone):
        if b["fuite_wp"] is None:
            cx, cy = zone["cible"][0] if zone["cible"] is not None else zone["c"]
            r = (zone["cible"][1] if zone["cible"] is not None else zone["r"]) * 0.5
            a, d = random.random() * 6.2832, r * math.sqrt(random.random())
            b["fuite_wp"] = (cx + math.cos(a) * d, cy + math.sin(a) * d)
        dx, dy = b["fuite_wp"][0] - b["x"], b["fuite_wp"][1] - b["y"]
    elif cible_pos is not None and b["los"]:
        b["fuite_wp"] = None
        vx, vy = cible_pos[0] - b["x"], cible_pos[1] - b["y"]
        d = math.hypot(vx, vy) or 1.0
        ux, uy = vx / d, vy / d
        b["t_strafe"] -= dt
        if b["t_strafe"] <= 0:
            b["strafe"], b["t_strafe"] = -b["strafe"], 1.0 + random.random() * 1.4
        sx_, sy_ = -uy * b["strafe"], ux * b["strafe"]
        if d > 560:
            dx, dy = ux * 0.7 + sx_ * 0.5, uy * 0.7 + sy_ * 0.5
        elif d < 260:
            dx, dy = -ux * 0.7 + sx_ * 0.5, -uy * 0.7 + sy_ * 0.5
        else:
            dx, dy = sx_, sy_
    else:
        b["fuite_wp"] = None
        b["t_wp"] += dt
        if b["wp"] is None or b["t_wp"] > 14.0 or math.hypot(b["wp"][0] - b["x"], b["wp"][1] - b["y"]) < 200:
            _bot_nouveau_wp(b, zone)
        dx, dy = b["wp"][0] - b["x"], b["wp"][1] - b["y"]
    b["t_detour"] -= dt
    if b["t_detour"] > 0:                                                # bloqué à l'instant : il part dans une autre direction un moment
        dx, dy = math.cos(b["detour_a"]), math.sin(b["detour_a"])
    n = math.hypot(dx, dy)
    if n > 1e-6:
        a0 = math.atan2(dy, dx)
        b["t_steer"] -= dt
        if b["t_steer"] <= 0:                                            # 5 fois par seconde : il cherche la direction la plus dégagée vers sa destination
            b["t_steer"] = 0.2
            meilleur = None
            for k_ in (0, b["side"], -b["side"], 2 * b["side"], -2 * b["side"], 3 * b["side"], -3 * b["side"], 4 * b["side"], -4 * b["side"],
                       5 * b["side"], -5 * b["side"], 6 * b["side"], -6 * b["side"], 8 * b["side"], -8 * b["side"]):
                a1 = a0 + k_ * 0.39
                clair = 0
                for d_ in (45, 90, 140):
                    if parc_bloque(b["x"] + math.cos(a1) * d_, b["y"] + math.sin(a1) * d_, 16):
                        break
                    clair = d_
                score = clair - abs(k_) * 18
                if meilleur is None or score > meilleur[0]:
                    meilleur = (score, a1 - a0)
            b["steer_off"] = meilleur[1]
        a1 = a0 + b["steer_off"]
        dx, dy = math.cos(a1) * vit, math.sin(a1) * vit
        av = (b["x"], b["y"])
        if parc_bloque(b["x"], b["y"], 16):
            _bot_liberer(b)
        if _bot_deplacer(b, dx, dy):
            b["stuck"] = max(0.0, b["stuck"] - dt)
            A["vel"][b["id"]] = [(b["x"] - av[0]) / dt, (b["y"] - av[1]) / dt]
        else:
            b["stuck"] += dt
            A["vel"][b["id"]] = [0.0, 0.0]
            if b["stuck"] > 0.5:
                b["stuck"], b["strafe"], b["side"], b["fuite_wp"] = 0.0, -b["strafe"], -b["side"], None
                b["t_detour"], b["detour_a"] = 0.9, random.random() * 6.2832
                _bot_nouveau_wp(b, zone)
        if cible_pos is None or not b["los"]:
            b["a"] = math.atan2(dy, dx)
        b["t_prog"] += dt
        if b["t_prog"] >= 0.5:
            fait = math.hypot(b["x"] - b["pos_prog"][0], b["y"] - b["pos_prog"][1])
            b["t_prog"], b["pos_prog"] = 0.0, (b["x"], b["y"])
            if fait < 0.3 * vit / dt * 0.5 and b["t_detour"] <= 0:
                b["side"], b["fuite_wp"] = -b["side"], None
                b["t_detour"], b["detour_a"] = 0.9, random.random() * 6.2832
    # ---- tir
    b["t_tir"] -= dt
    b["react"] -= dt
    if cible_pos is not None and b["los"] and b["react"] <= 0 and b["t_tir"] <= 0 and A["phase"] == "combat":
        d = math.hypot(cible_pos[0] - b["x"], cible_pos[1] - b["y"])
        if d <= 700.0 + 150.0 * sk:
            b["t_tir"] = ARENE_CADENCE * (1.6 - 0.6 * sk)
            t_vol = d / ARENE_V_BALLE
            lead = min(1.0, sk * 1.2)
            ax = cible_pos[0] + cible_pos[2] * t_vol * lead
            ay = cible_pos[1] + cible_pos[3] * t_vol * lead
            ang = math.atan2(ay - b["y"], ax - b["x"]) + random.gauss(0.0, (0.28 - 0.25 * sk) * min(2.0, d / 500.0))
            b["a"] = ang
            A["balles_bot"].append([b["x"] + math.cos(ang) * 26, b["y"] + math.sin(ang) * 26, math.cos(ang) * ARENE_V_BALLE,
                                    math.sin(ang) * ARENE_V_BALLE, ARENE_PORTEE / ARENE_V_BALLE, b["id"]])


def _bots_maj(dt, t_now, zone):
    """Fait vivre tous les bots : détaillé près du joueur, léger au loin ; combats lointains résolus par calcul ; dégâts de zone ; tirs."""
    A = ARENE
    px, py = PARC["x"], PARC["y"]
    bots = [b for b in A["bots"] if b["vivant"]]
    # nombre de bots selon les joueurs connectés (aucun à partir de 6 joueurs)
    A["t_ajust"] -= dt
    if A["t_ajust"] <= 0:
        A["t_ajust"] = 1.0
        cible_n = max(0, 16 - 3 * max(1, MP["n"]))
        if len(bots) > cible_n:
            bots.sort(key=lambda b: -((b["x"] - px) ** 2 + (b["y"] - py) ** 2))
            for b in bots[:len(bots) - cible_n]:
                b["vivant"] = False                                      # les plus éloignés quittent la partie
            bots = [b for b in bots if b["vivant"]]
    proches = [b for b in bots if (b["x"] - px) ** 2 + (b["y"] - py) ** 2 < BOTS_PROCHE ** 2]
    loin = [b for b in bots if b not in proches]
    for b in proches:
        _bot_ia_proche(b, dt, t_now, zone, proches)
    for b in loin:
        _bot_ia_loin(b, dt, zone)
    # combats entre bots éloignés du joueur : résolus par un calcul (aucune balle)
    for i in range(len(loin)):
        for j_ in range(i + 1, len(loin)):
            a_, b_ = loin[i], loin[j_]
            if (a_["x"] - b_["x"]) ** 2 + (a_["y"] - b_["y"]) ** 2 < 500 ** 2:
                a_["hp"] -= 5.0 * (0.5 + b_["skill"]) * dt
                b_["hp"] -= 5.0 * (0.5 + a_["skill"]) * dt
    # zone : mêmes dégâts que pour un joueur
    if zone["dps"] > 0:
        for b in bots:
            if math.hypot(b["x"] - zone["c"][0], b["y"] - zone["c"][1]) > zone["r"]:
                b["hp"] -= zone["dps"] * dt
    for b in bots:
        if b["hp"] <= 0:
            b["vivant"] = False
    # tirs des bots
    nouvelles = []
    for bl in A["balles_bot"]:
        bl[4] -= dt
        if bl[4] <= 0:
            continue
        n = int(ARENE_V_BALLE * dt / 14.0) + 1
        sx_, sy_ = bl[2] * dt / n, bl[3] * dt / n
        fini = False
        for _ in range(n):
            bl[0] += sx_
            bl[1] += sy_
            if parc_bloque(bl[0], bl[1], 2):
                fini = True
                break
            if not A["mort"] and not A["fin"] and A["phase"] == "combat" and (bl[0] - px) ** 2 + (bl[1] - py) ** 2 < (ARENE_R_JOUEUR + 4) ** 2:
                A["hp"] -= ARENE_DEGATS
                A["degat_t"] = t_now
                A["fx"].append([bl[0], bl[1], t_now, ROUGE_ALERTE])
                if A["hp"] <= 0:
                    A["hp"], A["mort"], A["rang"] = 0, True, max(1, _arene_vivants())
                fini = True
                break
            for o in proches:
                if o["vivant"] and o["id"] != bl[5] and (bl[0] - o["x"]) ** 2 + (bl[1] - o["y"]) ** 2 < (ARENE_R_JOUEUR + 4) ** 2:
                    o["hp"] -= ARENE_DEGATS
                    A["fx"].append([bl[0], bl[1], t_now, (255, 180, 60)])
                    if o["hp"] <= 0:
                        o["vivant"] = False
                    fini = True
                    break
            if fini:
                break
        if not fini:
            nouvelles.append(bl)
    A["balles_bot"] = nouvelles
    if len(A["bots"]) != len(bots) or any(not b["vivant"] for b in A["bots"]):
        A["bots"] = [b for b in A["bots"] if b["vivant"]]
        A["bots_idx"] = {b["id"]: b for b in A["bots"]}


def _bots_dessiner_balles(ox, oy):
    for bl in ARENE["balles_bot"]:
        bx, by = int(bl[0] + ox), int(bl[1] + oy)
        if -50 < bx < LARGEUR + 50 and -50 < by < HAUTEUR + 50:
            DRAW.line(ecran, (255, 170, 60), (bx, by), (int(bx - bl[2] * 0.03), int(by - bl[3] * 0.03)), 4)


def _arene_zone_plan(seed):
    """Plan complet de la zone, calculé à partir du numéro de la partie : identique sur tous les téléphones, aucun échange réseau."""
    rng = random.Random(f"zone:{seed}")
    plan, t = [], 0.0
    c_prev, r_prev = (PARC_MONDE / 2.0, PARC_MONDE / 2.0), float(ARENE_R0)   # on part du milieu de la carte
    lo, hi = 4000.0, PARC_MONDE - 4000.0                                     # les centres restent loin des bords : la zone finale est toujours sur la carte
    for i, (calme, alerte, retrec, r_new, dps) in enumerate(ARENE_PHASES):
        marge = r_prev - r_new                                           # la nouvelle zone reste dans l'ancienne
        a, d = rng.random() * 6.2832, marge * math.sqrt(rng.random()) * 0.9
        c_new = (min(max(c_prev[0] + math.cos(a) * d, lo), hi), min(max(c_prev[1] + math.sin(a) * d, lo), hi))
        plan.append({"i": i, "t_alerte": t + calme, "t_debut": t + calme + alerte, "t_fin": t + calme + alerte + retrec,
                     "c0": c_prev, "r0": r_prev, "c1": c_new, "r1": float(r_new), "dps": dps})
        t += calme + alerte + retrec
        c_prev, r_prev = c_new, float(r_new)
    return plan


def _arene_zone_etat(t):
    """Zone à l'instant t (secondes depuis le début du combat) : cercle, état (calme / alerte / retrecit / finale), dégâts, prochaine zone."""
    plan = ARENE["plan"]
    if not plan:
        return {"etat": "lobby", "phase": 0, "c": (0.0, 0.0), "r": 1e9, "cible": None, "dps": 0.0, "debut_dans": 0.0, "depuis_debut": 0.0, "prochaine": 0.0}
    if t < 0:
        p = plan[0]
        return {"etat": "lobby", "phase": 0, "c": p["c0"], "r": p["r0"], "cible": (p["c1"], p["r1"]), "dps": 0.0,
                "debut_dans": 0.0, "depuis_debut": 0.0, "prochaine": p["t_alerte"]}
    for p in plan:
        if t < p["t_fin"]:
            cible = (p["c1"], p["r1"])
            if t < p["t_alerte"]:
                return {"etat": "calme", "phase": p["i"], "c": p["c0"], "r": p["r0"], "cible": cible, "dps": p["dps"],
                        "debut_dans": 0.0, "depuis_debut": 0.0, "prochaine": p["t_alerte"] - t}
            if t < p["t_debut"]:
                return {"etat": "alerte", "phase": p["i"], "c": p["c0"], "r": p["r0"], "cible": cible, "dps": p["dps"],
                        "debut_dans": p["t_debut"] - t, "depuis_debut": 0.0, "prochaine": 0.0}
            f = (t - p["t_debut"]) / (p["t_fin"] - p["t_debut"])
            return {"etat": "retrecit", "phase": p["i"],
                    "c": (p["c0"][0] + (p["c1"][0] - p["c0"][0]) * f, p["c0"][1] + (p["c1"][1] - p["c0"][1]) * f),
                    "r": p["r0"] + (p["r1"] - p["r0"]) * f, "cible": cible, "dps": p["dps"],
                    "debut_dans": 0.0, "depuis_debut": t - p["t_debut"], "prochaine": 0.0}
    p = plan[-1]
    return {"etat": "finale", "phase": len(plan), "c": p["c1"], "r": p["r1"], "cible": None, "dps": ARENE_DPS_FINAL,
            "debut_dans": 0.0, "depuis_debut": 0.0, "prochaine": 0.0}


def _arene_zone_sur(tint, centre, rayon, cible, zone, largeur):
    """Dessine sur une surface transparente (radar ou grande carte) : teinte rouge hors de la zone, anneau de la zone, anneau de la prochaine zone.
    En alerte, tout clignote en rouge."""
    ticks = pygame.time.get_ticks()
    alerte = zone["etat"] == "alerte"
    flash = alerte and (ticks // 220) % 2 == 0
    alpha = (150 if flash else 70) if alerte else (110 if zone["etat"] == "retrecit" else 90)
    tint.fill((220, 20, 30, alpha))
    pygame.draw.circle(tint, (0, 0, 0, 0), (int(centre[0]), int(centre[1])), max(1, int(rayon)))
    rouge = flash or zone["etat"] == "retrecit"
    pygame.draw.circle(tint, (255, 50, 50, 255) if rouge else (245, 245, 255, 255), (int(centre[0]), int(centre[1])), max(1, int(rayon)), largeur)
    if cible is not None:
        pygame.draw.circle(tint, (255, 90, 90, 255) if flash else (255, 255, 255, 255), (int(cible[0][0]), int(cible[0][1])), max(1, int(cible[1])), 1)


def _arene_anneau_monde(c, r, ox, oy, couleur, largeur):
    """Anneau de la zone dans le monde : seul l'arc visible à l'écran est tracé (léger pour le téléphone)."""
    cx, cy = c[0] + ox, c[1] + oy
    px, py = PARC["x"] + ox, PARC["y"] + oy
    d = math.hypot(px - cx, py - cy)
    if abs(d - r) > 900:
        return
    if r < 340:
        pts = [(cx + math.cos(a * 6.2832 / 48) * r, cy + math.sin(a * 6.2832 / 48) * r) for a in range(49)]
    else:
        centre = math.atan2(py - cy, px - cx)
        demi = min(3.1416, 1100.0 / r)
        n = max(10, min(70, int(2 * demi * r / 36)))
        pts = [(cx + math.cos(centre - demi + 2 * demi * i / n) * r, cy + math.sin(centre - demi + 2 * demi * i / n) * r) for i in range(n + 1)]
    pygame.draw.lines(ecran, couleur, False, pts, largeur)


def _arene_vignette(intensite):
    for surf, pos in ARENE["strips"]:
        surf.set_alpha(int(intensite))
        ecran.blit(surf, pos)


def _arene_zone_hud(zone, dehors):
    """Alerte rouge « la zone rétrécit dans 10, 9... 0 », puis état de la zone."""
    ticks = pygame.time.get_ticks()
    et = zone["etat"]
    nb = len(ARENE_PHASES)
    y = 72
    if et == "alerte":
        n = int(zone["debut_dans"] + 0.5)
        col = (255, 40, 40) if (ticks // 250) % 2 == 0 else (255, 190, 190)
        t = rendu_texte(police_jeu, f"ALERTE : LA ZONE RÉTRÉCIT DANS {n}", True, col)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y + 6))
        y += 44
    elif et == "retrecit" and zone["depuis_debut"] < 4.0:
        t = rendu_texte(police_jeu, "LA ZONE RÉTRÉCIT !", True, (255, 40, 40))
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y + 6))
        y += 44
    else:
        if et == "calme":
            m, sec = divmod(int(zone["prochaine"]) + 1, 60)
            txt = f"ZONE {zone['phase'] + 1}/{nb}   •   PROCHAINE ALERTE DANS {m}:{sec:02d}"
        elif et == "retrecit":
            txt = f"ZONE {zone['phase'] + 1}/{nb}   •   EN RÉTRÉCISSEMENT"
        elif et == "finale":
            txt = "ZONE FINALE"
        else:
            txt = ""
        if txt:
            t = rendu_texte(police_petite, txt, True, BLANC_NEON)
            ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y))
            y += 30
    if dehors:
        col = (255, 60, 60) if (ticks // 300) % 2 == 0 else (255, 200, 200)
        t = rendu_texte(police_petite, f"HORS ZONE !   -{zone['dps']:.0f} PV par seconde", True, col)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y))


def _arene_cap(ang):
    return ["E", "SE", "S", "SO", "O", "NO", "N", "NE"][int(round(ang / (math.pi / 4))) % 8]


def _arene_verrouiller(cibles):
    """Bouton L : verrouille le joueur le plus proche (et le garde tant qu'il reste à portée) ; retourne (identifiant, x, y) visés un peu devant lui."""
    A = ARENE
    x, y = PARC["x"], PARC["y"]
    choisi = None
    if A["lock"] is not None:
        for u, px, py, o in cibles:
            if u == A["lock"] and math.hypot(px - x, py - y) <= ARENE_LOCK * 1.25:
                choisi = (u, px, py)
                break
    if choisi is None:
        meilleur = None
        for u, px, py, o in cibles:
            d2 = (px - x) ** 2 + (py - y) ** 2
            if d2 <= ARENE_LOCK ** 2 and (meilleur is None or d2 < meilleur[0]):
                meilleur = (d2, u, px, py)
        if meilleur is not None:
            choisi = (meilleur[1], meilleur[2], meilleur[3])
    A["lock"] = choisi[0] if choisi else None
    if choisi is None:
        return None
    u, px, py = choisi
    vx, vy = A["vel"].get(u, (0.0, 0.0))
    t = min(0.8, math.hypot(px - x, py - y) / ARENE_V_BALLE)       # temps de vol du tir : on vise là où il sera
    return u, px + vx * t, py + vy * t


def _arene_silhouette(surf, cx, cy, ox, oy, k, arbres):
    """Silhouette d'une zone (routes, bâtiments, eau, rochers, arbres) à l'échelle k, avec son coin haut gauche en (ox, oy)."""
    d = _parc_gen(cx, cy)
    x0, y0 = cx * PARC_CH, cy * PARC_CH
    dr = pygame.draw
    route = (46, 58, 98)
    lr = max(1, int(PARC_LARG_ALLEE * k))
    kx = round((x0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS)
    ky = round((y0 + PARC_CH // 2 - PARC_DEC) / PARC_PAS)
    if 0 <= kx < PARC_NAXES:
        ax = PARC_DEC + kx * PARC_PAS
        if x0 - 80 < ax < x0 + PARC_CH + 80:
            dr.rect(surf, route, (ox + (ax - x0) * k - lr / 2, oy, lr, PARC_CH * k))
    if 0 <= ky < PARC_NAXES:
        ay = PARC_DEC + ky * PARC_PAS
        if y0 - 80 < ay < y0 + PARC_CH + 80:
            dr.rect(surf, route, (ox, oy + (ay - y0) * k - lr / 2, PARC_CH * k, lr))
    pl = _parc_place_proche(x0 + PARC_CH // 2, y0 + PARC_CH // 2)
    if pl is not None:
        dr.circle(surf, route, (int(ox + (pl[0] - x0) * k), int(oy + (pl[1] - y0) * k)), max(2, int(PARC_R_PLACE * k)))
    for ex, ey, rx, ry in d["etangs"]:
        dr.ellipse(surf, (30, 84, 150), (ox + (ex - x0 - rx) * k, oy + (ey - y0 - ry) * k, max(2, rx * 2 * k), max(2, ry * 2 * k)))
    for x, y, r in d["rochers"]:
        dr.circle(surf, (120, 90, 190), (int(ox + (x - x0) * k), int(oy + (y - y0) * k)), max(1, int(r * k)))
    if arbres:
        for x, y, r in d["arbres"]:
            dr.circle(surf, (22, 92, 86), (int(ox + (x - x0) * k), int(oy + (y - y0) * k)), max(1, int(r * k * 0.8)))
    for bx, by, bw, bh, _c in d["batiments"]:
        rect = (ox + (bx - x0) * k, oy + (by - y0) * k, max(2, bw * k), max(2, bh * k))
        dr.rect(surf, (96, 78, 190), rect)
        if bw * k >= 6:
            dr.rect(surf, (0, 225, 255), rect, 1)
    if d["fontaine"]:
        fx, fy, fr = d["fontaine"]
        dr.circle(surf, (40, 100, 170), (int(ox + (fx - x0) * k), int(oy + (fy - y0) * k)), max(2, int(fr * k)))


def _arene_surfaces_init():
    """Surfaces de l'arène : radar rond (avec son masque), grande carte (qui se remplit au fil de l'exploration)."""
    A = ARENE
    R = _AR_RADAR_R
    rad = pygame.Surface((R * 2, R * 2))
    rad.set_colorkey((255, 0, 255))
    masque = pygame.Surface((R * 2, R * 2), pygame.SRCALPHA)
    masque.fill((255, 0, 255, 255))
    pygame.draw.circle(masque, (0, 0, 0, 0), (R, R), R)
    t = min(HAUTEUR - 80, int(LARGEUR * 0.55), 560)
    carte = pygame.Surface((t, t))
    carte.fill((10, 16, 22))
    k = t / PARC_MONDE
    for i in range(PARC_NAXES):                                          # grille des allées (repères discrets)
        a = int((PARC_DEC + i * PARC_PAS) * k)
        pygame.draw.line(carte, (30, 40, 52), (a, 0), (a, t), 1)
        pygame.draw.line(carte, (30, 40, 52), (0, a), (t, a), 1)
    for i in range(1, PARC_NAXES, 3):                                    # places avec fontaine
        for j in range(1, PARC_NAXES, 3):
            pygame.draw.circle(carte, (46, 60, 76), (int((PARC_DEC + i * PARC_PAS) * k), int((PARC_DEC + j * PARC_PAS) * k)), max(3, int(PARC_R_PLACE * k)))
    A["radar"], A["radar_masque"], A["carte_surf"], A["carte_t"], A["decouv"], A["thumbs"] = rad, masque, carte, t, set(), {}
    A["radar_zone"] = pygame.Surface((R * 2, R * 2), pygame.SRCALPHA)
    A["carte_zone"] = pygame.Surface((t, t), pygame.SRCALPHA)
    e = 36                                                               # bandes rouges sur les bords de l'écran (zone / alerte)
    bandes = []
    for w, h, pos in ((LARGEUR, e, (0, 0)), (LARGEUR, e, (0, HAUTEUR - e)), (e, HAUTEUR, (0, 0)), (e, HAUTEUR, (LARGEUR - e, 0))):
        b = pygame.Surface((w, h), pygame.SRCALPHA)
        b.fill((255, 0, 0, 255))
        bandes.append((b, pos))
    A["strips"] = bandes


def _arene_carte_maj():
    """Dessine sur la grande carte la silhouette des zones que tu viens de découvrir (une zone par image)."""
    A = ARENE
    if A["carte_surf"] is None:
        return
    for cle in PARC["surf"]:
        if cle not in A["decouv"]:
            k = A["carte_t"] / PARC_MONDE
            _arene_silhouette(A["carte_surf"], cle[0], cle[1], cle[0] * PARC_CH * k, cle[1] * PARC_CH * k, k, False)
            A["decouv"].add(cle)
            return


def _arene_thumb(cx, cy):
    A = ARENE
    th = A["thumbs"].get((cx, cy))
    if th is None:
        th = pygame.Surface((_AR_TS, _AR_TS))
        th.fill((12, 22, 30))
        _arene_silhouette(th, cx, cy, 0, 0, _AR_TS / PARC_CH, True)
        A["thumbs"][(cx, cy)] = th
    return th


def _arene_radar_dessiner(cibles, ang, zone=None):
    """Radar rond (coin bas gauche) : la vraie silhouette du lieu où tu te trouves, en temps réel. Bleu = toi, rouge = adversaires (position approximative)."""
    A = ARENE
    R = _AR_RADAR_R
    cxs, cys = R + 16, HAUTEUR - R - 14
    px, py = PARC["x"], PARC["y"]
    k = _AR_TS / PARC_CH
    rad = A["radar"]
    rad.fill((12, 22, 30))
    portee = R / k
    for cx in range(max(0, int((px - portee) // PARC_CH)), min(PARC_NC - 1, int((px + portee) // PARC_CH)) + 1):
        for cy in range(max(0, int((py - portee) // PARC_CH)), min(PARC_NC - 1, int((py + portee) // PARC_CH)) + 1):
            rad.blit(_arene_thumb(cx, cy), (int((cx * PARC_CH - px) * k + R), int((cy * PARC_CH - py) * k + R)))
    if zone is not None and A["radar_zone"] is not None:
        zc = ((zone["c"][0] - px) * k + R, (zone["c"][1] - py) * k + R)
        zt = None if zone["cible"] is None else (((zone["cible"][0][0] - px) * k + R, (zone["cible"][0][1] - py) * k + R), zone["cible"][1] * k)
        _arene_zone_sur(A["radar_zone"], zc, zone["r"] * k, zt, zone, 2)
        rad.blit(A["radar_zone"], (0, 0))
    rad.blit(A["radar_masque"], (0, 0))
    pcx, pcy = int(px // PARC_CH), int(py // PARC_CH)
    for cle in [c for c in A["thumbs"] if abs(c[0] - pcx) > 3 or abs(c[1] - pcy) > 3]:
        del A["thumbs"][cle]
    ecran.blit(rad, (cxs - R, cys - R))
    DRAW.circle(ecran, (0, 70, 95), (cxs, cys), R // 2, 1)
    a_b = pygame.time.get_ticks() / 900.0
    DRAW.line(ecran, (0, 150, 110), (cxs, cys), (int(cxs + math.cos(a_b) * (R - 3)), int(cys + math.sin(a_b) * (R - 3))), 2)
    DRAW.circle(ecran, BLEU_CYBER, (cxs, cys), R, 3)
    pulse = 8 + int(3 * abs(math.sin(pygame.time.get_ticks() / 300.0)))
    for u, ex, ey, o in cibles:
        ex, ey = round(ex / 100.0) * 100.0, round(ey / 100.0) * 100.0                # position approximative
        dx_, dy_ = (ex - px) * k, (ey - py) * k
        d_ = math.hypot(dx_, dy_)
        if d_ <= R - 8:
            pos = (int(cxs + dx_), int(cys + dy_))
            DRAW.circle(ecran, (255, 130, 130), pos, pulse, 1)
            DRAW.circle(ecran, (0, 0, 0), pos, 7)
            DRAW.circle(ecran, (235, 40, 50), pos, 5)
        else:                                                                       # hors du radar : flèche rouge sur le bord
            ux, uy = dx_ / d_, dy_ / d_
            bx, by = cxs + ux * (R - 13), cys + uy * (R - 13)
            pygame.draw.polygon(ecran, (235, 40, 50), [(cxs + ux * (R - 2), cys + uy * (R - 2)), (bx - uy * 6, by + ux * 6), (bx + uy * 6, by - ux * 6)])
    DRAW.line(ecran, BLANC_NEON, (cxs, cys), (int(cxs + math.cos(ang) * 15), int(cys + math.sin(ang) * 15)), 2)
    DRAW.circle(ecran, BLANC_NEON, (cxs, cys), 8)
    DRAW.circle(ecran, (40, 140, 255), (cxs, cys), 6)


def _arene_dessiner_carte(cibles, ang, vivants, nom_biome, zone=None):
    """Grande carte (menu pause) : ce que tu as exploré, toi en bleu, les adversaires en rouge (positions approximatives)."""
    A = ARENE
    t = A["carte_t"]
    x0, y0 = LARGEUR // 2 - t // 2, (HAUTEUR - t) // 2 + 10
    ecran.blit(A["carte_surf"], (x0, y0))
    k = t / PARC_MONDE
    if zone is not None and A["carte_zone"] is not None:
        zt = None if zone["cible"] is None else ((zone["cible"][0][0] * k, zone["cible"][0][1] * k), zone["cible"][1] * k)
        _arene_zone_sur(A["carte_zone"], (zone["c"][0] * k, zone["c"][1] * k), zone["r"] * k, zt, zone, 3)
        ecran.blit(A["carte_zone"], (x0, y0))
    DRAW.rect(ecran, (230, 240, 230), (x0, y0, t, t), 3)
    mx, my = x0 + PARC["x"] * k, y0 + PARC["y"] * k
    pulse = 9 + int(3 * abs(math.sin(pygame.time.get_ticks() / 300.0)))
    proche = None
    for u, px, py, o in cibles:
        ex, ey = x0 + round(px / 100.0) * 100.0 * k, y0 + round(py / 100.0) * 100.0 * k
        DRAW.circle(ecran, (255, 130, 130), (int(ex), int(ey)), pulse, 1)
        DRAW.circle(ecran, (0, 0, 0), (int(ex), int(ey)), 8)
        DRAW.circle(ecran, (235, 40, 50), (int(ex), int(ey)), 6)
        d = math.hypot(px - PARC["x"], py - PARC["y"])
        if proche is None or d < proche[0]:
            proche = (d, ex, ey, math.atan2(py - PARC["y"], px - PARC["x"]))
    if proche is not None:
        DRAW.line(ecran, (255, 255, 255), (int(mx), int(my)), (int(proche[1]), int(proche[2])), 1)
    DRAW.line(ecran, BLANC_NEON, (int(mx), int(my)), (int(mx + math.cos(ang) * 16), int(my + math.sin(ang) * 16)), 2)
    DRAW.circle(ecran, BLANC_NEON, (int(mx), int(my)), 9)
    DRAW.circle(ecran, (40, 140, 255), (int(mx), int(my)), 7)
    DRAW.rect(ecran, (8, 12, 18), (x0, y0, t, 26))
    if zone is not None and zone["etat"] == "alerte":
        t1 = rendu_texte(police_petite, f"ALERTE : LA ZONE RÉTRÉCIT DANS {int(zone['debut_dans'] + 0.5)}", True,
                         (255, 40, 40) if (pygame.time.get_ticks() // 250) % 2 == 0 else (255, 190, 190))
    elif zone is not None and zone["etat"] == "retrecit":
        t1 = rendu_texte(police_petite, "LA ZONE RÉTRÉCIT", True, (255, 40, 40))
    else:
        t1 = rendu_texte(police_petite, "CARTE", True, BLANC_NEON)
    ecran.blit(t1, (x0 + t // 2 - t1.get_width() // 2, y0 + 3))
    DRAW.rect(ecran, (8, 12, 18), (x0, y0 + t - 78, t, 78))
    txt = f"PLUS PROCHE : à environ {int(proche[0] / 40)} m ({_arene_cap(proche[3])})" if proche is not None else "AUCUN ADVERSAIRE EN VIE"
    t2 = rendu_texte(police_petite, txt, True, JAUNE_CYBER)
    ecran.blit(t2, (x0 + t // 2 - t2.get_width() // 2, y0 + t - 74))
    t3 = rendu_texte(police_petite, f"EN VIE {vivants}   •   {nom_biome.upper()}   •   ZONES EXPLORÉES {len(A['decouv'])}", True, BLANC_NEON)
    ecran.blit(t3, (x0 + t // 2 - t3.get_width() // 2, y0 + t - 50))
    lx, ly = x0 + 12, y0 + t - 18
    for coul, lab in (((40, 140, 255), "TOI"), ((235, 40, 50), "ADVERSAIRES (approx.)")):
        DRAW.circle(ecran, coul, (lx + 6, ly), 6)
        tn = rendu_texte(police_petite, lab, True, BLANC_NEON)
        ecran.blit(tn, (lx + 18, ly - 12))
        lx += 18 + tn.get_width() + 20
    DRAW.circle(ecran, (245, 245, 255), (lx + 6, ly), 6, 2)
    tn = rendu_texte(police_petite, "ZONE SÛRE", True, BLANC_NEON)
    ecran.blit(tn, (lx + 18, ly - 12))


def _arene_rects_menu():
    cx, y = LARGEUR // 2, int(HAUTEUR * 0.36)
    return {"reprendre": pygame.Rect(cx - 150, y, 300, 56), "carte": pygame.Rect(cx - 150, y + 72, 300, 56),
            "quitter": pygame.Rect(cx - 150, y + 144, 300, 56), "retour": pygame.Rect(24, 24, 190, 56)}


def _arene_menu(nom):
    """Ouvre / ferme le menu pause (la partie continue pour les autres) ; les commandes tactiles sont relâchées."""
    A = ARENE
    A["menu"] = nom
    if nom is not None:
        A.update(tir=False, viser=False, aim_actif=False, id_tir=None, id_viser=None, id_aim=None, aim_kx=0.0, aim_ky=0.0)


def _arene_dessiner_menu(cibles, ang, vivants, zone=None):
    A = ARENE
    ecran.blit(A["voile"], (0, 0))
    r = _arene_rects_menu()
    if A["menu"] == "pause":
        dessiner_titre_glitch("PAUSE", police_titre, LARGEUR // 2, int(HAUTEUR * 0.18))
        t = rendu_texte(police_petite, "La partie continue pour les autres joueurs", True, JAUNE_CYBER)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, int(HAUTEUR * 0.18) + 56))
        bouton_neon(r["reprendre"], VERT_FLUO, "REPRENDRE", police_bouton)
        bouton_neon(r["carte"], CYAN_NEON, "CARTE", police_bouton)
        bouton_neon(r["quitter"], ROUGE_ALERTE, "QUITTER", police_bouton)
    else:
        _arene_dessiner_carte(cibles, ang, vivants, _PC_BIOMES[_parc_biome(int(PARC["x"] // PARC_CH), int(PARC["y"] // PARC_CH))], zone)
        bouton_neon(r["retour"], JAUNE_CYBER, "< RETOUR", police_bouton)


def _arene_echanger(j, ang):
    """Envoie notre état (position, tirs, vie), reçoit celui des autres joueurs et les coups qu'on nous a portés."""
    A = ARENE
    j.send(float(PARC["x"]), float(PARC["y"]), float(ang), int(MP["f"]), float(MP["fa"]), int(max(0, A["hp"])))
    v = int(j.ver)
    if v != MP["ver"]:
        MP["ver"] = v
        tous = [o for o in json.loads(str(j.json)) if int(o.get("r", 0)) == A["manche"]]
        MP["n"] = len(tous)
        MP["autres"] = [o for o in tous if o.get("u") != MP["uid"]]
        for o in MP["autres"]:                               # tirs des autres joueurs (affichage seulement)
            u, f = o.get("u"), int(o.get("f", 0))
            vu = A["f_vu"].get(u)
            A["f_vu"][u] = f
            if vu is not None and f > vu and int(o.get("h", 100)) > 0:
                a = float(o.get("fa", 0))
                for q in range(min(f - vu, 3)):
                    A["balles_d"].append([float(o.get("x", 0)) + math.cos(a) * (26 - 40 * q), float(o.get("y", 0)) + math.sin(a) * (26 - 40 * q),
                                          math.cos(a) * ARENE_V_BALLE, math.sin(a) * ARENE_V_BALLE, ARENE_PORTEE / ARENE_V_BALLE, _mp_couleur(u)])
                if len(A["balles_d"]) > 60:
                    del A["balles_d"][:20]
    MP["tick"] += 1
    if MP["tick"] % 30 == 0:
        MP["rtt"] = int(j.rtt)
    return json.loads(str(j.takeHits()))


def _arene_maj_autres(dt, maintenant):
    """Lisse la position des autres joueurs et retourne ceux qui sont encore en vie."""
    A = ARENE
    lisse = A["lisse"]
    k = 1.0 - math.exp(-dt * 10.0)
    vus, cibles = set(), []
    for o in MP["autres"]:
        u = str(o.get("u", ""))
        vus.add(u)
        tx, ty = float(o.get("x", 0)), float(o.get("y", 0))
        p = lisse.get(u)
        if p is None or abs(tx - p[0]) + abs(ty - p[1]) > 500:
            p = lisse[u] = [tx, ty]
            A["vel"][u] = [0.0, 0.0]
        ax_, ay_ = p[0], p[1]
        p[0] += (tx - p[0]) * k
        p[1] += (ty - p[1]) * k
        v_ = A["vel"].setdefault(u, [0.0, 0.0])
        v_[0] = v_[0] * 0.85 + (p[0] - ax_) / dt * 0.15
        v_[1] = v_[1] * 0.85 + (p[1] - ay_) / dt * 0.15
        vivant = int(o.get("h", 100)) > 0
        if A["vivants_vu"].get(u, True) and not vivant and maintenant - A["hits"].get(u, -99.0) < 3.0:
            A["kills"] += 1                                  # il vient de mourir juste après un de nos tirs
        A["vivants_vu"][u] = vivant
        if vivant:
            cibles.append((u, p[0], p[1], o))
    for u in list(lisse):
        if u not in vus:
            del lisse[u]
    return cibles


def _arene_vivants():
    return (0 if ARENE["mort"] else 1) + sum(1 for o in MP["autres"] if int(o.get("h", 100)) > 0) + sum(1 for b in ARENE["bots"] if b["vivant"])


def _arene_dessiner_joueurs(cibles, ox, oy):
    for u, px, py, o in cibles:
        sx, sy = int(px + ox), int(py + oy)
        if sx < -80 or sx > LARGEUR + 80 or sy < -90 or sy > HAUTEUR + 80:
            continue
        col = _mp_couleur(u)
        a = float(o.get("a", 0))
        dessiner_halo(sx, sy, 46, col, 0.45)
        pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 18, sy + 8, 36, 14))
        if MODE_GRAPHIQUE == "REALISTE":
            spr = _mp_sprites(str(o.get("s", "")))
            img = spr[0] if math.cos(a) >= 0 else spr[1]
            ecran.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2))
        else:
            DRAW.rect(ecran, col, (sx - TAILLE_PERSO // 2, sy - TAILLE_PERSO // 2, TAILLE_PERSO, TAILLE_PERSO))
        tag = rendu_texte(police_petite, str(o.get("p", "?")), True, col)
        ecran.blit(tag, (sx - tag.get_width() // 2, sy - 64))
        h = max(0, min(100, int(o.get("h", 100))))
        DRAW.rect(ecran, (40, 10, 14), (sx - 24, sy - 46, 48, 6))
        DRAW.rect(ecran, (60, 220, 90) if h > 40 else ROUGE_ALERTE, (sx - 24, sy - 46, int(48 * h / 100), 6))


def _arene_dessiner_commandes():
    A = ARENE
    aim, viser, tir = _arene_geo()
    ecran.blit(SURF_SOCLE_JOY, (aim[0] - JOY_RAYON_SOCLE - 6, aim[1] - JOY_RAYON_SOCLE - 6))
    DRAW.circle(ecran, ROUGE_ALERTE, aim, JOY_RAYON_SOCLE, 4)
    kx, ky = int(aim[0] + A["aim_kx"]), int(aim[1] + A["aim_ky"])
    DRAW.circle(ecran, (170, 30, 40), (kx, ky), JOY_RAYON_MANETTE)
    DRAW.circle(ecran, (255, 120, 120), (kx, ky), max(2, JOY_RAYON_MANETTE - 4))
    for pos, lab, col, actif in ((viser, "AUTO" if A["lock"] is not None else "VISER", (0, 170, 255), A["viser"]), (tir, "TIR", ROUGE_ALERTE, A["tir"])):
        if actif:
            DRAW.circle(ecran, (col[0] // 2, col[1] // 2, col[2] // 2), pos, _AR_RBTN)
        DRAW.circle(ecran, col, pos, _AR_RBTN, 4)
        t = rendu_texte(police_petite, lab, True, BLANC_NEON)
        ecran.blit(t, (pos[0] - t.get_width() // 2, pos[1] - t.get_height() // 2))


def jouer_arene():
    """Boucle de l'arène : départ commun, déplacement, visée manuelle, tirs, coups reçus, élimination, victoire."""
    A = ARENE
    t_now = _time.perf_counter()
    dt = min(0.05, max(0.001, t_now - A["t_last"]))
    A["t_last"] = t_now
    if A["spectateur"]:
        _arene_spectateur(t_now)
        return
    quitter = False
    esc = bool(pygame.key.get_pressed()[pygame.K_ESCAPE])
    if A["fin"] or A["mort"]:
        A["menu"] = None
        if clic_detecte and (rect_bouton_quitter_defaite.collidepoint(clic_x, clic_y) or rect_bouton_pause.collidepoint(clic_x, clic_y)):
            quitter = True
    else:
        r_m = _arene_rects_menu()
        if esc and not A["k_esc"]:
            _arene_menu(None if A["menu"] == "pause" else "pause")
        elif clic_detecte:
            if A["menu"] is None:
                if rect_bouton_pause.collidepoint(clic_x, clic_y):
                    _arene_menu("pause")                         # la carte ne s'ouvre que depuis ce menu : aucune ouverture accidentelle
            elif A["menu"] == "pause":
                if rect_bouton_pause.collidepoint(clic_x, clic_y) or r_m["reprendre"].collidepoint(clic_x, clic_y):
                    _arene_menu(None)
                elif r_m["carte"].collidepoint(clic_x, clic_y):
                    _arene_menu("carte")
                elif r_m["quitter"].collidepoint(clic_x, clic_y):
                    quitter = True
            elif r_m["retour"].collidepoint(clic_x, clic_y):
                _arene_menu("pause")
    A["k_esc"] = esc
    if quitter:
        _arene_quitter()
        return
    j = _mp_js()
    now_srv = int(_time.time() * 1000) + A["off"]
    _arene_suivi_manche(j, now_srv, t_now)
    if A["phase"] == "lobby" and now_srv >= A["debut"]:
        A["phase"], A["t_combat"] = "combat", t_now
    if A["phase"] == "combat" and not A["bots_ok"] and MP["ver"] >= 0:    # une fois la liste des joueurs connue : bots (13 seul, moins avec d'autres joueurs)
        _bots_creer()
        A["n0"] = max(1, MP["n"]) + len(A["bots"])
        A["bots_ok"] = True
    zone = _arene_zone_etat((now_srv - A["debut"]) / 1000.0)     # la zone ne dépend que de l'heure du serveur : identique pour tous
    dehors = math.hypot(PARC["x"] - zone["c"][0], PARC["y"] - zone["c"][1]) > zone["r"]
    # ---------- déplacement (vitesse indépendante du nombre d'images par seconde : même vitesse pour tous)
    dx = dy = 0.0
    vit = joueur_vitesse * dt * 60.0 * (0.6 if A["viser"] else 1.0)
    if joystick_actif:
        vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
        dist = math.hypot(vx, vy)
        if dist > CTRL["dz"]:
            dx, dy = vx / dist * vit, vy / dist * vit
    im = _in_deplacement()
    if im is not None:
        dx, dy = im[0] * vit, im[1] * vit
    if A["mort"] or A["menu"] is not None:
        dx = dy = 0.0
    if dx or dy:
        A["dirx"], A["diry"] = dx / (math.hypot(dx, dy) or 1.0), dy / (math.hypot(dx, dy) or 1.0)
    x_av, y_av = PARC["x"], PARC["y"]
    if dx != 0 and not parc_bloque(PARC["x"] + dx, PARC["y"]):
        PARC["x"] += dx
    if dy != 0 and not parc_bloque(PARC["x"], PARC["y"] + dy):
        PARC["y"] += dy
    A["pvel"] = [(PARC["x"] - x_av) / dt, (PARC["y"] - y_av) / dt]        # vitesse du joueur (les bots visent un peu devant lui)
    # ---------- visée : stick de droite (ou manette), sinon la direction du déplacement
    if IN["src"] in ("pad", "key"):
        vis = _in_visee()
        if vis is not None:
            A["aim_ang"], A["aim_utilise"] = math.atan2(vis[1], vis[0]), True
    ang = A["aim_ang"] if A["aim_utilise"] else math.atan2(A["diry"], A["dirx"])
    PARC["face"] = 1 if math.cos(ang) >= 0 else 0
    # ---------- réseau
    coups = []
    if j is not None:
        try:
            coups = _arene_echanger(j, ang)
        except Exception as e:
            MP["dbg"] = repr(e)[:70]
    cibles = _arene_maj_autres(dt, t_now)
    if A["phase"] == "combat" and not A["mort"] and not A["fin"]:
        _bots_maj(dt, t_now, zone)
    cibles = cibles + _bots_cibles()
    # ---------- bouton L : visée automatique sur le joueur le plus proche (sinon, visée manuelle au stick)
    verrou = None
    if A["viser"] and not A["mort"]:
        verrou = _arene_verrouiller(cibles)
        if verrou is not None:
            ang = math.atan2(verrou[2] - PARC["y"], verrou[1] - PARC["x"])
    else:
        A["lock"] = None
    # ---------- coups reçus
    for c in coups:
        if A["phase"] == "combat" and not A["mort"] and not A["fin"]:
            A["hp"] -= min(20, max(0, int(c.get("d", 0))))
            A["degat_t"] = t_now
            if A["hp"] <= 0:
                A["hp"], A["mort"], A["rang"] = 0, True, max(1, _arene_vivants())      # place = joueurs encore en vie, moi compris
    # ---------- zone : dégâts continus hors du cercle
    if A["phase"] == "combat" and not A["mort"] and not A["fin"] and dehors and zone["dps"] > 0:
        A["hp"] -= zone["dps"] * dt
        if A["hp"] <= 0:
            A["hp"], A["mort"], A["rang"] = 0, True, max(1, _arene_vivants())
    # ---------- tirs
    A["t_tir"] -= dt
    veut = (A["tir"] or (IN["src"] in ("pad", "key") and _in_tir())) and A["menu"] is None
    if veut and A["phase"] == "combat" and not A["mort"] and not A["fin"] and A["t_tir"] <= 0:
        A["t_tir"] = ARENE_CADENCE
        a = ang + random.uniform(-0.012, 0.012) if A["viser"] else ang + random.uniform(-0.07, 0.07)
        A["balles"].append([PARC["x"] + math.cos(a) * 26, PARC["y"] + math.sin(a) * 26, math.cos(a) * ARENE_V_BALLE, math.sin(a) * ARENE_V_BALLE,
                            ARENE_PORTEE / ARENE_V_BALLE])
        MP["f"] += 1
        MP["fa"] = a
        try:
            if SON_ACTIF:
                son_tir.play()
        except Exception:
            pass
    restantes = []
    for b in A["balles"]:
        b[4] -= dt
        if b[4] <= 0:
            continue
        n = int(ARENE_V_BALLE * dt / 14.0) + 1                # petits pas : un tir ne traverse ni obstacle ni joueur
        sx_, sy_ = b[2] * dt / n, b[3] * dt / n
        fini = False
        for _ in range(n):
            b[0] += sx_
            b[1] += sy_
            if parc_bloque(b[0], b[1], 2):
                A["fx"].append([b[0], b[1], t_now, (255, 220, 120)])
                fini = True
                break
            for u, px, py, o in cibles:
                if (b[0] - px) ** 2 + (b[1] - py) ** 2 < (ARENE_R_JOUEUR + 4) ** 2:
                    A["fx"].append([b[0], b[1], t_now, ROUGE_ALERTE])
                    if str(u).startswith("bot:"):
                        _bot_toucher(u, ARENE_DEGATS)
                    else:
                        A["hits"][u] = t_now
                        try:
                            j.hit(u, ARENE_DEGATS)
                        except Exception:
                            pass
                    fini = True
                    break
            if fini:
                break
        if not fini:
            restantes.append(b)
    A["balles"] = restantes
    # ---------- fin de partie
    vivants = _arene_vivants()
    h_viv = (0 if A["mort"] else 1) + sum(1 for o in MP["autres"] if int(o.get("h", 100)) > 0)
    vivants_fin = vivants if MP["n"] <= 1 else h_viv                  # seul : les bots comptent ; à plusieurs : seuls les joueurs décident de la fin
    if A["phase"] == "combat" and A["bots_ok"] and A["n0"] >= 2 and vivants_fin <= 1 and not A["fin"]:
        A["fin"] = "defaite" if A["mort"] else "victoire"
        if A["fin"] == "victoire":
            A["rang"] = 1
    if (A["mort"] or A["fin"]) and not A["xp_fait"]:                 # l'expérience du joueur (donc la difficulté des bots) est mise à jour
        A["xp_fait"] = True
        _arene_xp_enregistrer(A["rang"], A["n0"], A["kills"], A["fin"] == "victoire")
    _arene_fin_manche(j, now_srv, t_now)
    # ---------- caméra : un peu en avant quand on vise
    decal = 280.0
    if verrou is not None:
        decal = min(280.0, math.hypot(verrou[1] - PARC["x"], verrou[2] - PARC["y"]) * 0.5)
    cdx = math.cos(ang) * decal if A["viser"] else 0.0
    cdy = math.sin(ang) * decal if A["viser"] else 0.0
    A["cam_dx"] += (cdx - A["cam_dx"]) * min(1.0, dt * 6.0)
    A["cam_dy"] += (cdy - A["cam_dy"]) * min(1.0, dt * 6.0)
    cam_x = int(min(max(PARC["x"] + A["cam_dx"] - LARGEUR // 2, 0), PARC_MONDE - LARGEUR))
    cam_y = int(min(max(PARC["y"] + A["cam_dy"] - HAUTEUR // 2, 0), PARC_MONDE - HAUTEUR))
    _parc_gerer(cam_x, cam_y)
    _parc_decouvrir(PARC["x"], PARC["y"])
    # ---------- affichage
    for cx in range(max(0, cam_x // PARC_CH), min(PARC_NC - 1, (cam_x + LARGEUR) // PARC_CH) + 1):
        for cy in range(max(0, cam_y // PARC_CH), min(PARC_NC - 1, (cam_y + HAUTEUR) // PARC_CH) + 1):
            surf = PARC["surf"].get((cx, cy))
            px, py = cx * PARC_CH - cam_x, cy * PARC_CH - cam_y
            if surf is not None:
                ecran.blit(surf, (px, py))
            else:
                ecran.fill(_PC_HERBE, (px, py, PARC_CH, PARC_CH))
    ox, oy = -cam_x, -cam_y
    ticks_ = pygame.time.get_ticks()
    flash_ = zone["etat"] == "alerte" and (ticks_ // 220) % 2 == 0
    _arene_anneau_monde(zone["c"], zone["r"], ox, oy, (255, 50, 50) if (flash_ or zone["etat"] == "retrecit") else (245, 245, 255), 6)
    if zone["cible"] is not None:
        _arene_anneau_monde(zone["cible"][0], zone["cible"][1], ox, oy, (255, 120, 120) if flash_ else (255, 255, 255), 2)
    restantes = []                                           # tirs des autres joueurs
    for b in A["balles_d"]:
        b[0] += b[2] * dt
        b[1] += b[3] * dt
        b[4] -= dt
        if b[4] <= 0 or parc_bloque(b[0], b[1], 2):
            continue
        restantes.append(b)
        bx, by = int(b[0] + ox), int(b[1] + oy)
        DRAW.line(ecran, b[5], (bx, by), (int(bx - b[2] * 0.03), int(by - b[3] * 0.03)), 4)
    A["balles_d"] = restantes
    _bots_dessiner_balles(ox, oy)
    _arene_dessiner_joueurs(cibles, ox, oy)
    sx, sy = int(PARC["x"] + ox), int(PARC["y"] + oy)
    if not A["mort"]:
        pygame.draw.ellipse(ecran, (2, 4, 12), (sx - 18, sy + 8, 36, 14))
        if MODE_GRAPHIQUE == "REALISTE":
            img = img_joueur_droite if PARC["face"] else img_joueur_gauche
            ecran.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2))
        else:
            pygame.draw.rect(ecran, VERT_FLUO, (sx - 16, sy - 16, 32, 32))
        if MP["pseudo"]:
            tag = rendu_texte(police_petite, MP["pseudo"], True, VERT_FLUO)
            ecran.blit(tag, (sx - tag.get_width() // 2, sy - 52))
        if verrou is not None:                               # cible verrouillée : viseur sur l'adversaire
            for u_, px_, py_, o_ in cibles:
                if u_ == verrou[0]:
                    cx_, cy_ = int(px_ + ox), int(py_ + oy)
                    DRAW.circle(ecran, (255, 60, 60), (cx_, cy_), 34, 3)
                    DRAW.line(ecran, (255, 60, 60), (cx_ - 44, cy_), (cx_ - 22, cy_), 3)
                    DRAW.line(ecran, (255, 60, 60), (cx_ + 22, cy_), (cx_ + 44, cy_), 3)
                    DRAW.line(ecran, (255, 60, 60), (cx_, cy_ - 44), (cx_, cy_ - 22), 3)
                    DRAW.line(ecran, (255, 60, 60), (cx_, cy_ + 22), (cx_, cy_ + 44), 3)
                    DRAW.line(ecran, (255, 120, 120), (sx, sy), (cx_, cy_), 1)
        elif A["viser"]:                                     # ligne de visée (L2, manuelle)
            lx, ly, d_ = PARC["x"], PARC["y"], 0
            while d_ < 620 and not parc_bloque(lx, ly, 2):
                lx += math.cos(ang) * 20
                ly += math.sin(ang) * 20
                d_ += 20
            DRAW.line(ecran, (255, 70, 70), (sx, sy), (int(lx + ox), int(ly + oy)), 2)
            DRAW.circle(ecran, (255, 70, 70), (int(lx + ox), int(ly + oy)), 5)
        elif A["aim_actif"] or A["aim_utilise"]:
            DRAW.line(ecran, (255, 255, 255), (int(sx + math.cos(ang) * 34), int(sy + math.sin(ang) * 34)),
                      (int(sx + math.cos(ang) * 70), int(sy + math.sin(ang) * 70)), 2)
    for b in A["balles"]:                                    # nos tirs
        bx, by = int(b[0] + ox), int(b[1] + oy)
        DRAW.line(ecran, (255, 230, 120), (bx, by), (int(bx - b[2] * 0.03), int(by - b[3] * 0.03)), 4)
    nouv = []
    for f in A["fx"]:
        age = t_now - f[2]
        if age < 0.25:
            DRAW.circle(ecran, f[3], (int(f[0] + ox), int(f[1] + oy)), int(5 + 70 * age), 2)
            nouv.append(f)
    A["fx"] = nouv
    if t_now - A["degat_t"] < 0.22 and A["rouge"] is not None:
        ecran.blit(A["rouge"], (0, 0))
    if A["phase"] == "combat" and not A["mort"]:                  # bords rouges : hors zone (pulse) ou alerte (clignote)
        if dehors:
            _arene_vignette(70 + 60 * abs(math.sin(ticks_ / 220.0)))
        elif flash_:
            _arene_vignette(60)
    # ---------- radar rond (coin bas gauche : le toucher ne fait rien), barre de vie en haut au centre
    if A["menu"] is None:
        _arene_radar_dessiner(cibles, ang, zone)
    _arene_carte_maj()
    hp = int(max(0, A["hp"]))
    bx0 = LARGEUR // 2 - 115
    DRAW.rect(ecran, (40, 10, 14), (bx0, 14, 230, 22))
    DRAW.rect(ecran, (60, 220, 90) if hp > 40 else ROUGE_ALERTE, (bx0, 14, int(230 * hp / ARENE_PV), 22))
    DRAW.rect(ecran, BLANC_NEON, (bx0, 14, 230, 22), 2)
    t_pv = rendu_texte(police_petite, f"PV {hp}", True, BLANC_NEON)
    ecran.blit(t_pv, (bx0 + 8, 16))
    if A["phase"] == "combat":
        t_info = rendu_texte(police_petite, f"EN VIE {vivants}/{max(A['n0'], vivants)}   ÉLIMINATIONS {A['kills']}", True, BLANC_NEON)
    else:
        t_info = rendu_texte(police_petite, f"JOUEURS {max(1, MP['n'])}/{MP_MAX}", True, BLANC_NEON)
    ecran.blit(t_info, (LARGEUR // 2 - t_info.get_width() // 2, 42))
    if A["phase"] == "combat" and not A["mort"] and not A["fin"]:
        _arene_zone_hud(zone, dehors)
    if A["phase"] == "lobby":
        reste = max(0, int(math.ceil((A["debut"] - now_srv) / 1000.0)))
        t = rendu_texte(police_titre, f"DÉPART DANS {reste}", True, JAUNE_CYBER)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, int(HAUTEUR * 0.30)))
        t = rendu_texte(police_petite, "Cherche un endroit pour te placer : les tirs commencent au départ", True, BLANC_NEON)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, int(HAUTEUR * 0.30) + 74))
    elif t_now - A["t_combat"] < 2.0:
        t = rendu_texte(police_titre, "COMBAT !" if A["n0"] >= 2 else "ENTRAÎNEMENT", True, ROUGE_ALERTE)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, int(HAUTEUR * 0.30)))
    if A["menu"] is not None:
        _arene_dessiner_menu(cibles, ang, vivants, zone)
    elif not _in_masquer_tactile():
        ecran.blit(SURF_SOCLE_JOY, (JOY_CENTRE_X - JOY_RAYON_SOCLE - 6, JOY_CENTRE_Y - JOY_RAYON_SOCLE - 6))
        DRAW.circle(ecran, VERT_FLUO, (JOY_CENTRE_X, JOY_CENTRE_Y), JOY_RAYON_SOCLE, 4)
        DRAW.circle(ecran, (0, 120, 190), (int(manette_x), int(manette_y)), JOY_RAYON_MANETTE)
        DRAW.circle(ecran, CYAN_NEON, (int(manette_x), int(manette_y)), max(2, JOY_RAYON_MANETTE - 4))
        _arene_dessiner_commandes()
    DRAW.circle(ecran, (10, 10, 20), (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON)             # bouton pause (même dessin qu'en solo)
    DRAW.circle(ecran, BLEU_CYBER, (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON, 3)
    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X - 9, BTN_PAUSE_Y - 10, 6, 20))
    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X + 3, BTN_PAUSE_Y - 10, 6, 20))
    rtt = MP["rtt"]
    if rtt > 0:
        col_i = VERT_FLUO if rtt < 200 else (JAUNE_CYBER if rtt < 500 else ROUGE_ALERTE)
        t = rendu_texte(police_petite, f"{rtt} ms  •  {int(clock.get_fps())} FPS", True, col_i)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR - 36))
    if MP["dbg"]:
        t = rendu_texte(police_petite, "ERR " + MP["dbg"], True, ROUGE_ALERTE)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR - 66))
    # ---------- fin : éliminé ou victoire
    if A["mort"] or A["fin"]:
        ecran.blit(A["voile"], (0, 0))
        gagne = A["fin"] == "victoire"
        dessiner_titre_glitch("VICTOIRE" if gagne else "ÉLIMINÉ", police_titre, LARGEUR // 2, int(HAUTEUR * 0.24))
        t = rendu_texte(police_jeu, f"Place n°{A['rang']}   •   {A['kills']} élimination(s)", True, BLANC_NEON)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR // 2 - 40))
        if A["endAt"] > 0:
            info_m = f"PROCHAINE MANCHE DANS {max(0, int(math.ceil((A['endAt'] - now_srv) / 1000.0)))}"
        elif A["fin"] or MP["n"] <= 1:
            info_m = "La manche se termine..."
        else:
            info_m = "La manche continue pour les autres joueurs"
        t = rendu_texte(police_petite, info_m, True, JAUNE_CYBER)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, HAUTEUR // 2 + 8))
        bouton_neon(rect_bouton_quitter_defaite, VERT_FLUO if gagne else ROUGE_ALERTE, "QUITTER", police_bouton)


def _injecter_firebase():
    try:
        _pfs.window.eval(_JS_HEURE)
    except Exception:
        pass
    try:
        _pfs.window.eval(_JS_MULTI)
    except Exception:
        pass
    try:
        _pfs.window.eval(_JS_FIREBASE)
    except Exception:
        try:
            s = _pfs.window.document.createElement("script")
            s.textContent = _JS_FIREBASE
            _pfs.window.document.head.appendChild(s)
        except Exception as e:
            print("Firebase indisponible :", e)


SKIN_IDS = ["recrue", "sergent_du_desert", "rodeur_urbain", "fantassin_polaire", "chasseur_de_primes", "mercenaire_rouge", "tireur_delite", "punk_anarchiste", "pilote_jet", "gladiateur", "cow_boy_cyber", "colosse_dacier", "cyber_ninja", "fantome", "samourai_neon", "chevalier_toxique", "commandant_dore", "titan_solaire", "seigneur_du_vide", "eclaireur_bronze", "eclaireuse", "amazone_des_neiges", "pilote_rose", "chasseresse_verte", "alchimiste", "valkyrie", "ninja_violette", "cyber_chat", "reine_ecarlate", "deesse_solaire"]
_skin_courant = None
_planche_skins = None


def _appliquer_skin():
    """Met le sprite du joueur selon le skin équipé (planche skins_sheet.png)."""
    global img_joueur_droite, img_joueur_gauche, img_joueur_actuel, _skin_courant, _planche_skins
    noel = skin_noel_porte()
    if noel:
        sid = SKIN_NOEL_ID                                   # skin spécial de la mission (porté si le joueur l'a choisi)
    elif not IS_WEB:
        if _skin_courant != SKIN_NOEL_ID:
            return
        sid = ""                                             # (PC) le skin spécial est retiré : on revient au personnage par défaut
    else:
        try:
            sid = str(_pfs.window.flexAuth.skinActif or "")
        except Exception:
            sid = ""
    _skin_noel_publier(noel)
    if sid == _skin_courant:
        return
    try:
        if sid == SKIN_NOEL_ID:
            img = _skin_noel_img()
        elif sid in SKIN_IDS:
            if _planche_skins is None:
                _planche_skins = pygame.image.load(_asset("skins_sheet.png")).convert_alpha()
            i = SKIN_IDS.index(sid)
            morceau = _planche_skins.subsurface(pygame.Rect((i % 6) * 160, (i // 6) * 160, 160, 160)).copy()
            img = pygame.transform.smoothscale(morceau, (TAILLE_PERSO, TAILLE_PERSO))
        else:
            img = _img_joueur_defaut
        img_joueur_droite = img
        img_joueur_gauche = pygame.transform.flip(img, True, False)
        img_joueur_actuel = img_joueur_droite
        _skin_courant = sid
    except Exception as e:
        print("Skin indisponible :", e)


_inst_visible = False
_inst_tick = 0


def _install_visible():
    """Vrai tant que le jeu n'est pas installé (vérifié 1 fois par seconde)."""
    global _inst_visible, _inst_tick
    if not IS_WEB:
        return False
    _inst_tick += 1
    if _inst_tick % 60 == 1:
        try:
            _inst_visible = bool(_pfs.window.flexInstall.peut)
        except Exception:
            _inst_visible = False
    return _inst_visible


def _ouvrir_install():
    """Bouton INSTALLER : ouvre la fenêtre d'installation ou l'animation guide."""
    if not IS_WEB:
        return
    try:
        _pfs.window.flexInstall.ouvrir()
    except Exception:
        pass


def _install_rappel_victoire():
    """Petit rappel d'installation après une première victoire (une seule fois)."""
    if not IS_WEB:
        return
    try:
        _pfs.window.flexInstall.victoire()
    except Exception:
        pass


def _ouvrir_skins():
    """Ouvre l'écran des personnages (page web par-dessus le jeu)."""
    if not IS_WEB:
        return
    try:
        _pfs.window.flexAuth.showSkins()
    except Exception:
        pass


def _ouvrir_classement():
    """Ouvre la fenêtre du classement (page web par-dessus le jeu)."""
    if not IS_WEB:
        return
    try:
        _pfs.window.flexAuth.showRank()
    except Exception:
        pass


def _stat(type_, niveau=0):
    """Envoie une statistique anonyme (visite, connexion, début/fin de niveau). Ne plante jamais le jeu."""
    if not IS_WEB or MP["actif"]:
        return
    try:
        _pfs.window.flexAuth.log(type_, int(niveau))
    except Exception:
        pass


def _fa():
    try:
        return _pfs.window.flexAuth
    except Exception:
        return None


def _cloud_local():
    files = {}
    base = _DOSSIER_DONNEES or "."
    try:
        for nom in os.listdir(base):
            if nom.endswith(".json"):
                with open(os.path.join(base, nom), "r", encoding="utf-8") as f:
                    files[nom] = f.read()
    except Exception:
        pass
    niveau = 0
    try:
        niveau = int(json.loads(files.get("progression_flex.json", "{}")).get("niveau", 0))
    except Exception:
        pass
    t = 0
    try:
        t = int(float(str(_LS.getItem("flexsave_t") or 0)))
    except Exception:
        pass
    return files, niveau, t


def _cloud_push(fa):
    files, niveau, t = _cloud_local()
    if not files:
        return
    if not t:
        t = int(_time.time() * 1000)
        try:
            _LS.setItem("flexsave_t", str(t))
        except Exception:
            pass
    fa.push(json.dumps({"files": files, "niveau": niveau, "t": t}))
    try:
        _LS.setItem("flexsave_owner", str(fa.uid or ""))
    except Exception:
        pass


def _cloud_appliquer(cloud):
    """Copie la sauvegarde en ligne dans la mémoire du navigateur ; elle sera relue au rechargement."""
    _CLOUD["gel"] = True
    noms = []
    for nom, txt in (cloud.get("files") or {}).items():
        nom = os.path.basename(str(nom))
        if nom.endswith(".json"):
            _LS.setItem("flexsave:" + nom, str(txt))
            noms.append(nom)
    _LS.setItem("flexsave:index", json.dumps(sorted(noms)))
    _LS.setItem("flexsave_t", str(int(cloud.get("t", 0) or 0)))
    try:
        _LS.setItem("flexsave_owner", str(_fa().uid or ""))
        _pfs.window.sessionStorage.setItem("flexskip", "1")
    except Exception:
        pass


def _cloud_decider(fa, brut):
    """Compare la sauvegarde locale et celle en ligne. Retourne 'reload' (le jeu doit redémarrer) ou 'ok'."""
    uid = str(fa.uid or "")
    files, niveau, t = _cloud_local()
    proprio = ""
    try:
        proprio = str(_LS.getItem("flexsave_owner") or "")
    except Exception:
        pass
    etranger = bool(proprio) and proprio != uid
    if etranger:                       # ces données locales appartiennent à un AUTRE compte : on ne les mélange jamais
        files, niveau, t = {}, 0, 0
    cloud = None
    if brut:
        try:
            cloud = json.loads(brut)
        except Exception:
            cloud = None

    def _redemarrer():
        try:
            _pfs.window.sessionStorage.setItem("flexskip", "1")
            _pfs.window.location.reload()
        except Exception:
            pass

    if not cloud or not cloud.get("files"):
        if etranger:                   # nouveau compte sans sauvegarde : on repart de zéro
            _CLOUD["gel"] = True
            _cloud_effacer_local()
            _LS.setItem("flexsave_owner", uid)
            _redemarrer()
            return "reload"
        if files:
            _cloud_push(fa)
        else:
            _LS.setItem("flexsave_owner", uid)
        return "ok"
    try:
        c_niveau = int(cloud.get("niveau", 0) or 0)
        c_t = int(cloud.get("t", 0) or 0)
    except Exception:
        c_niveau, c_t = 0, 0
    if (not files) or c_niveau > niveau or (c_niveau == niveau and c_t > t):
        _cloud_appliquer(cloud)
        try:
            _pfs.window.location.reload()
        except Exception:
            pass
        return "reload"
    if niveau > c_niveau or t > c_t:
        _cloud_push(fa)
    else:
        _LS.setItem("flexsave_owner", uid)
    return "ok"


_persos_etat = {"vu": None, "t": 0.0}


def _persos_tick():
    """Achat des personnages avec les pièces du jeu (la page web demande, le jeu paie et enregistre)."""
    if not IS_WEB or _CLOUD["gel"]:
        return
    try:
        w = _pfs.window
        demande = str(w.flexAchat or "")
        if ":" in demande:
            w.flexAchat = ""
            sid, prix = demande.split(":", 1)
            prix = int(prix)
            if sid in SKIN_IDS and sid not in BOUTIQUE["persos"] and BOUTIQUE["pieces"] >= prix:
                BOUTIQUE["pieces"] -= prix
                BOUTIQUE["persos"].append(sid)
                sauvegarder_boutique()
        etat = (BOUTIQUE["pieces"], tuple(BOUTIQUE["persos"]))
        if etat != _persos_etat["vu"] or _time.time() - _persos_etat["t"] > 1.0:
            w.flexPieces = BOUTIQUE["pieces"]
            w.flexPersos = json.dumps(BOUTIQUE["persos"])
            w.flexAuth.rafraichir()
            _persos_etat["vu"], _persos_etat["t"] = etat, _time.time()
    except Exception:
        pass


def _cloud_tick():
    _persos_tick()
    c = _CLOUD
    if c["mode"] != "user" or not c["dirty"] or c["gel"]:
        return
    now = _time.time()
    if now - c["last"] < 8:
        return
    fa = _fa()
    if fa is None or not str(fa.uid or ""):
        return
    c["dirty"] = False
    c["last"] = now
    try:
        _cloud_push(fa)
    except Exception:
        pass


def _cloud_effacer_local():
    try:
        brut = _LS.getItem("flexsave:index")
        for nom in (json.loads(str(brut)) if brut is not None else []):
            _LS.removeItem("flexsave:" + os.path.basename(str(nom)))
        _LS.removeItem("flexsave:index")
        _LS.removeItem("flexsave_t")
        _LS.removeItem("flexsave_owner")
    except Exception:
        pass


_MSG_ERREURS = {
    "auth/popup-blocked": "Fenêtre bloquée : autorise les pop-ups pour ce site",
    "auth/popup-closed-by-user": "Connexion annulée",
    "auth/cancelled-popup-request": "Connexion annulée",
    "auth/unauthorized-domain": "Domaine non autorisé dans Firebase",
    "auth/network-request-failed": "Pas de connexion internet",
    "permission-denied": "Accès refusé par les règles de sécurité",
    "unavailable": "Service en ligne indisponible",
}


async def ecran_connexion():
    _CLOUD["gate"] = True          # pas de plein écran pendant la connexion (sinon la fenêtre Google peut être bloquée)
    try:
        await _ecran_connexion_interne()
    finally:
        _CLOUD["gate"] = False
        try:
            _fa().hideBtn()
        except Exception:
            pass


async def _ecran_connexion_interne():
    """Écran affiché avant le menu : connexion Google ou 'Jouer sans compte'. Sans effet hors navigateur."""
    if not IS_WEB or _LS is None:
        return
    try:
        if str(_pfs.window.sessionStorage.getItem("flexskip") or "") == "1":      # on vient de restaurer la sauvegarde en ligne
            _pfs.window.sessionStorage.removeItem("flexskip")
            _CLOUD["mode"] = "user"
            return
    except Exception:
        pass
    W, H = ecran.get_width(), ecran.get_height()
    f_titre = pygame.font.SysFont(None, max(36, int(H * 0.17)))
    f_btn = pygame.font.SysFont(None, max(24, int(H * 0.065)))
    f_pet = pygame.font.SysFont(None, max(18, int(H * 0.042)))
    ROSE, CYAN, BLANC, GRIS = (255, 0, 170), (0, 190, 255), (240, 245, 255), (140, 150, 170)
    etat, t_etat, t0, dernier = ("out_push" if PAR.pop("deconnexion", False) else "menu"), _time.time(), _time.time(), 0.0
    lance = False
    auto = False          # session Google déjà mémorisée : on entre sans rien demander
    erreur_txt = ""
    horloge = pygame.time.Clock()
    while True:
        await asyncio.sleep(0)
        fa = _fa()
        now = _time.time()
        pret = bool(fa is not None and fa.ready) or (now - t0 > 8)
        uid = str(fa.uid or "") if fa is not None else ""
        nom = str(fa.name or "") if fa is not None else ""
        err = str(fa.err or "") if fa is not None else ""
        occupe = bool(fa.busy) if fa is not None else False
        if etat == "menu" and occupe and not uid:        # le clic sur le bouton HTML a lancé la connexion
            etat, t_etat = "connexion", now
        message, boutons = "", []
        if etat == "menu":
            if not pret:
                message, boutons = "Chargement du service de connexion...", [("Jouer sans compte", "guest", CYAN)]
            elif uid:
                # connexion automatique ; pour changer de compte : Paramètres > Se déconnecter
                auto, lance, etat, t_etat = True, False, "pull", now
                message = "Connecté : " + nom
                try:
                    if not _pfs.window.navigator.onLine:      # hors ligne : rien à synchroniser
                        _CLOUD["mode"] = "user"
                        return
                except Exception:
                    pass
            else:
                message = _MSG_ERREURS.get(err, err) if err else "Connecte-toi pour garder ta progression sur tous tes téléphones"
                if not err:
                    try:                  # site et ancienne appli seulement : la nouvelle appli n'a pas besoin de cet avertissement
                        if not getattr(_pfs.window, "flexGoogle", None) and _cloud_local()[1] > 0:
                            message = "IMPORTANT : connecte-toi avant la prochaine mise à jour, sinon tu perdras ta progression"
                    except Exception:
                        pass
                boutons = [("Se connecter avec Google", "google", ROSE), ("Jouer sans compte", "guest", CYAN)]
        elif etat == "connexion":
            message, boutons = "Connexion en cours...", [("Annuler", "annuler", CYAN)]
            if uid:
                etat, lance, t_etat = "pull", False, now
            elif not occupe and now - t_etat > 1.0:
                etat = "menu"
        elif etat == "pull":
            message = "Synchronisation de ta sauvegarde..."
            if not lance:
                lance = True
                fa.pull()
            else:
                cs = str(fa.cloudState or "")
                if cs == "done":
                    if _cloud_decider(fa, str(fa.cloud or "")) == "reload":
                        etat, t_etat = "reload", now
                    else:
                        _CLOUD["mode"] = "user"
                        return
                elif cs == "error" or now - t_etat > 12:
                    if auto:                       # joueur déjà connu : on ne le retient pas
                        _CLOUD["mode"] = "user"
                        return
                    erreur_txt = _MSG_ERREURS.get(err, err or "délai dépassé")
                    etat = "erreur"
        elif etat == "erreur":
            message, boutons = "Sauvegarde en ligne indisponible : " + erreur_txt, [("Continuer quand même", "go_err", ROSE)]
        elif etat == "reload":
            message = "Restauration de ta sauvegarde... le jeu redémarre"
        elif etat == "out_push":
            message = "Envoi de ta sauvegarde avant déconnexion..."
            if not lance:
                lance = True
                try:
                    _cloud_push(fa)
                except Exception:
                    pass
            elif str(fa.pushState or "") == "error" or (str(fa.pushState or "") == "loading" and now - t_etat > 8):
                erreur_txt = "déconnexion annulée, réessaie avec internet"     # on ne perd pas la progression
                etat = "erreur"
            elif str(fa.pushState or "") != "loading":
                _CLOUD["gel"] = True
                fa.signOut()
                etat, t_etat = "out_wait", now
        elif etat == "out_wait":
            message = "Déconnexion..."
            if not uid or now - t_etat > 3:
                _cloud_effacer_local()
                try:
                    _pfs.window.location.reload()
                except Exception:
                    pass
                etat = "reload"
        # --- dessin ---
        ecran.fill((4, 4, 12))
        for i in range(8):
            y = int(H * (0.62 + i * i * 0.0065))
            pygame.draw.line(ecran, (10, 40, 70), (0, y), (W, y), 1)
        cx = W // 2
        for dx, couleur in ((-3, ROSE), (3, CYAN), (0, BLANC)):
            t = f_titre.render("FLEX CYBERPUNK", True, couleur)
            ecran.blit(t, (cx - t.get_width() // 2 + dx, int(H * 0.10)))
        rects = []
        bw, bh = int(H * 1.05), int(H * 0.13)
        y0 = int(H * 0.36)
        for i, (lib, cle, couleur) in enumerate(boutons):
            r = pygame.Rect(cx - bw // 2, y0 + i * int(H * 0.19), bw, bh)
            rects.append((r, cle))
            plein = (couleur == ROSE)
            pygame.draw.rect(ecran, couleur if plein else (10, 12, 24), r, border_radius=18)
            pygame.draw.rect(ecran, couleur, r, 4, border_radius=18)
            t = f_btn.render(lib, True, (0, 0, 0) if plein else couleur)
            ecran.blit(t, (r.centerx - t.get_width() // 2, r.centery - t.get_height() // 2))
        try:
            g_rect = None
            for r, cle in rects:
                if cle == "google":
                    g_rect = r
            if fa is not None and g_rect is not None and etat == "menu" and not occupe:
                f = _FX
                fa.showBtn(f["ox"] + g_rect.x * f["sc"], f["oy"] + g_rect.y * f["sc"], g_rect.w * f["sc"], g_rect.h * f["sc"], f["rw"])
            elif fa is not None:
                fa.hideBtn()
        except Exception:
            pass
        if message:
            t = f_pet.render(message, True, BLANC)
            ecran.blit(t, (cx - t.get_width() // 2, int(H * 0.86)))
        if err and etat == "menu" and not message.startswith(_MSG_ERREURS.get(err, "§§")):
            t = f_pet.render(err, True, GRIS)
            ecran.blit(t, (cx - t.get_width() // 2, int(H * 0.92)))
        pygame.display.flip()
        horloge.tick(30)
        # --- clics ---
        clic = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            px = py = None
            if e.type == pygame.MOUSEBUTTONDOWN:
                px, py = e.pos
            elif e.type == pygame.FINGERDOWN:
                px, py = e.x * W, e.y * H
            if px is not None and now - dernier > 0.4:
                for r, cle in rects:
                    if r.collidepoint(px, py):
                        clic, dernier = cle, now
                        break
        if clic == "guest":
            _CLOUD["mode"] = "guest"
            return
        if clic == "google" and fa is not None:
            fa.signIn()
            etat, t_etat = "connexion", now
        elif clic == "annuler":
            etat = "menu"
        elif clic == "go":
            etat, lance, t_etat = "pull", False, now
        elif clic == "go_err":
            _CLOUD["mode"] = "user"
            return
        elif clic == "out":
            etat, lance, t_etat = "out_push", False, now


if IS_WEB:
    _injecter_firebase()


def chemin_donnees(nom):
    return os.path.join(_DOSSIER_DONNEES, nom) if _DOSSIER_DONNEES else nom


# ==================== PROTECTION DU JEU (dissuasion) ====================
# Empreinte du code officiel : calculée à la livraison. Si main.py est modifié, le jeu affiche « VERSION MODIFIÉE ».
# (Tu modifies toi-même le code ? Lance le jeu, copie « Empreinte actuelle » affichée dans la console, colle-la ci-dessous.)
EMPREINTE_OFFICIELLE = "3b03c562330db306c1d234fc27f8a993220cab08d8af810911a70fe617a84626"


def _empreinte_du_fichier():
    try:
        with open(__file__, "rb") as f:
            texte = f.read().decode("utf-8", "ignore").lstrip("\ufeff")
    except Exception:
        return None                      # impossible de lire le fichier (autre environnement) : pas de vérification
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")
    texte = re.sub(r'^EMPREINTE_OFFICIELLE = "[0-9a-f]*"$', 'EMPREINTE_OFFICIELLE = ""', texte, flags=re.M)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


_empreinte_actuelle = _empreinte_du_fichier()
VERSION_MODIFIEE = False if IS_WEB else (_empreinte_actuelle is not None and _empreinte_actuelle != EMPREINTE_OFFICIELLE)
if VERSION_MODIFIEE:
    print("⚠️ Version modifiée. Empreinte actuelle :", _empreinte_actuelle)

# Sauvegardes signées : un fichier modifié à la main (pièces, niveaux...) est refusé et remis à zéro.
_SECRET = b"flex" + b"play" + bytes([37, 91, 12, 77, 205, 8]) + b"-cyber-2026"
AVERTISSEMENT = {"texte": "", "debut": None}


def _signature(donnees):
    msg = json.dumps(donnees, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(_SECRET, msg, hashlib.sha256).hexdigest()[:32]


def ecrire_json_signe(chemin, donnees):
    d = dict(donnees)
    d.pop("sig", None)
    d["v"] = 2
    d["sig"] = _signature(d)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(d, f)


def lire_json_signe(chemin):
    """Retourne (données, statut) ; statut : 'absent', 'ok', 'ancien' (ancienne sauvegarde non signée) ou 'altere'."""
    if not os.path.exists(chemin):
        return None, "absent"
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return None, "altere"
    if not isinstance(d, dict):
        return None, "altere"
    if d.get("v") == 2:
        sig = d.pop("sig", None)
        if sig != _signature(d):
            return None, "altere"
        d.pop("v", None)
        return d, "ok"
    return d, "ancien"


def signaler_sauvegarde_alteree():
    AVERTISSEMENT["texte"] = "Sauvegarde modifiée ou illisible : remise à zéro"
    print("⚠️", AVERTISSEMENT["texte"])


def _journal_erreur(type_, valeur, tb):
    """Écrit l'erreur dans crash_flex.log (à côté du jeu) avant que le programme se ferme."""
    try:
        with open(chemin_donnees("crash_flex.log"), "a", encoding="utf-8") as f:
            f.write("\n=== " + _time.strftime("%Y-%m-%d %H:%M:%S") + " ===\n")
            traceback.print_exception(type_, valeur, tb, file=f)
    except Exception:
        pass
    sys.__excepthook__(type_, valeur, tb)


sys.excepthook = _journal_erreur

# 1. INITIALISATION DE PYGAME & PLEIN ÉCRAN
if IS_WEB:
    # Son saccadé : tampon audio plus grand (4096 par défaut), posé AVANT pygame.init() sans arrêter le mixeur.
    # (Arrêter puis relancer le mixeur après pygame.init() faisait planter le démarrage : « divide by zero ».)
    # Pour comparer : ...?abuf=2048 ou ...?abuf=8192 ; ...?abuf=0 pour revenir au réglage d'origine.
    try:
        import platform as _pfa
        _tampon = 4096
        _ma = re.search(r"abuf=(\d+)", str(_pfa.window.location.search))
        if _ma and int(_ma.group(1)) in (0, 1024, 2048, 4096, 8192):
            _tampon = int(_ma.group(1))
        if _tampon:
            pygame.mixer.pre_init(44100, -16, 2, _tampon)
    except Exception:
        pass
pygame.init()
info_ecran = pygame.display.Info()
LARGEUR, HAUTEUR = info_ecran.current_w, info_ecran.current_h
if HAUTEUR > LARGEUR:
    LARGEUR, HAUTEUR = HAUTEUR, LARGEUR
if IS_WEB:
    # Résolution virtuelle : tout est dessiné comme sur ton téléphone (1080 px de haut),
    # puis le navigateur adapte l'image à l'écran du joueur. Plus grand = interface plus petite.
    try:
        import platform as _pf
        _w, _h = float(_pf.window.innerWidth), float(_pf.window.innerHeight)
    except Exception:
        _w, _h = float(LARGEUR), float(HAUTEUR)
    _INNER = (int(_w), int(_h))
    try:
        _SEARCH = str(_pf.window.location.search)
    except Exception:
        _SEARCH = ""
    import re as _re

    def _param(nom, defaut):
        try:
            m = _re.search(r"[?&]" + nom + r"=([0-9.]+)", _SEARCH)
            return float(m.group(1)) if m else defaut
        except Exception:
            return defaut

    _DBG = "dbg=1" in _SEARCH          # ...?dbg=1 : étiquette de diagnostic
    _CSS = _param("css", 0) >= 0.5     # ...?css=1 : force la taille d'affichage du canvas (secours)
    try:
        _DPR = float(_pf.window.devicePixelRatio)
    except Exception:
        _DPR = 1.0
    _DPR = max(1.0, min(3.0, _DPR))
    _K = _DPR if _param("hd", 1) >= 0.5 else 1.0     # canvas à la vraie résolution de l'écran
    if _h > _w:
        _w, _h = _h, _w
    try:     # taille de l'écran entier du téléphone : le jeu est préparé pour le plein écran
        _sw, _sh = float(_pf.window.screen.width), float(_pf.window.screen.height)
    except Exception:
        _sw, _sh = _w, _h
    if _sh > _sw:
        _sw, _sh = _sh, _sw
    _K = min(_K, (2800000.0 / max(1.0, _sw * _sh)) ** 0.5)     # plafond de pixels (fluidité)
    _U = max(0.5, min(3.0, _param("u", 1.0)))                  # ...?u=1.2 : interface 20% plus grande
    # taille du jeu = taille de l'écran (en px CSS) x 1.64 : même taille réelle des boutons sur tous les téléphones
    _VW_F, _VH_F = _sw * 1.64 / _U, _sh * 1.64 / _U
    _hq = _param("h", 0)
    if 500 <= _hq <= 3200:
        _VH_F = _hq
        _VW_F = _hq * (_sw / _sh)
    HAUTEUR = max(400, int(round(_VH_F)))
    LARGEUR = max(400, int(round(_VW_F)))
    _REQ = (max(200, int(_sw * _K)), max(200, int(_sh * _K)))   # canvas = écran entier (le navigateur l'adapte à la fenêtre)

ecran = pygame.display.set_mode(_REQ if IS_WEB else (LARGEUR, HAUTEUR), 0 if IS_WEB else pygame.FULLSCREEN)
# Sur certains téléphones (encoche / caméra) la surface réellement affichée est plus petite que celle annoncée :
# on utilise sa vraie taille, sinon les boutons à droite sont coupés et le toucher est décalé.
if IS_WEB:
    _VW, _VH = LARGEUR, HAUTEUR
    ecran = pygame.Surface((_VW, _VH)).convert()
    _FX = {"ox": 0, "oy": 0, "sc": 0.0, "rw": 1, "rh": 1, "w": _VW, "h": _VH, "n": 0}
    _FLIP_REEL = pygame.display.flip
    _EVENT_REEL = pygame.event.get
    _POLICE_DBG = {"f": None}

    def _maj_fx():
        reel = pygame.display.get_surface()
        rw, rh = reel.get_size()
        sc = min(rw / float(_VW), rh / float(_VH))
        w, h = max(1, int(_VW * sc)), max(1, int(_VH * sc))
        _FX.update(ox=(rw - w) // 2, oy=(rh - h) // 2, sc=sc, rw=rw, rh=rh, w=w, h=h)
        return reel

    def _flip_web():
        _FX["k"] = _FX.get("k", 0) + 1
        _tn = _time.time()
        if "t0" not in _FX:
            _FX["t0"] = _FX["tf"] = _tn
            _FX["fps"] = 0
        if _FX["k"] % 30 == 0:
            _dt = _tn - _FX["tf"]
            _FX["tf"] = _tn
            if _dt > 0:
                _FX["fps"] = int(30 / _dt)
        if _FX["k"] % 30 == 0:
            _sync_sauvegardes()
            _cloud_tick()
        if _FX["k"] % 20 == 0:      # la fenêtre a changé (rotation du téléphone...) : on réajuste le canvas
            try:
                _FX["port"] = bool(_pf.window.innerHeight > _pf.window.innerWidth)
            except Exception:
                pass
        reel = _maj_fx()
        f = _FX
        if f["ox"] or f["oy"]:
            reel.fill((0, 0, 0))
        if abs(f["w"] - _VW) <= 2 and abs(f["h"] - _VH) <= 2:
            reel.blit(ecran, (f["ox"], f["oy"]))
        else:
            pygame.transform.scale(ecran, (f["w"], f["h"]), reel.subsurface((f["ox"], f["oy"], f["w"], f["h"])))
        f["n"] += 1
        try:
            if _POLICE_DBG["f"] is None:
                _POLICE_DBG["f"] = pygame.font.Font(None, 30)
            if _DBG:     # étiquette de version + tailles (diagnostic)
                t = _POLICE_DBG["f"].render("w18 R%dx%d V%dx%d I%s S%s F%s T%d" % (f["rw"], f["rh"], _VW, _VH, str(globals().get("_INNER")), "-" if _LS is None else len(_SYNC_ETAT), f.get("fps", 0), int(_time.time() - f.get("t0", _time.time()))), True, (255, 255, 0), (0, 0, 0))
                reel.blit(t, (4, max(0, f["rh"] - t.get_height() - 4)))
                if f["n"] < 1200:
                    pygame.draw.rect(reel, (255, 255, 0), (0, 0, f["rw"], f["rh"]), 3)
            if f.get("port"):
                t = _POLICE_DBG["f"].render("Tourne le telephone en paysage, puis recharge la page", True, (255, 255, 255), (200, 0, 80))
                reel.blit(t, (max(0, (f["rw"] - t.get_width()) // 2), f["rh"] - 60))
        except Exception:
            pass
        _FLIP_REEL()

    def _modal_web():
        try:
            return bool(getattr(_pf.window, "flexModal", False))
        except Exception:
            return False

    def _event_get_web(*a, **k):
        evs = _EVENT_REEL(*a, **k)
        f = _FX
        for e in evs:
            try:
                if e.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN) and not _CLOUD.get("gate") and not _modal_web() and not _pf.window.document.fullscreenElement:
                    _pf.window.document.documentElement.requestFullscreen()      # cache la barre de Chrome
                    try:
                        _pf.window.screen.orientation.lock("landscape")
                    except Exception:
                        pass
                break
            except Exception:
                break
        if f["sc"]:
            for e in evs:
                try:
                    if e.type in (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION):
                        e.x = ((e.x * f["rw"] - f["ox"]) / f["sc"]) / float(_VW)
                        e.y = ((e.y * f["rh"] - f["oy"]) / f["sc"]) / float(_VH)
                    elif e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
                        e.pos = (int((e.pos[0] - f["ox"]) / f["sc"]), int((e.pos[1] - f["oy"]) / f["sc"]))
                except Exception:
                    pass
        return evs

    def _style_canvas(w, h):
        if not _CSS:
            return
        try:      # on garde la taille d'affichage = fenêtre, même si le canvas a plus de pixels
            _c = _pf.window.canvas
            _c.style.width = "%dpx" % w
            _c.style.height = "%dpx" % h
        except Exception:
            pass

    _maj_fx()
    _style_canvas(_INNER[0], _INNER[1])
    _FX["req"] = (_INNER[0], _INNER[1])
    pygame.display.flip = _flip_web
    pygame.display.update = lambda *a, **k: _flip_web()
    pygame.event.get = _event_get_web
LARGEUR, HAUTEUR = ecran.get_size()
pygame.display.set_caption("Flex Cyberpunk Réaliste 🚀 - MODE INFINI")

# TAILLES DU JEU
TAILLE_CASE = 100
TAILLE_PERSO = 45

# QUALITÉ DES EFFETS :  0 = léger (très bas de gamme)  |  1 = équilibré (par défaut)  |  2 = complet (téléphones puissants)
# Avec AUTO_QUALITE = True, le jeu baisse tout seul le niveau s'il détecte que ça rame.
QUALITE_EFFETS = 1
AUTO_QUALITE = True
QUALITE = {"niveau": QUALITE_EFFETS}

# ---- Résolution réduite : le jeu est dessiné en petit puis agrandi (ça allège beaucoup les téléphones faibles).
# Le reste du code dessine comme d'habitude : CibleEchelle convertit les coordonnées à la volée.
_cache_reduits = {}


class CibleEchelle:
    """Reçoit les ordres de dessin dans le repère du jeu (taille normale) et les convertit à l'échelle de la vraie surface."""

    def __init__(self, s, surf=None):
        self.s = s
        self.surf = surf if surf is not None else pygame.Surface((max(1, int(LARGEUR * s)), max(1, int(HAUTEUR * s)))).convert()

    def get_size(self):
        return (LARGEUR, HAUTEUR)

    def fill(self, c, *a, **k):
        self.surf.fill(c, *a, **k)

    def set_clip(self, r):
        if r is None:
            self.surf.set_clip(None)
            return
        s = self.s
        x, y, w, h = r
        nx, ny = math.floor(x * s), math.floor(y * s)
        self.surf.set_clip((nx, ny, max(1, int(round((x + w) * s)) - nx), max(1, int(round((y + h) * s)) - ny)))

    def blit(self, src, dest, area=None, special_flags=0):
        s = self.s
        cle = (id(src), s)
        v = _cache_reduits.get(cle)
        if v is None:
            if len(_cache_reduits) > 700:
                _cache_reduits.clear()
            w, h = src.get_size()
            taille = (max(1, int(round(w * s))), max(1, int(round(h * s))))
            try:
                r = pygame.transform.smoothscale(src, taille)
            except Exception:
                r = pygame.transform.scale(src, taille)
            v = (src, r)
            _cache_reduits[cle] = v
        self.surf.blit(v[1], (math.floor(dest[0] * s), math.floor(dest[1] * s)), None, special_flags)


_cible_monde = None


def obtenir_cible_monde():
    global _cible_monde
    if _cible_monde is None or _cible_monde.s != ECHELLE:
        _cible_monde = CibleEchelle(ECHELLE)
    return _cible_monde


def _pt(p, s):
    return (int(round(p[0] * s)), int(round(p[1] * s)))


def _lw(w, s):
    return max(1, int(round(w * s))) if w else 0


class _Dessin:
    def rect(self, surf, couleur, rect, width=0, **kw):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            x, y, w, h = rect
            nx, ny = math.floor(x * s), math.floor(y * s)
            nw = max(1, int(round((x + w) * s)) - nx)
            nh = max(1, int(round((y + h) * s)) - ny)
            if "border_radius" in kw:
                kw["border_radius"] = int(kw["border_radius"] * s)
            return pygame.draw.rect(surf.surf, couleur, (nx, ny, nw, nh), _lw(width, s), **kw)
        return pygame.draw.rect(surf, couleur, rect, width, **kw)

    def circle(self, surf, couleur, centre, rayon, width=0, **kw):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            return pygame.draw.circle(surf.surf, couleur, _pt(centre, s), max(1, int(round(rayon * s))), _lw(width, s), **kw)
        return pygame.draw.circle(surf, couleur, centre, rayon, width, **kw)

    def line(self, surf, couleur, a, b, width=1):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            return pygame.draw.line(surf.surf, couleur, _pt(a, s), _pt(b, s), max(1, int(round(width * s))))
        return pygame.draw.line(surf, couleur, a, b, width)

    def lines(self, surf, couleur, ferme, points, width=1):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            return pygame.draw.lines(surf.surf, couleur, ferme, [_pt(p, s) for p in points], max(1, int(round(width * s))))
        return pygame.draw.lines(surf, couleur, ferme, points, width)

    def polygon(self, surf, couleur, points, width=0):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            return pygame.draw.polygon(surf.surf, couleur, [_pt(p, s) for p in points], _lw(width, s))
        return pygame.draw.polygon(surf, couleur, points, width)

    def ellipse(self, surf, couleur, rect, width=0):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            x, y, w, h = rect
            return pygame.draw.ellipse(surf.surf, couleur, (int(x * s), int(y * s), max(1, int(w * s)), max(1, int(h * s))), _lw(width, s))
        return pygame.draw.ellipse(surf, couleur, rect, width)

    def arc(self, surf, couleur, rect, debut, fin, width=1):
        if isinstance(surf, CibleEchelle):
            s = surf.s
            x, y, w, h = rect
            return pygame.draw.arc(surf.surf, couleur, (int(x * s), int(y * s), max(1, int(w * s)), max(1, int(h * s))), debut, fin, max(1, int(round(width * s))))
        return pygame.draw.arc(surf, couleur, rect, debut, fin, width)


_DESSIN_ECHELLE = _Dessin()
DRAW = pygame.draw


# ==================== RÉSOLUTION MATÉRIELLE ====================
# Le jeu garde son repère habituel (LARGEUR x HAUTEUR) mais la vraie surface est plus petite : le téléphone dessine
# 2 à 4 fois moins de pixels, et SDL (carte graphique) agrandit gratuitement l'image à la fin.
def _lire_prefs_boot():
    try:
        with open(chemin_donnees("parametres_flex.json"), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ecrire_prefs_boot(maj):
    d = _lire_prefs_boot()
    d.update(maj)
    try:
        with open(chemin_donnees("parametres_flex.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def _mini_benchmark_ecran():
    """Mesure la vitesse réelle de l'écran (remplissage + 120 tuiles + affichage) pour choisir la résolution."""
    try:
        tuile = pygame.Surface((100, 100)).convert()
        tuile.fill((30, 40, 70))
        travail, affichage = [], []
        for _ in range(12):
            t0 = _time.perf_counter()
            ecran.fill((8, 10, 20))
            for a in range(15):
                for b in range(8):
                    ecran.blit(tuile, (a * 100, b * 90))
            t1 = _time.perf_counter()
            pygame.display.flip()
            affichage.append((_time.perf_counter() - t1) * 1000.0)
            travail.append((t1 - t0) * 1000.0)
        cout = sum(travail[4:]) / len(travail[4:]) + max(0.0, sum(affichage[4:]) / len(affichage[4:]) - 15.0)
    except Exception:
        return 1.0
    return 1.0 if cout <= 7 else (0.75 if cout <= 14 else 0.5)


_PB = _lire_prefs_boot()
EXTRA = {"echelle_auto": _PB.get("echelle_auto"), "_essai": int(_PB.get("_essai", 0) or 0), "suggere": False}
ECHELLE = 1.0
MOUSE_K = {"k": 1.0}
CAL = {"f": None, "m": None}
_idx_res = _PB.get("resolution", 0)
if not isinstance(_idx_res, int) or not 0 <= _idx_res <= 3:
    _idx_res = 0
if EXTRA["_essai"] >= 2:
    # deux lancements de suite n'ont pas tenu avec une résolution réduite : retour sécurisé à 100 %
    _idx_res, EXTRA["echelle_auto"], EXTRA["_essai"] = 1, 1.0, 0
    _ecrire_prefs_boot({"resolution": 1, "echelle_auto": 1.0, "_essai": 0})
_cible_ech = 1.0
if _idx_res == 2:
    _cible_ech = 0.75
elif _idx_res == 3:
    _cible_ech = 0.5
elif _idx_res == 0:
    if EXTRA["echelle_auto"] in (0.75, 0.5, 1.0):
        _cible_ech = EXTRA["echelle_auto"]
    else:
        _cible_ech = 1.0 if IS_WEB else _mini_benchmark_ecran()
        EXTRA["echelle_auto"] = _cible_ech
        _ecrire_prefs_boot({"echelle_auto": _cible_ech})
if IS_WEB:
    _cible_ech = 1.0
if _cible_ech < 0.99:
    try:
        _taille_petite = (int(LARGEUR * _cible_ech), int(HAUTEUR * _cible_ech))
        _petit = pygame.display.set_mode(_taille_petite, pygame.FULLSCREEN | pygame.SCALED)
        if _petit.get_size() != _taille_petite:
            raise RuntimeError("taille de surface inattendue : " + str(_petit.get_size()))
        ECHELLE = _cible_ech
        ecran = CibleEchelle(ECHELLE, _petit)
        DRAW = _DESSIN_ECHELLE
        MOUSE_K["k"] = 1.0 / ECHELLE
        EXTRA["_essai"] += 1
        _ecrire_prefs_boot({"_essai": EXTRA["_essai"]})
    except Exception as _e:
        print("⚠️ Résolution réduite indisponible, on reste à 100% :", _e)
        ecran = pygame.display.set_mode((LARGEUR, HAUTEUR), 0 if IS_WEB else pygame.FULLSCREEN)
        LARGEUR, HAUTEUR = ecran.get_size()


def pos_ev(event):
    """Position d'un événement souris dans le repère du jeu."""
    k = MOUSE_K["k"]
    return (event.pos[0] * k, event.pos[1] * k)


def _calibrer_souris(event):
    """Un toucher envoie un événement doigt ET souris : on compare les deux pour vérifier l'échelle de la souris."""
    if ECHELLE >= 0.99:
        return
    t = pygame.time.get_ticks()
    if event.type == pygame.FINGERDOWN:
        CAL["f"] = (event.x * LARGEUR, event.y * HAUTEUR, t)
    elif event.type == pygame.MOUSEBUTTONDOWN:
        CAL["m"] = (event.pos[0], event.pos[1], t)
    else:
        return
    f, m = CAL["f"], CAL["m"]
    if f and m and abs(f[2] - m[2]) < 80:
        for fv, mv in ((f[0], m[0]), (f[1], m[1])):
            if mv > 120 and fv > 120 and 0.9 <= fv / float(mv) <= 2.3:
                MOUSE_K["k"] = fv / float(mv)
        CAL["f"] = CAL["m"] = None



# ==================== ÉCRAN IMMÉDIAT ====================
# Dès que la fenêtre existe, on affiche le logo : le joueur ne reste jamais devant un écran noir pendant que les fichiers se chargent.
DEMARRAGE = {"actif": True}


def _ecran_precoce():
    try:
        police_logo = pygame.font.SysFont(None, 110)
        police_info = pygame.font.SysFont(None, 34)
        ecran.fill((4, 5, 14))
        cx, cy = LARGEUR // 2, int(HAUTEUR * 0.40)
        for dx, couleur in ((-4, (255, 60, 190)), (4, (0, 220, 255)), (0, (255, 255, 255))):
            t = police_logo.render("FLEXPLAY", True, couleur)
            ecran.blit(t, (cx - t.get_width() // 2 + dx, cy - t.get_height() // 2))
        t = police_info.render("présente", True, (0, 200, 240))
        ecran.blit(t, (cx - t.get_width() // 2, cy + 52))
        t = police_info.render("Chargement des ressources...", True, (235, 240, 255))
        ecran.blit(t, (cx - t.get_width() // 2, HAUTEUR - 112))
        bw = min(460, LARGEUR - 120)
        bx, by = cx - bw // 2, HAUTEUR - 64
        DRAW.rect(ecran, (16, 20, 40), (bx, by, bw, 12), border_radius=6)
        DRAW.rect(ecran, (0, 220, 255), (bx, by, bw // 6, 12), border_radius=6)
        DRAW.rect(ecran, (0, 150, 190), (bx, by, bw, 12), 2, border_radius=6)
        pygame.display.flip()
        pygame.event.pump()
    except Exception as e:
        print("⚠️ Écran de démarrage immédiat indisponible :", e)


_ecran_precoce()


# ==================== AMBIANCE DE NOËL (1er décembre → 6 janvier) ====================
# Musique : une playlist de 5 pistes qui s'enchaînent (la dernière est suivie de la première) à la place de la musique habituelle.
# Décor : neige, guirlandes lumineuses, sapins décorés dans le solo (murs, toits de la ville) et dans le mode Devil (salle).
NOEL_FORCE = False                 # saison terminée (remettre None l'an prochain) ; None = automatique (période de Noël) ; True = toujours actif (pour tester) ; False = jamais
NOEL_PISTES = ["noel_1_silent_night", "noel_2_oh_xmas", "noel_3_winter_wind", "noel_4_wintery_loop", "noel_5_christmass"]
_NOEL = {"i": 0, "joue": False, "dispo": True}
_NOEL_CACHE = {"t": -99.0, "v": False}
_NOEL_AMPOULES = [(255, 70, 80), (255, 214, 90), (90, 230, 130), (100, 170, 255)]


def noel_actif():
    """Vrai du 1er décembre au 6 janvier (date du serveur, pas celle du téléphone)."""
    if NOEL_FORCE is not None:
        return bool(NOEL_FORCE)
    maintenant = _time.time()
    if maintenant - _NOEL_CACHE["t"] > 30.0:
        _NOEL_CACHE["t"] = maintenant
        try:
            g = _time.gmtime(heure_serveur_s())
            _NOEL_CACHE["v"] = (g.tm_mon == 12) or (g.tm_mon == 1 and g.tm_mday <= 6)
        except Exception:
            _NOEL_CACHE["v"] = False
    return _NOEL_CACHE["v"]


# ---------- musique : playlist en boucle ----------
def _noel_chemin(i):
    return _asset(NOEL_PISTES[i % len(NOEL_PISTES)] + (".ogg" if IS_WEB else ".mp3"))


def musique_ambiance_charger():
    """Charge la musique d'ambiance : playlist de Noël pendant les fêtes (si les fichiers sont là), sinon la musique habituelle."""
    if noel_actif():
        try:
            pygame.mixer.music.load(_noel_chemin(_NOEL["i"]))
            _NOEL["dispo"] = True
            return
        except Exception as e:
            print(f"⚠️ Musique de Noël indisponible : {e}")
            _NOEL["dispo"] = False
    pygame.mixer.music.load(_asset("musique_ambiance.ogg" if IS_WEB else "musique_ambiance.mp3"))


def noel_musique_en_cours():
    return noel_actif() and _NOEL["dispo"] and _NOEL["joue"]


def _noel_jouer(i):
    """Joue la piste i (si elle ne se charge pas, essaie la suivante ; si aucune ne marche, on revient à la musique habituelle)."""
    for k in range(len(NOEL_PISTES)):
        try:
            _NOEL["i"] = (i + k) % len(NOEL_PISTES)
            pygame.mixer.music.load(_noel_chemin(_NOEL["i"]))
            pygame.mixer.music.play(0)
            _NOEL["joue"] = True
            return True
        except Exception as e:
            print(f"⚠️ Piste de Noël {NOEL_PISTES[_NOEL['i']]} : {e}")
    _NOEL["dispo"], _NOEL["joue"] = False, False
    return False


def musique_demarrer():
    """Lance la musique d'ambiance (à la place de pygame.mixer.music.play(-1))."""
    if noel_actif() and _NOEL["dispo"]:
        if _NOEL["joue"] and pygame.mixer.music.get_busy():
            return                                          # la playlist tourne déjà : on ne la relance pas
        if _noel_jouer(_NOEL["i"]):
            return
    pygame.mixer.music.load(_asset("musique_ambiance.ogg" if IS_WEB else "musique_ambiance.mp3"))
    pygame.mixer.music.play(-1)


def noel_musique_tick():
    """À appeler à chaque image : quand une piste se termine, la suivante démarre ; après la dernière, on recommence par la première."""
    if not (_NOEL["joue"] and _NOEL["dispo"] and MUSIQUE_ACTIVE and noel_actif()):
        return
    try:
        if PARAMS["vol_musique"] <= 0:
            return                                          # musique coupée dans les réglages (en pause) : on n'enchaîne pas
        if not pygame.mixer.music.get_busy():
            _noel_jouer(_NOEL["i"] + 1)
            appliquer_audio()
    except Exception as e:
        print(f"⚠️ Enchaînement des musiques : {e}")


# ---------- décor : sapin décoré, neige, guirlandes ----------
def noel_sapin(s, cx, base_y, h):
    """Sapin décoré (surface opaque ou transparente) : 3 étages, neige, guirlande dorée, boules colorées, étoile."""
    pg = pygame.draw
    pg.rect(s, (80, 50, 30), (int(cx - h * 0.05), int(base_y - h * 0.14), max(2, int(h * 0.1)), max(2, int(h * 0.14))))
    for (ap, bs, lg, col) in ((1.0, 0.58, 0.22, (36, 118, 66)), (0.8, 0.34, 0.3, (26, 98, 56)), (0.55, 0.12, 0.36, (18, 78, 46))):
        pts = [(cx, base_y - h * ap), (cx - h * lg, base_y - h * bs), (cx + h * lg, base_y - h * bs)]
        pg.polygon(s, col, [(int(x), int(y)) for x, y in pts])
        pg.polygon(s, (214, 226, 250), [(int(cx), int(base_y - h * ap)), (int(cx - h * lg * 0.42), int(base_y - h * (ap - 0.1 * 1.4))), (int(cx + h * lg * 0.42), int(base_y - h * (ap - 0.1 * 1.4)))])
    for k, y in enumerate((0.72, 0.46, 0.22)):
        w = h * (0.14 + 0.1 * k)
        pg.line(s, (255, 214, 100), (int(cx - w), int(base_y - h * y)), (int(cx + w), int(base_y - h * (y - 0.06))), max(1, int(h * 0.025)))
    alea = random.Random(int(h) * 7 + int(cx))
    for i in range(9):
        yy = alea.uniform(0.2, 0.85)
        demi = h * (0.06 + 0.25 * (1 - yy))
        pg.circle(s, _NOEL_AMPOULES[i % 4], (int(cx + alea.uniform(-demi, demi)), int(base_y - h * yy)), max(2, int(h * 0.04)))
    star = [(cx + h * 0.07 * (1 if i % 2 == 0 else 0.45) * math.sin(math.radians(i * 36)), base_y - h * 1.02 - h * 0.07 * (1 if i % 2 == 0 else 0.45) * math.cos(math.radians(i * 36))) for i in range(10)]
    pg.polygon(s, (255, 220, 90), [(int(x), int(y)) for x, y in star])


def noel_decorer_mur(t, masque, variante):
    """Neige sur les bords des murs côté couloir + guirlande d'ampoules (tuile mise en cache : aucun coût pendant le jeu)."""
    pg = pygame.draw
    T = TAILLE_CASE
    pas = 17
    neige, ombre_n = (236, 243, 255), (160, 182, 228)
    for k in range(-6, T, pas):
        j = (k * 7 + variante * 5 + masque * 3) % 5
        if masque & 1:
            pg.ellipse(t, ombre_n, (k, -4, pas + 8, 11 + j % 3))
            pg.ellipse(t, neige, (k, -5, pas + 8, 8 + j % 3))
        if masque & 2:
            pg.ellipse(t, ombre_n, (k, T - 9 - j % 3, pas + 8, 11 + j % 3))
            pg.ellipse(t, neige, (k, T - 11 - j % 3, pas + 8, 8 + j % 3))
        if masque & 4:
            pg.ellipse(t, ombre_n, (-4, k, 11 + j % 3, pas + 8))
            pg.ellipse(t, neige, (-5, k, 8 + j % 3, pas + 8))
        if masque & 8:
            pg.ellipse(t, ombre_n, (T - 9 - j % 3, k, 11 + j % 3, pas + 8))
            pg.ellipse(t, neige, (T - 11 - j % 3, k, 8 + j % 3, pas + 8))
    for bit, horiz, bord in ((1, True, 17), (2, True, T - 18), (4, False, 17), (8, False, T - 18)):
        if not masque & bit:
            continue
        pg.line(t, (36, 28, 24), (0, bord) if horiz else (bord, 0), (T, bord) if horiz else (bord, T), 1)
        for n in range(4):
            p = 10 + n * 25
            col = _NOEL_AMPOULES[(n + variante + bit) % 4]
            centre = (p, bord) if horiz else (bord, p)
            pg.circle(t, melange((12, 15, 27), col, 0.30), centre, 6)
            pg.circle(t, col, centre, 3)


def noel_decorer_sol(t, variante):
    """Petits flocons posés sur le sol."""
    alea = random.Random(variante * 91 + 13)
    T = TAILLE_CASE
    for _ in range(7):
        x, y = alea.randint(8, T - 9), alea.randint(8, T - 9)
        pygame.draw.circle(t, (120, 142, 190), (x, y), alea.choice((1, 1, 2)))


def noel_decorer_toit(s, rect):
    """Toit de la ville : neige, ampoules sur le bord et un sapin décoré dans un coin."""
    pg = pygame.draw
    x, y, w, h = rect
    alea = random.Random(x * 31 + y * 17 + w)
    for _ in range(max(5, (w + h) // 36)):
        bx, by = alea.randint(x, x + w - 22), alea.randint(y, y + h - 14)
        pg.ellipse(s, (96, 112, 156), (bx, by + 3, alea.randint(20, 40), alea.randint(9, 16)))
        pg.ellipse(s, (226, 236, 252), (bx, by, alea.randint(20, 40), alea.randint(9, 16)))
    n = 0
    for px in range(x + 8, x + w - 6, 20):
        for py in (y + 4, y + h - 4):
            pg.circle(s, _NOEL_AMPOULES[n % 4], (px, py), 3)
            n += 1
    for py in range(y + 16, y + h - 10, 20):
        for px in (x + 4, x + w - 4):
            pg.circle(s, _NOEL_AMPOULES[n % 4], (px, py), 3)
            n += 1
    noel_sapin(s, x + w - 34 if alea.random() < 0.5 else x + 34, y + h - 16, min(90, h * 0.6))


# neige qui tombe devant le jeu (solo et Devil)
_NOEL_NEIGE = []


def noel_neige():
    if not noel_actif():
        return
    nb = 30 if QUALITE["niveau"] < 1 else 70
    if len(_NOEL_NEIGE) != nb:
        _NOEL_NEIGE[:] = [[random.uniform(0, LARGEUR), random.uniform(0, HAUTEUR), random.uniform(50, 150), random.uniform(-22, 12), random.choice((1, 2, 2, 3))] for _ in range(nb)]
    dt = min(0.07, clock.get_time() / 1000.0)
    for f in _NOEL_NEIGE:
        f[1] += f[2] * dt
        f[0] += f[3] * dt
        if f[1] > HAUTEUR + 4:
            f[1], f[0] = -4.0, random.uniform(0, LARGEUR)
        if f[0] < -4:
            f[0] = LARGEUR + 4.0
        ecran.fill((236, 243, 255), (int(f[0]), int(f[1]), f[4], f[4]))


# salle du mode Devil : guirlandes et sapins posés sur les murs (dessinés une seule fois, puis simplement affichés)
_NOEL_DEVIL = {"cle": None, "bandes": []}


def _noel_devil_construire(T, nl, nc, B):
    pg = pygame.draw
    w, h, ep = nc * T, nl * T, B * T
    haut = pygame.Surface((w, ep), pygame.SRCALPHA)
    bas = pygame.Surface((w, ep), pygame.SRCALPHA)
    gauche = pygame.Surface((ep, h), pygame.SRCALPHA)
    droite = pygame.Surface((ep, h), pygame.SRCALPHA)

    def guirlande(s, x0, y0, x1, y1, creux, nb):
        pts = []
        for i in range(nb + 1):
            u = i / float(nb)
            pts.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u + creux * 4 * u * (1 - u)))
        pg.lines(s, (30, 22, 18), False, [(int(a), int(b)) for a, b in pts], 3)
        for i, (a, b) in enumerate(pts):
            col = _NOEL_AMPOULES[i % 4]
            pg.circle(s, col + (80,), (int(a), int(b)), 9)
            pg.circle(s, col + (255,), (int(a), int(b)), 4)

    yb = int(ep * 0.62)
    for x in range(0, w, int(T * 3)):
        guirlande(haut, x, yb, min(w, x + T * 3), yb, T * 0.14, 9)
        guirlande(bas, x, ep - yb, min(w, x + T * 3), ep - yb, -T * 0.14, 9)
    for y in range(0, h, int(T * 3)):
        guirlande(gauche, yb, y, yb, min(h, y + T * 3), T * 0.14, 9)
        guirlande(droite, ep - yb, y, ep - yb, min(h, y + T * 3), -T * 0.14, 9)
    hs = int(ep * 0.8)
    for k in range(5):                                                   # sapins sur les murs du haut et du bas
        x = int((k + 0.5) * w / 5)
        noel_sapin(haut, x, int(ep * 0.96), hs)
        noel_sapin(bas, x + int(w / 10), int(ep * 0.96), hs)
    for k in range(3):
        y = int((k + 0.5) * h / 3)
        noel_sapin(gauche, int(ep * 0.5), y + int(hs * 0.45), int(hs * 0.8))
        noel_sapin(droite, int(ep * 0.5), y + int(hs * 0.45) + int(h / 6), int(hs * 0.8))
    _NOEL_DEVIL["bandes"] = [(haut, 0, 0), (bas, 0, h - ep), (gauche, 0, 0), (droite, w - ep, 0)]


def noel_devil_deco(ox, oy, T, nl, nc, B):
    if not noel_actif():
        return
    cle = (T, nl, nc, B)
    if _NOEL_DEVIL["cle"] != cle:
        _NOEL_DEVIL["cle"] = cle
        _noel_devil_construire(T, nl, nc, B)
    larg_e, haut_e = ecran.get_size()
    for (surf, dx, dy) in _NOEL_DEVIL["bandes"]:
        x, y = ox + dx, oy + dy
        if x + surf.get_width() < 0 or y + surf.get_height() < 0 or x > larg_e or y > haut_e:
            continue
        ecran.blit(surf, (x, y))


# 2. CHARGEMENT DES SONS (fichiers déposés dans le dossier du jeu)
try:
    pygame.mixer.init()
    son_tir = pygame.mixer.Sound(_asset("tir.wav"))
    son_explosion = pygame.mixer.Sound(_asset("explosion.ogg" if IS_WEB else "explosion.mp3"))
    son_echec = pygame.mixer.Sound(_asset("echec.wav"))
    son_victoire = pygame.mixer.Sound(_asset("victoire.wav"))
    son_tir.set_volume(0.5)
    son_explosion.set_volume(0.6)
    son_echec.set_volume(0.7)
    son_victoire.set_volume(0.7)
    SON_ACTIF = True
except Exception as e:
    print(f"⚠️ Sons indisponibles : {e}")
    SON_ACTIF = False

try:
    musique_ambiance_charger()                      # playlist de Noël pendant les fêtes, sinon la musique habituelle
    pygame.mixer.music.set_volume(0.4)
    MUSIQUE_ACTIVE = True
except Exception as e:
    print(f"⚠️ Musique d'ambiance indisponible : {e}")
    MUSIQUE_ACTIVE = False

musique_lancee = False

# 3. CHARGEMENT DES SPRITES AVEC LES NOMS DE FICHIERS REMOVEBG
try:
    img_joueur_droite = pygame.image.load(_asset("perso-removebg-preview.png")).convert_alpha()
    img_joueur_droite = pygame.transform.scale(img_joueur_droite, (TAILLE_PERSO, TAILLE_PERSO))
    img_joueur_gauche = pygame.transform.flip(img_joueur_droite, True, False)
    img_joueur_actuel = img_joueur_droite
    _img_joueur_defaut = img_joueur_droite

    img_drone = pygame.image.load(_asset("drone__23_-removebg-preview.png")).convert_alpha()
    img_drone = pygame.transform.scale(img_drone, (40, 40))

    img_core = pygame.image.load(_asset("core.png")).convert_alpha()
    img_core = pygame.transform.scale(img_core, (TAILLE_CASE, TAILLE_CASE))

    MODE_GRAPHIQUE = "REALISTE"
except Exception as e:
    print(f"⚠️ Mode réaliste indisponible (fichiers manquants) : {e}")
    MODE_GRAPHIQUE = "NEON"

# 3bis. CHARGEMENT DU BOSS
TAILLE_BOSS = 260
RAYON_CORPS_BOSS = TAILLE_BOSS * 0.30
try:
    img_boss = pygame.image.load(_asset("boss.png")).convert_alpha()
    img_boss = pygame.transform.smoothscale(img_boss, (TAILLE_BOSS, TAILLE_BOSS))
    BOSS_IMAGE_DISPONIBLE = True
except Exception as e:
    print(f"⚠️ Image du boss indisponible : {e}")
    BOSS_IMAGE_DISPONIBLE = False

# COULEURS
NOIR_ESPACE = (5, 5, 10)
GRIS_HACKER = (20, 25, 35)
BLANC_NEON = (240, 245, 255)
VERT_FLUO = (0, 255, 128)
ROUGE_ALERTE = (255, 0, 85)
VIOLET_CYBER = (180, 0, 255)
BLEU_CYBER = (0, 190, 255)
ORANGE_MEC = (255, 130, 0)
ROSE_SYNTH = (255, 0, 180)
JAUNE_CYBER = (255, 220, 0)
CYAN_NEON = (0, 235, 255)

NOMS = [
    "TRON GRID", "TRACKERS REZ", "SYSTEM OVERLOAD", "INFILTRATION CORE", "CYBER STREETS",
    "GHOST IN THE NET", "BLACKOUT HEIST", "THE MAINFRAME", "NEON DISTRICT", "OVERLORD INTRUSION",
    "PROXY GATE", "QUANTUM FIREWALL", "DATA CORRUPTION", "CYBERDOME FALL", "THE FINAL FLEX"
]
COULEURS = [BLEU_CYBER, ORANGE_MEC, ROUGE_ALERTE, VIOLET_CYBER, BLEU_CYBER, ORANGE_MEC, ROUGE_ALERTE,
            VERT_FLUO, ROSE_SYNTH, JAUNE_CYBER, BLEU_CYBER, ORANGE_MEC, ROUGE_ALERTE, VIOLET_CYBER, JAUNE_CYBER]


# ==================== MOTEUR D'EFFETS VISUELS ====================
# Halos lumineux (additifs), tuiles néon pré-rendues, particules, secousse d'écran.
# Tout est mis en cache : très peu de calculs par image, même sur téléphone.
def melange(c1, c2, a):
    a = max(0.0, min(1.0, a))
    return (int(c1[0] * (1 - a) + c2[0] * a), int(c1[1] * (1 - a) + c2[1] * a), int(c1[2] * (1 - a) + c2[2] * a))


def eclaircir(c, a):
    a = max(0.0, a)
    return (min(255, int(c[0] * a)), min(255, int(c[1] * a)), min(255, int(c[2] * a)))


_cache_halos = {}


def obtenir_halo(rayon, couleur, intensite=1.0):
    rayon = max(4, int(rayon) // 4 * 4)
    intensite = max(0.0, min(1.0, round(intensite * 6) / 6.0))
    cle = (rayon, couleur, intensite)
    surf = _cache_halos.get(cle)
    if surf is None:
        base_r = 24
        petit = pygame.Surface((base_r * 2, base_r * 2))
        petit.fill((0, 0, 0))
        for r in range(base_r, 0, -1):
            f = min(1.0, (1 - r / float(base_r)) ** 2 * intensite)
            DRAW.circle(petit, (int(couleur[0] * f), int(couleur[1] * f), int(couleur[2] * f)), (base_r, base_r), r)
        petit = petit.convert()
        if rayon == base_r:
            surf = petit
        else:
            try:
                surf = pygame.transform.smoothscale(petit, (rayon * 2, rayon * 2))
            except Exception:
                surf = pygame.transform.scale(petit, (rayon * 2, rayon * 2))
            surf = surf.convert()
        _cache_halos[cle] = surf
    return surf


def dessiner_halo(x, y, rayon, couleur, intensite=1.0, min_q=1):
    """Lueur additive. N'est dessinée que si la qualité actuelle >= min_q."""
    if intensite < 0.08 or QUALITE["niveau"] < min_q:
        return
    rayon_q = max(4, int(rayon) // 4 * 4)
    ecran.blit(obtenir_halo(rayon, couleur, intensite), (int(x) - rayon_q, int(y) - rayon_q),
               special_flags=pygame.BLEND_RGB_ADD)


_cache_tuiles = {}


def tuile_mur(couleur, masque, variante=0):
    """Mur sombre avec arête néon du côté des couloirs. masque : 1=haut 2=bas 4=gauche 8=droite."""
    cle = ("m", couleur, masque, variante if noel_actif() else -1)
    t = _cache_tuiles.get(cle)
    if t is None:
        T = TAILLE_CASE
        base = (12, 15, 27)
        t = pygame.Surface((T, T))
        t.fill(base)
        DRAW.rect(t, (22, 28, 46), (14, 14, T - 28, T - 28), 2)
        DRAW.line(t, (17, 22, 38), (14, 14), (T - 14, T - 14), 1)
        DRAW.line(t, (17, 22, 38), (T - 14, 14), (14, T - 14), 1)
        DRAW.circle(t, (30, 38, 64), (T // 2, T // 2), 6, 1)
        for i in range(14):
            a = (1 - i / 14.0) ** 2
            col = melange(base, couleur, a)
            if i == 0:
                col = melange(couleur, BLANC_NEON, 0.55)
            if masque & 1:
                DRAW.line(t, col, (0, i), (T, i))
            if masque & 2:
                DRAW.line(t, col, (0, T - 1 - i), (T, T - 1 - i))
            if masque & 4:
                DRAW.line(t, col, (i, 0), (i, T))
            if masque & 8:
                DRAW.line(t, col, (T - 1 - i, 0), (T - 1 - i, T))
        if noel_actif():
            noel_decorer_mur(t, masque, variante)
        t = t.convert()
        _cache_tuiles[cle] = t
    return t


def tuile_sol(couleur, variante, masque=0):
    """Sol sombre teinté. masque (1=haut 2=bas 4=gauche 8=droite) : murs voisins qui projettent une ombre."""
    cle = ("s", couleur, variante, masque, noel_actif())
    t = _cache_tuiles.get(cle)
    if t is None:
        T = TAILLE_CASE
        fond = melange((5, 7, 14), couleur, 0.07 + 0.02 * variante)
        t = pygame.Surface((T, T))
        t.fill(fond)
        DRAW.rect(t, melange(fond, couleur, 0.22), (0, 0, T, T), 1)
        coin = melange(fond, couleur, 0.55)
        for cx_, cy_, sx, sy in ((0, 0, 1, 1), (T - 1, 0, -1, 1), (0, T - 1, 1, -1), (T - 1, T - 1, -1, -1)):
            DRAW.line(t, coin, (cx_, cy_), (cx_ + sx * 9, cy_), 2)
            DRAW.line(t, coin, (cx_, cy_), (cx_, cy_ + sy * 9), 2)
        if variante:
            DRAW.rect(t, melange(fond, couleur, 0.10), (20, 20, T - 40, T - 40), 1)
        if masque:
            ombre = pygame.Surface((T, T), pygame.SRCALPHA)
            for i in range(18):
                a = int(150 * (1 - i / 18.0) ** 2)
                if masque & 1:
                    DRAW.line(ombre, (0, 0, 8, a), (0, i), (T, i))
                if masque & 4:
                    DRAW.line(ombre, (0, 0, 8, a), (i, 0), (i, T))
            for i in range(10):
                a = int(95 * (1 - i / 10.0) ** 2)
                if masque & 2:
                    DRAW.line(ombre, (0, 0, 8, a), (0, T - 1 - i), (T, T - 1 - i))
                if masque & 8:
                    DRAW.line(ombre, (0, 0, 8, a), (T - 1 - i, 0), (T - 1 - i, T))
            t.blit(ombre, (0, 0))
        if noel_actif():
            noel_decorer_sol(t, variante)
        t = t.convert()
        _cache_tuiles[cle] = t
    return t


# ---- Particules, ondes de choc, secousse d'écran
particules_fx = []   # [x, y, vx, vy, vie, vie_max, couleur, taille]
ondes_fx = []        # [x, y, rayon, rayon_max, couleur, vie, vie_max]
ETAT_FX = {"secousse": 0.0}
CAM = {"x": 0.0, "y": 0.0}   # position lissée de la caméra
def max_particules():
    return (40, 90, 200)[QUALITE["niveau"]]


def creer_explosion(x, y, couleur, nombre=24, vitesse=7.0, secousse=3.0):
    if PARAMS["secousse"]:
        ETAT_FX["secousse"] = min(14.0, max(ETAT_FX["secousse"], secousse))
    if not PARAMS["particules"]:
        return
    palette = [couleur, couleur, BLANC_NEON, JAUNE_CYBER if couleur != VERT_FLUO else (180, 255, 210)]
    for _ in range(nombre):
        if len(particules_fx) >= max_particules():
            break
        ang = random.uniform(0, math.tau)
        v = random.uniform(1.0, vitesse)
        vie = random.randint(18, 40)
        particules_fx.append([x, y, math.cos(ang) * v, math.sin(ang) * v, vie, vie,
                              random.choice(palette), random.uniform(1.5, 3.6)])
    ondes_fx.append([x, y, 6.0, 40.0 + nombre * 1.2, couleur, 20, 20])


def creer_etincelles(x, y, couleur, nombre=6):
    if not PARAMS["particules"]:
        return
    for _ in range(nombre):
        if len(particules_fx) >= max_particules():
            break
        ang = random.uniform(0, math.tau)
        v = random.uniform(0.8, 4.0)
        vie = random.randint(8, 18)
        particules_fx.append([x, y, math.cos(ang) * v, math.sin(ang) * v, vie, vie,
                              random.choice([couleur, BLANC_NEON]), random.uniform(1.2, 2.4)])


def creer_propulsion(x, y, vx, vy, couleur):
    if not PARAMS["particules"]:
        return
    if len(particules_fx) < max_particules():
        vie = random.randint(10, 18)
        particules_fx.append([x - vx * 1.5 + random.uniform(-5, 5), y - vy * 1.5 + random.uniform(-5, 5),
                              -vx * 0.12 + random.uniform(-0.4, 0.4), -vy * 0.12 + random.uniform(-0.4, 0.4),
                              vie, vie, couleur, 2.6])


def mettre_a_jour_fx():
    for p in particules_fx:
        p[0] += p[2]
        p[1] += p[3]
        p[2] *= 0.93
        p[3] *= 0.93
        p[4] -= 1
    particules_fx[:] = [p for p in particules_fx if p[4] > 0]
    for o in ondes_fx:
        o[2] += (o[3] - o[2]) * 0.2
        o[5] -= 1
    ondes_fx[:] = [o for o in ondes_fx if o[5] > 0]
    s = ETAT_FX["secousse"]
    ETAT_FX["secousse"] = s * 0.86 if s > 0.4 else 0.0


def dessiner_fx(ox, oy):
    for o in ondes_fx:
        a = o[5] / float(o[6])
        ex_, ey_ = int(o[0] + ox), int(o[1] + oy)
        dessiner_halo(ex_, ey_, int(o[2]) + 24, o[4], 0.8 * a, 2)
        DRAW.circle(ecran, eclaircir(o[4], a), (ex_, ey_), max(2, int(o[2])), max(1, int(4 * a)))
    for p in particules_fx:
        a = p[4] / float(p[5])
        x, y = int(p[0] + ox), int(p[1] + oy)
        DRAW.line(ecran, eclaircir(p[6], a), (x, y), (int(x - p[2] * 2), int(y - p[3] * 2)),
                         max(1, int(p[7] * a + 0.5)))


_cache_textes = {}


# ==================== LANGUES : le texte français sert de clé, traduit au moment du dessin ====================
_TEXTES = {l.split("|")[0]: l.split("|")[1:] for l in """
GRAPHISMES|GRAPHICS|GRÁFICOS|BILILI
EFFETS|EFFECTS|EFECTOS|BA EFFETS
COMMANDES|CONTROLS|CONTROLES|BOTAMBWISI
AUDIO|AUDIO|AUDIO|MONGONGO
NOTIFICATIONS|NOTIFICATIONS|NOTIFICACIONES|BAYEBISI
LANGUES|LANGUAGES|IDIOMAS|BAMINOKO
Ennemi ! Appuie sur TIR|Enemy! Press FIRE|¡Enemigo! Pulsa FUEGO|Monguna! Fina TIR
Reste ici jusqu'à 100 %|Stay here until 100%|Quédate aquí hasta el 100 %|Tikala awa kino 100 %
Bravo ! Suis les flèches jusqu'à la sortie|Great! Follow the arrows to the exit|¡Bravo! Sigue las flechas hasta la salida|Malamu! Landa baflèches kino na esika ya kobima
Glisse le joystick pour avancer|Drag the joystick to move|Arrastra el joystick para avanzar|Benda joystick mpo na kotambola
Suis les flèches jusqu'au CORE|Follow the arrows to the CORE|Sigue las flechas hasta el CORE|Landa baflèches kino na CORE
Langue|Language|Idioma|Monoko
Vue de jeu|Camera view|Vista|Komona
Du dessus|Top-down|Desde arriba|Na likolo
3e personne|3rd person|3ª persona|Na nsima
Qualité de la 3D|3D quality|Calidad 3D|Kitoko ya 3D
Qualité graphique|Graphics quality|Calidad gráfica|Kitoko ya bililingi
Résolution (au lancement)|Resolution (at start)|Resolución (al iniciar)|Résolution (na ebandeli)
Images dessinées|Frames drawn|Imágenes dibujadas|Bililingi
Ombres|Shadows|Sombras|Bilili ya molili
Profondeur de champ|Depth of field|Profundidad de campo|Mozindo
Afficher les FPS|Show FPS|Mostrar FPS|Lakisa FPS
Secousse d'écran|Screen shake|Temblor de pantalla|Koningana ya écran
Particules|Particles|Partículas|Biteni
Ville animée|Animated city|Ciudad animada|Engumba ya bomoi
Sensibilité|Sensitivity|Sensibilidad|Sensibilité
Zone morte|Dead zone|Zona muerta|Esika ekufa
Disposition des commandes|Control layout|Disposición de controles|Bisika ya babouton
Volume musique|Music volume|Volumen de música|Makasi ya miziki
Volume effets|Effects volume|Volumen de efectos|Makasi ya makelele
Rappels du jeu|Game reminders|Recordatorios|Bokundoli ya lisano
Non|No|No|Te
Oui|Yes|Sí|Ee
Léger|Light|Ligero|Pete
Moyen|Medium|Medio|Katikati
Équilibré|Balanced|Equilibrado|Ndambo
Complet|Full|Completo|Nyonso
Toutes|All|Todas|Nyonso
< RETOUR|< BACK|< VOLVER|< ZONGA
RETOUR|BACK|VOLVER|ZONGA
BOUTIQUE|SHOP|TIENDA|MAGAZIN
CARTE|MAP|MAPA|KARTE
COMMENCER|START|EMPEZAR|BANDA
CONTINUER|CONTINUE|CONTINUAR|KOBA
DÉFIS|CHALLENGES|DESAFÍOS|MIMEKANO
ENREGISTRER|SAVE|GUARDAR|BOMBA
GUIDE TACTIQUE|TACTICAL GUIDE|GUÍA TÁCTICA|MALAKISI
INFORMATIONS|INFORMATION|INFORMACIÓN|BANSANGO
MENU PRINCIPAL|MAIN MENU|MENÚ PRINCIPAL|MENU YA MONENE
MISSIONS|MISSIONS|MISIONES|MISALA
MODIFIER|EDIT|EDITAR|BONGOLA
MON PROFIL|MY PROFILE|MI PERFIL|PROFIL NA NGAI
MULTIJOUEUR|MULTIPLAYER|MULTIJUGADOR|BASANI EBELE
PARAMÈTRES|SETTINGS|AJUSTES|BOBONGISI
PARC|PARK|PARQUE|PARKI
PAUSE|PAUSE|PAUSA|PEMA
QUITTER|QUIT|SALIR|BIMA
REJOUE|REPLAY|REPETIR|BANDA LISUSU
REJOUER|REPLAY|REPETIR|BANDA LISUSU
REPRENDRE|RESUME|REANUDAR|KOBA
RÉTABLIR PAR DÉFAUT|RESET DEFAULTS|RESTABLECER|ZONGISA NDENGE EZALAKI
SUIVANT|NEXT|SIGUIENTE|OYO ELANDI
VICTOIRE|VICTORY|VICTORIA|ELONGA
MISSION ÉCHOUÉE|MISSION FAILED|MISIÓN FALLIDA|MOSALA EKWEI
DATA SECURED !|DATA SECURED!|¡DATOS ASEGURADOS!|BADONNÉES EBATELAMI!
SYSTÈME CORROMPU|SYSTEM CORRUPTED|SISTEMA CORRUPTO|SYSTÈME EBEBI
BOSS ACTIF : TIRE SANS ARRÊT ET ESQUIVE LE FEU|BOSS ACTIVE: KEEP SHOOTING AND DODGE THE FIRE|JEFE ACTIVO: DISPARA SIN PARAR Y ESQUIVA EL FUEGO|BOSS AZALI: BETA NTANGO NYONSO, KIMA MOTO
BOSS VAINCU : REJOINS LE CORE POUR HACKER|BOSS DOWN: REACH THE CORE TO HACK|JEFE VENCIDO: VE AL NÚCLEO PARA HACKEAR|BOSS AKWEI: KENDE NA CORE MPO NA HACK
Glisse pour voir les autres réglages|Swipe to see more settings|Desliza para ver más ajustes|Senga mpo na komona mosusu
Absorbe des coups de drone ou de Boss|Absorbs drone or Boss hits|Absorbe golpes de drones o del Jefe|Ebatelaka na bafimbu ya drone to Boss
Bouclier énergétique|Energy shield|Escudo de energía|Nguba ya énergie
Cadence de tir|Fire rate|Cadencia de tiro|Lombangu ya masasi
Tire plus vite quand tu maintiens TIR|Fire faster while holding FIRE|Dispara más rápido al mantener FUEGO|Beta noki soki osimbi TIR
Plus de dégâts contre le Boss|More damage to the Boss|Más daño al Jefe|Kobebisa Boss makasi
Puissance anti-Boss|Anti-Boss power|Poder anti-Jefe|Makasi ya kobundisa Boss
Le laser traverse plusieurs drones|The laser goes through several drones|El láser atraviesa varios drones|Laser elekaka na badrone ebele
Tir perforant|Piercing shot|Tiro perforante|Lisasi ya kotobola
Hack accéléré|Faster hack|Hackeo rápido|Hack ya noki
Le CORE se pirate plus vite|The CORE is hacked faster|El NÚCLEO se hackea más rápido|CORE ezwamaka noki
Chaque potion donne plus de temps|Each potion gives more time|Cada poción da más tiempo|Potion nyonso epesaka ntango mingi
Potions prolongées|Longer potions|Pociones prolongadas|Bapotion ya molai
Chrono étendu|Extended timer|Tiempo extendido|Ntango ya kobakisa
Plus de temps au départ de la mission|More time at mission start|Más tiempo al empezar la misión|Ntango mingi na ebandeli
SKINS DE LASER|LASER SKINS|ASPECTOS DE LÁSER|BALANGI YA LASER
Cyan néon|Neon cyan|Cian neón|Cyan néon
Rose synthwave|Synthwave pink|Rosa synthwave|Rose synthwave
Vert acide|Acid green|Verde ácido|Vert makasi
Touche une commande, puis glisse|Touch a control, then drag|Toca un control y arrastra|Fina bouton, na nsima benda
Touche une commande, puis glisse pour agrandir / réduire|Touch a control, then drag to resize|Toca un control y arrastra para cambiar el tamaño|Fina bouton, benda mpo na kokolisa / kokitisa
Reste en mouvement : les drones foncent tout droit sur toi.|Keep moving: drones rush straight at you.|Muévete: los drones van directo hacia ti.|Kotelema te: badrone eyaka mbala moko epai na yo.
Maintiens TIR : le laser vise tout seul le drone le plus proche.|Hold FIRE: the laser auto-aims at the nearest drone.|Mantén FUEGO: el láser apunta solo al dron más cercano.|Simba TIR: laser emonaka drone ya pene.
Les potions jaunes ajoutent du temps au chrono.|Yellow potions add time.|Las pociones amarillas suman tiempo.|Bapotion ya jaune ebakisaka ntango.
Le Boss lance des boules de feu : esquive-les, puis tire.|The Boss throws fireballs: dodge, then shoot.|El Jefe lanza bolas de fuego: esquiva y dispara.|Boss abwakaka moto: kima, na nsima beta.
Reste dans la zone violette jusqu'à 100% pour pirater le CORE.|Stay in the purple zone until 100% to hack the CORE.|Quédate en la zona violeta hasta el 100% para hackear.|Tikala na zone violet kino 100% mpo na hack CORE.
Passe par la BOUTIQUE : le bouclier encaisse des coups à ta place.|Visit the SHOP: the shield takes hits for you.|Visita la TIENDA: el escudo recibe golpes por ti.|Kende na MAGAZIN: nguba ezwaka bafimbu na esika na yo.
Glisse pour naviguer  •  Touche une mission débloquée pour jouer|Swipe to browse  •  Tap an unlocked mission to play|Desliza  •  Toca una misión desbloqueada|Senga  •  Fina mosala efungwami
Manette gauche : déplacement|Left stick: move|Mando izquierdo: moverse|Manette ya mwasi: kotambola
Bouton TIR : laser avec autolock sur le|FIRE button: auto-lock laser on the|Botón FUEGO: láser automático al|Bouton TIR: laser emonaka yango moko
drone (ou boss) le plus proche|nearest drone (or boss)|dron (o jefe) más cercano|drone (to boss) ya pene
OBJECTIF DE CHAQUE MISSION|GOAL OF EACH MISSION|OBJETIVO DE CADA MISIÓN|MOKANO YA MOSALA NYONSO
1. Rejoins la zone violette (CORE)|1. Reach the purple zone (CORE)|1. Llega a la zona violeta (NÚCLEO)|1. Kende na zone violet (CORE)
2. Reste dedans jusqu'à 100% de hack|2. Stay inside until the hack hits 100%|2. Quédate hasta el 100% de hackeo|2. Tikala wana kino hack 100%
3. Fonce vers la sortie (zone verte)|3. Rush to the exit (green zone)|3. Corre a la salida (zona verde)|3. Kima na esika ya kobima (zone verte)
DANGERS À ÉVITER|DANGERS TO AVOID|PELIGROS A EVITAR|MAKAMA YA KOKIMA
Chrono : 130s, plus s'il y a beaucoup de drones|Timer: 130s, more with many drones|Tiempo: 130s, más si hay muchos drones|Ntango: 130s, mingi soki badrone ezali ebele
Potions jaunes +5s, dès la mission 9|Yellow potions +5s, from mission 9|Pociones amarillas +5s, desde la misión 9|Potion jaune +5s, banda mosala 9
Toutes les 5 missions, sans drones|Every 5 missions, no drones|Cada 5 misiones, sin drones|Nsima ya misala 5, drone te
Le CORE reste verrouillé tant qu'il est en vie|The CORE stays locked while it lives|El NÚCLEO sigue bloqueado mientras viva|CORE ekangami ntango azali na bomoi
Tire sans arrêt et esquive ses boules de feu|Keep shooting and dodge its fireballs|Dispara sin parar y esquiva sus bolas de fuego|Beta ntango nyonso, kima moto na ye
Glisse pour voir la suite|Swipe to see more|Desliza para ver más|Senga mpo na komona mosusu
DÉVELOPPEUR ET CRÉATEUR|DEVELOPER AND CREATOR|DESARROLLADOR Y CREADOR|MOSALI YA LISANO
PORTER LE SKIN|WEAR SKIN|USAR ASPECTO|LATA SKIN
RETIRER LE SKIN|REMOVE SKIN|QUITAR ASPECTO|LONGOLA SKIN
SKIN DÉBLOQUÉ !|SKIN UNLOCKED!|¡ASPECTO DESBLOQUEADO!|SKIN EFUNGWAMI!
Touche l'écran pour passer|Tap the screen to skip|Toca la pantalla para saltar|Fina écran mpo na koleka
NIVEAU MAX|MAX LEVEL|NIVEL MÁXIMO|NIVEAU YA NSUKA
ÉQUIPÉ|EQUIPPED|EQUIPADO|OLATI YANGO
ÉQUIPER|EQUIP|EQUIPAR|LATA
DÉBLOQUÉ|UNLOCKED|DESBLOQUEADO|EFUNGWAMI
FERMER|CLOSE|CERRAR|KANGA
SKIN PORTÉ : OUI|SKIN WORN: YES|ASPECTO PUESTO: SÍ|SKIN OLATI: EE
SKIN PORTÉ : NON|SKIN WORN: NO|ASPECTO PUESTO: NO|SKIN OLATI: TE
MISSION ACCOMPLIE|MISSION COMPLETE|MISIÓN CUMPLIDA|MOSALA ESILI
Récompenses déjà reçues|Rewards already claimed|Recompensas ya recibidas|Osili kozwa mbano
TEST DE PERFORMANCE|PERFORMANCE TEST|PRUEBA DE RENDIMIENTO|MEKA LOMBANGU
RECHARGER LA PHOTO|RELOAD PHOTO|RECARGAR FOTO|ZONGISA FOTO
Depose 'photo_profil.png' dans le dossier du jeu|Put 'photo_profil.png' in the game folder|Pon 'photo_profil.png' en la carpeta del juego|Tia 'photo_profil.png' na dossier ya lisano
Toucher pour saisir un pseudo|Tap to enter a nickname|Toca para escribir un apodo|Fina mpo na kokoma kombo
Développé par FlexPlay|Developed by FlexPlay|Desarrollado por FlexPlay|Esalemi na FlexPlay
""".strip().split("\n")}

_MOTIFS = [   # textes qui contiennent des nombres
    (r"^ACHETER\s+(\d+)$", ("BUY  {}", "COMPRAR  {}", "SOMBA  {}")),
    (r"^\+\s?([\d ]+) PIÈCES$", ("+{} COINS", "+{} MONEDAS", "+{} BIBENDE")),
    (r"^Tu as maintenant ([\d ]+) pièces$", ("You now have {} coins", "Ahora tienes {} monedas", "Sik\'oyo ozali na bibende {}")),
    (r"^DRONES ACTIFS : (\d+)   EN APPROCHE : (\d+)$", ("ACTIVE DRONES: {}   INCOMING: {}", "DRONES ACTIVOS: {}   EN CAMINO: {}", "BADRONE: {}   EZOYA: {}")),
    (r"^TEMPS : (\d+)s$", ("TIME: {}s", "TIEMPO: {}s", "NTANGO: {}s")),
    (r"^Drones détruits : (\d+)   ·   Hack : (\d+)%$", ("Drones destroyed: {}   ·   Hack: {}%", "Drones destruidos: {}   ·   Hack: {}%", "Badrone ebebi: {}   ·   Hack: {}%")),
]


_cache_tr = {}


def tr(texte):
    """Traduction mémorisée : chaque texte n'est cherché qu'une fois par langue."""
    i = PARAMS.get("langue", 0) - 1
    if i < 0 or not isinstance(texte, str):
        return texte
    r = _cache_tr.get((i, texte))
    if r is None:
        if len(_cache_tr) > 2000:
            _cache_tr.clear()
        r = _cache_tr[(i, texte)] = _traduire(texte, i)
    return r


def _traduire(texte, i):
    if texte in _TEXTES:
        return _TEXTES[texte][i]
    for motif, formes in _MOTIFS:
        m = re.match(motif, texte)
        if m:
            return formes[i].format(*m.groups())
    return texte.replace("MISSION ", ("MISSION ", "MISIÓN ", "MOSALA ")[i], 1) if re.search(r"MISSION \d", texte) else texte


def rendu_texte(police, texte, aa, couleur):
    """Comme police.render() mais mémorise le résultat (gros gain : le texte n'est dessiné qu'une fois)."""
    texte = tr(texte)
    cle = (id(police), texte, couleur)
    s = _cache_textes.get(cle)
    if s is None:
        if len(_cache_textes) > 500:
            _cache_textes.clear()
        s = police.render(texte, aa, couleur)
        _cache_textes[cle] = s
    return s


_cache_voiles = {}


def obtenir_voile(w, h, rgba):
    """Surface translucide créée une seule fois (au lieu de la recréer à chaque image)."""
    cle = (w, h, rgba)
    s = _cache_voiles.get(cle)
    if s is None:
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        s.fill(rgba)
        s = s.convert_alpha()
        _cache_voiles[cle] = s
    return s


_cache_boutons = {}


def bouton_neon(rect, couleur, texte, police, plein=False, pulse=False):
    """Bouton néon pré-rendu (le halo 'respire' sur 4 niveaux mis en cache)."""
    texte = tr(texte)
    complet = QUALITE["niveau"] >= 1
    niveau_pulse = 3
    if pulse and complet:
        niveau_pulse = int((math.sin(pygame.time.get_ticks() / 280.0) + 1) * 1.5 + 0.5)
    cle = (rect.width, rect.height, couleur, texte, id(police), plein, niveau_pulse, complet)
    s = _cache_boutons.get(cle)
    marge = 22
    if s is None:
        force = 0.55 + 0.15 * niveau_pulse
        s = pygame.Surface((rect.width + marge * 2, rect.height + marge * 2), pygame.SRCALPHA)
        r0 = pygame.Rect(marge, marge, rect.width, rect.height)
        rayon_coin = 12
        for i in (range(6, 0, -1) if complet else (3, 1)):
            a = (1 - i / 7.0) * 0.55 * force
            DRAW.rect(s, eclaircir(couleur, a), r0.inflate(i * 5, i * 5), width=3, border_radius=rayon_coin + i * 2)
        if plein:
            DRAW.rect(s, couleur, r0, border_radius=rayon_coin)
            DRAW.rect(s, melange(couleur, BLANC_NEON, 0.45), (r0.x + 4, r0.y + 4, r0.width - 8, r0.height // 3),
                             border_radius=min(rayon_coin - 3, r0.height // 6))
            couleur_texte = NOIR_ESPACE
        else:
            DRAW.rect(s, (8, 10, 20), r0, border_radius=rayon_coin)
            DRAW.rect(s, couleur, r0, width=3, border_radius=rayon_coin)
            couleur_texte = couleur
        t = rendu_texte(police, texte, True, couleur_texte)
        s.blit(t, (r0.centerx - t.get_width() // 2, r0.centery - t.get_height() // 2))
        s = s.convert_alpha()
        _cache_boutons[cle] = s
    ecran.blit(s, (rect.x - marge, rect.y - marge))


# ==================== FOND DE VILLE (vue du dessus, autour du labyrinthe) ====================
# Une seule tuile est dessinée au démarrage, puis répétée avec un effet de profondeur (parallaxe).
TUILE_VILLE = 480
LARGEUR_ROUTE = 40
_tuile_ville = None


def dessiner_toit(s, rect, couleur, alea):
    x, y, w, h = rect
    base = alea.choice([(10, 9, 24), (12, 10, 28), (8, 11, 24)])
    DRAW.rect(s, base, rect)
    DRAW.rect(s, melange(base, couleur, 0.10), (x - 4, y - 4, w + 8, h + 8), 4)
    DRAW.rect(s, melange(base, couleur, 0.30), rect, 3)
    DRAW.rect(s, melange(couleur, BLANC_NEON, 0.35), rect, 1)
    DRAW.rect(s, melange(base, couleur, 0.16), (x + 10, y + 10, w - 20, h - 20), 1)
    cx_, cy_ = x + w // 2, y + h // 2
    type_toit = alea.randint(0, 3)
    if type_toit == 0:      # héliport
        r = min(w, h) // 5
        DRAW.circle(s, melange(base, couleur, 0.55), (cx_, cy_), r, 3)
        DRAW.line(s, melange(base, couleur, 0.55), (cx_ - r // 2, cy_ - r // 2), (cx_ - r // 2, cy_ + r // 2), 3)
        DRAW.line(s, melange(base, couleur, 0.55), (cx_ + r // 2, cy_ - r // 2), (cx_ + r // 2, cy_ + r // 2), 3)
        DRAW.line(s, melange(base, couleur, 0.55), (cx_ - r // 2, cy_), (cx_ + r // 2, cy_), 3)
    elif type_toit == 1:    # panneaux / ventilateurs
        for gx in range(x + 22, x + w - 40, 38):
            for gy in range(y + 22, y + h - 40, 38):
                DRAW.rect(s, melange(base, (70, 90, 130), 0.30), (gx, gy, 28, 28))
                DRAW.rect(s, melange(base, couleur, 0.35), (gx, gy, 28, 28), 1)
                DRAW.circle(s, melange(base, couleur, 0.40), (gx + 14, gy + 14), 8, 1)
    elif type_toit == 2:    # bandeau néon + antennes
        DRAW.line(s, melange(base, couleur, 0.30), (x + 16, cy_), (x + w - 16, cy_), 7)
        DRAW.line(s, couleur, (x + 16, cy_), (x + w - 16, cy_), 2)
        for ax in (x + w // 4, x + 3 * w // 4):
            DRAW.circle(s, melange(couleur, BLANC_NEON, 0.5), (ax, y + h // 4), 3)
            DRAW.circle(s, melange(base, couleur, 0.5), (ax, y + h // 4), 9, 1)
    else:                   # noyau énergétique
        for k in range(4):
            c_k = melange(base, couleur, 0.15 + 0.12 * k)
            m = 20 + k * 16
            DRAW.rect(s, c_k, (x + m, y + m, w - 2 * m, h - 2 * m), 2)
        DRAW.rect(s, melange(base, couleur, 0.6), (cx_ - 8, cy_ - 8, 16, 16))
    for _ in range(alea.randint(2, 4)):
        bw, bh = alea.randint(12, 22), alea.randint(10, 18)
        bx = alea.randint(x + 14, max(x + 15, x + w - 14 - bw))
        by = alea.randint(y + 14, max(y + 15, y + h - 14 - bh))
        DRAW.rect(s, melange(base, (80, 95, 130), 0.28), (bx, by, bw, bh))
        DRAW.rect(s, melange(base, (80, 95, 130), 0.55), (bx, by, bw, bh), 1)
    for px_, py_ in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
        DRAW.circle(s, melange(couleur, BLANC_NEON, 0.4), (px_, py_), 3)
    if noel_actif():                                    # Noël : neige, ampoules et sapin sur les toits
        noel_decorer_toit(s, rect)


def construire_tuile_ville():
    T, L = TUILE_VILLE, LARGEUR_ROUTE
    alea = random.Random(21)
    s = pygame.Surface((T, T))
    s.fill((5, 5, 13))
    route = (3, 3, 9)
    DRAW.rect(s, route, (0, 0, T, L))
    DRAW.rect(s, route, (0, 0, L, T))
    c = L // 2
    for d in range(0, T, 30):
        DRAW.line(s, (62, 54, 12), (d, c), (d + 15, c), 2)
        DRAW.line(s, (62, 54, 12), (c, d), (c, d + 15), 2)
    bord = melange((5, 5, 13), BLEU_CYBER, 0.30)
    for d in (3, L - 4):
        DRAW.line(s, bord, (0, d), (T, d), 1)
        DRAW.line(s, bord, (d, 0), (d, T), 1)
    for i in range(5):                                   # passages piétons
        DRAW.rect(s, (34, 34, 52), (L + 8 + i * 8, 7, 4, L - 14))
        DRAW.rect(s, (34, 34, 52), (7, L + 8 + i * 8, L - 14, 4))
    palette = [BLEU_CYBER, ROSE_SYNTH, VIOLET_CYBER]
    ruelle = 16
    cote = (T - L - ruelle) // 2
    for i in range(2):
        for j in range(2):
            marge = alea.randint(7, 12)
            x0 = L + i * (cote + ruelle) + marge
            y0 = L + j * (cote + ruelle) + marge
            dessiner_toit(s, (x0, y0, cote - 2 * marge, cote - 2 * marge), palette[(i * 2 + j + alea.randint(0, 2)) % 3], alea)
    return s.convert()


# ==================== AMBIANCE EXTÉRIEURE DES MISSIONS ====================
# Missions 1, 3, 5… : ville piratée sous la pluie.  Missions 2, 4, 6… : soleil orange.
# Les images de la ville sont fabriquées une seule fois : aucun calcul en plus pendant le jeu.
_AMB = {}


def _amb_soleil():
    return niveau_actuel % 2 == 1          # niveau_actuel commence à 0 (mission 1)


def construire_tuile_amb(soleil, graine):
    T, L = TUILE_VILLE, LARGEUR_ROUTE
    d = pygame.draw
    alea = random.Random(graine)
    s = pygame.Surface((T, T))
    s.fill((70, 28, 10) if soleil else (6, 8, 22))
    route = (38, 16, 8) if soleil else (10, 14, 34)
    d.rect(s, route, (0, 0, T, L))
    d.rect(s, route, (0, 0, L, T))
    marque = (255, 190, 80) if soleil else (0, 190, 230)
    for k in range(0, T, 30):
        d.line(s, marque, (k, L // 2), (k + 15, L // 2), 3)
        d.line(s, marque, (L // 2, k), (L // 2, k + 15), 3)
    if soleil:
        neons = [(255, 140, 30), (255, 196, 60), (255, 92, 24)]
        toits = [(122, 54, 22), (150, 72, 26), (102, 42, 20)]
        vitres = [(255, 226, 140), (255, 170, 60)]
    else:
        neons = [(0, 229, 255), (255, 43, 181), (182, 255, 58)]
        toits = [(16, 24, 56), (30, 16, 52), (10, 34, 54)]
        vitres = [(0, 229, 255), (255, 43, 181), (255, 210, 63)]
    cote = (T - L - 16) // 2
    ordre = [0, 1, 2, 3]
    alea.shuffle(ordre)
    for n, genre in enumerate(ordre):
        x = L + (n % 2) * (cote + 16) + 10
        y = L + (n // 2) * (cote + 16) + 10
        w = cote - 26
        neon = neons[(n + graine) % 3]
        if soleil:          # longue ombre portée
            d.polygon(s, (36, 12, 4), [(x + w, y), (x + w + 24, y + 24), (x + w + 24, y + w + 24),
                                       (x + 24, y + w + 24), (x, y + w), (x + w, y + w)])
        d.rect(s, toits[n % 3], (x, y, w, w))
        d.rect(s, neon, (x, y, w, w), 4)
        cx, cy = x + w // 2, y + w // 2
        if genre == 0:      # façade aux fenêtres allumées
            for fx in range(x + 16, x + w - 18, 24):
                for fy in range(y + 16, y + w - 18, 28):
                    if alea.random() < 0.65:
                        d.rect(s, alea.choice(vitres), (fx, fy, 11, 16))
        elif genre == 1:    # panneau publicitaire géant
            d.rect(s, (8, 6, 16), (x + 14, cy - 38, w - 28, 76))
            d.rect(s, neon, (x + 14, cy - 38, w - 28, 76), 4)
            gros = pygame.font.SysFont(None, 40)
            titre = "SOLAR" if soleil else ("PIRATÉ" if graine % 2 else "FLEXNET")
            t = rendu_texte(gros, titre, True, neon)
            s.blit(t, (cx - t.get_width() // 2, cy - 24))
            t = rendu_texte(police_petite, "NOVA CORP", True, (255, 255, 255))
            s.blit(t, (cx - t.get_width() // 2, cy + 10))
            for k in range(5):
                d.rect(s, neons[k % 3], (x + 18 + k * 28, y + 14, 18, 12))
        elif genre == 2:    # hologramme géant
            clair = (255, 236, 190) if soleil else (150, 248, 255)
            for r in (66, 50):
                d.circle(s, neon, (cx, cy), r, 3)
            for lw in (64, 34, 8):
                d.ellipse(s, clair, (cx - lw // 2, cy - 36, lw, 72), 2)
            for k in (-18, 0, 18):
                d.line(s, clair, (cx - 32, cy + k), (cx + 32, cy + k), 2)
            d.line(s, neon, (cx - 78, cy + 22), (cx + 78, cy - 22), 4)
        else:               # héliport lumineux
            d.circle(s, neon, (cx, cy), w // 3, 5)
            d.line(s, neon, (cx - 20, cy - 26), (cx - 20, cy + 26), 7)
            d.line(s, neon, (cx + 20, cy - 26), (cx + 20, cy + 26), 7)
            d.line(s, neon, (cx - 20, cy), (cx + 20, cy), 7)
            for px, py in ((x + 14, y + 14), (x + w - 14, y + 14), (x + 14, y + w - 14), (x + w - 14, y + w - 14)):
                d.circle(s, vitres[0], (px, py), 6)
    return s.convert()


def _amb_objet(genre, variante):
    """Petits décors intérieurs, fabriqués une seule fois puis simplement recopiés (très rapide)."""
    cle = (_amb_soleil(), genre, variante)
    s = _AMB.get(cle)
    if s is None:
        soleil, d = cle[0], pygame.draw
        neons = [(255, 140, 30), (255, 196, 60), (255, 92, 24)] if soleil else [(0, 229, 255), (255, 43, 181), (182, 255, 58)]
        col, t = neons[variante % 3], TAILLE_CASE
        s = pygame.Surface((t - 16, t - 16))
        s.fill((0, 0, 0))
        c = (t - 16) // 2
        w = t - 16
        if genre == "panneau":
            nom = (("SOLAR", "HELIOS", "SUNSET") if soleil else ("FLEXNET", "NOVA", "PIRATÉ"))[variante % 3]
            d.rect(s, (10, 8, 22), (2, c - 20, w - 4, 40))
            d.rect(s, col, (2, c - 20, w - 4, 40), 3)
            txt = rendu_texte(police_petite, nom, True, col)
            s.blit(txt, (c - txt.get_width() // 2, c - txt.get_height() // 2))
        elif genre == "fenetres":
            for i in range(3):
                for j in range(3):
                    if (i * 2 + j + variante) % 4:
                        d.rect(s, neons[(i + j + variante) % 3], (c - 30 + i * 24, c - 32 + j * 24, 12, 16))
        else:  # hologramme au sol
            d.circle(s, col, (c, c), 34, 3)
            d.circle(s, col, (c, c), 24, 1)
            for lw in (36, 16):
                d.ellipse(s, (255, 236, 190) if soleil else (170, 248, 255), (c - lw // 2, c - 18, lw, 36), 2)
            d.line(s, col, (c - 40, c + 12), (c + 40, c - 12), 3)
        s = s.convert()
        s.set_colorkey((0, 0, 0))
        _AMB[cle] = s
    return s


def amb_interieur(ox, oy, li0, li1, ci0, ci1):
    t = TAILLE_CASE
    for li in range(li0, li1):
        for ci in range(ci0, ci1):
            case, h = CARTE[li][ci], (li * 37 + ci * 91 + li * ci * 7) % 23
            if case == 1 and h < 7:
                genre = "panneau" if h < 3 else "fenetres"
            elif case == 0 and h == 9:
                genre = "holo"
            else:
                continue
            ecran.blit(_amb_objet(genre, (li + ci * 2 + h) % 3), (ci * t + ox + 8, li * t + oy + 8))


def amb_tuiles():
    cle = _amb_soleil()
    if cle not in _AMB:
        _AMB[cle] = (construire_tuile_amb(cle, 4), construire_tuile_amb(cle, 9))
    return _AMB[cle]


def amb_pluie(t_ms):
    """Pluie dessinée sur la ville seulement (le labyrinthe est peint par-dessus)."""
    for i in range(45):
        x = (i * 197 - t_ms // 9) % (LARGEUR + 40)
        y = (i * 113 + t_ms * (50 + i % 20) // 100) % (HAUTEUR + 40) - 20
        DRAW.line(ecran, (120, 165, 215), (x, y), (x - 5, y + 20), 2)


# ==================== GUIDE DES NOUVEAUX JOUEURS (mission 1 seulement) ====================
_TUTO = {"cle": None, "chemin": []}


def _tuto_chemin(depart, but):
    """Plus court chemin (en cases) du joueur jusqu'à la case voulue (2 = CORE, 3 = sortie)."""
    if _TUTO["cle"] == (depart, but, id(CARTE)):
        return _TUTO["chemin"]
    vus, file, fin = {depart: None}, [depart], None
    for case in file:                          # la liste grandit pendant le parcours
        x, y = case
        if CARTE[y][x] == but:
            fin = case
            break
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in vus and 0 <= n[1] < len(CARTE) and 0 <= n[0] < len(CARTE[0]) and CARTE[n[1]][n[0]] != 1:
                vus[n] = case
                file.append(n)
    chemin = []
    while fin is not None and fin != depart:
        chemin.append(fin)
        fin = vus[fin]
    chemin.reverse()
    _TUTO["cle"], _TUTO["chemin"] = (depart, but, id(CARTE)), chemin
    return chemin


def dessiner_tuto(ox, oy, t_ms):
    T = TAILLE_CASE
    case = (int(joueur_x // T), int(joueur_y // T))
    danger = any(math.hypot(e[0] - joueur_x, e[1] - joueur_y) < T * 4.5 for e in liste_ennemis)
    sur_core = CARTE[case[1]][case[0]] == 2 and not hack_reussi
    depart = niveau_data["depart"]
    debut = math.hypot(joueur_x - (depart[1] + 0.5) * T, joueur_y - (depart[0] + 0.5) * T) < T * 0.8
    battement = int(5 + 5 * math.sin(t_ms / 140.0))
    if danger:
        texte, col = "Ennemi ! Appuie sur TIR", (255, 60, 100)
        DRAW.circle(ecran, col, (BTN_TIR_X, BTN_TIR_Y), BTN_TIR_RAYON + 8 + battement, 5)
    elif sur_core:
        texte, col = "Reste ici jusqu'à 100 %", (200, 110, 255)
    elif hack_reussi:
        texte, col = "Bravo ! Suis les flèches jusqu'à la sortie", (80, 255, 150)
    elif debut:
        texte, col = "Glisse le joystick pour avancer", (0, 229, 255)
        DRAW.circle(ecran, col, (JOY_CENTRE_X, JOY_CENTRE_Y), 100 + battement, 5)
    else:
        texte, col = "Suis les flèches jusqu'au CORE", (0, 229, 255)
    if not sur_core and not _v3_actif():       # flèches qui montrent la route (vue de dessus)
        avant = case
        for i, (x, y) in enumerate(_tuto_chemin(case, 3 if hack_reussi else 2)[:6]):
            dx, dy = x - avant[0], y - avant[1]
            avant = (x, y)
            fort = (t_ms // 140) % 6 == i          # la flèche allumée avance vers l'objectif
            n = 22 if fort else 17
            cx, cy = (x + 0.5) * T + ox, (y + 0.5) * T + oy
            for k in (-13, 9):                     # double chevron >>
                bx, by = cx + dx * k, cy + dy * k
                pointe = (int(bx + dx * n * 0.6), int(by + dy * n * 0.6))
                for c in (1, -1):
                    aile = (int(bx - dx * n * 0.4 - dy * n * c), int(by - dy * n * 0.4 + dx * n * c))
                    DRAW.line(ecran, (4, 8, 20), aile, pointe, 13 if fort else 11)
                    DRAW.line(ecran, BLANC_NEON if fort else col, aile, pointe, 7 if fort else 5)
    t = rendu_texte(police_bouton, texte, True, BLANC_NEON)
    boite = t.get_rect(center=(LARGEUR // 2, HAUTEUR - 105)).inflate(36, 22)
    DRAW.rect(ecran, (8, 10, 24), boite, border_radius=14)
    DRAW.rect(ecran, col, boite, width=3, border_radius=14)
    ecran.blit(t, t.get_rect(center=boite.center))


def dessiner_fond_ville(ox, oy, t_ms, rect_cache=None):
    global _tuile_ville
    if _tuile_ville is None:
        _tuile_ville = construire_tuile_ville()
    T = TUILE_VILLE
    c = LARGEUR_ROUTE // 2
    brut_x, brut_y = int(ox * 0.45), int(oy * 0.45)      # la ville bouge moins vite que le labyrinthe : effet de profondeur
    depart_x, depart_y = brut_x % T - T, brut_y % T - T
    tuiles = amb_tuiles()                                 # ambiance de la mission
    avec_trafic = QUALITE["niveau"] >= 1 and bool(PARAMS["ville_anim"])
    couleurs_trafic = (ROSE_SYNTH, BLEU_CYBER, JAUNE_CYBER)
    x = depart_x
    while x < LARGEUR:
        y = depart_y
        while y < HAUTEUR:
            if rect_cache is not None and x >= rect_cache[0] and y >= rect_cache[1] \
                    and x + T <= rect_cache[0] + rect_cache[2] and y + T <= rect_cache[1] + rect_cache[3]:
                y += T          # tuile entièrement sous le labyrinthe : inutile de la dessiner
                continue
            ecran.blit(tuiles[((x - brut_x) // T + (y - brut_y) // T) % 2], (x, y))
            if avec_trafic:
                wi, wj = (x - brut_x) // T, (y - brut_y) // T
                h = ((wi * 73856093) ^ (wj * 19349663)) & 0xFFFF
                if h % 3:
                    sens = 1 if h & 4 else -1
                    avance = int((t_ms * (0.16 + (h % 5) * 0.03) + h) % T)
                    tete = x + avance if sens > 0 else x + T - avance
                    ligne_y = y + c + 7 * sens
                    col = couleurs_trafic[h % 3]
                    DRAW.line(ecran, eclaircir(col, 0.35), (tete - sens * 46, ligne_y), (tete, ligne_y), 5)
                    DRAW.line(ecran, eclaircir(col, 1.0), (tete - sens * 30, ligne_y), (tete, ligne_y), 2)
                if (h >> 3) % 3:
                    sens = 1 if h & 8 else -1
                    avance = int((t_ms * (0.14 + (h % 4) * 0.03) + h * 3) % T)
                    tete = y + avance if sens > 0 else y + T - avance
                    ligne_x = x + c + 7 * sens
                    col = couleurs_trafic[(h >> 2) % 3]
                    DRAW.line(ecran, eclaircir(col, 0.35), (ligne_x, tete - sens * 46), (ligne_x, tete), 5)
                    DRAW.line(ecran, eclaircir(col, 1.0), (ligne_x, tete - sens * 30), (ligne_x, tete), 2)
            y += T
        x += T
    if not _amb_soleil():
        amb_pluie(t_ms)


def _anneau(x, y, w, h, ep, couleur):
    """Cadre d'épaisseur ep AUTOUR du rectangle (x, y, w, h), dessiné uniquement dans la zone visible."""
    X0, Y0, X1, Y1 = x - ep, y - ep, x + w + ep, y + h + ep
    for bx0, by0, bx1, by1 in ((X0, Y0, X1, Y0 + ep), (X0, Y1 - ep, X1, Y1),
                                (X0, Y0 + ep, X0 + ep, Y1 - ep), (X1 - ep, Y0 + ep, X1, Y1 - ep)):
        bx0, by0, bx1, by1 = max(bx0, 0), max(by0, 0), min(bx1, LARGEUR), min(by1, HAUTEUR)
        if bx1 > bx0 and by1 > by0:
            DRAW.rect(ecran, couleur, (bx0, by0, bx1 - bx0, by1 - by0))


def dessiner_cadre_carte(ox, oy, phase):
    """Phase 0 : ombre sombre autour du labyrinthe (avant). Phase 1 : liseré néon (après les murs)."""
    w, h = len(CARTE[0]) * TAILLE_CASE, len(CARTE) * TAILLE_CASE
    if phase == 0:
        _anneau(ox, oy, w, h, 22, (2, 2, 8))
    else:
        _anneau(ox, oy, w, h, 6, eclaircir(COULEUR_MUR, 0.22))
        _anneau(ox, oy, w, h, 3, eclaircir(COULEUR_MUR, 0.55))
        _anneau(ox + 1, oy + 1, w - 2, h - 2, 2, melange(COULEUR_MUR, BLANC_NEON, 0.5))


# ==================== TRANSITIONS D'ÉCRAN, ÉCRAN DE CHARGEMENT ET MARQUE ====================
# Durées en secondes (modifie-les à ta guise)
DUREE_CHARGEMENT = 2.0          # texte « Chargement... » pour un changement d'écran
DUREE_CHARGEMENT_RAPIDE = 0.9   # pour REJOUER / SUIVANT (pour ne pas trop attendre à chaque essai)
DUREE_COUVRIR = 0.35            # le rideau néon se ferme
DUREE_REVELER = 0.45            # le rideau néon s'ouvre sur le nouvel écran

TRANS = {"actif": False, "phase": 0, "t0": 0, "duree": 2000.0, "cible": None}
AIDE = {"scroll": 0.0, "drag": False, "id": None, "y": 0.0}   # défilement vertical du guide


def lancer_transition(cible, duree=None):
    """cible = ('etat', ETAT_X) | ('commencer',) | ('niveau', idx) | ('quitter_partie',) | ('rejouer',) | ('suivant',)"""
    if TRANS["actif"]:
        return
    TRANS["actif"] = True
    TRANS["phase"] = 0
    TRANS["t0"] = pygame.time.get_ticks()
    TRANS["duree"] = (DUREE_CHARGEMENT if duree is None else duree) * 1000.0
    TRANS["cible"] = cible


def dessiner_rideau(w):
    """Deux panneaux sombres bordés de néon qui se ferment (ou s'ouvrent) depuis les côtés."""
    if w <= 0:
        return
    fond = (4, 5, 14)
    DRAW.rect(ecran, fond, (0, 0, w, HAUTEUR))
    DRAW.rect(ecran, fond, (LARGEUR - w, 0, w, HAUTEUR))
    for y in range(0, HAUTEUR, 48):
        DRAW.line(ecran, (10, 16, 34), (0, y), (w, y), 1)
        DRAW.line(ecran, (10, 16, 34), (LARGEUR - w, y), (LARGEUR, y), 1)
    for i in range(8):
        c = eclaircir(BLEU_CYBER, (1 - i / 8.0) ** 2)
        DRAW.line(ecran, c, (w + i, 0), (w + i, HAUTEUR))
        DRAW.line(ecran, c, (LARGEUR - w - i - 1, 0), (LARGEUR - w - i - 1, HAUTEUR))
    bord = melange(BLEU_CYBER, BLANC_NEON, 0.6)
    DRAW.line(ecran, bord, (w, 0), (w, HAUTEUR), 3)
    DRAW.line(ecran, bord, (LARGEUR - w - 1, 0), (LARGEUR - w - 1, HAUTEUR), 3)


def dessiner_chargement(avancement):
    ecran.fill((4, 5, 14))
    t = pygame.time.get_ticks()
    dessiner_halo(LARGEUR // 2, HAUTEUR // 2 - 40, 200, (60, 20, 110), 0.55)
    dessiner_titre_glitch("FLEX CYBERPUNK", police_titre, LARGEUR // 2, HAUTEUR // 2 - 90)
    s2 = rendu_texte(police_petite, "Développé par FlexPlay", True, ROSE_SYNTH)
    ecran.blit(s2, (LARGEUR // 2 - s2.get_width() // 2, HAUTEUR // 2 + 5))

    aff = min(1.0, max(0.0, avancement)) ** 0.85
    nb_points = 1 + (t // 350) % 3
    ref = rendu_texte(police_jeu, "Chargement...", True, BLANC_NEON)
    txt = rendu_texte(police_jeu, "Chargement" + "." * nb_points, True, BLANC_NEON)
    ecran.blit(txt, (LARGEUR // 2 - ref.get_width() // 2, HAUTEUR - 112))

    bw, bh = min(460, LARGEUR - 120), 12
    bx, by = LARGEUR // 2 - bw // 2, HAUTEUR - 64
    DRAW.rect(ecran, (16, 20, 40), (bx, by, bw, bh), border_radius=6)
    rempli = int(bw * aff)
    if rempli > 4:
        DRAW.rect(ecran, BLEU_CYBER, (bx, by, rempli, bh), border_radius=min(6, rempli // 2))
        DRAW.rect(ecran, (170, 235, 255), (bx + 2, by + 2, max(2, rempli - 4), 3), border_radius=1)
        dessiner_halo(bx + rempli, by + bh // 2, 34, BLEU_CYBER, 0.8)
    DRAW.rect(ecran, eclaircir(BLEU_CYBER, 0.55), (bx, by, bw, bh), 2, border_radius=6)
    pct = rendu_texte(police_petite, f"{int(aff * 100)}%", True, BLEU_CYBER)
    ecran.blit(pct, (LARGEUR // 2 - pct.get_width() // 2, by + 18))
    cr = rendu_texte(police_petite, "© 2026 FlexPlay", True, (150, 160, 195))
    ecran.blit(cr, (LARGEUR - cr.get_width() - 24, HAUTEUR - 30))


def lisser(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def dessiner_transition():
    t = pygame.time.get_ticks() - TRANS["t0"]
    phase = TRANS["phase"]
    demi = LARGEUR // 2 + 2
    if phase == 0:
        dessiner_rideau(int(demi * lisser(t / (DUREE_COUVRIR * 1000.0))))
    elif phase == 1:
        dessiner_chargement(t / TRANS["duree"])
    else:
        dessiner_rideau(int(demi * (1.0 - lisser(t / (DUREE_REVELER * 1000.0)))))


# ==================== RÉSEAUX OFFICIELS ET CONFIDENTIALITÉ (menu, en bas à gauche) ====================
RESEAUX_LIENS = (
    ("youtube", "https://www.youtube.com/@FlexCyberpunkOfficiel"),
    ("facebook", "https://www.facebook.com/profile.php?id=61595735976172"),
    ("tiktok", "https://www.tiktok.com/@flexcyberpunk?_r=1&_t=ZS-9CQr3ms4omV"),
    ("instagram", "https://www.instagram.com/flex_cyberpunk?fqnt=NjVsem5rZzNleTFw"),
)
_RES_CACHE = {}


def _reseaux_disposition():
    """Rangée d'icônes en bas à gauche : 4 réseaux, puis (en ligne) la confidentialité."""
    n = len(RESEAUX_LIENS) + (1 if IS_WEB else 0)
    t, ec = 46, 12
    place = LARGEUR // 2 - 160 - 40                                      # on s'arrête avant la signature du centre
    while t > 32 and n * t + (n - 1) * ec > place:
        t -= 2
        ec = max(6, ec - 1)
    return [pygame.Rect(24 + i * (t + ec), HAUTEUR - 24 - t, t, t) for i in range(n)]


RES_RECTS = _reseaux_disposition()
for _i, _r in enumerate(RES_RECTS):
    globals()["rect_res_%d" % _i] = _r                                   # pour la navigation à la manette / au clavier


def _ouvrir_lien(url):
    """Ouvre une page dans le navigateur (le jeu reste ouvert derrière)."""
    try:
        import platform as _pfl
        _pfl.window.open(url, "_blank")
        return
    except Exception:
        pass
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass


def _ouvrir_confidentialite():
    """Ouvre la page de confidentialité du jeu (confidentialite.html, à côté du jeu sur le site)."""
    if not IS_WEB:
        return
    try:
        import platform as _pfc
        _pfc.window.eval("window.open(new URL('confidentialite.html', location.href).href, '_blank')")
    except Exception:
        pass


def _res_logo_youtube(cx, cy, s):
    w, h = int(s * 2.2), int(s * 1.55)
    pygame.draw.rect(ecran, (255, 0, 0), (cx - w // 2, cy - h // 2, w, h), border_radius=int(h * 0.32))
    pygame.draw.polygon(ecran, (255, 255, 255), [(cx - s * 0.28, cy - s * 0.45), (cx - s * 0.28, cy + s * 0.45), (cx + s * 0.52, cy)])


def _res_logo_facebook(cx, cy, s):
    r = int(s * 1.25)
    cle = ("fb", r)
    surf = _RES_CACHE.get(cle)
    if surf is None:                                                     # le « f » est coupé par le cercle, comme le vrai logo
        surf = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
        pygame.draw.circle(surf, (24, 119, 242), (r, r), r)
        t = pygame.font.SysFont(None, int(r * 2.5), bold=True).render("f", True, (255, 255, 255))
        surf.blit(t, (r - t.get_width() // 2 + int(r * 0.1), 2 * r - int(t.get_height() * 0.86)))
        masque = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
        pygame.draw.circle(masque, (255, 255, 255, 255), (r, r), r)
        surf.blit(masque, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        _RES_CACHE[cle] = surf
    ecran.blit(surf, (cx - r, cy - r))


def _res_logo_tiktok(cx, cy, s):
    def note(couleur, ox, oy):
        x, y = cx + ox, cy + oy
        pygame.draw.circle(ecran, couleur, (int(x - s * 0.3), int(y + s * 0.5)), int(s * 0.42))
        pygame.draw.line(ecran, couleur, (int(x + s * 0.06), int(y + s * 0.5)), (int(x + s * 0.06), int(y - s * 0.75)), max(3, int(s * 0.3)))
        pygame.draw.lines(ecran, couleur, False, [(int(x + s * 0.06), int(y - s * 0.75)), (int(x + s * 0.32), int(y - s * 0.5)), (int(x + s * 0.62), int(y - s * 0.4))], max(3, int(s * 0.28)))
    note((37, 244, 238), -1.6, -1.2)
    note((254, 44, 85), 1.6, 1.2)
    note((255, 255, 255), 0, 0)


def _res_logo_instagram(cx, cy, s):
    t = int(s * 2.1)
    cle = ("ig", t)
    surf = _RES_CACHE.get(cle)
    if surf is None:
        stops = [(0.0, (254, 218, 119)), (0.25, (250, 126, 30)), (0.5, (214, 41, 118)), (0.75, (150, 47, 191)), (1.0, (79, 91, 213))]
        surf = pygame.Surface((t, t), pygame.SRCALPHA)
        for y in range(t):
            for x in range(t):
                k = (x + (t - 1 - y)) / float(2 * t - 2)
                for j in range(len(stops) - 1):
                    if k <= stops[j + 1][0]:
                        a = (k - stops[j][0]) / (stops[j + 1][0] - stops[j][0])
                        c0, c1 = stops[j][1], stops[j + 1][1]
                        surf.set_at((x, y), (int(c0[0] + (c1[0] - c0[0]) * a), int(c0[1] + (c1[1] - c0[1]) * a), int(c0[2] + (c1[2] - c0[2]) * a), 255))
                        break
        masque = pygame.Surface((t, t), pygame.SRCALPHA)
        pygame.draw.rect(masque, (255, 255, 255, 255), (0, 0, t, t), border_radius=int(t * 0.28))
        surf.blit(masque, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        _RES_CACHE[cle] = surf
    ecran.blit(surf, (cx - t // 2, cy - t // 2))
    e = max(2, int(t * 0.075))
    pygame.draw.rect(ecran, (255, 255, 255), (cx - int(t * 0.34), cy - int(t * 0.34), int(t * 0.68), int(t * 0.68)), e, border_radius=int(t * 0.2))
    pygame.draw.circle(ecran, (255, 255, 255), (cx, cy), int(t * 0.17), e)
    pygame.draw.circle(ecran, (255, 255, 255), (cx + int(t * 0.2), cy - int(t * 0.2)), max(2, int(t * 0.05)))


def _res_icone_confidentialite(cx, cy, s):
    col = BLEU_CYBER
    pts = [(cx - s * 0.95, cy - s * 0.9), (cx + s * 0.95, cy - s * 0.9), (cx + s * 0.95, cy + s * 0.1), (cx, cy + s * 1.05), (cx - s * 0.95, cy + s * 0.1)]
    pygame.draw.polygon(ecran, col, pts, 3)
    bw, bh = max(8, int(s * 0.85)), max(6, int(s * 0.62))
    bx, by = cx - bw // 2, cy - int(s * 0.12)
    pygame.draw.rect(ecran, col, (bx, by, bw, bh), border_radius=2)                                    # cadenas : corps
    pygame.draw.arc(ecran, col, (bx + 2, by - int(s * 0.62), bw - 4, int(s * 0.95)), 0, math.pi, 2)    # cadenas : anse
    pygame.draw.line(ecran, col, (bx + 2, by - int(s * 0.15)), (bx + 2, by), 2)
    pygame.draw.line(ecran, col, (bx + bw - 3, by - int(s * 0.15)), (bx + bw - 3, by), 2)


def dessiner_reseaux():
    """Texte discret + logos des réseaux officiels + bouclier de confidentialité, en bas à gauche du menu."""
    t = rendu_texte(police_petite, "Suivez-nous sur...", True, (140, 150, 185))
    r0 = RES_RECTS[0]
    ecran.blit(t, (r0.x + 2, r0.y - t.get_height() - 8))
    for i, r in enumerate(RES_RECTS):
        cx, cy = r.center
        rad = r.width // 2
        s = rad * 0.62
        pygame.draw.circle(ecran, (14, 16, 30), (cx, cy), rad)
        if i == 0:
            _res_logo_youtube(cx, cy, s)
        elif i == 1:
            _res_logo_facebook(cx, cy, s)
        elif i == 2:
            _res_logo_tiktok(cx, cy, s)
        elif i == 3:
            _res_logo_instagram(cx, cy, s)
        else:
            _res_icone_confidentialite(cx, cy, s)
        pygame.draw.circle(ecran, (70, 80, 120), (cx, cy), rad, 2)


def _reseaux_clic(x, y):
    """Vrai si le clic était sur une icône (et ouvre la page correspondante)."""
    for i, r in enumerate(RES_RECTS):
        if r.inflate(10, 10).collidepoint(x, y):
            if i < len(RESEAUX_LIENS):
                _ouvrir_lien(RESEAUX_LIENS[i][1])
            else:
                _ouvrir_confidentialite()
            return True
    return False


def dessiner_marque(y_haut):
    """Signature du créateur (écrans hors jeu)."""
    l1 = rendu_texte(police_jeu, "FLEX CYBERPUNK", True, BLEU_CYBER)
    l2 = rendu_texte(police_petite, "Développé par FlexPlay", True, BLANC_NEON)
    l3 = rendu_texte(police_petite, "© 2026 FlexPlay", True, (150, 160, 195))
    cx = LARGEUR // 2
    ecran.blit(obtenir_voile(320, 84, (5, 6, 16, 150)), (cx - 160, y_haut - 6))
    ecran.blit(l1, (cx - l1.get_width() // 2, y_haut))
    ecran.blit(l2, (cx - l2.get_width() // 2, y_haut + 30))
    ecran.blit(l3, (cx - l3.get_width() // 2, y_haut + 50))


_tuile_ville_floue = None


def _lisser(surf, taille):
    try:
        return pygame.transform.smoothscale(surf, taille)
    except Exception:
        return pygame.transform.scale(surf, taille)


def obtenir_tuile_ville_floue():
    """Version floutée et assombrie de la ville : le décor paraît lointain, le labyrinthe reste net (profondeur de champ)."""
    global _tuile_ville_floue, _tuile_ville
    if _tuile_ville_floue is None:
        if _tuile_ville is None:
            _tuile_ville = construire_tuile_ville()
        T = TUILE_VILLE
        pt = max(8, T // 5)
        petite = _lisser(_tuile_ville, (pt, pt))
        mosaique = pygame.Surface((pt * 3, pt * 3))
        for i in range(3):
            for j in range(3):
                mosaique.blit(petite, (i * pt, j * pt))
        flou = _lisser(mosaique, (T * 3, T * 3))
        res = pygame.Surface((T, T))
        res.blit(flou, (0, 0), (T, T, T, T))
        res.fill((165, 165, 185), special_flags=pygame.BLEND_RGB_MULT)
        _tuile_ville_floue = res.convert()
    return _tuile_ville_floue


_cache_ombres = {}


def dessiner_ombre(cx, cy, w, h):
    """Ombre douce (ellipse dégradée pré-calculée) sous un personnage."""
    cle = (w, h)
    s = _cache_ombres.get(cle)
    if s is None:
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(8):
            r = i * 0.09
            DRAW.ellipse(s, (0, 0, 0, 16 + i * 11),
                         (int(w * r / 2), int(h * r / 2), max(2, int(w * (1 - r))), max(2, int(h * (1 - r)))))
        s = s.convert_alpha()
        _cache_ombres[cle] = s
    ecran.blit(s, (int(cx - w // 2), int(cy - h // 2)))


# 4. GÉNÉRATION PROCÉDURALE DE LABYRINTHE (mode infini)
def generer_labyrinthe(largeur_cellules, hauteur_cellules):
    lignes = hauteur_cellules * 2 + 1
    colonnes = largeur_cellules * 2 + 1
    grille = [[1] * colonnes for _ in range(lignes)]

    def voisins_cellule(r, c):
        candidats = []
        for dr, dc in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
            nr, nc = r + dr, c + dc
            if 0 < nr < lignes - 1 and 0 < nc < colonnes - 1:
                candidats.append((nr, nc))
        random.shuffle(candidats)
        return candidats

    grille[1][1] = 0
    pile = [(1, 1)]
    while pile:
        r, c = pile[-1]
        suivants = [(nr, nc) for nr, nc in voisins_cellule(r, c) if grille[nr][nc] == 1]
        if suivants:
            nr, nc = suivants[0]
            grille[(r + nr) // 2][(c + nc) // 2] = 0
            grille[nr][nc] = 0
            pile.append((nr, nc))
        else:
            pile.pop()
    return grille


def cellule_la_plus_eloignee(grille, depart):
    lignes, colonnes = len(grille), len(grille[0])
    distances = {depart: 0}
    file = [depart]
    while file:
        r, c = file.pop(0)
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < lignes and 0 <= nc < colonnes and grille[nr][nc] == 0 and (nr, nc) not in distances:
                distances[(nr, nc)] = distances[(r, c)] + 1
                file.append((nr, nc))
    plus_loin = max(distances, key=distances.get)
    return plus_loin, distances


def trouver_position_core(carte):
    for r, ligne in enumerate(carte):
        for c, val in enumerate(ligne):
            if val == 2:
                return r, c
    return 1, 1


# Rythme de difficulté : des missions dures suivies de missions de repos, et une montée plus douce.
# La position dans chaque groupe de 5 missions donne l'intensité (la 5e est le boss).
RYTHME_DIFFICULTE = (0.45,   # après un boss : vrai repos
                     1.00,   # difficile
                     0.65,   # facile
                     0.85,   # soutenue
                     1.00)   # boss


def difficulte_mission(niveau):
    """Niveau de difficulté réel (labyrinthe, drones, vitesse) pour la mission d'indice « niveau » (0 = mission 1)."""
    if niveau < 5 or MP["actif"]:                  # les 5 premières et la salle en ligne ne changent pas
        return niveau
    base = min(18.0, 4 + (niveau - 4) * 0.5)       # montée deux fois plus lente, puis plafond
    return int(round(base * RYTHME_DIFFICULTE[niveau % 5]))


def calcul_delais_spawn(niveau):
    niveau = difficulte_mission(niveau)
    delai_min = max(15, 90 - niveau * 3)
    delai_max = max(30, 180 - niveau * 5)
    return delai_min, delai_max


def position_spawn_ennemi(carte):
    colonnes, lignes = len(carte[0]), len(carte)
    largeur_px, hauteur_px = colonnes * TAILLE_CASE, lignes * TAILLE_CASE
    x = random.randint(int(largeur_px * 0.3), max(int(largeur_px * 0.3) + 50, largeur_px - 100))
    y = random.randint(100, max(150, hauteur_px - 100))
    return x, y


DUREE_MISSION_FRAMES = 130 * 60  
NIVEAU_APPARITION_POTIONS = 8  
BONUS_POTION_FRAMES = 5 * 60
TEMPS_MAX_FRAMES = 99 * 60


def position_spawn_potion(carte):
    cellules_libres = [(r, c) for r, ligne in enumerate(carte) for c, val in enumerate(ligne) if val == 0]
    r, c = random.choice(cellules_libres)
    return c * TAILLE_CASE + TAILLE_CASE / 2, r * TAILLE_CASE + TAILLE_CASE / 2


CHEMIN_PROGRESSION = chemin_donnees("progression_flex.json")


def _test_tuto():
    """Mode test : un fichier test_tuto.txt à côté de main.py fait repartir à la mission 1, sans toucher à la sauvegarde."""
    return not IS_WEB and os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_tuto.txt"))


def charger_progression():
    if _test_tuto():
        return 0
    d, statut = lire_json_signe(CHEMIN_PROGRESSION)
    if statut == "altere":
        signaler_sauvegarde_alteree()
        return 0
    if d is None:
        return 0
    try:
        return max(0, int(d.get("niveau", 0)))
    except Exception as e:
        print(f"⚠️ Progression illisible : {e}")
        return 0


def sauvegarder_progression(niveau):
    if _test_tuto():
        return                      # mode test : on n'écrase pas la vraie progression
    try:
        ecrire_json_signe(CHEMIN_PROGRESSION, {"niveau": niveau})
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder la progression : {e}")


# ==================== EXTENSION : MODE DEVIL ====================
# Mode à part, façon « troll » : missions infinies, SANS drones, SANS boss, SANS chrono, SANS pouvoirs,
# avec des pièges imprévisibles : décryptage qui retombe à 99 %, clé qui s'enfuit, sol qui disparaît, fausses portes.
# Chaque mission est TOUJOURS la même (graine fixe) : le piège est injuste la 1re fois, mais on peut le mémoriser.
# Décor : une salle 30 x 18 cases (image salle_devil.png étirée dessus). Sauvegarde séparée (progression_devil.json).
# Sons : ambiance_devil en boucle pendant les missions, victoire_devil / defaite_devil à chaque issue (.ogg sur Online).
CHEMIN_DEVIL = chemin_donnees("progression_devil.json")
DEVIL_COLONNES, DEVIL_LIGNES, DEVIL_BORD = 30, 18, 2        # salle : 30 x 18 cases, murs de 2 cases (comme sur l'image)
DEVIL_CHUTE_MS = 750            # durée de la chute dans le vide avant la défaite
DEVIL_RELANCE_MS = 650          # délai avant le redémarrage automatique (après une chute)
DEVIL_RELANCE_MORT_MS = 900     # idem pour les autres morts
DEVIL = {"actif": False, "max": 0, "morts": 0, "morts_total": 0, "niveau_courant": -1,
         "trous": set(), "effondres": set(), "chute": None, "resets": 0, "gel": 0, "tp": 0,
         "sorties": [], "idx_sortie": 0, "rng": random.Random(1), "props": [],
         "relance_t": None, "musique": False, "musique_ko": False, "duck_fin": None, "stat_open": False, "stat_lose_t": -99999}
DEVIL_STAT_LOSE_MS = 10000      # statistiques : au plus 1 défaite envoyée toutes les 10 s (les morts s'enchaînent, on protège le quota Firebase)
DEVIL_COULEURS = [(255, 40, 70), (160, 70, 255), (255, 0, 180), (255, 140, 40)]


def devil_charger():
    """Retourne (mission atteinte, total des morts) depuis la sauvegarde signée du mode Devil."""
    d, statut = lire_json_signe(CHEMIN_DEVIL)
    if statut == "altere":
        signaler_sauvegarde_alteree()
        return 0, 0
    if d is None:
        return 0, 0
    try:
        return max(0, int(d.get("niveau", 0))), max(0, int(d.get("morts", 0)))
    except Exception as e:
        print(f"⚠️ Sauvegarde Devil illisible : {e}")
        return 0, 0


def devil_sauvegarder():
    try:
        ecrire_json_signe(CHEMIN_DEVIL, {"niveau": DEVIL["max"], "morts": DEVIL["morts_total"]})
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder le mode Devil : {e}")


def _devil_types(niveau):
    """Pièges actifs sur une mission : un par mission au début (appris un à un), puis des combinaisons de plus en plus vicieuses."""
    base = ["hack", "core", "fausse", "sol"]
    if niveau < 4:
        return [base[niveau]]
    r = random.Random(niveau * 977 + 5)
    return r.sample(base, min(4, 2 + (niveau - 4) // 4))


def _devil_bfs(grille, depart, bloques=()):
    """Cases atteignables depuis `depart` (sans traverser les murs, les portes ni les cases `bloques`)."""
    vu, file, i = {depart}, [depart], 0
    while i < len(file):
        r, c = file[i]
        i += 1
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            n = (r + dr, c + dc)
            if n not in vu and n not in bloques and 0 <= n[0] < len(grille) and 0 <= n[1] < len(grille[0]) and grille[n[0]][n[1]] in (0, 2):
                vu.add(n)
                file.append(n)
    return vu


def _devil_interieur(porte, lignes, colonnes):
    """Case de la salle située juste devant une porte (les portes sont sur la rangée intérieure des murs)."""
    r, c = porte
    if r == DEVIL_BORD - 1:
        return (r + 1, c)
    if r == lignes - DEVIL_BORD:
        return (r - 1, c)
    if c == DEVIL_BORD - 1:
        return (r, c + 1)
    return (r, c - 1)


def devil_generer_niveau(niveau):
    """Une SALLE de 30 x 18 cases : murs de 2 cases, caisses d'angle (dessinées sur l'image), mobilier qui sert d'obstacles,
    une clé à trouver, une porte à atteindre."""
    graine = 7919 * (niveau + 1) + 4242
    for tentative in range(60):
        rng = random.Random(graine + tentative * 7919)          # 1re tentative = disposition normale ; sinon on en retire une autre
        colonnes, lignes, B = DEVIL_COLONNES, DEVIL_LIGNES, DEVIL_BORD
        grille = [[1] * colonnes for _ in range(lignes)]
        for r in range(B, lignes - B):
            for c in range(B, colonnes - B):
                grille[r][c] = 0
        depart = (lignes // 2, B)

        props = []
        for r, c in ((B, B), (B, colonnes - B - 2), (lignes - B - 2, B), (lignes - B - 2, colonnes - B - 2)):
            for i in range(2):                                  # les 4 grosses caisses d'angle de l'image
                for j in range(2):
                    grille[r + i][c + j] = 1
            props.append((r, c, 2, 2, "coin", 0))

        nb_obstacles, posees = min(8 + niveau * 2, 36), 0       # mobilier : de plus en plus nombreux
        for _ in range(nb_obstacles * 10):
            if posees >= nb_obstacles:
                break
            h, w = rng.choice([(1, 1), (1, 1), (1, 2), (2, 1), (2, 2), (1, 3), (3, 1)])
            r, c = rng.randint(B, lignes - B - h), rng.randint(B + 2, colonnes - B - w)
            cases = [(r + i, c + j) for i in range(h) for j in range(w)]
            if not all(grille[a][b] == 0 and abs(a - depart[0]) + abs(b - depart[1]) >= 3 for a, b in cases):
                continue
            if (h, w) == (1, 1):
                genre = rng.choice(["caisse", "baril", "chaise", "caisse"])
            elif (h, w) in ((1, 2), (2, 1)):
                genre = "banc"
            elif (h, w) == (2, 2):
                genre = "clim"
            else:
                genre = rng.choice(["etagere", "banc"])
            for a, b in cases:
                grille[a][b] = 1
            props.append((r, c, h, w, genre, rng.randrange(4)))
            posees += 1
        libres = _devil_bfs(grille, depart)
        for r in range(B, lignes - B):                          # poches fermées : on les bouche
            for c in range(B, colonnes - B):
                if grille[r][c] == 0 and (r, c) not in libres:
                    grille[r][c] = 1
                    props.append((r, c, 1, 1, "caisse", rng.randrange(4)))

        types = _devil_types(niveau)
        resets = min(1 + niveau // 10, 3) if "hack" in types else 0
        nb_tp = min(1 + niveau // 8, 3) if "core" in types else 0
        nb_fausses = min(1 + niveau // 9, 3) if "fausse" in types else 0
        nb_sols = min(2 + niveau // 2, 10) if "sol" in types else 0

        # emplacements de portes : rangée intérieure des murs, avec une case libre juste devant
        emplacements = []
        for c in range(B + 1, colonnes - B - 1):
            emplacements += [(B - 1, c), (lignes - B, c)]
        for r in range(B + 1, lignes - B - 1):
            emplacements.append((r, colonnes - B))
            if abs(r - depart[0]) > 2:
                emplacements.append((r, B - 1))
        emplacements = [p for p in emplacements if _devil_interieur(p, lignes, colonnes) in libres]
        droite = [p for p in emplacements if p[1] == colonnes - B]
        if not droite:
            continue                                        # mur de droite bouché par le mobilier : nouvelle disposition
        premiere = rng.choice(sorted(droite))                   # la porte « évidente », à droite
        devant0 = _devil_interieur(premiere, lignes, colonnes)

        def _loin(p, q):                                        # hors de vue l'un de l'autre (la caméra suit le joueur)
            return abs(p[1] - q[1]) >= 11 or abs(p[0] - q[0]) >= 6
        cands = sorted(p for p in libres if _loin(p, depart) and _loin(p, devant0))
        if not cands:
            cands = sorted(p for p in libres if abs(p[0] - depart[0]) + abs(p[1] - depart[1]) >= 5)
        if droite and cands:                                # une porte à droite et une clé possibles : disposition valide
            break
    cle = rng.choice(cands)

    sorties = [premiere]
    if nb_fausses:                                          # fausses portes, puis la vraie, cachée loin d'elles
        def _dist(p, q):
            return abs(p[0] - q[0]) + abs(p[1] - q[1])
        for _ in range(nb_fausses):
            reste = [p for p in sorted(emplacements) if p not in sorties and all(_dist(p, q) >= 10 for q in sorties)]
            if len(sorties) < nb_fausses and reste:
                sorties.append(rng.choice(reste))
        reste = sorted((p for p in emplacements if p not in sorties), key=lambda p: -min(_dist(p, q) for q in sorties))
        sorties.append(rng.choice(reste[:max(1, len(reste) // 4)]) if reste else premiere)
        sorties = list(dict.fromkeys(sorties))
    devants = {_devil_interieur(p, lignes, colonnes) for p in sorties}

    trous = []                                              # sol qui disparaît : salle ouverte, donc toujours contournable
    if nb_sols:
        a, b = cle, devant0

        def _vers_segment(p):
            dx, dy = b[1] - a[1], b[0] - a[0]
            t = max(0.0, min(1.0, ((p[1] - a[1]) * dx + (p[0] - a[0]) * dy) / float(dx * dx + dy * dy or 1)))
            return math.hypot(p[1] - (a[1] + t * dx), p[0] - (a[0] + t * dy))
        cands = [p for p in sorted(libres) if abs(p[0] - depart[0]) + abs(p[1] - depart[1]) > 3 and abs(p[0] - cle[0]) + abs(p[1] - cle[1]) > 2
                 and p not in devants and grille[p[0]][p[1]] == 0]
        cands.sort(key=_vers_segment)                       # les pièges se placent surtout sur le trajet clé -> porte
        pool = cands[:max(nb_sols * 3, len(cands) // 6)]
        rng.shuffle(pool)
        for p in pool:
            if len(trous) >= nb_sols:
                break
            if any(abs(p[0] - q[0]) + abs(p[1] - q[1]) < 3 for q in trous):
                continue
            ok = _devil_bfs(grille, depart, set(trous) | {p})
            if cle in ok and all(d in ok for d in devants):
                trous.append(p)

    grille[cle[0]][cle[1]] = 2
    grille[sorties[0][0]][sorties[0][1]] = 3                # seule la 1re porte est visible : la vraie est cachée dans un mur

    if DEVIL["niveau_courant"] != niveau:
        DEVIL["morts"] = 0
    DEVIL.update(niveau_courant=niveau, trous=set(trous), effondres=set(), chute=None, resets=resets, gel=0, tp=nb_tp,
                 sorties=sorties, idx_sortie=0, rng=random.Random(graine + 99), props=props, relance_t=None)
    _devil_fond_pour(colonnes * TAILLE_CASE, lignes * TAILLE_CASE)        # image + décor préparés ici (écran de chargement)

    cycle = niveau // len(NOMS)
    suffixe = f" [CYCLE {cycle + 1}]" if cycle > 0 else ""
    return {"carte": grille, "couleur_mur": DEVIL_COULEURS[niveau % len(DEVIL_COULEURS)],
            "nom": f"MISSION {niveau + 1:02d} : {NOMS[niveau % len(NOMS)]}{suffixe}",
            "nb_ennemis": 0, "vitesse_ennemis": 1.0, "depart": depart, "est_boss": False,
            "core_cell": cle, "sortie_cell": sorties[0]}


def _niv_max():
    """Mission la plus avancée du mode actif (Devil ou solo) : sert à l'écran des missions."""
    return DEVIL["max"] if DEVIL["actif"] else niveau_max_atteint


def devil_ouvrir():
    """Clic sur l'icône DEVIL : charge la sauvegarde du mode, puis on affiche la ligne des missions (comme le solo)."""
    n, m = devil_charger()
    DEVIL["max"], DEVIL["morts_total"], DEVIL["niveau_courant"] = n, m, -1
    DEVIL["actif"] = True
    if not DEVIL["stat_open"]:
        DEVIL["stat_open"] = True
        _stat("devil_open", n)                              # stats : le joueur a ouvert le mode (lvl = mission atteinte)


def devil_lancer(idx):
    reinitialiser_partie(False, niveau_cible=idx)
    _stat("devil_start", idx)                               # stats : mission lancée depuis la ligne des missions


def _devil_teleporter_core():
    global pos_core_x, pos_core_y
    r0, c0 = niveau_data["core_cell"]
    interdits = set(DEVIL["sorties"]) | DEVIL["trous"] | DEVIL["effondres"] | {tuple(niveau_data["depart"]), (r0, c0)}
    atteignables = _devil_bfs(CARTE, tuple(niveau_data["depart"]), DEVIL["trous"] | DEVIL["effondres"])
    libres = [(r, c) for r, ligne in enumerate(CARTE) for c, v in enumerate(ligne) if v == 0 and (r, c) not in interdits and (r, c) in atteignables]
    loin = [p for p in libres if math.hypot(p[0] - r0, p[1] - c0) >= 7]
    if not loin:
        loin = sorted(libres, key=lambda p: -math.hypot(p[0] - r0, p[1] - c0))[:10]
    if not loin:
        return
    loin.sort()
    r1, c1 = DEVIL["rng"].choice(loin)
    CARTE[r0][c0] = 0
    CARTE[r1][c1] = 2
    niveau_data["core_cell"] = (r1, c1)
    pos_core_x, pos_core_y = c1 * TAILLE_CASE + TAILLE_CASE / 2, r1 * TAILLE_CASE + TAILLE_CASE / 2
    DEVIL["tp"] -= 1
    creer_explosion(c0 * TAILLE_CASE + TAILLE_CASE / 2, r0 * TAILLE_CASE + TAILLE_CASE / 2, VIOLET_CYBER, 34, 8.0, 8.0)
    creer_explosion(pos_core_x, pos_core_y, VIOLET_CYBER, 20, 5.0, 0.0)
    if SON_ACTIF:
        son_echec.play()


def _devil_fausse_sortie(cy, cx):
    global pos_sortie_x, pos_sortie_y, joueur_x, joueur_y
    ir, ic = _devil_interieur((cy, cx), len(CARTE), len(CARTE[0]))
    joueur_x, joueur_y = ic * TAILLE_CASE + TAILLE_CASE / 2, ir * TAILLE_CASE + TAILLE_CASE / 2   # le joueur est repoussé dans la salle
    CARTE[cy][cx] = 1                                       # la fausse porte disparaît : le mur se referme
    DEVIL["idx_sortie"] += 1
    nr, nc = DEVIL["sorties"][DEVIL["idx_sortie"]]
    CARTE[nr][nc] = 3
    niveau_data["sortie_cell"] = (nr, nc)
    pos_sortie_x, pos_sortie_y = nc * TAILLE_CASE + TAILLE_CASE / 2, nr * TAILLE_CASE + TAILLE_CASE / 2
    creer_explosion(cx * TAILLE_CASE + TAILLE_CASE / 2, cy * TAILLE_CASE + TAILLE_CASE / 2, ROUGE_ALERTE, 34, 8.0, 9.0)
    creer_explosion(pos_sortie_x, pos_sortie_y, VERT_FLUO, 20, 5.0, 0.0)
    if SON_ACTIF:
        son_echec.play()


def devil_pas(cx, cy):
    """Un pas de logique du mode Devil (appelé à la place du bloc hack/sortie du solo)."""
    global jauge_hack, hack_reussi, partie_gagnee, partie_perdue, message_defaite, joueur_x, joueur_y
    now = pygame.time.get_ticks()
    if DEVIL["chute"] is not None:                          # le joueur tombe : plus rien ne bouge, puis défaite
        if now - DEVIL["chute"]["t0"] >= DEVIL_CHUTE_MS and not partie_perdue:
            partie_perdue = True
            message_defaite = ""
        return
    if not (0 <= cx < len(CARTE[0]) and 0 <= cy < len(CARTE)) or _collision_reelle(joueur_x, joueur_y):
        dr, dc = niveau_data["depart"]                      # sécurité : jamais coincé dans un mur
        joueur_x, joueur_y = dc * TAILLE_CASE + TAILLE_CASE / 2, dr * TAILLE_CASE + TAILLE_CASE / 2
        return

    if (cy, cx) in DEVIL["trous"]:                          # PIÈGE : le sol disparaît
        DEVIL["trous"].discard((cy, cx))
        DEVIL["effondres"].add((cy, cx))
        DEVIL["chute"] = {"t0": now}
        creer_explosion(cx * TAILLE_CASE + TAILLE_CASE / 2, cy * TAILLE_CASE + TAILLE_CASE / 2, (110, 70, 170), 30, 6.0, 7.0)
        return

    if DEVIL["tp"] > 0 and not hack_reussi and math.hypot(joueur_x - pos_core_x, joueur_y - pos_core_y) < TAILLE_CASE * 2.2:
        _devil_teleporter_core()                            # PIÈGE : la clé s'enfuit quand on s'approche
        jauge_hack = 0.0
        return

    if DEVIL["gel"] > 0 and not hack_reussi:                # PIÈGE : le hack se bloque à 99 % puis retombe à 0
        DEVIL["gel"] -= 1
        jauge_hack = 99.0
        if DEVIL["gel"] == 0:
            jauge_hack = 0.0
            DEVIL["resets"] -= 1
            creer_explosion(joueur_x, joueur_y, ROSE_SYNTH, 30, 7.0, 9.0)
            if SON_ACTIF:
                son_echec.play()
    elif CARTE[cy][cx] == 2 and not hack_reussi:
        jauge_hack = min(jauge_hack + 0.7 * _hack(), 100.0)
        if DEVIL["resets"] > 0 and jauge_hack >= 99.0:
            jauge_hack, DEVIL["gel"] = 99.0, 40
        elif jauge_hack >= 100.0:
            hack_reussi = True
    elif not hack_reussi:
        jauge_hack = max(jauge_hack - 0.3, 0.0)

    if CARTE[cy][cx] == 3 and hack_reussi and not partie_gagnee:
        if DEVIL["idx_sortie"] < len(DEVIL["sorties"]) - 1:
            _devil_fausse_sortie(cy, cx)                    # PIÈGE : fausse porte, la vraie est cachée ailleurs
        else:
            partie_gagnee = True


# ---------------------------------------------------------------- sons
def _devil_volume_musique(facteur=1.0):
    try:
        vm = PARAMS["vol_musique"] / 10.0
        pygame.mixer.music.set_volume(vm * facteur)
        if vm <= 0:
            pygame.mixer.music.pause()                      # musique coupée dans les réglages
        else:
            pygame.mixer.music.unpause()
    except Exception as e:
        print(f"⚠️ Volume musique Devil : {e}")


def devil_musique(actif):
    """Ambiance Devil en boucle pendant les missions ; la musique normale du jeu revient en quittant le mode."""
    try:
        if actif:
            if noel_actif() and _NOEL["dispo"]:             # Noël : la même playlist que dans le solo continue
                if not _NOEL["joue"]:
                    musique_demarrer()
            else:
                pygame.mixer.music.load(_asset("ambiance_devil.ogg" if IS_WEB else "ambiance_devil.mp3"))
                pygame.mixer.music.play(-1)
            DEVIL["musique"] = True
            _devil_volume_musique()
        else:
            DEVIL["musique"], DEVIL["duck_fin"] = False, None
            if MUSIQUE_ACTIVE:
                if noel_actif() and _NOEL["dispo"]:         # Noël : la playlist continue sans interruption
                    if musique_lancee and not _NOEL["joue"]:
                        musique_demarrer()
                else:
                    pygame.mixer.music.load(_asset("musique_ambiance.ogg" if IS_WEB else "musique_ambiance.mp3"))
                    if musique_lancee:
                        pygame.mixer.music.play(-1)
                appliquer_audio()
            else:
                pygame.mixer.music.stop()
    except Exception as e:
        print(f"⚠️ Musique Devil : {e}")
        DEVIL["musique_ko"] = bool(actif)
        DEVIL["musique"] = False


_DEVIL_SONS = {"essai": False, "victoire": None, "defaite": None}


def _devil_jingle(nom):
    """Jingle de fin (victoire_devil / defaite_devil) ; la musique baisse le temps qu'il joue."""
    if not SON_ACTIF:
        return
    try:
        if not _DEVIL_SONS["essai"]:
            _DEVIL_SONS["essai"] = True
            for cle in ("victoire", "defaite"):
                try:
                    _DEVIL_SONS[cle] = pygame.mixer.Sound(_asset(cle + "_devil." + ("ogg" if IS_WEB else "mp3")))
                except Exception as e:
                    print(f"⚠️ Son Devil indisponible ({cle}) : {e}")
        s = _DEVIL_SONS[nom]
        if s is None:
            return
        s.set_volume(min(1.0, 0.9 * PARAMS["vol_effets"] / 10.0))
        s.play()
        if DEVIL["musique"]:
            _devil_volume_musique(0.2)
            DEVIL["duck_fin"] = pygame.time.get_ticks() + int(s.get_length() * 1000) + 200
    except Exception as e:
        print(f"⚠️ Jingle Devil : {e}")


def devil_mort():
    DEVIL["morts"] += 1
    DEVIL["morts_total"] += 1
    devil_sauvegarder()
    if DEVIL["chute"] is None:
        creer_explosion(joueur_x, joueur_y, ROUGE_ALERTE, 46, 9.0, 12.0)
    maintenant = pygame.time.get_ticks()
    DEVIL["relance_t"] = maintenant + (DEVIL_RELANCE_MS if DEVIL["chute"] is not None else DEVIL_RELANCE_MORT_MS)
    if maintenant - DEVIL["stat_lose_t"] >= DEVIL_STAT_LOSE_MS:
        DEVIL["stat_lose_t"] = maintenant
        _stat("devil_lose", niveau_actuel)                  # stats : défaite (le total exact des morts est dans progression_devil.json)
    _devil_jingle("defaite")


def devil_victoire():
    FIN["t0"] = pygame.time.get_ticks()
    if niveau_actuel + 1 > DEVIL["max"]:
        DEVIL["max"] = niveau_actuel + 1                    # la mission suivante est débloquée dès la victoire
    devil_sauvegarder()
    _stat("devil_win", niveau_actuel)                       # stats : mission réussie
    _devil_jingle("victoire")


def devil_hook():
    """Appelé à chaque image en mission : ambiance, fin de la sourdine, redémarrage automatique après une mort."""
    now = pygame.time.get_ticks()
    if not DEVIL["musique"] and not DEVIL["musique_ko"]:
        devil_musique(True)
    if DEVIL["duck_fin"] is not None and now >= DEVIL["duck_fin"]:
        DEVIL["duck_fin"] = None
        _devil_volume_musique()
    if DEVIL["relance_t"] is not None and partie_perdue and now >= DEVIL["relance_t"]:
        DEVIL["relance_t"] = None
        reinitialiser_partie(False)


# ---------------------------------------------------------------- décor
_DEVIL_TUILES = {}
_DEVIL_PROPS = {}
_DEVIL_FOND = {"img": None, "essai": False, "cache": None, "cle": None}


def _devil_tuile(nom):
    """Tuiles du décor, dessinées une seule fois (sol et murs de secours si l'image de salle est absente, portes)."""
    s = _DEVIL_TUILES.get(nom)
    if s is not None:
        return s
    T = TAILLE_CASE
    d = pygame.draw
    if nom in ("porte_fermee", "porte_ouverte"):            # une vraie porte coulissante en acier
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        d.rect(s, (52, 56, 66), (4, 2, 92, 96), border_radius=6)
        d.rect(s, (22, 24, 30), (10, 8, 80, 84), border_radius=4)
        if nom == "porte_fermee":
            d.rect(s, (104, 112, 126), (10, 8, 80, 84), border_radius=4)
            for y in (22, 40, 58, 76):
                d.line(s, (78, 86, 98), (14, y), (86, y), 2)
            for i in range(8):                              # bande de danger en bas du battant
                d.rect(s, (235, 190, 40) if i % 2 == 0 else (30, 30, 34), (10 + i * 10, 84, 10, 8))
            d.rect(s, (30, 32, 38), (60, 38, 22, 30), border_radius=3)
            d.circle(s, (255, 50, 60), (71, 48), 4)
            d.rect(s, (255, 50, 60), (30, 3, 40, 5), border_radius=2)
        else:
            d.rect(s, (104, 112, 126), (10, 8, 16, 84))
            d.rect(s, (30, 130, 90), (26, 8, 64, 84))
            d.rect(s, (90, 240, 170), (34, 14, 48, 72))
            d.rect(s, (60, 255, 140), (30, 3, 40, 5), border_radius=2)
        s = s.convert_alpha()
    else:
        s = pygame.Surface((T, T))
        if nom in ("solA", "solB"):
            s.fill((150, 152, 160) if nom == "solA" else (158, 160, 168))
            d.rect(s, (120, 122, 132), (0, 0, T, T), 1)
        elif nom == "mur":
            s.fill((58, 62, 72))
            d.rect(s, (40, 44, 52), (0, 0, T, T), 3)
            d.line(s, (84, 88, 100), (0, T // 2), (T, T // 2), 2)
        s = s.convert()
    _DEVIL_TUILES[nom] = s
    return s


def _devil_prop_surf(genre, h, w, var):
    """Mobilier vu de dessus (caisse, baril rouillé, chaise, banc, climatiseur abîmé, étagère rouillée), dessiné une seule fois."""
    cle = (genre, h, w, var)
    s = _DEVIL_PROPS.get(cle)
    if s is not None:
        return s
    T, d = TAILLE_CASE, pygame.draw
    W, H = w * T, h * T
    rouille, acier = (150, 70, 30), (74, 78, 88)
    s = pygame.Surface((W, H), pygame.SRCALPHA)
    if genre == "coin":                                     # grosse caisse d'angle (déjà sur l'image ; sert si l'image manque)
        d.rect(s, (46, 48, 56), (6, 6, W - 12, H - 12), border_radius=6)
        for k in range(5):
            d.line(s, (235, 190, 40), (14 + k * 40, H - 14), (14 + k * 40 + 70, 14), 6)
        d.rect(s, (20, 22, 26), (6, 6, W - 12, H - 12), 4, border_radius=6)
    elif genre == "caisse":
        d.rect(s, (0, 0, 0, 80), (12, 14, W - 14, H - 14), border_radius=6)
        d.rect(s, (112, 84, 52), (6, 6, W - 14, H - 14), border_radius=4)
        for i in range(1, 4):
            d.line(s, (82, 60, 36), (8, 6 + i * (H - 14) // 4), (W - 10, 6 + i * (H - 14) // 4), 2)
        d.rect(s, (66, 46, 28), (6, 6, W - 14, H - 14), 4, border_radius=4)
        d.line(s, (66, 46, 28), (10, 10), (W - 12, H - 12), 3)
        d.circle(s, rouille + (140,), (W // 3 + var * 6, H // 2), 13)
        d.circle(s, rouille + (110,), (W // 2 + 12, H // 3), 8)
    elif genre == "baril":
        d.ellipse(s, (0, 0, 0, 90), (14, 16, W - 18, H - 18))
        couleur = [(150, 64, 32), (70, 96, 124), (132, 56, 28), (96, 100, 60)][var]
        d.circle(s, couleur, (W // 2, H // 2), 40)
        d.circle(s, (couleur[0] // 2, couleur[1] // 2, couleur[2] // 2), (W // 2, H // 2), 40, 5)
        d.circle(s, (min(255, couleur[0] + 30), min(255, couleur[1] + 30), min(255, couleur[2] + 30)), (W // 2, H // 2), 26)
        d.circle(s, (couleur[0] // 2, couleur[1] // 2, couleur[2] // 2), (W // 2, H // 2), 26, 3)
        d.circle(s, rouille + (150,), (W // 2 + 14, H // 2 - 12), 9)
        d.circle(s, (30, 30, 34), (W // 2 - 8, H // 2 + 6), 5)
    elif genre == "chaise":
        c = pygame.Surface((W, H), pygame.SRCALPHA)
        d.rect(c, (0, 0, 0, 80), (22, 22, 60, 56), border_radius=8)
        d.rect(c, (70, 80, 112), (20, 28, 58, 52), border_radius=8)
        d.rect(c, (46, 52, 76), (20, 14, 58, 14), border_radius=5)
        for x, y in ((22, 78), (70, 78), (22, 30), (70, 30)):
            d.circle(c, (30, 30, 36), (x, y), 4)
        s = pygame.transform.rotate(c, 90 * var)
    elif genre in ("banc", "etagere"):
        L = max(W, H)
        c = pygame.Surface((L, T), pygame.SRCALPHA)
        d.rect(c, (0, 0, 0, 80), (12, 22, L - 14, 60), border_radius=6)
        if genre == "banc":
            d.rect(c, (128, 96, 62), (8, 24, L - 16, 50), border_radius=5)
            for x in range(8, L - 8, 26):
                d.line(c, (84, 58, 34), (x, 26), (x, 72), 2)
            d.rect(c, (70, 48, 30), (8, 24, L - 16, 50), 3, border_radius=5)
            d.rect(c, acier, (14, 72, 12, 14))
            d.rect(c, acier, (L - 26, 72, 12, 14))
            d.circle(c, rouille + (150,), (L // 2 + 10, 50), 9)
        else:
            d.rect(c, (74, 60, 52), (6, 14, L - 12, 72), border_radius=4)
            for x in range(6, L - 6, 50):
                d.line(c, (130, 66, 32), (x, 14), (x, 86), 4)
            d.line(c, (130, 66, 32), (6, 50), (L - 6, 50), 4)
            for i in range((L // T)):
                d.rect(c, (150, 120, 80), (14 + i * T + (var * 7) % 20, 22 + (i * 17 + var * 9) % 30, 40, 34))
            d.rect(c, (130, 66, 32), (6, 14, L - 12, 72), 4, border_radius=4)
        s = pygame.transform.rotate(c, 90) if h > w else c
    elif genre == "clim":                                   # climatiseur abîmé
        d.rect(s, (0, 0, 0, 90), (14, 16, W - 16, H - 16), border_radius=10)
        d.rect(s, (156, 160, 166), (8, 8, W - 16, H - 16), border_radius=10)
        d.rect(s, (66, 70, 78), (8, 8, W - 16, H - 16), 5, border_radius=10)
        d.circle(s, (40, 44, 52), (W // 2, H // 2), 62)
        d.circle(s, (90, 94, 100), (W // 2, H // 2), 62, 4)
        for k in range(6):
            a = math.radians(60 * k + 17 * var)
            d.line(s, (120, 124, 132), (W // 2, H // 2), (W // 2 + int(56 * math.cos(a)), H // 2 + int(56 * math.sin(a))), 6)
        d.circle(s, (90, 94, 100), (W // 2, H // 2), 11)
        d.polygon(s, (30, 30, 36), [(W - 70, 12), (W - 12, 12), (W - 12, 64), (W - 40, 40)])        # panneau arraché
        d.line(s, (36, 38, 44), (30, 24), (74, 80), 3)                                              # fissure
        d.polygon(s, rouille + (150,), [(20, H - 40), (80, H - 36), (70, H - 14), (22, H - 14)])
        d.rect(s, rouille + (120,), (W // 2 + 20, H - 50, 22, 36))
        d.circle(s, (255, 60, 60), (22, 22), 5)
    s = s.convert_alpha()
    _DEVIL_PROPS[cle] = s
    return s


def _devil_decorer(fond, niveau):
    """Petits détails d'ambiance sur le sol de la salle (taches, huile, rouille, fissures, câbles, papiers), toujours les mêmes pour une mission."""
    rng = random.Random(niveau * 131 + 17)
    T, B = TAILLE_CASE, DEVIL_BORD
    x0, y0, x1, y1 = B * T + 40, B * T + 40, (DEVIL_COLONNES - B) * T - 40, (DEVIL_LIGNES - B) * T - 40
    d = pygame.draw

    def poser(surf, x, y):
        fond.blit(surf, (x - surf.get_width() // 2, y - surf.get_height() // 2))

    for _ in range(16):                                     # taches sombres
        w, h = rng.randint(50, 150), rng.randint(40, 110)
        t = pygame.Surface((w, h), pygame.SRCALPHA)
        d.ellipse(t, (34, 34, 44, rng.randint(28, 60)), (0, 0, w, h))
        poser(t, rng.randint(x0, x1), rng.randint(y0, y1))
    for _ in range(7):                                      # flaques d'huile
        w, h = rng.randint(50, 110), rng.randint(36, 80)
        t = pygame.Surface((w, h), pygame.SRCALPHA)
        d.ellipse(t, (18, 18, 26, 120), (0, 0, w, h))
        d.ellipse(t, (150, 160, 190, 55), (w // 5, h // 5, w // 3, h // 4))
        poser(t, rng.randint(x0, x1), rng.randint(y0, y1))
    for _ in range(12):                                     # rouille
        t = pygame.Surface((90, 70), pygame.SRCALPHA)
        for _k in range(5):
            d.circle(t, (150, 70, 30, rng.randint(40, 90)), (rng.randint(16, 74), rng.randint(14, 56)), rng.randint(6, 16))
        poser(t, rng.randint(x0, x1), rng.randint(y0, y1))
    for _ in range(9):                                      # fissures
        x, y = rng.randint(x0, x1), rng.randint(y0, y1)
        pts = [(x, y)]
        for _k in range(rng.randint(4, 7)):
            x, y = x + rng.randint(-34, 34), y + rng.randint(8, 30) * rng.choice([-1, 1])
            pts.append((x, y))
        d.lines(fond, (60, 62, 72), False, pts, 3)
        d.lines(fond, (176, 178, 188), False, [(px + 2, py + 2) for px, py in pts], 1)
    for _ in range(6):                                      # câbles qui traînent
        x, y = rng.randint(x0, x1), rng.randint(y0, y1)
        pts = [(x, y)]
        for _k in range(6):
            x, y = x + rng.randint(-60, 60), y + rng.randint(-40, 40)
            pts.append((min(x1, max(x0, x)), min(y1, max(y0, y))))
        d.lines(fond, (28, 28, 34), False, pts, 5)
        d.lines(fond, (70, 70, 84), False, pts, 1)
    for _ in range(12):                                     # papiers et débris
        t = pygame.Surface((26, 18), pygame.SRCALPHA)
        d.rect(t, (214, 212, 200, 230), (0, 0, 26, 18))
        d.line(t, (120, 120, 130), (3, 6), (22, 6), 1)
        d.line(t, (120, 120, 130), (3, 11), (16, 11), 1)
        poser(pygame.transform.rotate(t, rng.randint(0, 359)), rng.randint(x0, x1), rng.randint(y0, y1))
    for _ in range(5):                                      # marques de brûlure
        t = pygame.Surface((80, 80), pygame.SRCALPHA)
        for r in (34, 24, 14):
            d.circle(t, (10, 10, 14, 55), (40, 40), r)
        poser(t, rng.randint(x0, x1), rng.randint(y0, y1))
    for _ in range(7):                                      # dalles abîmées
        cx, cy = rng.randrange(B, DEVIL_COLONNES - B), rng.randrange(B, DEVIL_LIGNES - B)
        t = pygame.Surface((T, T), pygame.SRCALPHA)
        d.rect(t, (40, 40, 50, 40), (0, 0, T, T))
        d.line(t, (50, 52, 62, 200), (8, 12), (T - 14, T - 20), 2)
        fond.blit(t, (cx * T, cy * T))


def _devil_fond_pour(w, h):
    """Image de la salle (salle_devil.png, ou .jpg / .jpeg / .webp), étirée exactement sur toute la salle + décor de la mission.
    Retourne None s'il n'y a pas d'image : le jeu dessine alors un décor de secours."""
    if not _DEVIL_FOND["essai"]:
        _DEVIL_FOND["essai"] = True
        for nom in ("salle_devil.png", "salle_devil.jpg", "salle_devil.jpeg", "salle_devil.webp"):
            chemin = _asset(nom)
            if os.path.exists(chemin):
                try:
                    _DEVIL_FOND["img"] = pygame.image.load(chemin).convert()
                    break
                except Exception as e:
                    print(f"⚠️ Image de salle illisible ({nom}) : {e}")
    if _DEVIL_FOND["img"] is None:
        return None
    cle = (DEVIL["niveau_courant"], w, h)
    if _DEVIL_FOND["cle"] != cle:
        try:
            _DEVIL_FOND["cache"] = None                     # libère l'ancienne salle avant d'en préparer une autre
            fond = pygame.transform.smoothscale(_DEVIL_FOND["img"], (w, h))
            _devil_decorer(fond, max(0, DEVIL["niveau_courant"]))
            _DEVIL_FOND["cache"], _DEVIL_FOND["cle"] = fond, cle
        except Exception as e:
            print(f"⚠️ Image de salle inutilisable : {e}")
            _DEVIL_FOND["img"] = _DEVIL_FOND["cache"] = None
            return None
    return _DEVIL_FOND["cache"]


def _devil_dessiner_cle(cx, cy, t_ms):
    y = cy + int(4 * math.sin(t_ms / 260.0))
    c = (255, 215, 60)
    pygame.draw.ellipse(ecran, (30, 30, 40), (cx - 26, cy + 18, 52, 12))
    pygame.draw.circle(ecran, c, (cx - 16, y), 14, 6)
    pygame.draw.rect(ecran, c, (cx - 4, y - 3, 34, 6))
    pygame.draw.rect(ecran, c, (cx + 20, y, 6, 12))
    pygame.draw.rect(ecran, c, (cx + 10, y, 6, 9))
    pygame.draw.circle(ecran, (255, 250, 200), (cx - 16, y), 14, 2)


def devil_dessiner_carte(ox, oy, l0, l1, c0, c1, t_ms):
    """Dessine la salle Devil à la place du labyrinthe du solo. Retourne les halos à tracer par-dessus."""
    T, demi, B = TAILLE_CASE, TAILLE_CASE // 2, DEVIL_BORD
    nl, nc = len(CARTE), len(CARTE[0])
    lueurs = []
    fond = _devil_fond_pour(nc * T, nl * T)
    larg_e, haut_e = ecran.get_size()
    if fond is not None:                                    # image de la salle : on n'en dessine que la partie visible
        vx0, vy0 = max(0, -ox), max(0, -oy)
        vx1, vy1 = min(nc * T, larg_e - ox), min(nl * T, haut_e - oy)
        if vx1 > vx0 and vy1 > vy0:
            ecran.blit(fond, (ox + vx0, oy + vy0), (vx0, vy0, vx1 - vx0, vy1 - vy0))
    for li in range(l0, l1):
        ligne = CARTE[li]
        for ci in range(c0, c1):
            case = ligne[ci]
            rx, ry = ci * T + ox, li * T + oy
            bord = li < B or li >= nl - B or ci < B or ci >= nc - B
            if case == 1:
                if fond is None:                            # décor de secours (sans image)
                    ecran.blit(_devil_tuile("mur" if bord else "solA"), (rx, ry))
                continue                                    # le mobilier est dessiné plus bas
            if case == 3:
                if fond is None:
                    ecran.blit(_devil_tuile("mur"), (rx, ry))
                ecran.blit(_devil_tuile("porte_ouverte" if hack_reussi else "porte_fermee"), (rx, ry))
                lueurs.append((rx + demi, ry + demi, 95, VERT_FLUO if hack_reussi else ROUGE_ALERTE, 0.32 + 0.18 * math.sin(t_ms / 250.0)))
                continue
            if fond is None:
                ecran.blit(_devil_tuile("solA" if (li + ci) % 2 else "solB"), (rx, ry))
            if (li, ci) in DEVIL["effondres"]:
                devil_dessiner_trou(rx, ry)
            elif case == 2 and not hack_reussi:
                _devil_dessiner_cle(rx + demi, ry + demi, t_ms)
                lueurs.append((rx + demi, ry + demi, 110, JAUNE_CYBER, 0.5 + 0.2 * math.sin(t_ms / 300.0)))
    for (r, c, h, w, genre, var) in DEVIL["props"]:         # mobilier : obstacles de la salle
        if genre == "coin" and fond is not None:
            continue
        x, y = c * T + ox, r * T + oy
        if x + w * T < 0 or y + h * T < 0 or x > larg_e or y > haut_e:
            continue
        ecran.blit(_devil_prop_surf(genre, h, w, var), (x, y))
    noel_devil_deco(ox, oy, T, nl, nc, B)               # guirlandes et sapins de Noël sur les murs de la salle
    return lueurs


def devil_dessiner_trou(rx, ry):
    DRAW.rect(ecran, (2, 2, 8), (rx, ry, TAILLE_CASE, TAILLE_CASE))
    DRAW.rect(ecran, (150, 30, 60), (rx + 1, ry + 1, TAILLE_CASE - 2, TAILLE_CASE - 2), 2)
    DRAW.line(ecran, (60, 20, 90), (rx + 12, ry + 16), (rx + TAILLE_CASE - 18, ry + TAILLE_CASE - 12), 2)
    DRAW.line(ecran, (60, 20, 90), (rx + TAILLE_CASE - 14, ry + 12), (rx + 20, ry + TAILLE_CASE - 20), 2)


def devil_dessiner_chute(jx, jy):
    """Le joueur rétrécit, tourne et s'enfonce dans le vide."""
    p = min(1.0, (pygame.time.get_ticks() - DEVIL["chute"]["t0"]) / float(DEVIL_CHUTE_MS))
    k = max(0.06, 1.0 - p)
    if MODE_GRAPHIQUE == "REALISTE":
        w, h = img_joueur_actuel.get_size()
        s = pygame.transform.rotate(pygame.transform.smoothscale(img_joueur_actuel, (max(2, int(w * k)), max(2, int(h * k)))), p * 300)
        ecran.blit(s, (jx - s.get_width() // 2, jy - s.get_height() // 2 + int(p * 36)))
    else:
        taille = max(3, int(TAILLE_PERSO * k))
        DRAW.rect(ecran, VERT_FLUO, (jx - taille // 2, jy - taille // 2 + int(p * 36), taille, taille))


def devil_dessiner_fin():
    cx = LARGEUR // 2
    if partie_gagnee:
        t = pygame.time.get_ticks() - FIN["t0"]
        ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (4, 12, 14, 170)), (0, 0))
        dessiner_confettis(t)
        y_btn = rect_bouton_suivant.y
        y_haut, y_bas = y_btn - 160, y_btn + 90
        _panneau_fin(VERT_FLUO, y_haut, y_bas, t / 420.0)
        if t < 380:
            return
        dessiner_titre_glitch("DATA SECURED !", police_victoire, cx, y_haut + 18)
        if t >= DELAI_BOUTONS_FIN:
            bouton_neon(rect_bouton_rejouer, BLEU_CYBER, "REJOUE", police_bouton)
            bouton_neon(rect_bouton_suivant, VERT_FLUO, "SUIVANT", police_bouton, plein=True, pulse=True)
    elif partie_perdue:                                     # mort : simple voile rouge, la mission redémarre toute seule
        ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (22, 0, 6, 130)), (0, 0))


def generer_niveau(niveau):
    if DEVIL["actif"]:
        return devil_generer_niveau(niveau)
    diff = difficulte_mission(niveau)
    largeur_cellules = min(8 + diff, 34)
    hauteur_cellules = min(6 + diff, 22)
    grille = generer_labyrinthe(largeur_cellules, hauteur_cellules)

    depart = (1, 1)
    sortie, distances = cellule_la_plus_eloignee(grille, depart)

    cellules_triees = sorted(distances.items(), key=lambda x: x[1])
    idx_core = max(1, int(len(cellules_triees) * 0.55))
    core = cellules_triees[idx_core][0]

    grille[core[0]][core[1]] = 2
    grille[sortie[0]][sortie[1]] = 3

    est_mission_boss = (niveau + 1) % 5 == 0
    nb_ennemis = 0 if est_mission_boss else min(3 + diff * 2, 70)
    vitesse = min(2.2 + diff * 0.10, 7.0)

    cycle = niveau // len(NOMS)
    suffixe = f" [CYCLE {cycle + 1}]" if cycle > 0 else ""
    nom_base = f"MISSION {niveau + 1:02d} : {NOMS[niveau % len(NOMS)]}{suffixe}"
    nom = f"⚠ BOSS ⚠ {nom_base}" if est_mission_boss else nom_base
    couleur = COULEURS[niveau % len(COULEURS)]

    return {
        "carte": grille,
        "couleur_mur": couleur,
        "nom": nom,
        "nb_ennemis": nb_ennemis,
        "vitesse_ennemis": vitesse,
        "depart": depart,
        "est_boss": est_mission_boss,
        "core_cell": core,
        "sortie_cell": sortie
    }


def initialiser_etat_boss(niveau_data, niveau):
    if not niveau_data["est_boss"]:
        return False, False, 0, 0, 0, 0, [], 0
    cycle_boss = (niveau + 1) // 5
    vie_max = min(35 + cycle_boss * 12, 260)
    ligne_core, colonne_core = trouver_position_core(niveau_data["carte"])
    bx = colonne_core * TAILLE_CASE + TAILLE_CASE / 2
    by = ligne_core * TAILLE_CASE + TAILLE_CASE / 2
    return True, False, bx, by, vie_max, vie_max, [], random.randint(60, 90)


def duree_mission(nb_drones):
    """Chrono d'une mission normale : 130 s, plus 2,5 s par drone au-delà de 15."""
    return DUREE_MISSION_FRAMES + max(0, nb_drones - 15) * 150      # 150 images = 2,5 s


def duree_mission_boss(cycle_boss):
    if cycle_boss <= 3:
        return 150 * 60
    elif cycle_boss <= 7:
        return 200 * 60
    else:
        return 300 * 60


niveau_actuel = charger_progression()
niveau_max_atteint = niveau_actuel
niveau_data = generer_niveau(niveau_actuel)
CARTE = niveau_data["carte"]
COULEUR_MUR = niveau_data["couleur_mur"]
liste_ennemis = []
ennemis_restants_a_spawner = niveau_data["nb_ennemis"]
vitesse_ennemis_niveau = niveau_data["vitesse_ennemis"]
delai_min_init, delai_max_init = calcul_delais_spawn(niveau_actuel)
minuteur_spawn = random.randint(delai_min_init, delai_max_init)

boss_actif, boss_vaincu, boss_x, boss_y, boss_vie, boss_vie_max, boules_feu, minuteur_tir_boss = initialiser_etat_boss(niveau_data, niveau_actuel)
boss_angle_precedent = None
boss_surface_cache = None

# POSITIONS DU CORE ET DE LA SORTIE (pour le radar)
pos_core_x = niveau_data["core_cell"][1] * TAILLE_CASE + TAILLE_CASE / 2
pos_core_y = niveau_data["core_cell"][0] * TAILLE_CASE + TAILLE_CASE / 2
pos_sortie_x = niveau_data["sortie_cell"][1] * TAILLE_CASE + TAILLE_CASE / 2
pos_sortie_y = niveau_data["sortie_cell"][0] * TAILLE_CASE + TAILLE_CASE / 2

# PERSO & PROSPECTIVES
joueur_x = niveau_data["depart"][1] * TAILLE_CASE + TAILLE_CASE / 2
joueur_y = niveau_data["depart"][0] * TAILLE_CASE + TAILLE_CASE / 2
joueur_vitesse = 6.5
angle_visée_x, angle_visée_y = 1.0, 0.0
balles = []

jauge_hack = 0.0
hack_reussi = False
partie_gagnee = False
partie_perdue = False
message_defaite = "SYSTÈME CORROMPU"
if niveau_data["est_boss"]:
    temps_restant_frames = duree_mission_boss((niveau_actuel + 1) // 5)
else:
    temps_restant_frames = duree_mission(niveau_data["nb_ennemis"])
plafond_temps_frames = int(temps_restant_frames * 1.65)
liste_potions = []
minuteur_potion = random.randint(300, 600)
ETAT_MENU, ETAT_JEU, ETAT_AIDE, ETAT_PROFIL, ETAT_INFOS, ETAT_NIVEAUX = 0, 1, 2, 3, 4, 5
ETAT_PARAMS = 6
ETAT_BOUTIQUE = 7
ETAT_EDITEUR = 8
ETAT_DEFIS = 9
ETAT_MULTI = 10
ETAT_PARC = 11
etat_actuel = ETAT_MENU
en_pause = False

# TOUCH UI
JOY_CENTRE_X, JOY_CENTRE_Y = 180, HAUTEUR - 180
JOY_RAYON_SOCLE, JOY_RAYON_MANETTE = 85, 35
manette_x, manette_y = JOY_CENTRE_X, JOY_CENTRE_Y
joystick_actif = False
id_touch_joystick = None

# TIR MAINTENU (garder le doigt/clic appuyé pour tirer en continu)
tir_maintenu = False
id_touch_tir = None
CADENCE_TIR_FRAMES = 8  # nombre de frames entre 2 tirs pendant que le bouton est maintenu
minuteur_cadence_tir = 0

BTN_TIR_X, BTN_TIR_Y = LARGEUR - 180, HAUTEUR - 180
BTN_TIR_RAYON = 65
rect_tir_tactile = pygame.Rect(BTN_TIR_X - BTN_TIR_RAYON, BTN_TIR_Y - BTN_TIR_RAYON, BTN_TIR_RAYON * 2, BTN_TIR_RAYON * 2)

# RADAR (aide à la navigation : indique la direction du core et de la sortie)
RADAR_CENTRE_X, RADAR_CENTRE_Y = LARGEUR - 150, 150
RADAR_RAYON = 85
RADAR_PORTEE_MONDE = 900          # portée d'affichage des ennemis/potions sur le radar
RADAR_PORTEE_OBJECTIFS = 3200     # portée virtuelle utilisée pour situer le core/la sortie (toujours affichés, même très loin)

# BOUTON PAUSE (juste au-dessus du radar)
BTN_PAUSE_X, BTN_PAUSE_Y = LARGEUR - 150, 25
BTN_PAUSE_RAYON = 30
rect_bouton_pause = pygame.Rect(BTN_PAUSE_X - BTN_PAUSE_RAYON, BTN_PAUSE_Y - BTN_PAUSE_RAYON, BTN_PAUSE_RAYON * 2, BTN_PAUSE_RAYON * 2)
BTN_VUE_X, BTN_VUE_Y = BTN_PAUSE_X - 80, BTN_PAUSE_Y          # bouton 2D / 3D (change la vue de jeu)
rect_bouton_vue = pygame.Rect(BTN_VUE_X - BTN_PAUSE_RAYON, BTN_VUE_Y - BTN_PAUSE_RAYON, BTN_PAUSE_RAYON * 2, BTN_PAUSE_RAYON * 2)

# ÉCRAN DE SÉLECTION DES MISSIONS (chaîne de niveaux)
NIVEAU_NODE_ESPACEMENT = 160
NIVEAU_NODE_RAYON = 42
NIVEAU_MARGE_GAUCHE = 100
defilement_niveaux = 0.0
glissement_niveaux_actif = False
type_glissement_niveaux = None
dernier_x_glissement_niveaux = 0


def reinitialiser_partie(passer_au_suivant=False, niveau_cible=None):
    global joueur_x, joueur_y, jauge_hack, hack_reussi, partie_gagnee, partie_perdue, niveau_actuel, niveau_max_atteint
    global CARTE, COULEUR_MUR, etat_actuel, liste_ennemis, balles, img_joueur_actuel, niveau_data
    global ennemis_restants_a_spawner, vitesse_ennemis_niveau, minuteur_spawn
    global temps_restant_frames, liste_potions, minuteur_potion, message_defaite, plafond_temps_frames
    global boss_actif, boss_vaincu, boss_x, boss_y, boss_vie, boss_vie_max, boules_feu, minuteur_tir_boss
    global boss_angle_precedent, boss_surface_cache
    global pos_core_x, pos_core_y, pos_sortie_x, pos_sortie_y

    if niveau_cible is not None:
        niveau_actuel = niveau_cible
    elif passer_au_suivant:
        niveau_actuel += 1
        if DEVIL["actif"]:
            if niveau_actuel > DEVIL["max"]:
                DEVIL["max"] = niveau_actuel
            devil_sauvegarder()
        elif niveau_actuel > niveau_max_atteint:
            niveau_max_atteint = niveau_actuel
            sauvegarder_progression(niveau_max_atteint)

    if MP["actif"]:
        random.seed(MP["seed"])          # même labyrinthe pour tous les joueurs de la salle
    niveau_data = generer_niveau(niveau_actuel)
    if MP["actif"]:
        random.seed()
        MP["nb_base"] = niveau_data["nb_ennemis"]
        niveau_data["nb_ennemis"] = 0     # c'est l'hôte qui lance les drones (voir _mp_devenir_hote)
        _mp_reset_partie()
    CARTE = niveau_data["carte"]
    COULEUR_MUR = niveau_data["couleur_mur"]
    liste_ennemis = []
    ennemis_restants_a_spawner = niveau_data["nb_ennemis"]
    vitesse_ennemis_niveau = niveau_data["vitesse_ennemis"]
    delai_min, delai_max = calcul_delais_spawn(niveau_actuel)
    minuteur_spawn = random.randint(delai_min, delai_max)

    pos_core_x = niveau_data["core_cell"][1] * TAILLE_CASE + TAILLE_CASE / 2
    pos_core_y = niveau_data["core_cell"][0] * TAILLE_CASE + TAILLE_CASE / 2
    pos_sortie_x = niveau_data["sortie_cell"][1] * TAILLE_CASE + TAILLE_CASE / 2
    pos_sortie_y = niveau_data["sortie_cell"][0] * TAILLE_CASE + TAILLE_CASE / 2

    boss_actif, boss_vaincu, boss_x, boss_y, boss_vie, boss_vie_max, boules_feu, minuteur_tir_boss = initialiser_etat_boss(niveau_data, niveau_actuel)
    boss_angle_precedent = None
    boss_surface_cache = None

    if niveau_data["est_boss"]:
        temps_restant_frames = duree_mission_boss((niveau_actuel + 1) // 5)
    else:
        temps_restant_frames = duree_mission(niveau_data["nb_ennemis"])
    temps_restant_frames += STATS["chrono"]
    if DEVIL["actif"]:
        temps_restant_frames = 10 ** 9                      # Devil : aucun chrono
    plafond_temps_frames = int(temps_restant_frames * 1.65)
    liste_potions = []
    minuteur_potion = int(random.randint(300, 600) * STATS["gen_potion"])
    message_defaite = "SYSTÈME CORROMPU"

    joueur_x = niveau_data["depart"][1] * TAILLE_CASE + TAILLE_CASE / 2
    joueur_y = niveau_data["depart"][0] * TAILLE_CASE + TAILLE_CASE / 2
    jauge_hack, hack_reussi, partie_gagnee, partie_perdue = 0.0, False, False, False
    CAM["x"], CAM["y"] = joueur_x, joueur_y
    VUE["ang"], VUE["cam_d"] = _v3_cap_libre(0.0), 1.2
    balles.clear()
    particules_fx.clear()
    ondes_fx.clear()
    ETAT_FX["secousse"] = 0.0
    ETAT_JOUEUR["bouclier"], ETAT_JOUEUR["invuln"] = STATS["bouclier"], 0
    ETAT_JOUEUR["secours"], ETAT_JOUEUR["regen"] = STATS["secours"], 0
    MISSION.update(drones=0, recompense=None, versee=False, duree=max(1, temps_restant_frames), defis_ok=[])
    if MODE_GRAPHIQUE == "REALISTE":
        img_joueur_actuel = img_joueur_droite
    _appliquer_skin()
    _init_pouvoirs()
    if not DEVIL["actif"]:
        _stat("level_start", niveau_actuel)
# 5. SYSTÈME DE PROFIL JOUEUR 
CHEMIN_PROFIL = chemin_donnees("profil_flex.json")
NATIONALITES = ["France", "Belgique", "Suisse", "Canada", "Maroc", "Algérie", "Tunisie",
                "Sénégal", "Côte d'Ivoire", "États-Unis", "Royaume-Uni", "Autre"]


def charger_profil():
    if os.path.exists(CHEMIN_PROFIL):
        try:
            with open(CHEMIN_PROFIL, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ Profil illisible : {e}")
    return {"pseudo": "", "nationalite": "France"}


def sauvegarder_profil(donnees_profil):
    try:
        with open(CHEMIN_PROFIL, "w", encoding="utf-8") as f:
            json.dump(donnees_profil, f, ensure_ascii=False)
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder le profil : {e}")


def charger_photo_profil():
    for nom_fichier in ["photo_profil.png", "photo_profil.jpg", "photo_profil.jpeg"]:
        if os.path.exists(nom_fichier):
            try:
                taille = 160
                img = pygame.image.load(_asset(nom_fichier)).convert_alpha()
                img = pygame.transform.smoothscale(img, (taille, taille))
                masque = pygame.Surface((taille, taille), pygame.SRCALPHA)
                DRAW.circle(masque, (255, 255, 255, 255), (taille // 2, taille // 2), taille // 2)
                img_ronde = pygame.Surface((taille, taille), pygame.SRCALPHA)
                img_ronde.blit(img, (0, 0))
                img_ronde.blit(masque, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                return img_ronde
            except Exception as e:
                print(f"⚠️ Erreur chargement photo : {e}")
    return None


def dessiner_icone_personne(surface, centre_x, centre_y, taille, couleur):
    rayon_tete = int(taille * 0.22)
    DRAW.circle(surface, couleur, (centre_x, int(centre_y - taille * 0.14)), rayon_tete)
    rect_corps = pygame.Rect(0, 0, int(taille * 0.58), int(taille * 0.42))
    rect_corps.centerx = centre_x
    rect_corps.top = int(centre_y - taille * 0.14 + rayon_tete * 0.55)
    DRAW.ellipse(surface, couleur, rect_corps)


profil = charger_profil()
photo_profil_surface = charger_photo_profil()
index_nationalite = NATIONALITES.index(profil.get("nationalite", "France")) if profil.get("nationalite") in NATIONALITES else 0
saisie_pseudo_active = False


# 6. EFFETS VISUELS DU MENU (ville cyberpunk de nuit, grille néon, pluie)
HORIZON_Y = int(HAUTEUR * 0.60)
_fond_menu_surface = None
grille_scroll_offset = 0.0
pluie_menu = [[random.uniform(0, LARGEUR + 200), random.uniform(0, HAUTEUR), random.uniform(16, 28), random.randint(14, 30)]
              for _ in range(60)]
particules_menu = [[random.uniform(0, LARGEUR), random.uniform(0, HAUTEUR), random.uniform(0.3, 1.2), random.randint(1, 3)]
                   for _ in range(45)]


def couleur_ciel(y):
    a = (y / float(max(1, HORIZON_Y))) ** 2.2
    return melange((3, 2, 14), (70, 8, 95), a)


def construire_fond_menu():
    """Décor statique pré-rendu une seule fois : ciel, soleil néon, gratte-ciels, enseignes."""
    surf = pygame.Surface((LARGEUR, HAUTEUR))
    alea = random.Random(7)
    for y in range(HORIZON_Y):
        DRAW.line(surf, couleur_ciel(y), (0, y), (LARGEUR, y))

    # soleil néon rayé
    cx_s, rayon_s = int(LARGEUR * 0.74), int(HAUTEUR * 0.20)
    for r in range(rayon_s, 0, -2):
        a = 1 - r / float(rayon_s)
        DRAW.circle(surf, melange((200, 25, 120), (255, 150, 60), a), (cx_s, HORIZON_Y - 5), r)
    for k in range(7):
        y_bande = HORIZON_Y - 10 - k * int(rayon_s / 7.5)
        DRAW.rect(surf, couleur_ciel(y_bande), (cx_s - rayon_s, y_bande, rayon_s * 2, max(2, 9 - k)))

    # sol
    for y in range(HORIZON_Y, HAUTEUR):
        a = min(1.0, (y - HORIZON_Y) / float(max(1, HAUTEUR - HORIZON_Y)) * 1.6)
        DRAW.line(surf, melange((30, 8, 52), (2, 3, 10), a), (0, y), (LARGEUR, y))

    # skyline : 2 couches (lointaine puis proche)
    for couche, (couleur_bat, hmax, lum) in enumerate([((16, 7, 34), 0.30, 0.45), ((7, 5, 18), 0.42, 1.0)]):
        x = -20
        while x < LARGEUR:
            w = alea.randint(50, 130)
            h = int(HAUTEUR * alea.uniform(0.10, hmax))
            top = HORIZON_Y - h
            DRAW.rect(surf, couleur_bat, (x, top, w, h + 4))
            col_ar = alea.choice([BLEU_CYBER, ROSE_SYNTH, VIOLET_CYBER])
            DRAW.line(surf, eclaircir(col_ar, 0.55 * lum), (x, top), (x + w, top), 2)
            for wy in range(top + 12, HORIZON_Y - 8, 20):
                for wx in range(x + 8, x + w - 10, 14):
                    if alea.random() < 0.22:
                        col_f = alea.choice([JAUNE_CYBER, BLEU_CYBER, ROSE_SYNTH, BLANC_NEON])
                        DRAW.rect(surf, eclaircir(col_f, 0.75 * lum), (wx, wy, 6, 9))
            if couche == 1 and alea.random() < 0.28 and h > 90:
                col_e = alea.choice([ROSE_SYNTH, BLEU_CYBER, VERT_FLUO])
                ex_, ey_ = x + w - 14, top + 20
                hh = alea.randint(40, 90)
                DRAW.rect(surf, col_e, (ex_, ey_, 5, hh))
                surf.blit(obtenir_halo(44, col_e, 0.7), (ex_ + 2 - 44, ey_ + hh // 2 - 44),
                          special_flags=pygame.BLEND_RGB_ADD)
            x += w + alea.randint(-10, 12)

    # lueur de l'horizon
    lueur = pygame.Surface((LARGEUR, 90))
    for i in range(90):
        a = (1 - abs(i - 45) / 45.0) ** 3
        DRAW.line(lueur, (int(150 * a), int(40 * a), int(200 * a)), (0, i), (LARGEUR, i))
    surf.blit(lueur, (0, HORIZON_Y - 45), special_flags=pygame.BLEND_RGB_ADD)
    return surf.convert()


def dessiner_fond_menu():
    global _fond_menu_surface, grille_scroll_offset
    if _fond_menu_surface is None:
        _fond_menu_surface = construire_fond_menu()
    ecran.blit(_fond_menu_surface, (0, 0))

    # grille en perspective qui défile vers nous
    cx = LARGEUR // 2
    prof = HAUTEUR - HORIZON_Y
    grille_scroll_offset = (grille_scroll_offset + 0.010) % 1.0
    for k in range(-18, 19, 1 if QUALITE["niveau"] >= 1 else 2):
        DRAW.line(ecran, (110, 20, 150), (cx + k * 12, HORIZON_Y), (cx + k * (LARGEUR // 12), HAUTEUR), 1)
    nb_lignes = 14
    for i in range(nb_lignes):
        z = (i + grille_scroll_offset) / float(nb_lignes)
        y = HORIZON_Y + int(prof * (z ** 2.2))
        DRAW.line(ecran, eclaircir(BLEU_CYBER, 0.15 + 0.6 * z), (0, y), (LARGEUR, y), 1 if z < 0.6 else 2)

    # pluie de néon
    for g in pluie_menu[:(0, 28, 60)[QUALITE["niveau"]]]:
        g[1] += g[2]
        g[0] -= g[2] * 0.15
        if g[1] > HAUTEUR + 30 or g[0] < -60:
            g[1] = random.uniform(-60, -10)
            g[0] = random.uniform(0, LARGEUR + 200)
        DRAW.line(ecran, (70, 120, 175), (int(g[0]), int(g[1])), (int(g[0] + g[3] * 0.15), int(g[1] - g[3])), 1)

    # lucioles lumineuses
    for i, p in enumerate(particules_menu):
        couleur_p = BLEU_CYBER if i % 2 == 0 else ROSE_SYNTH
        p[1] -= p[2]
        if p[1] < -10:
            p[1] = HAUTEUR + 10
            p[0] = random.uniform(0, LARGEUR)
        DRAW.circle(ecran, couleur_p, (int(p[0]), int(p[1])), p[3])
        if p[3] == 3:
            dessiner_halo(p[0], p[1], 16, couleur_p, 0.8, 2)


def dessiner_panneau_neon(x, largeur, couleur, avec_fond=True, alpha=205):
    if avec_fond:
        dessiner_fond_menu()
    if alpha >= 200:        # panneau presque opaque : un aplat coûte bien moins cher qu'une transparence
        ecran.fill((8, 10, 22), (x, 0, largeur, HAUTEUR))
    else:
        ecran.blit(obtenir_voile(largeur, HAUTEUR, (6, 8, 18, alpha)), (x, 0))
    for i in range(10):
        c = eclaircir(couleur, (1 - i / 10.0) ** 2 * (1.0 if i else 1.2))
        DRAW.line(ecran, c, (x - i, 0), (x - i, HAUTEUR))
        DRAW.line(ecran, c, (x + largeur + i, 0), (x + largeur + i, HAUTEUR))


def dessiner_titre_glitch(texte, police, x_centre, y):
    dessiner_halo(x_centre - 90, y + police.get_height() // 2, 150, (0, 90, 150), 0.7, 2)
    dessiner_halo(x_centre + 90, y + police.get_height() // 2, 150, (150, 20, 120), 0.6, 2)
    decalage_glitch = random.randint(-4, 4) if random.random() < 0.06 else 0
    surf_rouge = rendu_texte(police, texte, True, (255, 50, 60))
    surf_bleu = rendu_texte(police, texte, True, (50, 170, 255))
    surf_principal = rendu_texte(police, texte, True, BLANC_NEON)
    largeur_texte = surf_principal.get_width()
    ecran.blit(surf_rouge, (x_centre - largeur_texte // 2 - 3 + decalage_glitch, y))
    ecran.blit(surf_bleu, (x_centre - largeur_texte // 2 + 3 + decalage_glitch, y))
    ecran.blit(surf_principal, (x_centre - largeur_texte // 2 + decalage_glitch, y))


def point_sur_radar(px, py, portee):
    """Convertit une position du monde en un point sur le radar, centré sur le joueur.
    Si le point est hors de portée, il est ramené (clampé) sur le bord du radar
    pour indiquer uniquement la direction."""
    dx, dy = px - joueur_x, py - joueur_y
    if _v3_actif():                      # en 3e personne le radar tourne : le haut = devant le joueur
        _c, _s = math.cos(VUE["ang"] + VUE["cam_off"]), math.sin(VUE["ang"] + VUE["cam_off"])
        dx, dy = -dx * _s + dy * _c, -(dx * _c + dy * _s)
    echelle = RADAR_RAYON / portee
    rx, ry = dx * echelle, dy * echelle
    dist_radar = math.hypot(rx, ry)
    limite = RADAR_RAYON - 9
    if dist_radar > limite:
        rx, ry = rx / dist_radar * limite, ry / dist_radar * limite
    return int(RADAR_CENTRE_X + rx), int(RADAR_CENTRE_Y + ry)


def dessiner_radar():
    # Fond et cadre du radar
    DRAW.circle(ecran, (6, 12, 20), (RADAR_CENTRE_X, RADAR_CENTRE_Y), RADAR_RAYON)
    dessiner_halo(RADAR_CENTRE_X, RADAR_CENTRE_Y, RADAR_RAYON + 30, BLEU_CYBER, 0.35, 2)
    nb_bal = (0, 6, 12)[QUALITE["niveau"]]
    ang_balayage = pygame.time.get_ticks() / 700.0
    if nb_bal == 0:
        DRAW.line(ecran, (0, 150, 110), (RADAR_CENTRE_X, RADAR_CENTRE_Y),
                         (int(RADAR_CENTRE_X + math.cos(ang_balayage) * (RADAR_RAYON - 4)),
                          int(RADAR_CENTRE_Y + math.sin(ang_balayage) * (RADAR_RAYON - 4))), 2)
    for k_bal in range(nb_bal):
        a_bal = ang_balayage - k_bal * (0.72 / nb_bal)
        f_bal = (1 - k_bal / float(nb_bal)) ** 1.5
        DRAW.line(ecran, (0, int(150 * f_bal), int(110 * f_bal)), (RADAR_CENTRE_X, RADAR_CENTRE_Y),
                         (int(RADAR_CENTRE_X + math.cos(a_bal) * (RADAR_RAYON - 4)),
                          int(RADAR_CENTRE_Y + math.sin(a_bal) * (RADAR_RAYON - 4))), 4)
    DRAW.circle(ecran, (0, 60, 80), (RADAR_CENTRE_X, RADAR_CENTRE_Y), int(RADAR_RAYON * 0.5), 1)
    DRAW.line(ecran, (0, 55, 75), (RADAR_CENTRE_X - RADAR_RAYON, RADAR_CENTRE_Y), (RADAR_CENTRE_X + RADAR_RAYON, RADAR_CENTRE_Y), 1)
    DRAW.line(ecran, (0, 55, 75), (RADAR_CENTRE_X, RADAR_CENTRE_Y - RADAR_RAYON), (RADAR_CENTRE_X, RADAR_CENTRE_Y + RADAR_RAYON), 1)
    DRAW.circle(ecran, BLEU_CYBER, (RADAR_CENTRE_X, RADAR_CENTRE_Y), RADAR_RAYON, 3)

    # Le CORE (violet, devient vert une fois hacké, rouge si le boss le garde)
    if boss_actif and not boss_vaincu:
        couleur_core = ROUGE_ALERTE
    elif hack_reussi:
        couleur_core = VERT_FLUO
    else:
        couleur_core = VIOLET_CYBER
    cxr, cyr = point_sur_radar(pos_core_x, pos_core_y, RADAR_PORTEE_OBJECTIFS)
    DRAW.circle(ecran, couleur_core, (cxr, cyr), 7)
    DRAW.circle(ecran, BLANC_NEON, (cxr, cyr), 7, 1)

    # La SORTIE (verte quand elle devient utile, grise sinon)
    couleur_sortie = VERT_FLUO if hack_reussi else (70, 90, 80)
    sxr, syr = point_sur_radar(pos_sortie_x, pos_sortie_y, RADAR_PORTEE_OBJECTIFS)
    DRAW.circle(ecran, couleur_sortie, (sxr, syr), 7)
    DRAW.circle(ecran, BLANC_NEON, (sxr, syr), 7, 1)

    # Boss (repérable même s'il est mobile)
    if boss_actif and not boss_vaincu:
        bxr, byr = point_sur_radar(boss_x, boss_y, RADAR_PORTEE_OBJECTIFS)
        DRAW.circle(ecran, VIOLET_CYBER, (bxr, byr), 5)

    # Ennemis à portée du radar
    for ex in liste_ennemis:
        if math.hypot(ex[0] - joueur_x, ex[1] - joueur_y) <= RADAR_PORTEE_MONDE:
            exr, eyr = point_sur_radar(ex[0], ex[1], RADAR_PORTEE_MONDE)
            DRAW.circle(ecran, ROUGE_ALERTE, (exr, eyr), 3)

    # Potions à portée du radar
    for potion in liste_potions:
        if math.hypot(potion[0] - joueur_x, potion[1] - joueur_y) <= RADAR_PORTEE_MONDE:
            pxr, pyr = point_sur_radar(potion[0], potion[1], RADAR_PORTEE_MONDE)
            DRAW.circle(ecran, JAUNE_CYBER, (pxr, pyr), 3)

    # Le joueur, toujours au centre
    DRAW.circle(ecran, BLANC_NEON, (RADAR_CENTRE_X, RADAR_CENTRE_Y), 5)
    DRAW.circle(ecran, VERT_FLUO, (RADAR_CENTRE_X, RADAR_CENTRE_Y), 5, 2)

    etiquette = rendu_texte(police_petite, "RADAR", True, BLEU_CYBER)
    ecran.blit(etiquette, (RADAR_CENTRE_X - etiquette.get_width() // 2, RADAR_CENTRE_Y + RADAR_RAYON + 6))


police_bouton = pygame.font.SysFont(None, 40)
police_jeu = pygame.font.SysFont(None, 36)
police_petite = pygame.font.SysFont(None, 26)
police_aide = pygame.font.SysFont(None, 30)
police_victoire = pygame.font.SysFont(None, 90)
police_titre = pygame.font.SysFont(None, 80)
clock = pygame.time.Clock()

rect_bouton_jouer = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 - 60, 300, 55)
rect_bouton_aide = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 + 20, 300, 55)
rect_bouton_boutique = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 + 100, 300, 55)
rect_bouton_multi = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 + 180, 300, 55)
rect_bouton_parc = pygame.Rect(LARGEUR // 2 + 170, HAUTEUR // 2 + 180, 170, 55)
rect_bouton_retour = pygame.Rect(40, 40, 160, 50)   # en haut à gauche : ne cache plus le texte du guide
rect_bouton_rejouer = pygame.Rect(LARGEUR // 2 - 260, HAUTEUR // 2 + 60, 240, 65)
rect_bouton_suivant = pygame.Rect(LARGEUR // 2 + 20, HAUTEUR // 2 + 60, 240, 65)

rect_icone_profil = pygame.Rect(LARGEUR - 110, 30, 70, 70)
rect_icone_infos = pygame.Rect(40, 30, 70, 70)
rect_icone_params = pygame.Rect(130, 30, 70, 70)
rect_icone_classement = pygame.Rect(220, 30, 70, 70)
rect_icone_skins = pygame.Rect(310, 30, 70, 70)
rect_icone_defis = pygame.Rect(400, 30, 70, 70)
rect_icone_devil = pygame.Rect(490, 30, 70, 70)
rect_icone_santa = pygame.Rect(670, 30, 70, 70)
rect_icone_install = pygame.Rect(580, 30, 70, 70)
# Rangée d'icônes du menu : Infos passe à droite (à côté du Profil) ; à gauche les icônes présentes se serrent sans trou
# (Online : Classement et Skins s'ajoutent ; sur Pygame elles n'existent pas, donc pas de vide)
rect_icone_infos.x = rect_icone_profil.x - 90
rect_icone_params.x = rect_icone_profil.x - 180                    # Paramètres : à droite, juste à côté d'Infos (la place à gauche est pour les icônes des missions)
for _i, _r in enumerate(([rect_icone_classement, rect_icone_skins] if IS_WEB else [])
                        + [rect_icone_defis, rect_icone_devil, rect_icone_santa, rect_icone_install]):
    _r.x = 40 + 90 * _i
rect_recharger_photo = pygame.Rect(LARGEUR // 2 - 140, 318, 280, 44)
rect_champ_pseudo = pygame.Rect(LARGEUR // 2 - 220, 378, 440, 56)
rect_fleche_gauche = pygame.Rect(LARGEUR // 2 - 220, 450, 56, 56)
rect_fleche_droite = pygame.Rect(LARGEUR // 2 + 164, 450, 56, 56)
rect_sauvegarder_profil = pygame.Rect(LARGEUR // 2 - 236, 530, 220, 62)
rect_retour_profil = pygame.Rect(LARGEUR // 2 + 16, 530, 220, 62)

# Boutons spécifiques
rect_bouton_rejouer_defaite = pygame.Rect(LARGEUR // 2 - 260, HAUTEUR // 2 + 60, 240, 65)
rect_bouton_quitter_defaite = pygame.Rect(LARGEUR // 2 + 20, HAUTEUR // 2 + 60, 240, 65)
rect_retour_infos = pygame.Rect(40, 40, 160, 50) # Nouveau bouton retour pour l'écran Infos
rect_retour_niveaux = pygame.Rect(40, 40, 160, 50)

# Menu PAUSE
rect_pause_continuer = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 - 100, 300, 60)
rect_pause_rejouer = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 - 20, 300, 60)
rect_pause_params = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 + 60, 300, 60)
rect_pause_quitter = pygame.Rect(LARGEUR // 2 - 150, HAUTEUR // 2 + 140, 300, 60)

# ==================== PARAMÈTRES ====================
CHEMIN_PARAMS = chemin_donnees("parametres_flex.json")
LOGIQUE = {"t": _time.perf_counter(), "acc": 0.0, "k": 1}   # pas de temps réel de la logique
PAUSE_T = {"t": -1000}
SAUT = {"n": 1}                   # on dessine 1 image sur n (la logique du jeu, elle, tourne à chaque tour)
TMR = {"l": 0.0, "r": 0.0, "f": 0.0}   # temps moyens (ms) : logique / dessin / affichage
CTRL = {"k": 1.0, "dz": 10.0}      # sensibilité (multiplicateur du déplacement du doigt) et zone morte (en pixels)
PAR = {"scroll": 0.0, "drag": False, "id": None, "y": 0.0, "x0": 0.0, "y0": 0.0, "moved": False,
       "origine": ETAT_MENU, "zones": [], "bench": [], "redemarrer": False}


def _liste_pct(debut, fin, pas):
    return [f"{p}%" for p in range(debut, fin + 1, pas)]


# ("SECTION", titre)  ou  (clé, libellé, [options], index par défaut)
PARAM_DEFS = [
    ("SECTION", "LANGUES"),
    ("langue", "Langue", ["Français", "English", "Español", "Lingala"], 0),
    ("SECTION", "GRAPHISMES"),
    ("vue", "Vue de jeu", ["Du dessus", "3e personne"], 0),
    ("qualite3d", "Qualité de la 3D", ["Auto", "Léger", "Moyen", "Max"], 0),
    ("qualite", "Qualité graphique", ["Auto", "Léger", "Équilibré", "Complet"], 0),
    ("resolution", "Résolution (au lancement)", ["Auto", "100%", "75%", "50%"], 0),
    ("saut", "Images dessinées", ["Auto", "Toutes", "1 sur 2", "1 sur 3"], 0),
    ("ombres", "Ombres", ["Non", "Oui"], 1),
    ("dof", "Profondeur de champ", ["Non", "Oui"], 1),
    ("fps", "Afficher les FPS", ["Non", "Oui"], 0),
    ("SECTION", "EFFETS"),
    ("secousse", "Secousse d'écran", ["Non", "Oui"], 1),
    ("particules", "Particules", ["Non", "Oui"], 1),
    ("ville_anim", "Ville animée", ["Non", "Oui"], 1),
    ("SECTION", "COMMANDES"),
    ("sensibilite", "Sensibilité", _liste_pct(50, 150, 10), 5),
    ("zone_morte", "Zone morte", ["0%", "5%", "12%", "20%", "30%"], 2),
    ("ACTION", "Disposition des commandes", "editeur"),
    ("SECTION", "AUDIO"),
    ("vol_musique", "Volume musique", _liste_pct(0, 100, 10), 4),
    ("vol_effets", "Volume effets", _liste_pct(0, 100, 10), 10),
]
if IS_WEB:
    PARAM_DEFS += [
        ("SECTION", "NOTIFICATIONS"),
        ("notifs", "Rappels du jeu", ["Non", "Oui"], 0),
        ("SECTION", "CONFIDENTIALITÉ"),
        ("ACTION", "Politique de confidentialité", "confidentialite"),
    ]
PARAM_OPTIONS = {d[0]: d[2] for d in PARAM_DEFS if len(d) == 4}
PARAM_DEFAUT = {d[0]: d[3] for d in PARAM_DEFS if len(d) == 4}
PARAMS = dict(PARAM_DEFAUT)


def dispo_par_defaut():
    """Disposition d'origine : joystick en bas à gauche, bouton TIR en bas à droite (positions en fraction de l'écran)."""
    return {"joy": {"x": 180.0 / LARGEUR, "y": (HAUTEUR - 180.0) / HAUTEUR, "s": 1.0},
            "tir": {"x": (LARGEUR - 180.0) / LARGEUR, "y": (HAUTEUR - 180.0) / HAUTEUR, "s": 1.0}}


DISPO = dispo_par_defaut()
ECHELLE_COMMANDE_MIN, ECHELLE_COMMANDE_MAX = 0.6, 1.8


def charger_parametres():
    if os.path.exists(CHEMIN_PARAMS):
        try:
            with open(CHEMIN_PARAMS, "r", encoding="utf-8") as f:
                donnees = json.load(f)
            for cle, options in PARAM_OPTIONS.items():
                v = donnees.get(cle)
                if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < len(options):
                    PARAMS[cle] = v
            for nom in ("joy", "tir"):                                   # disposition personnalisée des commandes
                d = (donnees.get("dispo") or {}).get(nom)
                if isinstance(d, dict) and all(isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) for k in ("x", "y", "s")):
                    DISPO[nom] = {"x": min(1.0, max(0.0, float(d["x"]))), "y": min(1.0, max(0.0, float(d["y"]))),
                                  "s": min(ECHELLE_COMMANDE_MAX, max(ECHELLE_COMMANDE_MIN, float(d["s"])))}
        except Exception as e:
            print(f"⚠️ Paramètres illisibles : {e}")


def sauvegarder_parametres():
    try:
        with open(CHEMIN_PARAMS, "w", encoding="utf-8") as f:
            json.dump({**PARAMS, **EXTRA, "dispo": DISPO}, f)
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder les paramètres : {e}")


def basculer_pause():
    """Active/désactive la pause (ignore le 2e événement d'un même toucher : doigt + souris)."""
    global en_pause
    maintenant = pygame.time.get_ticks()
    if maintenant - PAUSE_T["t"] < 350:
        return
    PAUSE_T["t"] = maintenant
    en_pause = not en_pause


def placer_manette(px, py):
    """Place le stick selon le doigt ; la sensibilité agrandit ou réduit le déplacement nécessaire."""
    global manette_x, manette_y
    vx, vy = (px - JOY_CENTRE_X) * CTRL["k"], (py - JOY_CENTRE_Y) * CTRL["k"]
    dist = math.hypot(vx, vy)
    if dist > JOY_RAYON_SOCLE:
        vx, vy = vx / dist * JOY_RAYON_SOCLE, vy / dist * JOY_RAYON_SOCLE
    manette_x, manette_y = JOY_CENTRE_X + vx, JOY_CENTRE_Y + vy


_cache_disques = {}


def _disque(rayon, rgba):
    """Disque translucide mémorisé : pas de recréation pendant qu'on déplace une commande dans l'éditeur."""
    cle = (rayon, rgba)
    if cle not in _cache_disques:
        _cache_disques[cle] = creer_disque_translucide(rayon, rgba)
    return _cache_disques[cle]


def _borner_commande(x, y, rayon):
    """Garde toute la commande à l'intérieur de l'écran."""
    marge = rayon + 6
    return (int(round(max(marge, min(LARGEUR - marge, x)))), int(round(max(marge, min(HAUTEUR - marge, y)))))


def appliquer_controles():
    """Place le joystick et le bouton TIR d'après DISPO (position et taille choisies dans l'éditeur de commandes)."""
    global JOY_CENTRE_X, JOY_CENTRE_Y, JOY_RAYON_SOCLE, JOY_RAYON_MANETTE
    global BTN_TIR_X, BTN_TIR_Y, BTN_TIR_RAYON, rect_tir_tactile
    global manette_x, manette_y, SURF_SOCLE_JOY, SURF_BTN_TIR
    joy, tir = DISPO["joy"], DISPO["tir"]
    JOY_RAYON_SOCLE, JOY_RAYON_MANETTE = int(85 * joy["s"]), int(35 * joy["s"])
    BTN_TIR_RAYON = int(65 * tir["s"])
    JOY_CENTRE_X, JOY_CENTRE_Y = _borner_commande(joy["x"] * LARGEUR, joy["y"] * HAUTEUR, JOY_RAYON_SOCLE)
    BTN_TIR_X, BTN_TIR_Y = _borner_commande(tir["x"] * LARGEUR, tir["y"] * HAUTEUR, BTN_TIR_RAYON)
    rect_tir_tactile = pygame.Rect(BTN_TIR_X - BTN_TIR_RAYON, BTN_TIR_Y - BTN_TIR_RAYON, BTN_TIR_RAYON * 2, BTN_TIR_RAYON * 2)
    manette_x, manette_y = JOY_CENTRE_X, JOY_CENTRE_Y
    SURF_SOCLE_JOY = _disque(JOY_RAYON_SOCLE, (10, 30, 45, 85))
    SURF_BTN_TIR = _disque(BTN_TIR_RAYON, (70, 0, 25, 95))
    CTRL["k"] = 0.5 + 0.1 * PARAMS["sensibilite"]
    CTRL["dz"] = (0.0, 0.05, 0.12, 0.20, 0.30)[PARAMS["zone_morte"]] * JOY_RAYON_SOCLE


def appliquer_audio():
    vm, ve = PARAMS["vol_musique"] / 10.0, PARAMS["vol_effets"] / 10.0
    try:
        if MUSIQUE_ACTIVE:
            pygame.mixer.music.set_volume(vm)
            if vm <= 0:
                pygame.mixer.music.pause()      # musique coupée : le téléphone n'a plus à la décoder
            elif musique_lancee:
                pygame.mixer.music.unpause()
        if SON_ACTIF:
            son_tir.set_volume(0.5 * ve)
            son_explosion.set_volume(0.6 * ve)
            son_echec.set_volume(0.7 * ve)
            son_victoire.set_volume(0.7 * ve)
    except Exception as e:
        print(f"⚠️ Volume : {e}")


def appliquer_parametres(cle=None):
    """Applique les réglages (tous si cle=None, sinon seulement ceux liés à la clé modifiée)."""
    global AUTO_QUALITE, ECHELLE
    AUTO_QUALITE = (PARAMS["qualite"] == 0)
    if cle in (None, "qualite"):
        QUALITE["niveau"] = (1, 0, 1, 2)[PARAMS["qualite"]]
    if cle in (None, "saut"):
        SAUT["n"] = (1, 1, 2, 3)[PARAMS["saut"]]
    if cle in (None, "sensibilite", "zone_morte"):
        appliquer_controles()
    if cle in (None, "vol_musique", "vol_effets"):
        appliquer_audio()


def _notifs_etat():
    """État des notifications côté navigateur : actif / demande / inactif / refuse / indispo."""
    if not IS_WEB:
        return "indispo"
    try:
        return str(_pfs.window.flexNotif.etat())
    except Exception:
        return "indispo"


def _notifs_sync():
    """Garde le réglage « Rappels du jeu » fidèle à la réalité (autorisation refusée, retirée, etc.)."""
    if not IS_WEB or "notifs" not in PARAMS:
        return
    voulu = 1 if _notifs_etat() in ("actif", "demande") else 0
    if PARAMS["notifs"] != voulu:
        PARAMS["notifs"] = voulu
        sauvegarder_parametres()


def _notifs_appliquer(oui):
    try:
        f = _pfs.window.flexNotif
        if oui:
            f.activer()
        else:
            f.desactiver()
    except Exception as e:
        print(f"⚠️ Notifications : {e}")


def changer_param(cle, delta):
    options = PARAM_OPTIONS[cle]
    i = PARAMS[cle] + delta
    i = i % len(options) if len(options) <= 4 else max(0, min(len(options) - 1, i))
    if i != PARAMS[cle]:
        PARAMS[cle] = i
        appliquer_parametres(cle)
        if cle == "resolution":
            PAR["redemarrer"] = True
        if cle == "notifs":
            _notifs_appliquer(PARAMS["notifs"] == 1)
        sauvegarder_parametres()


def reinitialiser_parametres():
    PARAMS.update(PARAM_DEFAUT)
    d = dispo_par_defaut()
    DISPO["joy"], DISPO["tir"] = d["joy"], d["tir"]
    appliquer_parametres()
    sauvegarder_parametres()


def dessiner_icone_engrenage(cx, cy, r, couleur):
    for k in range(8):
        a = k * math.pi / 4
        DRAW.line(ecran, couleur, (cx + math.cos(a) * r * 0.45, cy + math.sin(a) * r * 0.45),
                  (cx + math.cos(a) * r * 0.82, cy + math.sin(a) * r * 0.82), 6)
    DRAW.circle(ecran, couleur, (cx, cy), int(r * 0.52), 4)
    DRAW.circle(ecran, couleur, (cx, cy), int(r * 0.18))


FPS_AFF = {"v": 60.0, "n": 0}


def dessiner_fps():
    FPS_AFF["n"] += 1
    if FPS_AFF["n"] % 10 == 1:
        FPS_AFF["v"] = clock.get_fps()
    v = FPS_AFF["v"]
    col = VERT_FLUO if v >= 52 else (JAUNE_CYBER if v >= 38 else ROUGE_ALERTE)
    rendu = f" (dessin 1/{SAUT['n']})" if SAUT["n"] > 1 else ""
    l1 = rendu_texte(police_petite, f"FPS {int(round(v))}{rendu}   Q{QUALITE['niveau']}   {int(round(ECHELLE * 100))}%", True, col)
    pas = f"   pas x{LOGIQUE['k']}" if LOGIQUE["k"] > 1 else ""
    l2 = rendu_texte(police_petite, f"logique {int(TMR['l'])} ms   dessin {int(TMR['r'])} ms   écran {int(TMR['f'])} ms{pas}", True, (170, 180, 210))
    larg = max(l1.get_width(), l2.get_width()) + 16
    haut = l1.get_height() + l2.get_height() + 8
    ecran.blit(obtenir_voile(larg, haut, (5, 6, 16, 160)), (10, HAUTEUR - haut - 10))
    ecran.blit(l1, (18, HAUTEUR - haut - 7))
    ecran.blit(l2, (18, HAUTEUR - haut - 7 + l1.get_height() + 2))


def adapter_qualite():
    """Mode Auto : si le jeu rame, on allège d'abord les effets, puis on saute des images ; si ça ne suffit pas,
    on note une résolution plus basse pour le PROCHAIN lancement (la résolution ne se change pas en pleine partie)."""
    global frames_total, fps_bas_consecutifs
    frames_total += 1
    if frames_total < 120 or frames_total % 20 != 0:
        return
    if etat_actuel != ETAT_JEU or en_pause or TRANS["actif"]:
        fps_bas_consecutifs = 0
        return
    fps = clock.get_fps()
    peut_effets = AUTO_QUALITE and QUALITE["niveau"] > 0
    peut_saut = PARAMS["saut"] == 0 and SAUT["n"] < 3
    suggerer = PARAMS["resolution"] == 0 and ECHELLE > 0.55 and not EXTRA["suggere"]
    if fps >= 48 or not (peut_effets or peut_saut or suggerer):
        fps_bas_consecutifs = 0
        return
    fps_bas_consecutifs += 1
    if fps_bas_consecutifs < 2:
        return
    fps_bas_consecutifs = 0
    if suggerer and not peut_effets:
        EXTRA["echelle_auto"] = 0.75 if ECHELLE > 0.8 else 0.5
        EXTRA["suggere"] = True
        sauvegarder_parametres()
    for _ in range(2 if fps < 25 else 1):
        if AUTO_QUALITE and QUALITE["niveau"] > 0:
            QUALITE["niveau"] -= 1
        elif PARAMS["saut"] == 0 and SAUT["n"] < 3:
            SAUT["n"] += 1


def lancer_benchmark():
    """Mesure les coûts réels sur CE téléphone et affiche le résultat dans les Paramètres (et dans bench_flex.txt)."""
    def mesurer(f, n):
        t = _time.perf_counter()
        for _ in range(n):
            f()
        return (_time.perf_counter() - t) * 1000.0 / n

    tm, ts = tuile_mur(COULEUR_MUR, 5), tuile_sol(COULEUR_MUR, 0, 3)

    def tuiles():
        for i in range(15):
            for j in range(8):
                ecran.blit(tm if (i + j) % 3 == 0 else ts, (i * 100, j * 90))

    def lueurs():
        for i in range(20):
            dessiner_halo(100 + i * 60, 300, 84, BLEU_CYBER, 0.8, 0)

    def ombres():
        for i in range(20):
            dessiner_ombre(100 + i * 60, 300, 44, 16)

    def calcul():
        s = 0
        for i in range(60000):
            s += i * i
        return s

    ecran.fill((8, 10, 20))
    lueurs()
    ombres()
    tuiles()
    pygame.display.flip()                       # échauffement (création des caches)
    t_fill = mesurer(lambda: ecran.fill((10, 10, 20)), 10)
    t_flip = mesurer(pygame.display.flip, 10)
    t_tuiles = mesurer(tuiles, 5)
    t_lueurs = mesurer(lueurs, 10)
    t_ombres = mesurer(ombres, 10)
    t_calcul = mesurer(calcul, 3)
    total = t_fill + t_flip + t_tuiles + t_lueurs * 0.5 + t_ombres * 0.5 + t_calcul * 0.3
    fps = 1000.0 / max(1.0, total)
    lignes = [
        f"Remplir l'écran : {t_fill:.1f} ms     Afficher (flip) : {t_flip:.1f} ms",
        f"120 tuiles : {t_tuiles:.1f} ms     20 lueurs : {t_lueurs:.1f} ms     20 ombres : {t_ombres:.1f} ms",
        f"Calcul Python : {t_calcul:.1f} ms     Écran : {LARGEUR}x{HAUTEUR}",
        f"Estimation d'une image : {total:.0f} ms  (~{fps:.0f} FPS)",
    ]
    s2 = max(0.25, ECHELLE) ** 2
    est_plein = (t_fill + t_flip + t_tuiles + t_lueurs * 0.5 + t_ombres * 0.5) / s2
    conseil = 1.0 if est_plein <= 16 else (0.75 if est_plein <= 30 else 0.5)
    lignes.append(f"Résolution conseillée : {int(conseil * 100)}%  (redémarre le jeu pour l'appliquer)")
    if PARAMS["resolution"] == 0:
        EXTRA["echelle_auto"] = conseil
        sauvegarder_parametres()
    PAR["bench"] = lignes
    try:
        with open(chemin_donnees("bench_flex.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
    except Exception:
        pass


def _compte_visible():
    """Déconnexion et suppression : seulement sur le web, joueur connecté, hors mission."""
    if not IS_WEB or PAR["origine"] in (ETAT_JEU, ETAT_PARC):
        return False
    try:
        return bool(str(_fa().uid or ""))
    except Exception:
        return False


def traiter_tap_parametres(x, y):
    for rect, genre, cle, delta in PAR["zones"]:
        if rect.collidepoint(x, y):
            if genre == "chg":
                changer_param(cle, delta)
            elif genre == "reset":
                reinitialiser_parametres()
            elif genre == "bench":
                lancer_benchmark()
            elif genre == "deco":
                sauvegarder_parametres()
                PAR["deconnexion"] = True
            elif genre == "suppr":
                sauvegarder_parametres()
                _pfs.window.location.href = "supprimer-compte.html"
            elif genre == "action" and cle == "editeur":
                lancer_transition(("etat", ETAT_EDITEUR))
            elif genre == "action" and cle == "confidentialite":
                _ouvrir_confidentialite()
            elif genre == "retour":
                sauvegarder_parametres()
                if PAR["origine"] == ETAT_JEU:
                    lancer_transition(("retour_jeu",), DUREE_CHARGEMENT_RAPIDE)
                elif PAR["origine"] == ETAT_PARC:
                    lancer_transition(("retour_parc",), DUREE_CHARGEMENT_RAPIDE)      # retour dans la mission (menu pause)
                else:
                    lancer_transition(("etat", ETAT_MENU))
            return


def dessiner_parametres():
    _notifs_sync()
    dessiner_fond_menu()
    pw = min(780, LARGEUR - 40)
    px0 = LARGEUR // 2 - pw // 2
    dessiner_panneau_neon(px0, pw, BLEU_CYBER, False, 215)
    dessiner_titre_glitch("PARAMÈTRES", police_titre, LARGEUR // 2, 50)
    note = None
    if PAR["redemarrer"]:
        note = "Redémarre le jeu pour appliquer la nouvelle résolution"
    elif PARAMS["resolution"] == 0 and EXTRA.get("echelle_auto") not in (None, ECHELLE):
        note = f"Résolution automatique au prochain lancement : {int(EXTRA['echelle_auto'] * 100)}%"
    if note:
        tn_ = rendu_texte(police_petite, note, True, JAUNE_CYBER)
        ecran.blit(tn_, (LARGEUR // 2 - tn_.get_width() // 2, 110))

    y_zone = 130
    nb_sections = sum(1 for d in PARAM_DEFS if len(d) == 2)
    nb_lignes = len(PARAM_DEFS) - nb_sections
    hauteur_contenu = nb_sections * 50 + nb_lignes * 74 + 180 + (len(PAR["bench"]) * 26 + 16 if PAR["bench"] else 0) + 40 + (150 if _compte_visible() else 0)
    hauteur_visible = HAUTEUR - y_zone - 8
    defil_max = max(0, hauteur_contenu - hauteur_visible)
    PAR["scroll"] = max(-defil_max, min(0, PAR["scroll"]))

    zones = [(rect_retour_infos, "retour", None, 0)]
    couleurs_section = (ROSE_SYNTH, BLEU_CYBER, JAUNE_CYBER, VIOLET_CYBER)
    idx_section = 0
    y = y_zone + 6 + PAR["scroll"]
    ecran.set_clip(pygame.Rect(px0 - 14, y_zone, pw + 28, HAUTEUR - y_zone))
    for defn in PARAM_DEFS:
        if len(defn) == 2:
            col = couleurs_section[idx_section % 4]
            idx_section += 1
            if y_zone - 50 < y < HAUTEUR:
                t = rendu_texte(police_jeu, defn[1], True, col)
                ecran.blit(t, (px0 + 28, int(y + 8)))
                DRAW.line(ecran, eclaircir(col, 0.5), (px0 + 28, int(y + 40)), (px0 + pw - 28, int(y + 40)), 2)
            y += 50
            continue
        if defn[0] == "ACTION":
            if y_zone - 66 < y < HAUTEUR:
                r = pygame.Rect(px0 + 24, int(y), pw - 48, 62)
                DRAW.rect(ecran, (10, 13, 28), r, border_radius=12)
                DRAW.rect(ecran, eclaircir(VIOLET_CYBER, 0.5), r, 2, border_radius=12)
                tl = rendu_texte(police_aide, defn[1], True, BLANC_NEON)
                ecran.blit(tl, (r.x + 18, r.centery - tl.get_height() // 2))
                rb = pygame.Rect(r.right - 232, r.y + 8, 214, 46)
                bouton_neon(rb, VIOLET_CYBER, "LIRE" if defn[2] == "confidentialite" else "MODIFIER", police_petite, plein=True)
                if y_zone + 8 < r.centery < HAUTEUR - 8:
                    zones.append((rb, "action", defn[2], 0))
            y += 74
            continue
        cle, label, options, _defaut = defn
        if y_zone - 66 < y < HAUTEUR:
            r = pygame.Rect(px0 + 24, int(y), pw - 48, 62)
            DRAW.rect(ecran, (10, 13, 28), r, border_radius=12)
            DRAW.rect(ecran, eclaircir(BLEU_CYBER, 0.35), r, 2, border_radius=12)
            tl = rendu_texte(police_aide, label, True, BLANC_NEON)
            ecran.blit(tl, (r.x + 18, r.centery - tl.get_height() // 2))
            lc = min(320, r.width // 2 + 10)
            xc = r.right - 12 - lc
            rg = pygame.Rect(xc, r.y + 8, 46, 46)
            rd = pygame.Rect(xc + lc - 46, r.y + 8, 46, 46)
            for rr, sens in ((rg, -1), (rd, 1)):
                DRAW.rect(ecran, (14, 20, 44), rr, border_radius=10)
                DRAW.rect(ecran, BLEU_CYBER, rr, 2, border_radius=10)
                cx_, cy_ = rr.center
                DRAW.lines(ecran, BLANC_NEON, False,
                           [(cx_ - sens * 6, cy_ - 11), (cx_ + sens * 6, cy_), (cx_ - sens * 6, cy_ + 11)], 4)
            valeur = options[PARAMS[cle]]
            cv = VERT_FLUO if valeur == "Oui" else ((150, 160, 190) if valeur == "Non" else CYAN_NEON)
            tv = rendu_texte(police_aide, valeur, True, cv)
            ecran.blit(tv, (xc + lc // 2 - tv.get_width() // 2, r.centery - tv.get_height() // 2))
            if y_zone + 8 < r.centery < HAUTEUR - 8:
                zones.append((rg, "chg", cle, -1))
                zones.append((rd, "chg", cle, 1))
                zones.append((pygame.Rect(xc + 46, r.y, lc - 92, 62), "chg", cle, 1))
        y += 74
    rr = pygame.Rect(px0 + 60, int(y + 14), pw - 120, 56)
    if y_zone - 60 < y + 14 < HAUTEUR:
        bouton_neon(rr, ROUGE_ALERTE, "RÉTABLIR PAR DÉFAUT", police_bouton)
        if y_zone < rr.centery < HAUTEUR - 8:
            zones.append((rr, "reset", None, 0))
    rb = pygame.Rect(px0 + 60, int(y + 84), pw - 120, 56)
    if y_zone - 60 < y + 84 < HAUTEUR:
        bouton_neon(rb, VIOLET_CYBER, "TEST DE PERFORMANCE", police_bouton)
        if y_zone < rb.centery < HAUTEUR - 8:
            zones.append((rb, "bench", None, 0))
    for k_b, ligne_b in enumerate(PAR["bench"]):
        yb = int(y + 84 + 56 + 14 + k_b * 26)
        if y_zone - 26 < yb < HAUTEUR:
            tb = rendu_texte(police_petite, ligne_b, True, CYAN_NEON if k_b == len(PAR["bench"]) - 1 else BLANC_NEON)
            ecran.blit(tb, (LARGEUR // 2 - tb.get_width() // 2, yb))
    if _compte_visible():
        yc = int(y + 84 + 56 + 14 + len(PAR["bench"]) * 26)
        for genre, texte, col in (("deco", "DÉCONNEXION", BLEU_CYBER), ("suppr", "SUPPRIMER MON COMPTE", ROUGE_ALERTE)):
            rc = pygame.Rect(px0 + 60, yc, pw - 120, 56)
            if y_zone - 60 < yc < HAUTEUR:
                bouton_neon(rc, col, texte, police_bouton)
                if y_zone < rc.centery < HAUTEUR - 8:
                    zones.append((rc, genre, None, 0))
            yc += 70
    ecran.set_clip(None)
    PAR["zones"] = zones

    if defil_max > 0:
        x_barre, haut_piste = px0 + pw - 9, y_zone + 6
        long_piste = HAUTEUR - y_zone - 22
        long_pouce = max(30, int(long_piste * hauteur_visible / float(hauteur_contenu)))
        y_pouce = haut_piste + int((long_piste - long_pouce) * (-PAR["scroll"]) / float(defil_max))
        DRAW.rect(ecran, (16, 20, 40), (x_barre, haut_piste, 4, long_piste), border_radius=2)
        DRAW.rect(ecran, BLEU_CYBER, (x_barre, y_pouce, 4, long_pouce), border_radius=2)
        if PAR["scroll"] > -6:
            indice = rendu_texte(police_petite, "Glisse pour voir les autres réglages", True, BLEU_CYBER)
            ecran.blit(obtenir_voile(indice.get_width() + 30, 34, (5, 6, 16, 200)), (LARGEUR // 2 - indice.get_width() // 2 - 15, HAUTEUR - 50))
            ecran.blit(indice, (LARGEUR // 2 - indice.get_width() // 2, HAUTEUR - 41))

    bouton_neon(rect_retour_infos, ROUGE_ALERTE, "< RETOUR", police_bouton)


# ==================== BOUTIQUE ET ÉCONOMIE ====================
# Les pièces se gagnent en fin de mission ; la boutique les transforme en bouclier, armes, améliorations et skins de laser.
CHEMIN_BOUTIQUE = chemin_donnees("boutique_flex.json")

# Articles à niveaux : clé, nom, description, prix de chaque niveau, libellé de l'effet pour le niveau 0, 1, 2...
# (les prix sont volontairement élevés : une mission rapporte environ 300 pièces)
BOUTIQUE_ARTICLES = [
    {"section": "ARMURE"},
    {"cle": "bouclier", "nom": "Bouclier énergétique", "desc": "Absorbe des coups de drone ou de Boss",
     "prix": [800, 2200, 5000], "effets": ["Aucun", "1 coup", "2 coups", "3 coups"]},
    {"cle": "reactive", "nom": "Armure réactive", "desc": "Après un coup encaissé par le bouclier, tu restes invulnérable plus longtemps",
     "prix": [900, 2400, 5200], "effets": ["Normale", "+0,5 s", "+1 s", "+1,5 s"]},
    {"cle": "regen", "nom": "Bouclier régénérant", "desc": "Ton bouclier regagne des charges tout seul (il faut déjà posséder un bouclier)",
     "prix": [1800, 4200, 8500], "effets": ["Aucune", "1 charge / 30 s", "1 charge / 22 s", "1 charge / 15 s"]},
    {"cle": "secours", "nom": "Seconde chance", "desc": "Un coup fatal est annulé : tu repars aussitôt, invulnérable quelques secondes",
     "prix": [3500, 9000], "effets": ["Aucune", "1 fois / mission", "2 fois / mission"]},
    {"section": "ARMES"},
    {"cle": "cadence", "nom": "Cadence de tir", "desc": "Tire plus vite quand tu maintiens TIR",
     "prix": [600, 1500, 3200, 6000], "effets": ["Normale", "+12%", "+28%", "+50%", "+80%"]},
    {"cle": "degats", "nom": "Puissance anti-Boss", "desc": "Plus de dégâts contre le Boss",
     "prix": [900, 2400, 5200], "effets": ["Normale", "+40%", "+80%", "+120%"]},
    {"cle": "perfo", "nom": "Tir perforant", "desc": "Le laser traverse plusieurs drones",
     "prix": [1100, 2800, 6000], "effets": ["Aucun", "1 drone", "2 drones", "3 drones"]},
    {"cle": "critique", "nom": "Tir critique", "desc": "Certains tirs font le double de dégâts contre le Boss",
     "prix": [1000, 2600, 5600], "effets": ["Aucun", "8% de chance", "16% de chance", "25% de chance"]},
    {"cle": "vit_balle", "nom": "Laser accéléré", "desc": "Ton laser file plus vite : plus difficile à rater",
     "prix": [800, 2000, 4500], "effets": ["Normal", "+12%", "+25%", "+40%"]},
    {"section": "GADGETS"},
    {"cle": "hack", "nom": "Hack accéléré", "desc": "Le CORE se pirate plus vite",
     "prix": [700, 1800, 4000], "effets": ["Normal", "+25%", "+50%", "+80%"]},
    {"cle": "potion", "nom": "Potions prolongées", "desc": "Chaque potion donne plus de temps",
     "prix": [500, 1500], "effets": ["+5 s", "+7 s", "+9 s"]},
    {"cle": "chrono", "nom": "Chrono étendu", "desc": "Plus de temps au départ de la mission",
     "prix": [700, 1800, 4000], "effets": ["+0 s", "+5 s", "+10 s", "+15 s"]},
    {"cle": "bottes", "nom": "Bottes turbo", "desc": "Tu cours plus vite pendant les missions",
     "prix": [900, 2300, 5000], "effets": ["Normale", "+6%", "+12%", "+18%"]},
    {"cle": "brouilleur", "nom": "Brouilleur de drones", "desc": "Les drones et le Boss se déplacent plus lentement",
     "prix": [1200, 3000, 6500], "effets": ["Aucun", "-6%", "-12%", "-18%"]},
    {"cle": "aimant", "nom": "Aimant à potions", "desc": "Tu ramasses les potions de plus loin",
     "prix": [600, 1600], "effets": ["Normal", "+25 px", "+50 px"]},
    {"cle": "gen_potion", "nom": "Générateur de potions", "desc": "Les potions apparaissent plus souvent",
     "prix": [800, 2200, 4800], "effets": ["Normal", "-20% d'attente", "-35% d'attente", "-50% d'attente"]},
    {"section": "SKINS DE LASER"},
]
# Skins : identifiant, nom, prix, couleur du laser, couleur de sa traînée
SKINS_LASER = [
    # --- COMMUNS
    ("cyan", "Cyan néon", 0, (0, 235, 255), (0, 80, 150)),
    ("rose", "Rose synthwave", 600, (255, 70, 200), (140, 20, 100)),
    ("acide", "Vert acide", 600, (170, 255, 0), (70, 120, 0)),
    ("rouge", "Rouge alerte", 800, (255, 60, 60), (130, 10, 20)),
    ("blanc", "Blanc glacé", 800, (235, 245, 255), (90, 120, 160)),
    ("orange", "Orange solaire", 700, (255, 150, 40), (140, 60, 0)),
    ("turquoise", "Turquoise lagon", 700, (40, 230, 210), (0, 90, 100)),
    ("citron", "Citron flash", 900, (255, 245, 80), (130, 120, 0)),
    # --- RARES
    ("or", "Or électrique", 1800, (255, 205, 50), (140, 90, 0)),
    ("violet", "Violet plasma", 1800, (175, 95, 255), (80, 30, 150)),
    ("magenta", "Magenta pulsar", 2400, (255, 0, 160), (110, 0, 90)),
    ("azur", "Bleu électrique", 2400, (60, 140, 255), (10, 50, 150)),
    ("lave", "Lave en fusion", 3200, (255, 120, 20), (150, 30, 0)),
    ("emeraude", "Émeraude toxique", 3200, (40, 255, 150), (0, 100, 60)),
    ("corail", "Corail néon", 2000, (255, 110, 120), (140, 30, 50)),
    ("indigo", "Indigo profond", 2600, (110, 100, 255), (30, 20, 130)),
    ("menthe", "Menthe polaire", 3000, (150, 255, 200), (30, 130, 100)),
    # --- ÉPIQUES
    ("aurore", "Aurore boréale", 6000, (120, 255, 220), (130, 60, 200)),
    ("venin", "Venin radioactif", 7000, (200, 255, 40), (40, 110, 20)),
    ("rubis", "Rubis sang", 8000, (255, 30, 90), (100, 0, 40)),
    ("glace", "Cristal polaire", 9500, (190, 240, 255), (60, 150, 230)),
    ("pourpre", "Pourpre royal", 6500, (200, 80, 255), (70, 0, 120)),
    ("braise", "Braise ardente", 8500, (255, 190, 60), (190, 40, 0)),
    ("nebuleuse", "Nébuleuse", 10500, (255, 140, 230), (60, 40, 180)),
    # --- LÉGENDAIRES (les deux animés sont Arc-en-ciel et Flex Pulse)
    ("soleil_noir", "Soleil noir", 16000, (255, 255, 255), (70, 0, 140)),
    ("obsidienne", "Obsidienne", 17000, (150, 90, 255), (8, 0, 30)),
    ("arcenciel", "Arc-en-ciel", 20000, (255, 0, 0), (120, 0, 0)),
    ("diamant", "Diamant pur", 24000, (225, 250, 255), (110, 200, 255)),
    ("flex_pulse", "Flex Pulse", 28000, (0, 235, 255), (255, 0, 180)),
    # --- EXCLUSIF : jamais en vente, débloqué en terminant tous les défis de 3 semaines
    ("champion", "Champion Flex", 0, (255, 215, 0), (255, 80, 0)),
]
# Rareté de chaque skin : C = commun, R = rare, E = épique, L = légendaire
RARETE_SKIN = {"cyan": "C", "rose": "C", "acide": "C", "rouge": "C", "blanc": "C", "orange": "C", "turquoise": "C", "citron": "C",
               "or": "R", "violet": "R", "magenta": "R", "azur": "R", "lave": "R", "emeraude": "R", "corail": "R", "indigo": "R", "menthe": "R",
               "aurore": "E", "venin": "E", "rubis": "E", "glace": "E", "pourpre": "E", "braise": "E", "nebuleuse": "E",
               "obsidienne": "L", "soleil_noir": "L", "arcenciel": "L", "diamant": "L", "flex_pulse": "L", "champion": "L"}
EXCLUSIFS = ("champion",)                      # skins qu'on ne peut pas acheter
RARETES_INFO = {"C": ("COMMUN", (170, 180, 200)), "R": ("RARE", (60, 150, 255)),
                "E": ("ÉPIQUE", (190, 100, 255)), "L": ("LÉGENDAIRE", (255, 200, 50))}
SKINS_ANIMES = ("arcenciel", "flex_pulse")      # couleurs qui changent en continu
ARTICLES_NIVEAUX = {a["cle"]: a for a in BOUTIQUE_ARTICLES if "cle" in a}

DEFIS_VIDE = {"semaine": 0, "liste": [], "progres": {}, "valides": [], "bonus": False, "completes": 0, "serie": 0,
              "diff": 3, "precedents": [], "v": 2}
BOUTIQUE = {"pieces": 0, "niveaux": {}, "skins": ["cyan"], "skin_actif": "cyan", "faits": [], "etoiles": {},
            "defis": dict(DEFIS_VIDE), "santa_fait": False, "skin_noel": False, "skin_noel_actif": False, "persos": []}
STATS = {"bouclier": 0, "cadence": 8, "degats": 1.0, "perfo": 0, "hack": 1.0, "potion": 0, "chrono": 0,
         "reactive": 0, "regen": 0, "secours": 0, "critique": 0.0, "vit_balle": 1.0, "bottes": 1.0, "brouilleur": 1.0, "aimant": 0, "gen_potion": 1.0}
LASER = {"main": SKINS_LASER[0][3], "trail": SKINS_LASER[0][4]}
MISSION = {"drones": 0, "recompense": None, "versee": False, "duree": 1, "defis_ok": []}      # suivi de la mission en cours
ETAT_JOUEUR = {"bouclier": 0, "invuln": 0, "secours": 0, "regen": 0}                         # bouclier restant et invulnérabilité (en pas de logique)
BQ = {"scroll": 0.0, "drag": False, "id": None, "y": 0.0, "x0": 0.0, "y0": 0.0, "moved": False,
      "zones": [], "msg": "", "msg_couleur": VERT_FLUO, "msg_t": -10000}


def charger_boutique():
    d, statut = lire_json_signe(CHEMIN_BOUTIQUE)
    if statut == "altere":
        signaler_sauvegarde_alteree()
        return
    if d is None:
        return
    try:
        if isinstance(d.get("pieces"), int) and d["pieces"] >= 0:
            BOUTIQUE["pieces"] = d["pieces"]
        for cle, art in ARTICLES_NIVEAUX.items():
            v = d.get("niveaux", {}).get(cle, 0)
            if isinstance(v, int) and 0 <= v <= len(art["prix"]):
                BOUTIQUE["niveaux"][cle] = v
        ids = [s[0] for s in SKINS_LASER]
        BOUTIQUE["skins"] = [s for s in d.get("skins", []) if s in ids]
        if "cyan" not in BOUTIQUE["skins"]:
            BOUTIQUE["skins"].insert(0, "cyan")
        actif = d.get("skin_actif")
        BOUTIQUE["skin_actif"] = actif if actif in BOUTIQUE["skins"] else "cyan"
        BOUTIQUE["faits"] = [n for n in d.get("faits", []) if isinstance(n, int)]
        BOUTIQUE["etoiles"] = {k: v for k, v in d.get("etoiles", {}).items() if isinstance(v, int) and 1 <= v <= 3}
        BOUTIQUE["defis"] = _defis_depuis_sauvegarde(d.get("defis"))
        BOUTIQUE["persos"] = [p for p in d.get("persos", []) if p in SKIN_IDS]   # personnages achetés avec des pièces
        BOUTIQUE["santa_fait"] = d.get("santa_fait") is True               # mission Santa's Secret déjà accomplie (récompenses reçues)
        BOUTIQUE["skin_noel"] = d.get("skin_noel") is True                 # skin « Commando du Père Noël » débloqué
        BOUTIQUE["skin_noel_actif"] = BOUTIQUE["skin_noel"] and d.get("skin_noel_actif") is True
    except Exception as e:
        print(f"⚠️ Boutique illisible : {e}")
    if statut == "ancien":
        sauvegarder_boutique()            # une ancienne sauvegarde (sans signature) est acceptée une fois, puis signée


def sauvegarder_boutique():
    try:
        ecrire_json_signe(CHEMIN_BOUTIQUE, BOUTIQUE)
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder la boutique : {e}")


def recalculer_stats():
    """Traduit les niveaux achetés en valeurs de jeu."""
    n = BOUTIQUE["niveaux"]
    STATS["bouclier"] = n.get("bouclier", 0)
    STATS["cadence"] = (8, 7, 6, 5, 4)[n.get("cadence", 0)]
    STATS["degats"] = (1.0, 1.4, 1.8, 2.2)[n.get("degats", 0)]
    STATS["perfo"] = n.get("perfo", 0)
    STATS["hack"] = (1.0, 1.25, 1.5, 1.8)[n.get("hack", 0)]
    STATS["potion"] = (0, 120, 240)[n.get("potion", 0)]
    STATS["chrono"] = (0, 300, 600, 900)[n.get("chrono", 0)]
    STATS["reactive"] = (0, 30, 60, 90)[n.get("reactive", 0)]                  # images d'invulnérabilité en plus après un coup absorbé
    STATS["regen"] = (0, 1800, 1320, 900)[n.get("regen", 0)]                   # images entre deux charges de bouclier (0 = aucune)
    STATS["secours"] = n.get("secours", 0)
    STATS["critique"] = (0.0, 0.08, 0.16, 0.25)[n.get("critique", 0)]
    STATS["vit_balle"] = (1.0, 1.12, 1.25, 1.40)[n.get("vit_balle", 0)]
    STATS["bottes"] = (1.0, 1.06, 1.12, 1.18)[n.get("bottes", 0)]
    STATS["brouilleur"] = (1.0, 0.94, 0.88, 0.82)[n.get("brouilleur", 0)]
    STATS["aimant"] = (0, 25, 50)[n.get("aimant", 0)]
    STATS["gen_potion"] = (1.0, 0.8, 0.65, 0.5)[n.get("gen_potion", 0)]


def couleurs_skin(sid):
    """Couleurs (laser, traînée) d'un skin ; les skins animés changent avec le temps."""
    t = pygame.time.get_ticks() / 1000.0
    if sid == "arcenciel":
        p = (int(127 + 128 * math.sin(t * 2.2)), int(127 + 128 * math.sin(t * 2.2 + 2.094)), int(127 + 128 * math.sin(t * 2.2 + 4.188)))
        return p, (p[0] * 45 // 100, p[1] * 45 // 100, p[2] * 45 // 100)
    if sid == "flex_pulse":
        k = (math.sin(t * 3.0) + 1.0) / 2.0
        a, b = (0, 235, 255), (255, 0, 180)
        p = tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
        q = tuple(int(b[i] + (a[i] - b[i]) * k) for i in range(3))
        return p, tuple(c * 55 // 100 for c in q)
    for ident, _nom, _prix, principal, traine in SKINS_LASER:
        if ident == sid:
            return principal, traine
    return SKINS_LASER[0][3], SKINS_LASER[0][4]


def appliquer_skin():
    LASER["main"], LASER["trail"] = couleurs_skin(BOUTIQUE["skin_actif"])


def animer_skin():
    """À appeler à chaque image : fait vivre les skins animés (arc-en-ciel, pulse)."""
    if BOUTIQUE["skin_actif"] in SKINS_ANIMES:
        LASER["main"], LASER["trail"] = couleurs_skin(BOUTIQUE["skin_actif"])


def niveau_article(cle):
    return BOUTIQUE["niveaux"].get(cle, 0)


# ---------------------------------------------------------------- dégâts subis et récompenses
def subir_degats(message):
    """Retourne True si le joueur est vaincu ; False si le bouclier (ou l'invulnérabilité) a encaissé le coup."""
    global partie_perdue, message_defaite
    if ETAT_JOUEUR["invuln"] > 0:
        return False
    if message in ("ÉCRASÉ PAR LE BOSS", "BRÛLÉ PAR LE BOSS") and POUV.get("boss_boucliers", 0) > 0:
        POUV["boss_boucliers"] -= 1                 # pouvoir du personnage : absorbe un coup du boss
        ETAT_JOUEUR["invuln"] = 90
        creer_explosion(joueur_x, joueur_y, (120, 220, 255), 18, 6.0, 5.0)
        if SON_ACTIF:
            son_explosion.play()
        return False
    if message == "SYSTÈME CORROMPU" and POUV.get("survie", 0) > 0:
        POUV["survie"] -= 1                         # pouvoir du personnage : survit à un drone de plus
        ETAT_JOUEUR["invuln"] = 45
        creer_explosion(joueur_x, joueur_y, (255, 120, 140), 18, 6.0, 4.0)
        if SON_ACTIF:
            son_explosion.play()
        return False
    if ETAT_JOUEUR["bouclier"] > 0:
        ETAT_JOUEUR["bouclier"] -= 1
        ETAT_JOUEUR["invuln"] = 90 + STATS["reactive"]
        creer_explosion(joueur_x, joueur_y, LASER["main"], 18, 6.0, 5.0)
        if SON_ACTIF:
            son_explosion.play()
        return False
    if ETAT_JOUEUR.get("secours", 0) > 0:               # article « Seconde chance » : le coup fatal est annulé
        ETAT_JOUEUR["secours"] -= 1
        ETAT_JOUEUR["invuln"] = 150
        creer_explosion(joueur_x, joueur_y, (255, 230, 120), 24, 7.0, 5.0)
        if SON_ACTIF:
            son_explosion.play()
        return False
    partie_perdue = True
    message_defaite = message
    if SON_ACTIF:
        son_echec.play()
    return True


def calculer_recompense(victoire):
    drones = MISSION["drones"]
    mult_or = 1.0 + _cfg().get("or", 0) / 100.0                   # pouvoir « chasseur d'or »
    if not victoire:
        return {"total": int((drones // 3) * mult_or), "base": 0, "temps": 0, "drones": drones, "boss": 0, "reduite": False}
    n = niveau_actuel
    base = 200 + 15 * n
    temps = max(0, temps_restant_frames) // 60 // 2
    bonus_drones = drones * 3
    boss = (500 + 60 * ((n + 1) // 5)) if niveau_data["est_boss"] else 0
    total = base + temps + bonus_drones + boss
    reduite = n in BOUTIQUE["faits"]
    if reduite:
        total //= 2                                  # niveau déjà réussi : gains divisés par 2
    total = max(1, int(total * mult_or))
    return {"total": total, "base": base, "temps": temps, "drones": bonus_drones, "boss": boss, "reduite": reduite}


def accorder_recompense(victoire):
    """Verse les pièces de la mission (une seule fois par partie)."""
    if MISSION["versee"]:
        return
    MISSION["versee"] = True
    if MP["actif"]:                      # multijoueur (étape 1) : aucune pièce ni défi
        MISSION["recompense"] = {"total": 0, "base": 0, "temps": 0, "drones": 0, "boss": 0, "reduite": False}
        return
    r = calculer_recompense(victoire)
    MISSION["recompense"] = r
    BOUTIQUE["pieces"] += r["total"]
    if victoire and niveau_actuel not in BOUTIQUE["faits"]:
        BOUTIQUE["faits"].append(niveau_actuel)
    try:
        defis_evenement(victoire, r)
    except Exception as e:
        print(f"⚠️ Défis : {e}")
    sauvegarder_boutique()


# ---------------------------------------------------------------- achats
def message_boutique(texte, couleur):
    BQ["msg"], BQ["msg_couleur"], BQ["msg_t"] = texte, couleur, pygame.time.get_ticks()


def acheter_niveau(cle):
    art = ARTICLES_NIVEAUX[cle]
    niv = niveau_article(cle)
    if niv >= len(art["prix"]):
        message_boutique("Déjà au niveau maximum", JAUNE_CYBER)
        return
    prix = art["prix"][niv]
    if BOUTIQUE["pieces"] < prix:
        message_boutique(f"Il te manque {prix - BOUTIQUE['pieces']} pièces", ROUGE_ALERTE)
        return
    BOUTIQUE["pieces"] -= prix
    BOUTIQUE["niveaux"][cle] = niv + 1
    recalculer_stats()
    sauvegarder_boutique()
    message_boutique(f"{art['nom']} : niveau {niv + 1} acheté !", VERT_FLUO)


def acheter_ou_equiper_skin(sid):
    for ident, nom, prix, _principal, _traine in SKINS_LASER:
        if ident != sid:
            continue
        if sid not in BOUTIQUE["skins"]:
            if BOUTIQUE["pieces"] < prix:
                message_boutique(f"Il te manque {prix - BOUTIQUE['pieces']} pièces", ROUGE_ALERTE)
                return
            BOUTIQUE["pieces"] -= prix
            BOUTIQUE["skins"].append(sid)
            message_boutique(f"Skin « {nom} » acheté et équipé !", VERT_FLUO)
        else:
            message_boutique(f"Skin « {nom} » équipé", VERT_FLUO)
        BOUTIQUE["skin_actif"] = sid
        appliquer_skin()
        sauvegarder_boutique()
        return


def traiter_tap_boutique(x, y):
    for rect, genre, cle in BQ["zones"]:
        if rect.collidepoint(x, y):
            if genre == "niveau":
                BQ["sel"] = ("art", cle)
                acheter_niveau(cle)
            elif genre == "skin":
                BQ["sel"] = ("skin", cle)
                acheter_ou_equiper_skin(cle)
            elif genre == "carte":
                BQ["sel"] = cle
            elif genre == "retour":
                lancer_transition(("etat", ETAT_MENU))
            return


def gerer_liste_tactile(liste, event, etat_cible, action_tap):
    """Défilement au doigt d'un écran à liste ; un simple toucher (sans glisser) appelle action_tap(x, y)."""
    if etat_actuel == etat_cible:
        if event.type == pygame.FINGERDOWN:
            liste.update(drag=True, id=event.finger_id, y=event.y * HAUTEUR, x0=event.x * LARGEUR, y0=event.y * HAUTEUR, moved=False)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not liste["drag"]:
            p = pos_ev(event)
            liste.update(drag=True, id="souris", y=p[1], x0=p[0], y0=p[1], moved=False)
        elif event.type == pygame.FINGERMOTION and liste["drag"] and event.finger_id == liste["id"]:
            y_nouveau = event.y * HAUTEUR
            liste["scroll"] += y_nouveau - liste["y"]
            liste["y"] = y_nouveau
            if abs(y_nouveau - liste["y0"]) > 14:
                liste["moved"] = True
        elif event.type == pygame.MOUSEMOTION and liste["drag"] and liste["id"] == "souris":
            y_nouveau = pos_ev(event)[1]
            liste["scroll"] += y_nouveau - liste["y"]
            liste["y"] = y_nouveau
            if abs(y_nouveau - liste["y0"]) > 14:
                liste["moved"] = True
    if liste["drag"] and ((event.type == pygame.MOUSEBUTTONUP and liste["id"] == "souris") or
                          (event.type == pygame.FINGERUP and event.finger_id == liste["id"])):
        liste["drag"], liste["id"] = False, None
        if not liste["moved"] and etat_actuel == etat_cible and not TRANS["actif"]:
            action_tap(liste["x0"], liste["y0"])



# ==================== DÉFIS HEBDOMADAIRES ====================
# Chaque semaine (du lundi 00:00 UTC au dimanche soir), 4 défis tirés au sort (les mêmes pour tous les joueurs).
# Récompense en pièces à chaque défi réussi + bonus si les 4 sont terminés ; 3 semaines parfaites = skin « Champion Flex ».
DEFIS_NB = 4
DEFIS_BONUS = 250
DEFIS_SEMAINES_CHAMPION = 3
# type : (cible min, cible max, pas, récompense par unité, récompense fixe)
DEFIS_MODELES = {
    "missions":   (4, 8, 1, 15, 0),
    "drones":     (50, 120, 10, 1, 0),
    "boss":       (1, 3, 1, 70, 0),
    "pieces":     (600, 1200, 200, 0.125, 0),
    "rapides":    (2, 4, 1, 35, 0),
    "haut_niveau": (5, 15, 1, 4, 60),
    "serie":      (2, 4, 1, 45, 0),
    "total_etoiles": (6, 15, 1, 8, 0),
    "piece_unique": (150, 400, 50, 0.2, 20),
    "drones_mission": (15, 40, 5, 3, 0),
    # défis de découverte : ils avancent dans le Parc, quand on trouve des puces, des clés ou des lieux secrets
    "puces":      (3, 6, 1, 18, 0),
    "cles":       (1, 2, 1, 70, 0),
    "lieux":      (1, 3, 1, 50, 0),
    "decouvertes": (4, 8, 1, 14, 0),
}
DEFIS_EXPLO = ("puces", "cles", "lieux", "decouvertes")
DEFIS_NOTIFS = []                       # défis réussis dans le Parc (affichés là-bas)
DEFIS_UNIQUES = ("haut_niveau", "piece_unique", "drones_mission")      # défis à réussir en une seule mission (objectif = 1)
DEFIS_MAX = {"missions": 15, "drones": 300, "boss": 5, "pieces": 2800, "rapides": 8, "serie": 6,
             "total_etoiles": 30, "haut_niveau": 999, "piece_unique": 640, "drones_mission": 90,
             "puces": 10, "cles": 3, "lieux": 4, "decouvertes": 12}
DEFIS_DIFF_MAX = 10          # difficulté de 1 à 10 ; elle monte quand le joueur réussit tout, baisse quand il réussit peu


def bonus_defis(d):
    """Le bonus de semaine complète grandit avec la difficulté."""
    return max(150, DEFIS_BONUS + 25 * (d["diff"] - 3))
DEF = {"scroll": 0.0, "drag": False, "id": None, "y": 0.0, "x0": 0.0, "y0": 0.0, "moved": False, "zones": []}


def texte_defi(defi):
    n, k = defi["cible"], defi["type"]
    if k == "missions":
        return f"Remporte {n} missions"
    if k == "drones":
        return f"Détruis {n} drones"
    if k == "boss":
        return "Bats 1 boss" if n == 1 else f"Bats {n} boss"
    if k == "pieces":
        return f"Gagne {n} pièces en missions"
    if k == "rapides":
        return f"Réussis {n} missions avec 40 % du temps restant"
    if k == "haut_niveau":
        return f"Remporte une mission de niveau {n} ou plus"
    if k == "serie":
        return f"Enchaîne {n} victoires d'affilée"
    if k == "total_etoiles":
        return f"Gagne {n} étoiles au total"
    if k == "piece_unique":
        return f"Gagne {n} pièces en une seule mission"
    if k == "drones_mission":
        return f"Détruis {n} drones en une seule mission"
    if k == "puces":
        return f"Trouve {n} puce{'s' if n > 1 else ''} de données dans le Parc"
    if k == "cles":
        return f"Trouve {n} clé{'s' if n > 1 else ''} néon dans le Parc"
    if k == "lieux":
        return f"Découvre {n} lieu{'x' if n > 1 else ''} secret{'s' if n > 1 else ''} dans le Parc"
    if k == "decouvertes":
        return f"Trouve {n} objets cachés ou lieux secrets"
    return "Défi"


def _defis_depuis_sauvegarde(dd):
    """Relit les défis d'une sauvegarde en vérifiant chaque valeur."""
    d = {"semaine": 0, "liste": [], "progres": {}, "valides": [], "bonus": False, "completes": 0, "serie": 0,
         "diff": 3, "precedents": [], "v": 1}
    if not isinstance(dd, dict):
        return d
    try:
        d["semaine"] = max(0, int(dd.get("semaine", 0)))
        for x in dd.get("liste", []):
            if isinstance(x, dict) and x.get("type") in DEFIS_MODELES:
                d["liste"].append({"id": x["type"], "type": x["type"], "cible": max(1, int(x.get("cible", 1))),
                                   "recomp": max(0, int(x.get("recomp", 0)))})
        ids = [x["id"] for x in d["liste"]]
        d["progres"] = {k: max(0, int(v)) for k, v in dict(dd.get("progres", {})).items() if k in ids}
        d["valides"] = [k for k in dd.get("valides", []) if k in ids]
        d["bonus"] = bool(dd.get("bonus", False))
        d["completes"] = max(0, int(dd.get("completes", 0)))
        d["serie"] = max(0, int(dd.get("serie", 0)))
        d["diff"] = max(1, min(DEFIS_DIFF_MAX, int(dd.get("diff", 3))))
        d["precedents"] = [k for k in dd.get("precedents", []) if k in DEFIS_MODELES]
        d["v"] = max(1, min(2, int(dd.get("v", 1))))
    except Exception:
        return {"semaine": 0, "liste": [], "progres": {}, "valides": [], "bonus": False, "completes": 0, "serie": 0,
                "diff": 3, "precedents": [], "v": 1}
    return d


def semaine_courante():
    """Numéro de la semaine (elle commence le lundi à 00:00 UTC)."""
    jours = int(heure_serveur_s() // 86400)
    return (jours + 3) // 7


def fin_semaine_s(semaine):
    return ((semaine + 1) * 7 - 3) * 86400


def generer_defis(semaine, diff=3, precedents=()):
    """Tire au sort les défis de la semaine. La difficulté (1 à 10) règle les cibles et les récompenses ;
    les types de la semaine précédente ne reviennent pas tout de suite, pour éviter la répétition."""
    rng = random.Random(semaine * 7919 + 13)
    avance = int(globals().get("niveau_max_atteint", 0))
    facteur = 0.75 + 0.15 * (diff - 1)
    types = list(DEFIS_MODELES.keys())
    if avance < 4:                       # pas encore de boss atteignable : pas de défi boss
        types.remove("boss")
    explo = [k for k in types if k in DEFIS_EXPLO]
    autres = [k for k in types if k not in DEFIS_EXPLO]
    rng.shuffle(explo)
    rng.shuffle(autres)
    explo.sort(key=lambda k: k in precedents)            # on évite de répéter les types de la semaine d'avant
    autres.sort(key=lambda k: k in precedents)
    n_explo = 1 if rng.random() < 0.55 else 2            # chaque semaine : 1 ou 2 défis à faire dans le Parc
    choisis = explo[:n_explo] + autres[:DEFIS_NB - n_explo]
    rng.shuffle(choisis)
    liste = []
    for k in choisis:
        lo, hi, pas, par_unite, fixe = DEFIS_MODELES[k]
        n = rng.randrange(lo, hi + 1, pas)
        if k == "haut_niveau":
            n = max(2, min(n + (diff - 3), avance + 1))
        else:
            n = max(1, min(DEFIS_MAX[k], int(round(n * facteur / pas)) * pas))
            if k == "drones_mission":            # jamais plus de drones que les missions déjà débloquées n'en contiennent
                n = min(n, max(5, int(min(70, 3 + 2 * avance) * 0.8) // 5 * 5))
            elif k == "piece_unique":            # jamais plus que ce qu'une mission peut rapporter à ce stade
                n = min(n, 40 if avance < 4 else (100 if avance < 9 else 160))
        recomp = max(10, int((fixe + n * par_unite) * (1 + 0.04 * (diff - 3))))
        liste.append({"id": k, "type": k, "cible": n, "recomp": recomp})
    return liste


def _defi_exploration(semaine, diff):
    """Un défi de découverte (utilisé pour ajouter les nouveaux défis à une semaine déjà commencée)."""
    rng = random.Random(semaine * 6151 + 29)
    k = rng.choice(DEFIS_EXPLO)
    lo, hi, pas, par_unite, fixe = DEFIS_MODELES[k]
    n = max(1, min(DEFIS_MAX[k], int(round(rng.randrange(lo, hi + 1, pas) * (0.75 + 0.15 * (diff - 1)) / pas)) * pas))
    return {"id": k, "type": k, "cible": n, "recomp": max(10, int((fixe + n * par_unite) * (1 + 0.04 * (diff - 3))))}


def defis_verifier():
    """Retourne les défis de la semaine en cours (en les renouvelant quand une nouvelle semaine commence)."""
    d = BOUTIQUE["defis"]
    sem = max(semaine_courante(), d["semaine"])        # une horloge remise en arrière ne redonne jamais d'anciens défis
    if sem > d["semaine"] or not d["liste"]:
        if d["liste"]:
            faits, total = len(d["valides"]), len(d["liste"])
            if faits >= total:
                d["diff"] = min(DEFIS_DIFF_MAX, d["diff"] + 1)        # tout réussi : la semaine suivante est plus dure
            elif faits <= 1:
                d["diff"] = max(1, d["diff"] - 1)                     # presque rien de réussi : un peu plus facile
            d["precedents"] = [x["type"] for x in d["liste"]]
        d.update(semaine=sem, liste=generer_defis(sem, d["diff"], d["precedents"]), progres={}, valides=[], bonus=False, serie=0, v=2)
        sauvegarder_boutique()
    if d["liste"] and d.get("v", 1) < 2:                 # semaine déjà commencée avant les défis de découverte : on en ajoute un
        d["v"] = 2
        if not any(x["type"] in DEFIS_EXPLO for x in d["liste"]):
            for i in range(len(d["liste"]) - 1, -1, -1):
                x = d["liste"][i]
                if x["id"] not in d["valides"] and d["progres"].get(x["id"], 0) == 0:
                    d["liste"][i] = _defi_exploration(d["semaine"], d["diff"])
                    break
        sauvegarder_boutique()
    return d


def _notif_defi(texte, gain):
    """En mission : listé sur l'écran de fin. Dans le Parc : annoncé à l'écran."""
    if etat_actuel == ETAT_JEU:
        MISSION["defis_ok"].append((texte, gain))
    else:
        DEFIS_NOTIFS.append((texte, gain))


def _valider_defi(d, defi):
    d["valides"].append(defi["id"])
    BOUTIQUE["pieces"] += defi["recomp"]
    _notif_defi(texte_defi(defi), defi["recomp"])
    if len(d["valides"]) >= len(d["liste"]) and not d["bonus"]:
        d["bonus"] = True
        d["completes"] += 1
        b = bonus_defis(d)
        BOUTIQUE["pieces"] += b
        _notif_defi("BONUS SEMAINE COMPLÈTE", b)
        if d["completes"] >= DEFIS_SEMAINES_CHAMPION and "champion" not in BOUTIQUE["skins"]:
            BOUTIQUE["skins"].append("champion")
            _notif_defi("SKIN CHAMPION FLEX DÉBLOQUÉ", 0)


def defis_evenement(victoire, r):
    """Met à jour les défis à la fin d'une mission (r = récompense de la mission)."""
    d = defis_verifier()
    d["serie"] = d["serie"] + 1 if victoire else 0
    for defi in d["liste"]:
        if defi["id"] in d["valides"]:
            continue
        k = defi["type"]
        p = d["progres"].get(defi["id"], 0)
        if k == "missions" and victoire:
            p += 1
        elif k == "drones":
            p += MISSION["drones"]
        elif k == "boss" and victoire and niveau_data["est_boss"]:
            p += 1
        elif k == "pieces":
            p += r["total"]
        elif k == "rapides" and victoire and temps_restant_frames >= 0.4 * MISSION["duree"]:
            p += 1
        elif k == "haut_niveau" and victoire and niveau_actuel + 1 >= defi["cible"]:
            p += 1
        elif k == "serie":
            p = max(p, d["serie"])
        elif k == "total_etoiles" and victoire:
            p += int(FIN.get("etoiles", 0))
        elif k == "piece_unique" and victoire and r["total"] >= defi["cible"]:
            p += 1
        elif k == "drones_mission" and victoire and MISSION["drones"] >= defi["cible"]:
            p += 1
        objectif = 1 if k in DEFIS_UNIQUES else defi["cible"]
        d["progres"][defi["id"]] = min(p, objectif)
        if d["progres"][defi["id"]] >= objectif:
            _valider_defi(d, defi)


def defis_decouverte(genre):
    """Appelée dans le Parc quand on trouve une puce ('puce'), une clé ('cle') ou un lieu secret ('lieu').
    Retourne (défis réussis [(texte, récompense)], texte de progression du défi concerné)."""
    d = defis_verifier()
    suivi = ""
    for defi in d["liste"]:
        if defi["id"] in d["valides"]:
            continue
        k = defi["type"]
        if not ((k == "puces" and genre == "puce") or (k == "cles" and genre == "cle") or (k == "lieux" and genre == "lieu") or k == "decouvertes"):
            continue
        p = min(defi["cible"], d["progres"].get(defi["id"], 0) + 1)
        d["progres"][defi["id"]] = p
        if not suivi or k != "decouvertes":
            suivi = f"DÉFI : {p}/{defi['cible']}  ·  {texte_defi(defi)}"
        if p >= defi["cible"]:
            _valider_defi(d, defi)
    sauvegarder_boutique()
    gagnes = list(DEFIS_NOTIFS)
    del DEFIS_NOTIFS[:]
    return gagnes, suivi


def traiter_tap_defis(x, y):
    for rect, genre, _cle in DEF["zones"]:
        if rect.collidepoint(x, y) and genre == "retour":
            lancer_transition(("etat", ETAT_MENU))
            return


def _texte_ajuste(texte, couleur, largeur_max):
    t = rendu_texte(police_aide, texte, True, couleur)
    if t.get_width() > largeur_max:
        t = rendu_texte(police_petite, texte, True, couleur)
    return t


def dessiner_defis():
    d = defis_verifier()
    dessiner_fond_menu()
    pw = min(780, LARGEUR - 40)
    px0 = LARGEUR // 2 - pw // 2
    dessiner_panneau_neon(px0, pw, VERT_FLUO, False, 215)
    dessiner_titre_glitch("DÉFIS", police_titre, LARGEUR // 2, 50)
    dessiner_pieces(LARGEUR - 170, 52)

    y_zone, h_carte, pas = 130, 96, 108
    nb = len(d["liste"])
    hauteur_contenu = 52 + (nb + 2) * pas + 20
    hauteur_visible = HAUTEUR - y_zone - 8
    defil_max = max(0, hauteur_contenu - hauteur_visible)
    DEF["scroll"] = max(-defil_max, min(0, DEF["scroll"]))

    y = y_zone + 6 + DEF["scroll"]
    ecran.set_clip(pygame.Rect(px0 - 14, y_zone, pw + 28, HAUTEUR - y_zone))

    # temps restant avant le renouvellement
    restant = max(0, int(fin_semaine_s(d["semaine"]) - heure_serveur_s()))
    j, h, m = restant // 86400, (restant % 86400) // 3600, (restant % 3600) // 60
    reste_txt = f"{j} j {h} h" if j > 0 else f"{h} h {m} min"
    txt = f"Difficulté {d['diff']}/{DEFIS_DIFF_MAX}   ·   Nouveaux défis dans {reste_txt}"
    t_temps = rendu_texte(police_petite, txt, True, JAUNE_CYBER)
    ecran.blit(t_temps, (LARGEUR // 2 - t_temps.get_width() // 2, int(y + 10)))
    y += 52

    def carte(y_, couleur_bord):
        r = pygame.Rect(px0 + 24, int(y_), pw - 48, h_carte)
        DRAW.rect(ecran, (10, 13, 28), r, border_radius=12)
        DRAW.rect(ecran, couleur_bord, r, 2, border_radius=12)
        return r

    def ligne(r, titre, p, cible, recomp, fait, etiquette_fin):
        col = VERT_FLUO if fait else CYAN_NEON
        largeur_titre = r.w - 36 - 120
        ecran.blit(_texte_ajuste(titre, BLANC_NEON, largeur_titre), (r.x + 18, r.y + 12))
        # récompense à droite
        if recomp:
            t_r = rendu_texte(police_jeu, f"+{recomp}", True, JAUNE_CYBER)
            dessiner_piece(r.right - 24 - t_r.get_width() - 18, r.y + 26, 11)
            ecran.blit(t_r, (r.right - 18 - t_r.get_width(), r.y + 26 - t_r.get_height() // 2))
        # barre de progression
        barre = pygame.Rect(r.x + 18, r.y + 58, r.w - 36 - 110, 16)
        DRAW.rect(ecran, (28, 34, 60), barre, border_radius=8)
        if cible > 0 and p > 0:
            DRAW.rect(ecran, col, (barre.x, barre.y, max(8, int(barre.w * min(1.0, p / float(cible)))), barre.h), border_radius=8)
        DRAW.rect(ecran, eclaircir(col, 0.5), barre, 2, border_radius=8)
        t_p = rendu_texte(police_petite, etiquette_fin if fait else f"{min(p, cible)} / {cible}", True, col)
        ecran.blit(t_p, (r.right - 18 - t_p.get_width(), barre.centery - t_p.get_height() // 2))

    for defi in d["liste"]:
        fait = defi["id"] in d["valides"]
        r = carte(y, VERT_FLUO if fait else eclaircir(BLEU_CYBER, 0.35))
        objectif = 1 if defi["type"] in DEFIS_UNIQUES else defi["cible"]
        ligne(r, texte_defi(defi), d["progres"].get(defi["id"], 0), objectif, defi["recomp"], fait, "FAIT")
        y += pas

    # bonus de la semaine
    r = carte(y, VERT_FLUO if d["bonus"] else JAUNE_CYBER)
    ligne(r, f"BONUS : termine les {nb} défis", len(d["valides"]), nb, bonus_defis(d), d["bonus"], "FAIT")
    y += pas

    # skin exclusif
    possede = "champion" in BOUTIQUE["skins"]
    r = carte(y, VERT_FLUO if possede else (255, 215, 0))
    ligne(r, "Skin exclusif « Champion Flex » : termine tous les défis 3 semaines",
          min(d["completes"], DEFIS_SEMAINES_CHAMPION), DEFIS_SEMAINES_CHAMPION, 0, possede, "DÉBLOQUÉ")
    ecran.set_clip(None)
    DEF["zones"] = [(rect_retour_infos, "retour", None)]
    bouton_neon(rect_retour_infos, ROUGE_ALERTE, "RETOUR", police_bouton)

    if defil_max > 0:
        x_barre, haut_piste = px0 + pw - 9, y_zone + 6
        long_piste = HAUTEUR - y_zone - 22
        long_pouce = max(30, int(long_piste * hauteur_visible / float(hauteur_contenu)))
        y_pouce = haut_piste + int((long_piste - long_pouce) * (-DEF["scroll"]) / float(defil_max))
        DRAW.rect(ecran, (16, 20, 40), (x_barre, haut_piste, 4, long_piste), border_radius=2)
        DRAW.rect(ecran, VERT_FLUO, (x_barre, y_pouce, 4, long_pouce), border_radius=2)


def dessiner_defis_fin(y):
    """Sur l'écran de fin de mission : liste des défis accomplis pendant cette partie."""
    for i, (texte, gain) in enumerate(MISSION["defis_ok"][:4]):
        ligne_txt = f"DÉFI : {texte}" + (f"   +{gain}" if gain else "")
        t = rendu_texte(police_petite, ligne_txt, True, VERT_FLUO)
        ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, y + i * 24))


# ---------------------------------------------------------------- dessin
def dessiner_piece(cx, cy, r):
    DRAW.circle(ecran, (255, 200, 40), (cx, cy), r)
    DRAW.circle(ecran, (255, 235, 140), (cx, cy), r, 2)
    DRAW.circle(ecran, (185, 125, 10), (cx, cy), max(2, r // 2), 2)


def dessiner_pieces(cx, y):
    """Compteur de pièces centré en cx."""
    t = rendu_texte(police_jeu, f"{BOUTIQUE['pieces']}", True, JAUNE_CYBER)
    largeur = t.get_width() + 62
    rect = pygame.Rect(cx - largeur // 2, y, largeur, 44)
    DRAW.rect(ecran, (8, 10, 20), rect, border_radius=14)
    DRAW.rect(ecran, eclaircir(JAUNE_CYBER, 0.7), rect, 2, border_radius=14)
    dessiner_piece(rect.x + 24, rect.centery, 12)
    ecran.blit(t, (rect.x + 46, rect.centery - t.get_height() // 2))


def dessiner_hud_boutique():
    """En mission : pastilles de bouclier et pièces en banque (sous le texte des drones)."""
    x, y = 40, 108
    for i in range(STATS["bouclier"]):
        centre = (x + 11 + i * 28, y + 11)
        if i < ETAT_JOUEUR["bouclier"]:
            DRAW.circle(ecran, eclaircir(LASER["main"], 0.35), centre, 12)
            DRAW.circle(ecran, LASER["main"], centre, 12, 3)
        else:
            DRAW.circle(ecran, (60, 70, 100), centre, 12, 2)
    x_pieces = x + max(0, STATS["bouclier"]) * 28 + (8 if STATS["bouclier"] else 0)
    dessiner_piece(x_pieces + 11, y + 11, 10)
    t = rendu_texte(police_petite, f"{BOUTIQUE['pieces']}", True, JAUNE_CYBER)
    ecran.blit(t, (x_pieces + 28, y + 11 - t.get_height() // 2))


def _bouton_achat(rect, texte, couleur, actif=True, plein=False):
    """Petit bouton de la boutique (zone tactile gérée par l'appelant)."""
    if actif:
        bouton_neon(rect, couleur, texte, police_petite, plein=plein)
    else:
        DRAW.rect(ecran, (14, 18, 36), rect, border_radius=12)
        DRAW.rect(ecran, (60, 70, 100), rect, 2, border_radius=12)
        t = rendu_texte(police_petite, texte, True, (110, 120, 150))
        ecran.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))


def _bq_icone(cle, cx, cy, col):
    """Petite icône dessinée par le code pour chaque article."""
    P = DRAW
    if cle in ("bouclier", "reactive", "regen"):
        P.polygon(ecran, col, [(cx - 16, cy - 18), (cx + 16, cy - 18), (cx + 16, cy + 2), (cx, cy + 20), (cx - 16, cy + 2)], 3)
        if cle == "reactive":
            P.lines(ecran, col, False, [(cx + 4, cy - 12), (cx - 5, cy + 1), (cx + 5, cy + 1), (cx - 4, cy + 13)], 3)
        elif cle == "regen":
            P.line(ecran, col, (cx - 8, cy - 2), (cx + 8, cy - 2), 3)
            P.line(ecran, col, (cx, cy - 10), (cx, cy + 6), 3)
        else:
            P.circle(ecran, col, (cx, cy - 2), 5, 2)
    elif cle == "secours":
        P.circle(ecran, col, (cx - 8, cy - 6), 9)
        P.circle(ecran, col, (cx + 8, cy - 6), 9)
        P.polygon(ecran, col, [(cx - 16, cy - 2), (cx + 16, cy - 2), (cx, cy + 18)])
    elif cle == "cadence":
        for k in (-10, 0, 10):
            P.line(ecran, col, (cx - 16, cy + k), (cx + 6, cy + k), 4)
            P.circle(ecran, col, (cx + 14, cy + k), 3)
    elif cle == "degats":
        for k in range(8):
            a = k * math.pi / 4
            r2 = 21 if k % 2 == 0 else 14
            P.line(ecran, col, (cx + math.cos(a) * 6, cy + math.sin(a) * 6), (cx + math.cos(a) * r2, cy + math.sin(a) * r2), 3)
        P.circle(ecran, col, (cx, cy), 6)
    elif cle == "perfo":
        P.line(ecran, col, (cx - 20, cy), (cx + 14, cy), 4)
        P.polygon(ecran, col, [(cx + 12, cy - 7), (cx + 22, cy), (cx + 12, cy + 7)])
        for k in (-6, 6):
            P.line(ecran, col, (cx + k, cy - 16), (cx + k, cy + 16), 2)
    elif cle == "critique":
        P.circle(ecran, col, (cx, cy), 14, 3)
        P.line(ecran, col, (cx - 22, cy), (cx - 8, cy), 3)
        P.line(ecran, col, (cx + 8, cy), (cx + 22, cy), 3)
        P.line(ecran, col, (cx, cy - 22), (cx, cy - 8), 3)
        P.line(ecran, col, (cx, cy + 8), (cx, cy + 22), 3)
        P.circle(ecran, col, (cx, cy), 3)
    elif cle == "vit_balle":
        P.line(ecran, col, (cx - 22, cy), (cx + 2, cy), 2)
        P.line(ecran, col, (cx - 16, cy - 8), (cx + 6, cy - 8), 2)
        P.line(ecran, col, (cx - 16, cy + 8), (cx + 6, cy + 8), 2)
        P.circle(ecran, col, (cx + 14, cy), 6)
    elif cle == "hack":
        P.rect(ecran, col, (cx - 12, cy - 12, 24, 24), 3, border_radius=4)
        for k in (-6, 0, 6):
            P.line(ecran, col, (cx + k, cy - 18), (cx + k, cy - 12), 2)
            P.line(ecran, col, (cx + k, cy + 12), (cx + k, cy + 18), 2)
        P.circle(ecran, col, (cx, cy), 3)
    elif cle in ("potion", "gen_potion"):
        P.polygon(ecran, col, [(cx - 5, cy - 18), (cx + 5, cy - 18), (cx + 5, cy - 6), (cx + 15, cy + 15), (cx - 15, cy + 15), (cx - 5, cy - 6)], 3)
        if cle == "gen_potion":
            P.line(ecran, col, (cx - 6, cy + 5), (cx + 6, cy + 5), 3)
            P.line(ecran, col, (cx, cy - 1), (cx, cy + 11), 3)
    elif cle == "chrono":
        P.circle(ecran, col, (cx, cy), 17, 3)
        P.line(ecran, col, (cx, cy), (cx, cy - 11), 3)
        P.line(ecran, col, (cx, cy), (cx + 8, cy + 3), 3)
    elif cle == "bottes":
        for k in (-9, 5):
            P.lines(ecran, col, False, [(cx + k - 6, cy - 13), (cx + k + 6, cy), (cx + k - 6, cy + 13)], 4)
    elif cle == "brouilleur":
        P.circle(ecran, col, (cx, cy), 4)
        for r in (10, 17, 24):
            P.arc(ecran, col, (cx - r, cy - r, 2 * r, 2 * r), -0.9, 0.9, 3)
            P.arc(ecran, col, (cx - r, cy - r, 2 * r, 2 * r), math.pi - 0.9, math.pi + 0.9, 3)
    elif cle == "aimant":
        P.rect(ecran, col, (cx - 16, cy - 14, 9, 18))
        P.rect(ecran, col, (cx + 7, cy - 14, 9, 18))
        P.arc(ecran, col, (cx - 16, cy - 8, 32, 30), math.pi, 2 * math.pi, 8)
        P.rect(ecran, ROUGE_ALERTE, (cx - 16, cy - 14, 9, 6))
        P.rect(ecran, BLEU_CYBER, (cx + 7, cy - 14, 9, 6))
    else:
        P.circle(ecran, col, (cx, cy), 14, 3)


def _bq_fit(surf, largeur):
    """Rétrécit un texte trop large pour sa case."""
    if surf.get_width() <= largeur:
        return surf
    return pygame.transform.smoothscale(surf, (largeur, max(1, int(surf.get_height() * largeur / surf.get_width()))))


def _bq_prix(p):
    return "{:,}".format(p).replace(",", " ")


def dessiner_boutique():
    dessiner_fond_menu()
    pw = min(1120, LARGEUR - 30)
    px0 = LARGEUR // 2 - pw // 2
    dessiner_panneau_neon(px0, pw, JAUNE_CYBER, False, 215)
    dessiner_titre_glitch("BOUTIQUE", police_titre, LARGEUR // 2, 50)
    dessiner_pieces(LARGEUR - 170, 52)

    y_zone, h_barre = 120, 104
    y_fin = HAUTEUR - h_barre - 8                           # le contenu défile au-dessus du bandeau d'infos
    marge, ecart, cols = 26, 12, 5
    cw = (pw - 2 * marge - (cols - 1) * ecart) // cols
    ch, pas_l, h_titre = 208, 220, 50
    skins_visibles = [sk for sk in SKINS_LASER if sk[0] not in EXCLUSIFS or sk[0] in BOUTIQUE["skins"]]

    # ----- on range les articles : un titre par section, puis des rangées de 5 cartes
    blocs, courant = [], None
    for art in BOUTIQUE_ARTICLES:
        if "section" in art:
            blocs.append(("titre", art["section"]))
            courant = []
            blocs.append(("rangee", courant))
            continue
        if len(courant) >= cols:
            courant = []
            blocs.append(("rangee", courant))
        courant.append(("art", art))
    for sk in skins_visibles:
        if len(courant) >= cols:
            courant = []
            blocs.append(("rangee", courant))
        courant.append(("skin", sk))
    blocs = [b for b in blocs if not (b[0] == "rangee" and not b[1])]
    hauteur_contenu = sum(h_titre if b[0] == "titre" else pas_l for b in blocs) + 20
    hauteur_visible = y_fin - y_zone
    defil_max = max(0, hauteur_contenu - hauteur_visible)
    BQ["scroll"] = max(-defil_max, min(0, BQ["scroll"]))

    zones = [(rect_retour_infos, "retour", None)]
    couleurs_section = (ROSE_SYNTH, ROUGE_ALERTE, BLEU_CYBER, VIOLET_CYBER)
    idx_section = -1
    sel = BQ.get("sel")
    clip = pygame.Rect(px0 - 14, y_zone, pw + 28, y_fin - y_zone)
    ecran.set_clip(clip)
    y = y_zone + 6 + BQ["scroll"]
    for genre_bloc, contenu in blocs:
        if genre_bloc == "titre":
            idx_section += 1
            col = couleurs_section[idx_section % 4]
            if y_zone - h_titre < y < y_fin:
                t = rendu_texte(police_jeu, contenu, True, col)
                ecran.blit(t, (px0 + 28, int(y + 8)))
                DRAW.line(ecran, eclaircir(col, 0.5), (px0 + 28, int(y + 40)), (px0 + pw - 28, int(y + 40)), 2)
            y += h_titre
            continue
        if y_zone - ch < y < y_fin:
            for i, (genre, obj) in enumerate(contenu):
                r = pygame.Rect(px0 + marge + i * (cw + ecart), int(y), cw, ch)
                rb = pygame.Rect(r.x + 10, r.bottom - 46, cw - 20, 38)
                if genre == "art":
                    cle = obj["cle"]
                    niv = niveau_article(cle)
                    maxi = len(obj["prix"])
                    col = couleurs_section[idx_section % 4]
                    choisi = sel == ("art", cle)
                    DRAW.rect(ecran, (10, 13, 28), r, border_radius=12)
                    DRAW.rect(ecran, JAUNE_CYBER if choisi else eclaircir(col, 0.3), r, 3 if choisi else 2, border_radius=12)
                    _bq_icone(cle, r.centerx, r.y + 38, col if niv < maxi else JAUNE_CYBER)
                    for j, ligne in enumerate(_libre_wrap(obj["nom"], police_petite, cw - 14)[:2]):
                        t = rendu_texte(police_petite, ligne, True, BLANC_NEON)
                        ecran.blit(t, (r.centerx - t.get_width() // 2, r.y + 72 + j * 22))
                    x_p = r.centerx - (maxi * 18) // 2 + 9
                    for k in range(maxi):                                              # pastilles de niveau
                        if k < niv:
                            DRAW.circle(ecran, JAUNE_CYBER, (x_p + k * 18, r.y + 128), 6)
                        else:
                            DRAW.circle(ecran, (60, 70, 100), (x_p + k * 18, r.y + 128), 6, 2)
                    t = _bq_fit(rendu_texte(police_petite, obj["effets"][niv], True, CYAN_NEON), cw - 12)
                    ecran.blit(t, (r.centerx - t.get_width() // 2, r.y + 142))
                    if niv >= maxi:
                        _bouton_achat(rb, "NIVEAU MAX", JAUNE_CYBER, actif=False)
                        bouton_zone = None
                    else:
                        prix = obj["prix"][niv]
                        ok = BOUTIQUE["pieces"] >= prix
                        _bouton_achat(rb, (f"ACHETER  {_bq_prix(prix)}" if cw >= 175 else _bq_prix(prix)), JAUNE_CYBER, actif=ok, plein=ok)
                        bouton_zone = (rb, "niveau", cle)
                    ident = ("art", cle)
                else:
                    sid, nom, prix, _p, _t = obj
                    principal, traine = couleurs_skin(sid)
                    lib_rar, col_rar = RARETES_INFO[RARETE_SKIN.get(sid, "C")]
                    choisi = sel == ("skin", sid)
                    DRAW.rect(ecran, (10, 13, 28), r, border_radius=12)
                    DRAW.rect(ecran, JAUNE_CYBER if choisi else col_rar, r, 3 if choisi else 2, border_radius=12)
                    lx, ly = r.centerx, r.y + 40
                    DRAW.line(ecran, traine, (lx - 34, ly + 16), (lx + 30, ly - 16), 11)
                    DRAW.line(ecran, principal, (lx - 30, ly + 13), (lx + 30, ly - 16), 6)
                    DRAW.circle(ecran, BLANC_NEON, (lx + 30, ly - 16), 5)
                    for j, ligne in enumerate(_libre_wrap(nom, police_petite, cw - 14)[:2]):
                        t = rendu_texte(police_petite, ligne, True, BLANC_NEON)
                        ecran.blit(t, (r.centerx - t.get_width() // 2, r.y + 72 + j * 22))
                    t = rendu_texte(police_petite, lib_rar, True, col_rar)
                    ecran.blit(t, (r.centerx - t.get_width() // 2, r.y + 122))
                    possede = sid in BOUTIQUE["skins"]
                    etat_txt = "Équipé" if BOUTIQUE["skin_actif"] == sid else ("Possédé" if possede else f"{_bq_prix(prix)} pièces")
                    t = _bq_fit(rendu_texte(police_petite, etat_txt, True, VERT_FLUO if possede else JAUNE_CYBER), cw - 12)
                    ecran.blit(t, (r.centerx - t.get_width() // 2, r.y + 144))
                    if BOUTIQUE["skin_actif"] == sid:
                        _bouton_achat(rb, "ÉQUIPÉ", VERT_FLUO, actif=False)
                        bouton_zone = None
                    elif possede:
                        _bouton_achat(rb, "ÉQUIPER", VERT_FLUO)
                        bouton_zone = (rb, "skin", sid)
                    else:
                        ok = BOUTIQUE["pieces"] >= prix
                        _bouton_achat(rb, (f"ACHETER  {_bq_prix(prix)}" if cw >= 175 else _bq_prix(prix)), JAUNE_CYBER, actif=ok, plein=ok)
                        bouton_zone = (rb, "skin", sid)
                    ident = ("skin", sid)
                if bouton_zone is not None and clip.collidepoint(rb.center):
                    zones.append(bouton_zone)
                vis = r.clip(clip)
                if vis.width > 0 and vis.height > 0:
                    zones.append((vis, "carte", ident))
        y += pas_l
    ecran.set_clip(None)
    BQ["zones"] = zones

    if defil_max > 0:
        x_barre, haut_piste = px0 + pw - 9, y_zone + 6
        long_piste = y_fin - y_zone - 12
        long_pouce = max(30, int(long_piste * hauteur_visible / float(hauteur_contenu)))
        y_pouce = haut_piste + int((long_piste - long_pouce) * (-BQ["scroll"]) / float(defil_max))
        DRAW.rect(ecran, (16, 20, 40), (x_barre, haut_piste, 4, long_piste), border_radius=2)
        DRAW.rect(ecran, JAUNE_CYBER, (x_barre, y_pouce, 4, long_pouce), border_radius=2)

    # ----- bandeau d'infos : détails de l'article touché
    bar = pygame.Rect(px0 + 20, HAUTEUR - h_barre, pw - 40, h_barre - 10)
    DRAW.rect(ecran, (8, 10, 22), bar, border_radius=12)
    DRAW.rect(ecran, eclaircir(JAUNE_CYBER, 0.3), bar, 2, border_radius=12)
    if sel is None:
        t = rendu_texte(police_petite, "Touche un article pour voir ses détails", True, (150, 160, 190))
        ecran.blit(t, (bar.centerx - t.get_width() // 2, bar.centery - t.get_height() // 2))
    elif sel[0] == "art" and sel[1] in ARTICLES_NIVEAUX:
        art = ARTICLES_NIVEAUX[sel[1]]
        niv = niveau_article(sel[1])
        ecran.blit(rendu_texte(police_aide, art["nom"], True, JAUNE_CYBER), (bar.x + 18, bar.y + 8))
        ecran.blit(_bq_fit(rendu_texte(police_petite, art["desc"], True, BLANC_NEON), bar.width - 36), (bar.x + 18, bar.y + 38))
        if niv < len(art["prix"]):
            ligne = f"Actuel : {art['effets'][niv]}     >     Niveau suivant : {art['effets'][niv + 1]}     ({_bq_prix(art['prix'][niv])} pièces)"
        else:
            ligne = f"Niveau maximum atteint : {art['effets'][niv]}"
        ecran.blit(_bq_fit(rendu_texte(police_petite, ligne, True, CYAN_NEON), bar.width - 36), (bar.x + 18, bar.y + 64))
    elif sel[0] == "skin":
        for sid, nom, prix, _p, _t in SKINS_LASER:
            if sid == sel[1]:
                lib_rar, col_rar = RARETES_INFO[RARETE_SKIN.get(sid, "C")]
                ecran.blit(rendu_texte(police_aide, nom, True, col_rar), (bar.x + 18, bar.y + 8))
                ecran.blit(rendu_texte(police_petite, "Couleur de ton laser · rareté " + lib_rar.lower(), True, BLANC_NEON), (bar.x + 18, bar.y + 38))
                txt = "Possédé" if sid in BOUTIQUE["skins"] else f"Prix : {_bq_prix(prix)} pièces"
                ecran.blit(rendu_texte(police_petite, txt, True, VERT_FLUO if sid in BOUTIQUE["skins"] else JAUNE_CYBER), (bar.x + 18, bar.y + 64))
                break

    if BQ["msg"] and pygame.time.get_ticks() - BQ["msg_t"] < 2200:
        tm = rendu_texte(police_aide, BQ["msg"], True, BQ["msg_couleur"])
        ecran.blit(obtenir_voile(tm.get_width() + 40, 44, (5, 6, 16, 235)), (LARGEUR // 2 - tm.get_width() // 2 - 20, y_fin - 52))
        ecran.blit(tm, (LARGEUR // 2 - tm.get_width() // 2, y_fin - 42))

    bouton_neon(rect_retour_infos, ROUGE_ALERTE, "< RETOUR", police_bouton)


def dessiner_filigrane():
    """Bandeau permanent sur une version dont le code a été modifié."""
    t = rendu_texte(police_petite, "VERSION MODIFIÉE · non officielle · version officielle : TikTok @flexplay25", True, ROUGE_ALERTE)
    ecran.blit(obtenir_voile(t.get_width() + 24, 26, (5, 6, 16, 215)), (LARGEUR // 2 - t.get_width() // 2 - 12, 2))
    ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, 5))


def dessiner_avertissement():
    """Message temporaire (8 s) quand une sauvegarde modifiée à la main a été refusée."""
    if not AVERTISSEMENT["texte"]:
        return
    if AVERTISSEMENT["debut"] is None:
        AVERTISSEMENT["debut"] = _time.time()
    if _time.time() - AVERTISSEMENT["debut"] > 8:
        return
    t = rendu_texte(police_petite, AVERTISSEMENT["texte"], True, JAUNE_CYBER)
    ecran.blit(t, (LARGEUR // 2 - t.get_width() // 2, 88))


# ==================== ÉDITEUR DE COMMANDES ====================
def dessiner_commandes(mx, my, tir_actif):
    """Joystick et bouton TIR. Utilisée par le jeu et par l'éditeur : l'aperçu est donc identique à la réalité."""
    kj, kt = JOY_RAYON_SOCLE / 85.0, BTN_TIR_RAYON / 65.0
    ecran.blit(SURF_SOCLE_JOY, (JOY_CENTRE_X - JOY_RAYON_SOCLE - 6, JOY_CENTRE_Y - JOY_RAYON_SOCLE - 6))
    dessiner_halo(JOY_CENTRE_X, JOY_CENTRE_Y, JOY_RAYON_SOCLE + 25, COULEUR_MUR, 0.28, 2)
    DRAW.circle(ecran, COULEUR_MUR, (JOY_CENTRE_X, JOY_CENTRE_Y), JOY_RAYON_SOCLE, 4)
    DRAW.circle(ecran, eclaircir(COULEUR_MUR, 0.45), (JOY_CENTRE_X, JOY_CENTRE_Y), int(JOY_RAYON_SOCLE * 0.55), 1)
    mx_j, my_j = int(mx), int(my)
    dessiner_halo(mx_j, my_j, int(55 * kj), CYAN_NEON, 0.6)
    DRAW.circle(ecran, (0, 120, 190), (mx_j, my_j), JOY_RAYON_MANETTE)
    DRAW.circle(ecran, CYAN_NEON, (mx_j, my_j), max(2, JOY_RAYON_MANETTE - 4))
    DRAW.circle(ecran, (215, 250, 255), (mx_j - int(8 * kj), my_j - int(9 * kj)), max(2, int(9 * kj)))
    if not DEVIL["actif"]:                                   # Devil : pas de tir
        ecran.blit(SURF_BTN_TIR, (BTN_TIR_X - BTN_TIR_RAYON - 6, BTN_TIR_Y - BTN_TIR_RAYON - 6))
        dessiner_halo(BTN_TIR_X, BTN_TIR_Y, int((85 if tir_actif else 70) * kt), ROUGE_ALERTE, 0.95 if tir_actif else 0.35)
        DRAW.circle(ecran, ROUGE_ALERTE, (BTN_TIR_X, BTN_TIR_Y), BTN_TIR_RAYON, 5)
        tt = rendu_texte(police_bouton, "TIR", True, BLANC_NEON)
        ecran.blit(tt, (BTN_TIR_X - tt.get_width() // 2, BTN_TIR_Y - tt.get_height() // 2))


# ===== POUVOIRS DEBUT
POUVOIRS_SKINS = {
    "recrue": {"survie": 1},
    "sergent_du_desert": {"bouclier": 1, "grenades": 3},
    "rodeur_urbain": {"sprint": 3},
    "fantassin_polaire": {"or": 10},
    "chasseur_de_primes": {"perforant": 1, "munitions": 1},
    "mercenaire_rouge": {"sprint": 5, "grenades": 3, "munitions": 1},
    "tireur_delite": {"perforant": 2, "faufile": 1, "antenne": 1},
    "punk_anarchiste": {"radar": 4, "grenades": 3},
    "pilote_jet": {"fantome": 2, "holo": 1},
    "gladiateur": {"survie": 2},
    "cow_boy_cyber": {"or": 20, "holo": 1, "munitions": 1},
    "colosse_dacier": {"bouclier": 3, "roquettes": 2},
    "cyber_ninja": {"fantome": 4, "faufile": 1, "drone": 1},
    "fantome": {"ralenti": 4, "antenne": 1},
    "samourai_neon": {"sprint": 6, "holo": 1},
    "chevalier_toxique": {"survie": 3, "grenades": 3, "roquettes": 2},
    "commandant_dore": {"bouclier": 2, "or": 30, "munitions": 1},
    "titan_solaire": {"bouclier": 3, "survie": 3, "roquettes": 2, "munitions": 1},
    "seigneur_du_vide": {"fantome": 6, "ralenti": 4, "drone": 1},
    "eclaireur_bronze": {"radar": 3, "faufile": 1, "antenne": 1},
    "eclaireuse": {"sprint": 3, "faufile": 1, "grenades": 3},
    "amazone_des_neiges": {"ralenti": 3, "munitions": 1},
    "pilote_rose": {"fantome": 2, "faufile": 1, "holo": 1},
    "chasseresse_verte": {"perforant": 2, "munitions": 1},
    "alchimiste": {"or": 20, "faufile": 1, "holo": 1},
    "valkyrie": {"fantome": 5},
    "ninja_violette": {"sprint": 6, "faufile": 1, "holo": 1},
    "cyber_chat": {"radar": 6, "faufile": 1, "drone": 1},
    "reine_ecarlate": {"or": 30, "ralenti": 4},
    "deesse_solaire": {"bouclier": 3, "fantome": 5, "drone": 1},
}


# ================================================================ POUVOIRS DES PERSONNAGES
# Chaque personnage (skin) a ses pouvoirs. Tout est regroupé ici ; le reste du jeu n'appelle que quelques fonctions.
ACTIONS_ACTIVES = ("fantome", "sprint", "radar", "ralenti", "grenades", "roquettes")
LIB_ACTION = {"fantome": "PHASE", "sprint": "TURBO", "radar": "RADAR", "ralenti": "TEMPS", "grenades": "GRENADE", "roquettes": "ROQUETTE"}
COUL_ACTION = {"fantome": (120, 255, 230), "sprint": (255, 230, 60), "radar": (255, 200, 60), "ralenti": (110, 170, 255),
               "grenades": (255, 150, 50), "roquettes": (255, 80, 70)}
GRENADE_RAYON, GRENADE_DEGATS_BOSS = 150, 5.0            # dégâts au boss = 5 tirs
ROQUETTE_RAYON, ROQUETTE_DEGATS_BOSS = 130, 30.0         # dégâts au boss = 3 rafales de 10 tirs
POUV = {}
_voile_ralenti = None


def _init_pouvoirs():
    """Prépare les pouvoirs du personnage équipé au début de chaque niveau."""
    cfg = POUVOIRS_SKINS.get(_skin_courant or "", {}) if (IS_WEB and not DEVIL["actif"]) else {}
    slots = [a for a in ACTIONS_ACTIVES if a in cfg][:3]
    POUV.clear()
    POUV.update(cfg=cfg, slots=slots, boss_boucliers=cfg.get("bouclier", 0), survie=cfg.get("survie", 0),
                t_phase=0, t_sprint=0, t_radar=0, t_ralenti=0, utilise=set(), gren=cfg.get("grenades", 0),
                roq=cfg.get("roquettes", 0), cd=0, objets=[], explos=[], contre_mur=False, coince=0,
                sure=(joueur_x, joueur_y), ally_ang=0.0, ally=None, ally_cd=30, erreur=False)


def _cfg():
    return POUV.get("cfg") or {}


def _perfo():
    return STATS["perfo"] + _cfg().get("perforant", 0)


def _cadence():
    c = STATS["cadence"]
    return max(3.0, c / 1.2) if _cfg().get("munitions") else c        # munitions : intervalle de tir divisé par 1,2 (tir 20 % plus rapide)


def _hack():
    return STATS["hack"] * (1.5 if _cfg().get("holo") else 1.0)


def _facteur_vitesse():
    f = 1.0
    if etat_actuel == ETAT_JEU:
        f *= STATS["bottes"]                                    # article « Bottes turbo » (missions seulement)
    if POUV.get("t_sprint", 0) > 0:
        f *= 1.8
    if _cfg().get("faufile") and POUV.get("contre_mur"):
        f *= 1.2
    return f


def _facteur_ennemi(x, y):
    f = 0.45 if POUV.get("t_ralenti", 0) > 0 else 1.0
    if _cfg().get("antenne") and math.hypot(x - joueur_x, y - joueur_y) < 260:
        f *= 0.75
    return f * STATS["brouilleur"]                                # article « Brouilleur de drones »


def _facteur_boule():
    return 0.5 if POUV.get("t_ralenti", 0) > 0 else 1.0


def _esquive_boule(boule):
    """Faufilé : collé à un mur, une boule de feu du boss sur deux rate le joueur."""
    if not (_cfg().get("faufile") and POUV.get("contre_mur")):
        return False
    if len(boule) < 5:
        boule.append(random.random() < 0.5)
    return bool(boule[4])


def _collision_reelle(x, y):
    demi = int(TAILLE_PERSO * (0.35 if _cfg().get("faufile") else 0.5))       # Faufilé : corps 30 % plus fin
    gauche, droite, haut, bas = x - demi, x + demi, y - demi, y + demi
    for cx, cy in [(gauche, haut), (droite, haut), (gauche, bas), (droite, bas)]:
        case_x, case_y = int(cx // TAILLE_CASE), int(cy // TAILLE_CASE)
        if not (0 <= case_x < len(CARTE[0]) and 0 <= case_y < len(CARTE)):
            return True
        if CARTE[case_y][case_x] == 1:
            return True
        if CARTE[case_y][case_x] == 3 and not hack_reussi:
            return True
    return False


def check_collision_murs(x, y):
    if POUV.get("t_phase", 0) > 0:
        for cx, cy in ((x - 4, y - 4), (x + 4, y + 4)):         # en phase : seuls les bords de la carte arrêtent le joueur
            if not (0 <= int(cx // TAILLE_CASE) < len(CARTE[0]) and 0 <= int(cy // TAILLE_CASE) < len(CARTE)):
                return True
        return False
    return _collision_reelle(x, y)


# ---------------------------------------------------------------- cibles, explosions
def _cible_proche(portee, boss_prioritaire=False):
    if boss_prioritaire and boss_actif and not boss_vaincu and math.hypot(boss_x - joueur_x, boss_y - joueur_y) < portee:
        return (boss_x, boss_y)
    meilleur, d_min = None, portee
    for ex in liste_ennemis:
        d = math.hypot(ex[0] - joueur_x, ex[1] - joueur_y)
        if d < d_min:
            meilleur, d_min = (ex[0], ex[1]), d
    if boss_actif and not boss_vaincu:
        d = math.hypot(boss_x - joueur_x, boss_y - joueur_y)
        if d < d_min:
            meilleur = (boss_x, boss_y)
    return meilleur


def _exploser(x, y, rayon, degats_boss, couleur, fort):
    """Vraie explosion : détruit tous les drones dans le rayon et blesse le boss."""
    global boss_vie, boss_vaincu
    for ex in liste_ennemis[:]:
        if math.hypot(ex[0] - x, ex[1] - y) <= rayon:
            liste_ennemis.remove(ex)
            MISSION["drones"] += 1
            creer_explosion(ex[0], ex[1], ROUGE_ALERTE, 22, 7.0, 0.0)
    if boss_actif and not boss_vaincu and math.hypot(boss_x - x, boss_y - y) <= rayon + RAYON_CORPS_BOSS:
        boss_vie = round(boss_vie - degats_boss * STATS["degats"], 1)
        creer_etincelles(boss_x, boss_y, ORANGE_MEC, 12)
        if boss_vie <= 0:
            boss_vie = 0
            boss_vaincu = True
            if SON_ACTIF:
                son_victoire.play()
    creer_explosion(x, y, couleur, 44 if fort else 32, 10.0, 11.0 if fort else 8.0)
    POUV["explos"].append({"x": x, "y": y, "r": rayon, "n": 24, "n0": 24, "c": couleur})
    if SON_ACTIF:
        son_explosion.play()


def _lancer_grenade():
    cible = _cible_proche(430)
    if cible:
        vx, vy = cible[0] - joueur_x, cible[1] - joueur_y
    else:
        vx, vy = angle_visée_x * 220, angle_visée_y * 220
    d = math.hypot(vx, vy) or 1.0
    d_lancer = min(d, 360.0)
    n = 36
    POUV["objets"].append({"t": "gren", "x": joueur_x, "y": joueur_y, "vx": vx / d * d_lancer / n, "vy": vy / d * d_lancer / n, "n": n, "n0": n})


def _lancer_roquette():
    cible = _cible_proche(950, True)
    if cible:
        vx, vy = cible[0] - joueur_x, cible[1] - joueur_y
    else:
        vx, vy = angle_visée_x, angle_visée_y
    d = math.hypot(vx, vy) or 1.0
    POUV["objets"].append({"t": "roq", "x": joueur_x, "y": joueur_y, "vx": vx / d * 12.0, "vy": vy / d * 12.0, "n": 110, "n0": 110})
    creer_etincelles(joueur_x, joueur_y, ORANGE_MEC, 8)


def _activer_pouvoir(action):
    if partie_perdue or partie_gagnee or en_pause or not POUV.get("cfg"):
        return False
    cfg = _cfg()
    if action in ("fantome", "sprint", "radar", "ralenti"):
        if action in POUV["utilise"] or action not in cfg:
            return False
        POUV["utilise"].add(action)
        POUV["t_" + {"fantome": "phase", "sprint": "sprint", "radar": "radar", "ralenti": "ralenti"}[action]] = int(cfg[action] * 60)
        creer_explosion(joueur_x, joueur_y, COUL_ACTION[action], 16, 5.0, 2.0)
        return True
    if POUV["cd"] > 0:
        return False
    if action == "grenades" and POUV["gren"] > 0:
        POUV["gren"] -= 1
        POUV["cd"] = 30
        _lancer_grenade()
        return True
    if action == "roquettes" and POUV["roq"] > 0:
        POUV["roq"] -= 1
        POUV["cd"] = 30
        _lancer_roquette()
        return True
    return False


# ---------------------------------------------------------------- mise à jour (une fois par pas de logique)
def _maj_objets():
    for o in POUV["objets"][:]:
        o["n"] -= 1
        nx, ny = o["x"] + o["vx"], o["y"] + o["vy"]
        cx, cy = int(nx // TAILLE_CASE), int(ny // TAILLE_CASE)
        mur = not (0 <= cx < len(CARTE[0]) and 0 <= cy < len(CARTE)) or CARTE[cy][cx] == 1
        if o["t"] == "gren":
            if mur:
                o["n"] = 0                       # la grenade s'arrête contre le mur et explose
            else:
                o["x"], o["y"] = nx, ny
            if o["n"] <= 0:
                POUV["objets"].remove(o)
                _exploser(o["x"], o["y"], GRENADE_RAYON, GRENADE_DEGATS_BOSS, ORANGE_MEC, False)
        else:
            if not mur:
                o["x"], o["y"] = nx, ny
            touche = mur or o["n"] <= 0
            if not touche:
                for ex in liste_ennemis:
                    if math.hypot(ex[0] - o["x"], ex[1] - o["y"]) < 34:
                        touche = True
                        break
            if not touche and boss_actif and not boss_vaincu and math.hypot(boss_x - o["x"], boss_y - o["y"]) < RAYON_CORPS_BOSS:
                touche = True
            if QUALITE["niveau"] >= 1 and not touche:
                creer_propulsion(o["x"], o["y"], -o["vx"] * 0.4, -o["vy"] * 0.4, ORANGE_MEC)
            if touche:
                POUV["objets"].remove(o)
                _exploser(o["x"], o["y"], ROQUETTE_RAYON, ROQUETTE_DEGATS_BOSS, ROUGE_ALERTE, True)


def _maj_ami():
    if not _cfg().get("drone"):
        return
    POUV["ally_ang"] += 0.05
    ax = joueur_x + math.cos(POUV["ally_ang"]) * 52
    ay = joueur_y + math.sin(POUV["ally_ang"]) * 34 - 34
    POUV["ally"] = (ax, ay)
    POUV["ally_cd"] -= 1
    if POUV["ally_cd"] <= 0:
        meilleur, d_min = None, 420.0
        for ex in liste_ennemis:
            d = math.hypot(ex[0] - ax, ex[1] - ay)
            if d < d_min:
                meilleur, d_min = (ex[0], ex[1]), d
        if boss_actif and not boss_vaincu and math.hypot(boss_x - ax, boss_y - ay) < d_min:
            meilleur = (boss_x, boss_y)
        if meilleur:
            dx_, dy_ = meilleur[0] - ax, meilleur[1] - ay
            d = math.hypot(dx_, dy_) or 1.0
            balles.append([ax, ay, dx_ / d * 13, dy_ / d * 13, 0])
            POUV["ally_cd"] = 28
        else:
            POUV["ally_cd"] = 10


def _maj_pouvoirs():
    """Appelée à chaque pas de logique (1/60 s) pendant une partie."""
    global joueur_x, joueur_y
    if not POUV or not POUV.get("cfg") or POUV.get("erreur"):
        return
    try:
        for cle in ("t_sprint", "t_radar", "t_ralenti", "cd"):
            if POUV[cle] > 0:
                POUV[cle] -= 1
        # phase : si elle se termine alors que le joueur est dans un mur, elle se prolonge jusqu'à ce qu'il en sorte
        if POUV["t_phase"] > 0:
            POUV["t_phase"] -= 1
            if POUV["t_phase"] == 0 and _collision_reelle(joueur_x, joueur_y):
                POUV["t_phase"] = 1
                POUV["coince"] += 1
                if POUV["coince"] > 240:
                    joueur_x, joueur_y = POUV["sure"]
                    POUV["t_phase"], POUV["coince"] = 0, 0
        if not _collision_reelle(joueur_x, joueur_y):
            POUV["sure"] = (joueur_x, joueur_y)
            POUV["coince"] = 0
        if _cfg().get("faufile") and POUV["t_phase"] <= 0:
            POUV["contre_mur"] = any(_collision_reelle(joueur_x + a, joueur_y + b) for a, b in ((6, 0), (-6, 0), (0, 6), (0, -6)))
        else:
            POUV["contre_mur"] = False
        _maj_objets()
        _maj_ami()
    except Exception as e:
        POUV["erreur"] = True
        print("Pouvoirs désactivés (erreur) :", e)


# ---------------------------------------------------------------- dessin
def _boutons_pouvoirs():
    R = 44
    pos = [(BTN_TIR_X - BTN_TIR_RAYON - 62, BTN_TIR_Y + 8), (BTN_TIR_X - 30, BTN_TIR_Y - BTN_TIR_RAYON - 60),
           (BTN_TIR_X - BTN_TIR_RAYON - 150, BTN_TIR_Y + 12)]
    res = []
    for i, a in enumerate(POUV.get("slots", [])[:3]):
        x = min(max(pos[i][0], R + 4), LARGEUR - R - 4)
        y = min(max(pos[i][1], R + 4), HAUTEUR - R - 4)
        res.append((a, int(x), int(y), R))
    return res


def _toucher_pouvoir(x, y):
    """Vrai si le doigt est sur un bouton de pouvoir (et déclenche le pouvoir)."""
    if etat_actuel != ETAT_JEU or not POUV.get("slots"):
        return False
    for a, bx, by, R in _boutons_pouvoirs():
        if math.hypot(x - bx, y - by) <= R + 14:
            _activer_pouvoir(a)
            return True
    return False


def _fleche_bord(sx, sy, couleur):
    cx, cy = LARGEUR / 2, HAUTEUR / 2
    dx_, dy_ = sx - cx, sy - cy
    if dx_ == 0 and dy_ == 0:
        return
    t = min((cx - 40) / max(abs(dx_), 1e-6), (cy - 40) / max(abs(dy_), 1e-6))
    px, py = cx + dx_ * t, cy + dy_ * t
    a = math.atan2(dy_, dx_)
    pts = [(px + math.cos(a) * 16, py + math.sin(a) * 16),
           (px + math.cos(a + 2.5) * 13, py + math.sin(a + 2.5) * 13),
           (px + math.cos(a - 2.5) * 13, py + math.sin(a - 2.5) * 13)]
    DRAW.polygon(ecran, couleur, pts)
    DRAW.polygon(ecran, BLANC_NEON, pts, 2)


def _dessiner_pouvoirs_monde(ox, oy, t_ms):
    """Effets dessinés dans le monde (sous les particules)."""
    if not POUV.get("cfg"):
        return
    jx, jy = int(joueur_x + ox), int(joueur_y + oy)
    if POUV["t_phase"] > 0:
        dessiner_halo(jx, jy, 70, COUL_ACTION["fantome"], 0.7)
        DRAW.circle(ecran, COUL_ACTION["fantome"], (jx, jy), 34 + int(3 * math.sin(t_ms / 90.0)), 2)
    if POUV["t_sprint"] > 0:
        dessiner_halo(jx, jy, 64, COUL_ACTION["sprint"], 0.5)
    if _cfg().get("antenne"):
        rr = 250 + int(10 * math.sin(t_ms / 300.0))
        DRAW.circle(ecran, (30, 110, 140), (jx, jy), rr, 1)
    if POUV["t_radar"] > 0:
        pulse = 4 * math.sin(t_ms / 110.0)
        for ex in liste_ennemis:
            DRAW.circle(ecran, COUL_ACTION["radar"], (int(ex[0] + ox), int(ex[1] + oy)), int(34 + pulse), 2)
        if boss_actif and not boss_vaincu:
            DRAW.circle(ecran, COUL_ACTION["radar"], (int(boss_x + ox), int(boss_y + oy)), int(RAYON_CORPS_BOSS + 14 + pulse), 3)
    for o in POUV["objets"]:
        sx, sy = int(o["x"] + ox), int(o["y"] + oy)
        if o["t"] == "gren":
            prog = 1.0 - o["n"] / float(o["n0"])
            haut = math.sin(math.pi * prog) * 46
            DRAW.circle(ecran, (20, 20, 28), (sx, sy + 4), 8)
            DRAW.circle(ecran, (90, 110, 60), (sx, int(sy - haut)), 9)
            DRAW.circle(ecran, (200, 220, 140), (sx - 2, int(sy - haut - 2)), 3)
        else:
            dessiner_halo(sx, sy, 40, ORANGE_MEC, 0.9)
            DRAW.line(ecran, ORANGE_MEC, (int(sx - o["vx"] * 2.4), int(sy - o["vy"] * 2.4)), (sx, sy), 7)
            DRAW.circle(ecran, BLANC_NEON, (sx, sy), 6)
    for e in POUV["explos"][:]:
        e["n"] -= 1
        if e["n"] <= 0:
            POUV["explos"].remove(e)
            continue
        prog = 1.0 - e["n"] / float(e["n0"])
        r = int(e["r"] * (0.25 + 0.75 * prog))
        ex_, ey_ = int(e["x"] + ox), int(e["y"] + oy)
        dessiner_halo(ex_, ey_, int(e["r"] * (1.1 - 0.4 * prog)), e["c"], 0.9 * (1.0 - prog))
        DRAW.circle(ecran, e["c"], (ex_, ey_), r, max(2, int(7 * (1.0 - prog))))
    if POUV.get("ally"):
        ax, ay = int(POUV["ally"][0] + ox), int(POUV["ally"][1] + oy)
        dessiner_halo(ax, ay, 26, CYAN_NEON, 0.6)
        for dx_, dy_ in ((-9, -9), (9, -9), (-9, 9), (9, 9)):
            DRAW.circle(ecran, (150, 200, 230), (ax + dx_, ay + dy_), 5)
        DRAW.circle(ecran, (30, 40, 58), (ax, ay), 7)
        DRAW.circle(ecran, CYAN_NEON, (ax + 2, ay), 3)


def _dessiner_pouvoirs_hud(ox, oy, t_ms):
    """Boutons, alertes et indications à l'écran."""
    global _voile_ralenti
    if not POUV.get("cfg"):
        return
    if POUV["t_ralenti"] > 0:
        if _voile_ralenti is None:
            _voile_ralenti = pygame.Surface((LARGEUR, HAUTEUR), pygame.SRCALPHA)
            _voile_ralenti.fill((60, 120, 220, 34))
        ecran.blit(_voile_ralenti, (0, 0))
    # flèches vers les drones hors de l'écran (radar : tous ; écran holographique : ceux qui approchent)
    if POUV["t_radar"] > 0 or _cfg().get("holo"):
        for ex in liste_ennemis:
            sx, sy = ex[0] + ox, ex[1] + oy
            hors = sx < 24 or sx > LARGEUR - 24 or sy < 24 or sy > HAUTEUR - 24
            if hors and (POUV["t_radar"] > 0 or math.hypot(ex[0] - joueur_x, ex[1] - joueur_y) < 1100):
                _fleche_bord(sx, sy, ROUGE_ALERTE)
        if POUV["t_radar"] > 0 and boss_actif and not boss_vaincu:
            sx, sy = boss_x + ox, boss_y + oy
            if sx < 24 or sx > LARGEUR - 24 or sy < 24 or sy > HAUTEUR - 24:
                _fleche_bord(sx, sy, VIOLET_CYBER)
    # boutons
    for a, bx, by, R in _boutons_pouvoirs():
        col = COUL_ACTION[a]
        if a in ("grenades", "roquettes"):
            n = POUV["gren"] if a == "grenades" else POUV["roq"]
            pret, actif, bas = n > 0, False, "x%d" % n
        else:
            cle = {"fantome": "t_phase", "sprint": "t_sprint", "radar": "t_radar", "ralenti": "t_ralenti"}[a]
            actif = POUV[cle] > 0
            pret = (a not in POUV["utilise"])
            bas = ("%ds" % (POUV[cle] // 60 + 1)) if actif else ("PRÊT" if pret else "UTILISÉ")
        c_ring = col if (pret or actif) else (90, 90, 100)
        dessiner_halo(bx, by, int(R * 1.5), c_ring, 0.55 if actif else (0.35 if pret else 0.1))
        DRAW.circle(ecran, (8, 10, 24), (bx, by), R)
        if actif:
            DRAW.circle(ecran, eclaircir(col, 0.1), (bx, by), R - 5)
        DRAW.circle(ecran, c_ring, (bx, by), R, 4)
        t1 = rendu_texte(police_petite, LIB_ACTION[a], True, NOIR_ESPACE if actif else c_ring)
        t2 = rendu_texte(police_petite, bas, True, NOIR_ESPACE if actif else BLANC_NEON)
        ecran.blit(t1, (bx - t1.get_width() // 2, by - t1.get_height() - 1))
        ecran.blit(t2, (bx - t2.get_width() // 2, by + 2))
    # indications des protections et talents
    lignes = []
    if POUV["boss_boucliers"] > 0:
        lignes.append(("BOUCLIER BOSS x%d" % POUV["boss_boucliers"], (120, 220, 255)))
    if POUV["survie"] > 0:
        lignes.append(("PEAU D'ACIER x%d" % POUV["survie"], (255, 120, 140)))
    if POUV["contre_mur"]:
        lignes.append(("COLLÉ AU MUR  +20 %", (120, 255, 170)))
    if POUV["t_phase"] <= 0 and POUV.get("coince", 0) > 0:
        lignes.append(("SORS DU MUR !", ROUGE_ALERTE))
    for i, (txt, c) in enumerate(lignes):
        ecran.blit(rendu_texte(police_petite, txt, True, c), (40, 92 + i * 24))

# ===== POUVOIRS FIN


# ===== ENTREES DEBUT
# ================================================================ CLAVIER, SOURIS ET MANETTE
# La page web (controls.js) lit le clavier et les manettes et publie leur état ; le jeu le lit ici une fois par image.
# Dans les menus : un curseur (stick gauche = libre, croix directionnelle / flèches = saute de bouton en bouton),
# Croix (A) / Entrée = choisir, Rond (B) / Échap = retour. En partie : déplacement, visée, tir et pouvoirs.
import json as _json_in

IN = {"d": None, "n0": None, "a0": None, "src": "", "edges": [0] * 9, "post": [], "up": None,
      "souris_x": 0.0, "souris_y": 0.0, "souris_ok": False, "souris_tir": False, "cle": None}
CUR = {"x": 0.0, "y": 0.0, "vis": False}
_IN_ZERO = (0, 0)


def _modal_actif():
    """Vrai quand une fenêtre web (SKINS, classement...) est ouverte par-dessus le jeu."""
    if not IS_WEB:
        return False
    try:
        return bool(getattr(_pfs.window, "flexModal", False))
    except Exception:
        return False


def _in_lire():
    if not IS_WEB:
        return None
    try:
        txt = str(_pfs.window.flexInJ)
        if not txt or txt[0] != "{":
            return None
        return _json_in.loads(txt)
    except Exception:
        return None


def _in_contexte():
    """'jeu' en partie, 'ui' sur un écran de menu / pause / fin de partie, '' sinon."""
    if IN["d"] is None or _modal_actif() or TRANS["actif"] or saisie_pseudo_active:
        return ""
    if etat_actuel == ETAT_JEU:
        return "ui" if (en_pause or partie_gagnee or partie_perdue) else "jeu"
    if etat_actuel == ETAT_PARC:
        return "jeu"
    return "ui"


def _in_rects(*noms):
    sortie = []
    for n in noms:
        r = globals().get(n)
        if r is not None:
            sortie.append((r.centerx, r.centery))
    return sortie


def _in_cibles():
    """Boutons que la croix directionnelle peut atteindre sur l'écran actuel (centre de chaque bouton)."""
    e = etat_actuel
    if e == ETAT_JEU:
        if partie_perdue:
            return _in_rects("rect_bouton_rejouer_defaite", "rect_bouton_quitter_defaite")
        if partie_gagnee:
            return _in_rects("rect_bouton_rejouer", "rect_bouton_suivant")
        if en_pause:
            return _in_rects("rect_pause_continuer", "rect_pause_rejouer", "rect_pause_params", "rect_pause_quitter")
        return []
    if e == ETAT_MENU:
        noms = ["rect_bouton_jouer", "rect_bouton_aide", "rect_bouton_boutique", "rect_icone_profil", "rect_icone_infos", "rect_icone_params", "rect_icone_defis", "rect_icone_devil", "rect_icone_santa"]
        noms += ["rect_res_%d" % _k for _k in range(len(RES_RECTS))]
        if IS_WEB:
            noms += ["rect_bouton_multi", "rect_icone_classement", "rect_icone_skins"]
            if _inst_visible:
                noms.append("rect_icone_install")
        return _in_rects(*noms)
    if e == ETAT_NIVEAUX:
        pts = _in_rects("rect_retour_niveaux")
        for idx in range(0, _niv_max() + 1):
            x = NIVEAU_MARGE_GAUCHE + idx * NIVEAU_NODE_ESPACEMENT + defilement_niveaux
            if -NIVEAU_NODE_RAYON <= x <= LARGEUR + NIVEAU_NODE_RAYON:
                pts.append((x, HAUTEUR // 2 + int(60 * math.sin(idx * 0.9))))
        return pts
    if e == ETAT_AIDE:
        return _in_rects("rect_bouton_retour")
    if e == ETAT_INFOS:
        return _in_rects("rect_retour_infos")
    if e == ETAT_PROFIL:
        return _in_rects("rect_champ_pseudo", "rect_fleche_gauche", "rect_fleche_droite", "rect_recharger_photo", "rect_sauvegarder_profil", "rect_retour_profil")
    if e == ETAT_PARAMS:
        return [(z[0].centerx, z[0].centery) for z in PAR["zones"] if 0 <= z[0].centery <= HAUTEUR]
    if e == ETAT_BOUTIQUE:
        return [(z[0].centerx, z[0].centery) for z in BQ["zones"] if 0 <= z[0].centery <= HAUTEUR]
    if e == ETAT_DEFIS:
        return _in_rects("rect_retour_infos")
    return []


def _in_vers(cibles, x, y, dx, dy):
    """Bouton le plus proche dans la direction demandée (même principe que dans les fenêtres web)."""
    meilleur, score = None, 1e12
    for cx, cy in cibles:
        ddx, ddy = cx - x, cy - y
        if abs(ddx) < 3 and abs(ddy) < 3:
            continue
        prim = ddx * dx + ddy * dy
        if prim < 4:
            continue
        perp = abs(ddx * dy - ddy * dx)
        s = prim + 2.2 * perp
        if s < score:
            meilleur, score = (cx, cy), s
    return meilleur


def _in_retour_pos():
    """Position du bouton « retour » de l'écran actuel (None s'il n'y en a pas)."""
    e = etat_actuel
    if e == ETAT_JEU:
        if partie_perdue or partie_gagnee:
            return None
        return (rect_pause_continuer.centerx, rect_pause_continuer.centery) if en_pause else None
    if e == ETAT_NIVEAUX:
        return rect_retour_niveaux.center
    if e == ETAT_AIDE:
        return rect_bouton_retour.center
    if e == ETAT_INFOS:
        return rect_retour_infos.center
    if e == ETAT_PROFIL:
        return rect_retour_profil.center
    if e == ETAT_BOUTIQUE:
        for z in BQ["zones"]:
            if len(z) > 1 and z[1] == "retour":
                return z[0].center
        return rect_bouton_retour.center
    if e == ETAT_PARAMS:
        for z in PAR["zones"]:
            if "retour" in [str(v) for v in z[1:3]]:
                return z[0].center
        return rect_bouton_retour.center
    if e == ETAT_EDITEUR:
        return rect_bouton_retour.center
    if e == ETAT_DEFIS:
        return rect_retour_infos.center
    return None


def _in_pos_brute(x, y):
    """Position à donner à un clic simulé pour que le jeu la lise comme (x, y)."""
    sonde = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (100.0, 100.0), "button": 1})
    k = pos_ev(sonde)[0] / 100.0 or 1.0
    return (x / k, y / k)


def _in_clic(x, y):
    """Simule un clic (appui maintenant, relâchement à l'image suivante)."""
    p = _in_pos_brute(x, y)
    IN["post"].append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": p, "button": 1, "synth": True}))
    IN["up"] = p


def _in_cle_contexte():
    return (etat_actuel, bool(en_pause), bool(partie_gagnee), bool(partie_perdue), TRANS["actif"] and 1 or 0)


def _in_frame():
    """À appeler une fois par image, avant la lecture des événements."""
    global defilement_niveaux
    d = _in_lire()
    IN["d"] = d
    IN["post"] = []
    if IN["up"] is not None:                                   # relâchement du clic simulé de l'image précédente
        IN["post"].append(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": IN["up"], "button": 1, "synth": True}))
        IN["up"] = None
    ed = [0] * 9
    if d:
        n = d.get("n") or [0] * 9
        if IN["n0"] is None:
            IN["n0"] = list(n)
            IN["a0"] = d.get("a", 0)
        for i in range(9):
            ed[i] = max(0, n[i] - IN["n0"][i])
        IN["n0"] = list(n)
        if d.get("a", 0) != IN["a0"]:                          # une touche ou la manette vient de servir
            IN["a0"] = d.get("a", 0)
            if d.get("s"):
                IN["src"] = d["s"]
    IN["edges"] = ed
    ctx = _in_contexte()
    CUR["vis"] = ctx == "ui" and IN["src"] in ("pad", "key")
    if not d or ctx == "":
        return
    ok, bk, ps, p1, p2, hu, hd, hl, hr = ed
    if ctx == "jeu":
        if etat_actuel == ETAT_PARC:                              # parc / arène : pas de pause ni de pouvoirs
            return
        if ps or bk:
            basculer_pause()
        slots = POUV.get("slots") or []
        if p1 and len(slots) >= 1:
            _activer_pouvoir(slots[0])
        if p2 and len(slots) >= 2:
            _activer_pouvoir(slots[1])
        return
    # ----- écrans de menu, pause, fin de partie : curseur -----
    cles = _in_cle_contexte()
    cibles = _in_cibles()
    if IN["src"] not in ("pad", "key"):
        return
    if IN["cle"] != cles:                                      # nouvel écran (ou premier appui) : le curseur se pose sur un bouton
        IN["cle"] = cles
        if cibles:
            pt = cibles[-1] if (etat_actuel == ETAT_JEU and partie_gagnee) else cibles[0]
            CUR["x"], CUR["y"] = float(pt[0]), float(pt[1])
        elif CUR["x"] == 0.0 and CUR["y"] == 0.0:
            CUR["x"], CUR["y"] = LARGEUR / 2.0, HAUTEUR / 2.0
    sx, sy = d.get("sx", 0) or 0, d.get("sy", 0) or 0
    if sx or sy:                                               # stick gauche : curseur libre
        CUR["x"] = min(max(CUR["x"] + sx * 17.0, 0.0), float(LARGEUR))
        CUR["y"] = min(max(CUR["y"] + sy * 17.0, 0.0), float(HAUTEUR))
    for nb, (ddx, ddy) in ((hu, (0, -1)), (hd, (0, 1)), (hl, (-1, 0)), (hr, (1, 0))):
        for _ in range(min(nb, 3)):                            # croix directionnelle / flèches : bouton suivant
            cible = _in_vers(cibles, CUR["x"], CUR["y"], ddx, ddy) if cibles else None
            if cible is None and etat_actuel == ETAT_NIVEAUX and ddx != 0:
                defilement_niveaux = min(0, defilement_niveaux - ddx * NIVEAU_NODE_ESPACEMENT)   # niveaux : fait défiler la carte
                cibles = _in_cibles()
                continue
            if cible is None:
                cible = (min(max(CUR["x"] + ddx * 90.0, 0.0), float(LARGEUR)), min(max(CUR["y"] + ddy * 90.0, 0.0), float(HAUTEUR)))
            CUR["x"], CUR["y"] = float(cible[0]), float(cible[1])
            if etat_actuel == ETAT_NIVEAUX and (CUR["x"] > LARGEUR - 140 or CUR["x"] < 140) and ddx != 0:
                decal = LARGEUR / 2.0 - CUR["x"]
                defilement_niveaux = min(0, defilement_niveaux + decal)
                CUR["x"] = LARGEUR / 2.0
    if etat_actuel == ETAT_AIDE and sy:                       # écran d'aide : le stick fait défiler le texte
        AIDE["scroll"] -= sy * 14
    if etat_actuel == ETAT_DEFIS and sy:                      # écran des défis : idem
        DEF["scroll"] -= sy * 14
    if ok:
        _in_clic(CUR["x"], CUR["y"])
    if bk or ps:
        pos = _in_retour_pos()
        if pos is not None:
            _in_clic(pos[0], pos[1])


def _in_evenements():
    """Clics simulés à ajouter aux événements de cette image."""
    sortie = IN["post"]
    IN["post"] = []
    return sortie


def _in_deplacement():
    """Direction demandée au clavier / à la manette en partie : (x, y) entre -1 et 1, ou None."""
    d = IN["d"]
    if not d or _in_contexte() != "jeu":
        return None
    mx, my = d.get("mx", 0) or 0, d.get("my", 0) or 0
    n = math.hypot(mx, my)
    if n < 0.05:
        return None
    if n > 1.0:
        mx, my = mx / n, my / n
    return (mx, my)


def _in_visee():
    """Direction de visée choisie par le joueur (stick droit ou souris), ou None pour la visée automatique."""
    if _v3_actif():
        return _v3_viser()
    d = IN["d"]
    if not d or _in_contexte() != "jeu":
        return None
    ax, ay = d.get("ax", 0) or 0, d.get("ay", 0) or 0
    n = math.hypot(ax, ay)
    if n > 0.05:
        return (ax / n, ay / n)
    if IN["src"] == "mouse" and IN["souris_ok"]:
        px = joueur_x - CAM["x"] + LARGEUR // 2
        py = joueur_y - CAM["y"] + HAUTEUR // 2
        vx, vy = IN["souris_x"] - px, IN["souris_y"] - py
        n = math.hypot(vx, vy)
        if n > 14:
            return (vx / n, vy / n)
    return None


def _in_tir():
    """Vrai tant que le joueur tire (R2, Espace ou clic de souris)."""
    d = IN["d"]
    if _in_contexte() != "jeu":
        return False
    return bool((d and d.get("f")) or IN["souris_tir"])


def _in_masquer_tactile():
    """Cache les boutons tactiles quand on joue au clavier, à la souris ou à la manette."""
    return IN["src"] in ("pad", "key", "mouse") and IN["d"] is not None


def _dessiner_curseur():
    """Curseur de menu pour le clavier et la manette."""
    if not CUR["vis"]:
        return
    x, y = int(CUR["x"]), int(CUR["y"])
    dessiner_halo(x, y, 46, (255, 214, 70), 0.55)
    DRAW.circle(ecran, (255, 214, 70), (x, y), 24, 4)
    DRAW.circle(ecran, (255, 255, 255), (x, y), 5)
# ===== ENTREES FIN


GRILLES_EDITEUR = (0, 32, 64, 96)      # 0 = pas de grille
ED = {"mode": "deplacer", "grille": 0, "drag": False, "id": None, "cible": None, "bouton": None, "bouge": False,
      "x0": 0.0, "y0": 0.0, "x": 0.0, "y": 0.0, "orig": None, "selection": None, "zones": []}


def centre_commande(nom):
    """(x, y, rayon) actuels d'une commande : 'joy' ou 'tir'."""
    if nom == "joy":
        return JOY_CENTRE_X, JOY_CENTRE_Y, JOY_RAYON_SOCLE
    return BTN_TIR_X, BTN_TIR_Y, BTN_TIR_RAYON


def _en_conflit(nom):
    """Vrai si la commande chevauche l'autre commande, le bouton pause ou le radar."""
    cx, cy, r = centre_commande(nom)
    ax, ay, ar = centre_commande("tir" if nom == "joy" else "joy")
    for zx, zy, zr in ((ax, ay, ar), (BTN_PAUSE_X, BTN_PAUSE_Y, BTN_PAUSE_RAYON), (RADAR_CENTRE_X, RADAR_CENTRE_Y, RADAR_RAYON)):
        if math.hypot(cx - zx, cy - zy) < r + zr - 4:
            return True
    return False


def _magnetiser(v):
    g = GRILLES_EDITEUR[ED["grille"]]
    return round(v / float(g)) * g if g else v


def _debut_toucher(identifiant, x, y):
    ED.update(drag=True, id=identifiant, x0=x, y0=y, x=x, y=y, bouge=False, cible=None, bouton=None, orig=None)
    for rect, action in ED["zones"]:                         # d'abord les boutons du panneau
        if rect.collidepoint(x, y):
            ED["bouton"] = (rect, action)
            return
    meilleure, dist_min = None, 10 ** 9                         # sinon : la commande touchée (la plus proche du doigt)
    for nom in ("tir", "joy"):
        cx, cy, r = centre_commande(nom)
        d = math.hypot(x - cx, y - cy)
        if d <= r + 30 and d < dist_min:
            meilleure, dist_min = nom, d
    if meilleure:
        cx, cy, _r = centre_commande(meilleure)
        ED["cible"], ED["selection"] = meilleure, meilleure
        ED["orig"] = (cx, cy, DISPO[meilleure]["s"])


def _mouvement_toucher(x, y):
    ED["x"], ED["y"] = x, y
    if math.hypot(x - ED["x0"], y - ED["y0"]) > 8:
        ED["bouge"] = True
    nom = ED["cible"]
    if not nom or not ED["bouge"]:
        return
    ox, oy, os_ = ED["orig"]
    if ED["mode"] == "deplacer":
        nx, ny = _magnetiser(ox + (x - ED["x0"])), _magnetiser(oy + (y - ED["y0"]))
        s = DISPO[nom]["s"]
    else:                                                       # redimensionner : plus le doigt s'éloigne du centre, plus c'est grand
        nx, ny = ox, oy
        d0, d = math.hypot(ED["x0"] - ox, ED["y0"] - oy), math.hypot(x - ox, y - oy)
        s = round((os_ + (d - d0) / 150.0) * 20) / 20.0
        s = max(ECHELLE_COMMANDE_MIN, min(ECHELLE_COMMANDE_MAX, s))
    rayon = int((85 if nom == "joy" else 65) * s)
    cx, cy = _borner_commande(nx, ny, rayon)
    DISPO[nom] = {"x": cx / float(LARGEUR), "y": cy / float(HAUTEUR), "s": s}
    appliquer_controles()


def _action_editeur(action):
    if action in ("deplacer", "taille"):
        ED["mode"] = action
    elif action == "grille":
        ED["grille"] = (ED["grille"] + 1) % len(GRILLES_EDITEUR)
    elif action == "inverser":                                  # miroir gauche/droite (mode gaucher)
        for nom in ("joy", "tir"):
            DISPO[nom]["x"] = 1.0 - DISPO[nom]["x"]
        appliquer_controles()
        sauvegarder_parametres()
    elif action == "reset":
        d = dispo_par_defaut()
        DISPO["joy"], DISPO["tir"] = d["joy"], d["tir"]
        appliquer_controles()
        sauvegarder_parametres()
    elif action == "retour":
        sauvegarder_parametres()
        lancer_transition(("etat", ETAT_PARAMS))


def _fin_toucher():
    ED["drag"], ED["id"] = False, None
    if ED["bouton"]:
        rect, action = ED["bouton"]
        if rect.collidepoint(ED["x"], ED["y"]) and not TRANS["actif"]:
            _action_editeur(action)
    elif ED["cible"] and ED["bouge"]:
        sauvegarder_parametres()


def gerer_editeur(event):
    """Événements tactiles de l'éditeur de commandes (doigt et souris ; le 2e événement d'un même toucher est ignoré)."""
    if etat_actuel == ETAT_EDITEUR and not TRANS["actif"]:
        if event.type == pygame.FINGERDOWN:
            _debut_toucher(event.finger_id, event.x * LARGEUR, event.y * HAUTEUR)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not ED["drag"]:
            p = pos_ev(event)
            _debut_toucher("souris", p[0], p[1])
        elif event.type == pygame.FINGERMOTION and ED["drag"] and event.finger_id == ED["id"]:
            _mouvement_toucher(event.x * LARGEUR, event.y * HAUTEUR)
        elif event.type == pygame.MOUSEMOTION and ED["drag"] and ED["id"] == "souris":
            p = pos_ev(event)
            _mouvement_toucher(p[0], p[1])
    if ED["drag"] and ((event.type == pygame.MOUSEBUTTONUP and ED["id"] == "souris") or
                       (event.type == pygame.FINGERUP and event.finger_id == ED["id"])):
        _fin_toucher()


def dessiner_editeur():
    # Aperçu : le sol du jeu, l'interface (pause, radar, chrono) et les vraies commandes, aux positions réelles
    T = TAILLE_CASE
    for j in range(HAUTEUR // T + 1):
        for i in range(LARGEUR // T + 1):
            mur = (i * 7 + j * 13) % 6 == 0 and 0 < i < LARGEUR // T
            ecran.blit(tuile_mur(COULEUR_MUR, 0) if mur else tuile_sol(COULEUR_MUR, (i + j) % 2, 0), (i * T, j * T))
    ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (4, 5, 14, 110)), (0, 0))
    g = GRILLES_EDITEUR[ED["grille"]]
    if g:
        for x in range(0, LARGEUR, g):
            DRAW.line(ecran, (40, 60, 95), (x, 0), (x, HAUTEUR), 1)
        for y in range(0, HAUTEUR, g):
            DRAW.line(ecran, (40, 60, 95), (0, y), (LARGEUR, y), 1)

    DRAW.circle(ecran, (6, 12, 20), (RADAR_CENTRE_X, RADAR_CENTRE_Y), RADAR_RAYON)
    DRAW.circle(ecran, BLEU_CYBER, (RADAR_CENTRE_X, RADAR_CENTRE_Y), RADAR_RAYON, 3)
    tr_ = rendu_texte(police_petite, "RADAR", True, BLEU_CYBER)
    ecran.blit(tr_, (RADAR_CENTRE_X - tr_.get_width() // 2, RADAR_CENTRE_Y + RADAR_RAYON + 6))
    DRAW.circle(ecran, (10, 10, 20), (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON)
    DRAW.circle(ecran, BLEU_CYBER, (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON, 3)
    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X - 9, BTN_PAUSE_Y - 10, 6, 20))
    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X + 3, BTN_PAUSE_Y - 10, 6, 20))
    chrono = pygame.Rect(LARGEUR // 2 - 130, 96, 260, 44)
    DRAW.rect(ecran, (8, 10, 20), chrono, border_radius=14)
    DRAW.rect(ecran, VERT_FLUO, chrono, 2, border_radius=14)
    tc_ = rendu_texte(police_bouton, "TEMPS : 125s", True, VERT_FLUO)
    ecran.blit(tc_, (chrono.centerx - tc_.get_width() // 2, chrono.centery - tc_.get_height() // 2))

    dessiner_commandes(JOY_CENTRE_X, JOY_CENTRE_Y, False)

    for nom in ("joy", "tir"):                                  # commande sélectionnée : cercle jaune + taille ; conflit : rouge
        cx, cy, r = centre_commande(nom)
        conflit = _en_conflit(nom)
        if ED["selection"] == nom or conflit:
            col = ROUGE_ALERTE if conflit else JAUNE_CYBER
            DRAW.circle(ecran, col, (cx, cy), r + 14, 3)
            texte = f"{int(DISPO[nom]['s'] * 100)} %" + ("  ·  chevauche l'interface" if conflit else "")
            tl = rendu_texte(police_petite, texte, True, col)
            ecran.blit(obtenir_voile(tl.get_width() + 16, 26, (5, 6, 16, 200)), (int(cx - tl.get_width() // 2 - 8), int(cy - r - 46)))
            ecran.blit(tl, (int(cx - tl.get_width() // 2), int(cy - r - 42)))

    ecran.blit(obtenir_voile(250, 392, (4, 5, 14, 205)), (8, 14))     # panneau de boutons (à gauche, comme sur PPSSPP)
    g_txt = "GRILLE : OFF" if not g else f"GRILLE : {g}"
    boutons = [("deplacer", "DÉPLACER", BLEU_CYBER, ED["mode"] == "deplacer"),
               ("taille", "REDIMENSIONNER", BLEU_CYBER, ED["mode"] == "taille"),
               ("grille", g_txt, VIOLET_CYBER, bool(g)),
               ("inverser", "INVERSER G/D", JAUNE_CYBER, False),
               ("reset", "RÉTABLIR", ROUGE_ALERTE, False),
               ("retour", "RETOUR", VERT_FLUO, False)]
    zones = []
    for k, (action, texte, couleur, actif) in enumerate(boutons):
        rect = pygame.Rect(24, 28 + k * 62, 220, 50)
        bouton_neon(rect, couleur, texte, police_petite, plein=actif)
        zones.append((rect, action))
    ED["zones"] = zones
    aide = "Touche une commande, puis glisse" if ED["mode"] == "deplacer" else "Touche une commande, puis glisse pour agrandir / réduire"
    ta = rendu_texte(police_petite, aide, True, (170, 180, 210))
    ecran.blit(obtenir_voile(ta.get_width() + 24, 30, (5, 6, 16, 190)), (LARGEUR // 2 - ta.get_width() // 2 - 12, HAUTEUR - 44))
    ecran.blit(ta, (LARGEUR // 2 - ta.get_width() // 2, HAUTEUR - 40))


# ==================== ÉCRANS DE FIN DE MISSION ====================
FIN = {"t0": 0, "etoiles": 0, "record": False, "conseil": ""}
DELAI_BOUTONS_FIN = 1100          # les boutons n'apparaissent (et ne réagissent) qu'après l'animation : pas d'appui accidentel
CONSEILS_DEFAITE = [
    "Reste en mouvement : les drones foncent tout droit sur toi.",
    "Maintiens TIR : le laser vise tout seul le drone le plus proche.",
    "Les potions jaunes ajoutent du temps au chrono.",
    "Le Boss lance des boules de feu : esquive-les, puis tire.",
    "Reste dans la zone violette jusqu'à 100% pour pirater le CORE.",
]
CONSEIL_BOUCLIER = "Passe par la BOUTIQUE : le bouclier encaisse des coups à ta place."
_alea_confettis = random.Random(11)
CONFETTIS = [(_alea_confettis.random(), _alea_confettis.uniform(0.10, 0.28), _alea_confettis.uniform(0, 6.28),
              _alea_confettis.choice([VERT_FLUO, JAUNE_CYBER, ROSE_SYNTH, CYAN_NEON, VIOLET_CYBER]), _alea_confettis.randint(7, 12))
             for _ in range(40)]


def fin_pret():
    return pygame.time.get_ticks() - FIN["t0"] >= DELAI_BOUTONS_FIN


# ==================== PUBLICITÉ (version web uniquement) ====================
# La pub s'affiche seulement sur l'écran de fin de mission (le jeu est à l'arrêt), jamais en pleine partie.
PUB_TOUS_LES_N = 3            # une pub toutes les 3 fins de mission
PUB_ESPACEMENT_MS = 180000    # et au moins 3 minutes entre deux pubs
PUB_ATTENTE_MS = 1000         # on laisse 1 seconde au joueur pour voir son résultat avant la pub
PUB = {"fins": 0, "attente": None, "derniere": -10 ** 9}


def pubs_autorisees():
    """Plus tard : False pour les joueurs qui ont acheté « RETIRER LES PUBS »."""
    try:
        return not BOUTIQUE.get("pubs_retirees", False)
    except Exception:
        return True


def planifier_pub():
    """Appelée une fois à chaque fin de mission : décide si une pub sera montrée sur cet écran de fin."""
    PUB["attente"] = None
    if not IS_WEB or not pubs_autorisees():
        return
    PUB["fins"] += 1
    maintenant = pygame.time.get_ticks()
    if PUB["fins"] % PUB_TOUS_LES_N == 0 and maintenant - PUB["derniere"] >= PUB_ESPACEMENT_MS:
        PUB["attente"] = maintenant


def verifier_pub():
    """Appelée à chaque image tant que l'écran de fin est affiché : lance la pub une seule fois."""
    if PUB["attente"] is None or TRANS["actif"]:
        return
    if pygame.time.get_ticks() - PUB["attente"] < PUB_ATTENTE_MS:
        return
    PUB["attente"] = None
    PUB["derniere"] = pygame.time.get_ticks()
    try:
        import platform as _pfpub
        _pfpub.window.flexPub()
    except Exception:
        pass


def demarrer_ecran_fin(victoire):
    """Appelé une seule fois quand la mission se termine : prépare étoiles, record ou conseil."""
    FIN["t0"] = pygame.time.get_ticks()
    FIN["record"] = False
    _stat("level_win" if victoire else "level_lose", niveau_actuel)
    planifier_pub()
    if victoire:
        _install_rappel_victoire()
    if victoire:
        ratio = max(0, temps_restant_frames) / float(MISSION["duree"])
        etoiles = 3 if ratio >= 0.45 else (2 if ratio >= 0.20 else 1)
        cle = str(niveau_actuel)
        ancien = BOUTIQUE["etoiles"].get(cle, 0)
        FIN["record"] = 0 < ancien < etoiles
        if etoiles > ancien and not MP["actif"]:
            BOUTIQUE["etoiles"][cle] = etoiles
        FIN["etoiles"] = etoiles
    else:
        choix = list(CONSEILS_DEFAITE)
        if STATS["bouclier"] == 0:
            choix += [CONSEIL_BOUCLIER] * 3
        FIN["conseil"] = random.choice(choix)


def _avancement(t, debut, duree):
    return max(0.0, min(1.0, (t - debut) / float(duree)))


def dessiner_etoile(cx, cy, r, couleur, plein=True):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
    if plein:
        DRAW.polygon(ecran, couleur, pts)
        DRAW.polygon(ecran, (255, 245, 170), pts, 2)
    else:
        DRAW.polygon(ecran, (70, 80, 110), pts, 3)


def dessiner_confettis(t):
    nb = 40 if QUALITE["niveau"] >= 1 else 16
    for x0, vit, phase, couleur, taille in CONFETTIS[:nb]:
        y = (t * vit + phase * 200) % (HAUTEUR + 60) - 30
        x = x0 * LARGEUR + 28 * math.sin(t / 380.0 + phase)
        DRAW.rect(ecran, couleur, (int(x), int(y), taille, taille // 2 + 2))


def dessiner_parasites():
    """Lignes rouges qui sautent : effet de signal corrompu."""
    for _ in range(8 if QUALITE["niveau"] >= 1 else 4):
        y = random.randint(0, HAUTEUR)
        x = random.randint(0, LARGEUR - 100)
        DRAW.line(ecran, (random.randint(120, 255), 0, random.randint(20, 60)), (x, y), (x + random.randint(80, 420), y), random.randint(1, 3))


def _panneau_fin(couleur, y_haut, y_bas, avancement):
    """Panneau central qui s'ouvre en hauteur, avec un contour néon."""
    largeur = min(780, LARGEUR - 60)
    h = int((y_bas - y_haut) * lisser(avancement))
    if h < 8:
        return
    rect = pygame.Rect(LARGEUR // 2 - largeur // 2, (y_haut + y_bas) // 2 - h // 2, largeur, h)
    DRAW.rect(ecran, (7, 9, 20), rect, border_radius=min(18, h // 2))
    for i in range(5, 0, -1):
        DRAW.rect(ecran, eclaircir(couleur, (1 - i / 6.0) * 0.55), rect.inflate(i * 4, i * 4), 3, border_radius=min(18 + i * 2, (h + i * 4) // 2))
    DRAW.rect(ecran, couleur, rect, 3, border_radius=min(18, h // 2))


def dessiner_ecran_victoire():
    verifier_pub()
    t = pygame.time.get_ticks() - FIN["t0"]
    cx = LARGEUR // 2
    ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (4, 12, 14, 170)), (0, 0))
    dessiner_confettis(t)
    y_btn = rect_bouton_suivant.y
    y_haut, y_bas = y_btn - 312, y_btn + 90
    _panneau_fin(VERT_FLUO, y_haut, y_bas, t / 420.0)
    if t < 380:
        return
    dessiner_titre_glitch("DATA SECURED !", police_victoire, cx, y_haut + 18)

    for i in range(3):                                           # étoiles qui apparaissent une à une
        p = _avancement(t, 560 + i * 220, 300)
        centre = (cx + (i - 1) * 92, y_haut + 138)
        if i >= FIN["etoiles"]:
            if p > 0:
                dessiner_etoile(centre[0], centre[1], 30, None, plein=False)
        elif p > 0:
            echelle = p * (1.0 + 0.3 * math.sin(p * math.pi))
            dessiner_etoile(centre[0], centre[1], max(2, int(34 * echelle)), JAUNE_CYBER)
    if FIN["record"] and t > 1300 and (t // 300) % 2 == 0:
        tr = rendu_texte(police_petite, "NOUVEAU RECORD !", True, JAUNE_CYBER)
        ecran.blit(tr, (cx - tr.get_width() // 2, y_haut + 184))

    r = MISSION["recompense"]
    if r and t > 900:
        valeur = int(r["total"] * lisser(_avancement(t, 900, 900)))      # le total « monte » comme un compteur
        t1 = rendu_texte(police_jeu, f"+{valeur} PIÈCES", True, JAUNE_CYBER)
        dessiner_piece(cx - t1.get_width() // 2 - 24, y_haut + 218, 12)
        ecran.blit(t1, (cx - t1.get_width() // 2, y_haut + 206))
        morceaux = [f"Mission {r['base']}", f"Temps {r['temps']}", f"Drones {r['drones']}"]
        if r["boss"]:
            morceaux.append(f"Boss {r['boss']}")
        t2 = rendu_texte(police_petite, "   ·   ".join(morceaux), True, (170, 180, 210))
        ecran.blit(t2, (cx - t2.get_width() // 2, y_haut + 242))
        if r["reduite"]:
            t3 = rendu_texte(police_petite, "Mission déjà réussie : gains réduits de moitié", True, JAUNE_CYBER)
            ecran.blit(t3, (cx - t3.get_width() // 2, y_haut + 266))
    if t >= DELAI_BOUTONS_FIN:
        bouton_neon(rect_bouton_rejouer, BLEU_CYBER, "REJOUE", police_bouton)
        bouton_neon(rect_bouton_suivant, VERT_FLUO, "SUIVANT", police_bouton, plein=True, pulse=True)
        dessiner_defis_fin(rect_bouton_suivant.bottom + 16)


def dessiner_ecran_defaite():
    verifier_pub()
    t = pygame.time.get_ticks() - FIN["t0"]
    cx = LARGEUR // 2
    ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (22, 0, 6, 190)), (0, 0))
    if (t // 90) % 3:
        dessiner_parasites()
    y_btn = rect_bouton_rejouer_defaite.y
    y_haut, y_bas = y_btn - 300, y_btn + 90
    _panneau_fin(ROUGE_ALERTE, y_haut, y_bas, t / 420.0)
    if t < 380:
        return
    dessiner_titre_glitch(message_defaite, police_victoire, cx, y_haut + 20)
    ts = rendu_texte(police_jeu, "MISSION ÉCHOUÉE", True, ROSE_SYNTH)
    ecran.blit(ts, (cx - ts.get_width() // 2, y_haut + 112))
    if t > 600:
        stats = rendu_texte(police_petite, f"Drones détruits : {MISSION['drones']}   ·   Hack : {int(jauge_hack)}%", True, (170, 180, 210))
        ecran.blit(stats, (cx - stats.get_width() // 2, y_haut + 152))
    r = MISSION["recompense"]
    if r and r["total"] > 0 and t > 800:
        t1 = rendu_texte(police_aide, f"+{r['total']} pièces récupérées", True, JAUNE_CYBER)
        dessiner_piece(cx - t1.get_width() // 2 - 24, y_haut + 196, 11)
        ecran.blit(t1, (cx - t1.get_width() // 2, y_haut + 184))
    if t > 1000 and FIN["conseil"]:
        tc = rendu_texte(police_petite, FIN["conseil"], True, BLEU_CYBER)
        ecran.blit(tc, (cx - tc.get_width() // 2, y_haut + 232))
    if t >= DELAI_BOUTONS_FIN:
        bouton_neon(rect_bouton_rejouer_defaite, BLEU_CYBER, "REJOUER", police_bouton)
        bouton_neon(rect_bouton_quitter_defaite, ROUGE_ALERTE, "QUITTER", police_bouton)
        dessiner_defis_fin(rect_bouton_quitter_defaite.bottom + 16)


# ==================== ÉCRAN DE DÉMARRAGE ====================
def _tache_vide():
    pass


def _tache_ville():
    global _tuile_ville
    if _tuile_ville is None:
        _tuile_ville = construire_tuile_ville()
    if PARAMS["dof"]:
        obtenir_tuile_ville_floue()


def _tache_menu():
    global _fond_menu_surface
    if _fond_menu_surface is None:
        _fond_menu_surface = construire_fond_menu()


def _tache_lueurs():
    for rayon in (24, 30, 36, 42, 56, 84, 110):
        for couleur in (BLEU_CYBER, ROSE_SYNTH, VIOLET_CYBER, ROUGE_ALERTE, JAUNE_CYBER, VERT_FLUO, CYAN_NEON, ORANGE_MEC):
            obtenir_halo(rayon, couleur, 0.8)


def _tache_labyrinthe():
    for masque in range(16):
        tuile_mur(COULEUR_MUR, masque)
        for variante in (0, 1):
            tuile_sol(COULEUR_MUR, variante, masque)


def _tache_textes():
    for texte in ("COMMENCER", "GUIDE TACTIQUE", "BOUTIQUE"):
        rendu_texte(police_bouton, texte, True, NOIR_ESPACE)
        rendu_texte(police_bouton, texte, True, ROSE_SYNTH)
    for texte in ("MODE INFINI", "DATA SECURED !", "MISSION ÉCHOUÉE"):
        rendu_texte(police_jeu, texte, True, ROSE_SYNTH)


ETAPES_DEMARRAGE = [
    ("Initialisation du système", _tache_vide),
    ("Génération de la ville futuriste", _tache_ville),
    ("Calibrage du décor du menu", _tache_menu),
    ("Compilation des lueurs néon", _tache_lueurs),
    ("Préparation du labyrinthe", _tache_labyrinthe),
    ("Synchronisation du profil et de la boutique", _tache_textes),
    ("Connexion au réseau neuronal", _tache_vide),
]
DUREE_ETAPE_DEMARRAGE = 430        # ms par étape (≈ 3 s au total) ; chaque étape fait un vrai préchargement


def dessiner_grille_demarrage(t_ms, horizon):
    cx = LARGEUR // 2
    for k in range(-16, 17):
        DRAW.line(ecran, (90, 20, 130), (cx + k * 10, horizon), (cx + k * (LARGEUR // 11), HAUTEUR), 1)
    decal = (t_ms / 1400.0) % 1.0
    for i in range(12):
        z = (i + decal) / 12.0
        y = horizon + int((HAUTEUR - horizon) * z ** 2.2)
        DRAW.line(ecran, eclaircir(BLEU_CYBER, 0.12 + 0.55 * z), (0, y), (LARGEUR, y), 1 if z < 0.6 else 2)


async def ecran_de_demarrage():
    """Logo FlexPlay, titre du jeu et barre de chargement pendant que les décors sont réellement préparés."""
    n = len(ETAPES_DEMARRAGE)
    t_debut = pygame.time.get_ticks()
    derniere = -1
    t_pret = None
    cx = LARGEUR // 2
    horizon = int(HAUTEUR * 0.60)
    bw = min(520, LARGEUR - 120)
    bx, by = cx - bw // 2, HAUTEUR - 70
    while True:
        await asyncio.sleep(0)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                EXTRA["_essai"] = 0
                sauvegarder_parametres()
                pygame.quit()
                sys.exit()
        t = pygame.time.get_ticks() - t_debut
        etape = min(n - 1, int(t / DUREE_ETAPE_DEMARRAGE))
        if derniere < etape:                       # une nouvelle étape commence : on fait son vrai travail
            derniere = etape
            ETAPES_DEMARRAGE[etape][1]()
        fini = t >= n * DUREE_ETAPE_DEMARRAGE
        if fini and t_pret is None:
            t_pret = t
        avancement = min(1.0, t / float(n * DUREE_ETAPE_DEMARRAGE))

        ecran.fill((4, 5, 14))
        dessiner_halo(cx, horizon, 260, (110, 30, 170), 0.55)
        dessiner_grille_demarrage(t, horizon)
        dessiner_titre_glitch("FLEXPLAY", police_titre, cx, int(HAUTEUR * 0.10))
        ts = rendu_texte(police_petite, "présente", True, BLEU_CYBER)
        ecran.blit(ts, (cx - ts.get_width() // 2, int(HAUTEUR * 0.10) + 78))
        if t > 900:
            dessiner_titre_glitch("FLEX CYBERPUNK", police_titre, cx, int(HAUTEUR * 0.33))
        if t > 1300:
            tm = rendu_texte(police_jeu, "MODE INFINI", True, ROSE_SYNTH)
            ecran.blit(tm, (cx - tm.get_width() // 2, int(HAUTEUR * 0.33) + 84))

        message = "Système prêt" if fini else ETAPES_DEMARRAGE[etape][0] + "..."
        tx = rendu_texte(police_aide, message, True, VERT_FLUO if fini else BLANC_NEON)
        ecran.blit(tx, (cx - tx.get_width() // 2, by - 44))
        DRAW.rect(ecran, (16, 20, 40), (bx, by, bw, 12), border_radius=6)
        rempli = int(bw * avancement)
        if rempli > 4:
            DRAW.rect(ecran, BLEU_CYBER, (bx, by, rempli, 12), border_radius=min(6, rempli // 2))
            DRAW.rect(ecran, (170, 235, 255), (bx + 2, by + 2, max(2, rempli - 4), 3), border_radius=1)
            dessiner_halo(bx + rempli, by + 6, 34, BLEU_CYBER, 0.8)
        DRAW.rect(ecran, eclaircir(BLEU_CYBER, 0.55), (bx, by, bw, 12), 2, border_radius=6)
        pct = rendu_texte(police_petite, f"{int(avancement * 100)}%", True, BLEU_CYBER)
        ecran.blit(pct, (cx - pct.get_width() // 2, by + 18))
        cr = rendu_texte(police_petite, "© 2026 FlexPlay", True, (150, 160, 195))
        ecran.blit(cr, (LARGEUR - cr.get_width() - 24, HAUTEUR - 30))

        if VERSION_MODIFIEE:
            dessiner_filigrane()
        if t_pret is not None and t - t_pret > 350:          # fermeture du rideau, puis le menu s'ouvre derrière
            dessiner_rideau(int((LARGEUR // 2 + 2) * lisser((t - t_pret - 350) / 400.0)))
            if t - t_pret > 750:
                break
        pygame.display.flip()
        clock.tick(60)

    DEMARRAGE["actif"] = False
    TRANS.update(actif=True, phase=2, t0=pygame.time.get_ticks(), duree=0.0, cible=None)
    LOGIQUE["t"] = _time.perf_counter()


# 7. ASSETS D'EFFETS PRÉ-CALCULÉS
def creer_disque_translucide(rayon, couleur_rgba):
    s = pygame.Surface((rayon * 2 + 12, rayon * 2 + 12), pygame.SRCALPHA)
    DRAW.circle(s, couleur_rgba, (rayon + 6, rayon + 6), rayon)
    return s


def construire_vignette():
    """Assombrit doucement les bords de l'écran (calculée une seule fois, appliquée en multiplication)."""
    pw, ph = max(2, LARGEUR // 10), max(2, HAUTEUR // 10)
    petite = pygame.Surface((pw, ph))
    for y in range(ph):
        for x in range(pw):
            nx = (x / float(pw - 1) - 0.5) * 2
            ny = (y / float(ph - 1) - 0.5) * 2
            d = math.sqrt(nx * nx * 0.8 + ny * ny)
            f = 1.0 - 0.65 * max(0.0, min(1.0, (d - 0.55) / 0.75)) ** 1.6
            petite.set_at((x, y), (int(255 * f), int(255 * f), int(255 * min(1.0, f * 1.05))))
    return pygame.transform.smoothscale(petite, (LARGEUR, HAUTEUR)).convert()


SURF_SOCLE_JOY = creer_disque_translucide(JOY_RAYON_SOCLE, (10, 30, 45, 85))
SURF_BTN_TIR = creer_disque_translucide(BTN_TIR_RAYON, (70, 0, 25, 95))
VIGNETTE = None


def obtenir_vignette():
    global VIGNETTE
    if VIGNETTE is None:
        VIGNETTE = construire_vignette()
    return VIGNETTE


charger_parametres()
appliquer_parametres()
charger_boutique()
recalculer_stats()
appliquer_skin()
# ===== VUE 3E PERSONNE DEBUT
# ================================================================ VUE 3E PERSONNE (pseudo-3D)
# La logique du jeu reste 100 % 2D (positions en pixels). Seule la caméra change : ici on convertit
# les positions en « cases » (1 case = TAILLE_CASE pixels) et on dessine le labyrinthe en perspective.
VUE = {"ang": 0.0, "cam_d": 1.7, "surf": None, "dim": None, "carte": None, "faces": {}, "t_bascule": 0,
       "qa_i": 0, "ema": 16.0, "cool": 120, "scale_ok": True, "tmp": None,
       "perso_cle": None, "perso_hd": None, "perso_def": None, "perso_cache": {}, "face": 1, "flux": {}, "flux_cle": None,
       "lean": 0.0, "img": {}, "marche": 0.0, "coul": {}, "dos": {}, "dos_cache": {}, "mv": 0.0, "vise": 0.0,
       "look_id": None, "look_x": 0.0, "look_y": 0.0, "pitch": 0.0,
       "kick": 0.0, "nb": 0, "dust": [], "cos_prev": 1.0, "t_prev": 0,
       "cam_off": 0.0, "look_n": 0, "atlas": {}, "cadres": {}, "tours": {}}
V3_STYLES = ((60, 85), (35, 80), (35, 55))     # selon la mission : part de murs « métal néon », puis « briques », le reste « circuits »
V3_NEAR, V3_CAMZ, V3_MUR_H, V3_PORTEE, V3_CAM_D_MAX = 0.12, 0.85, 1.35, 8.0, 2.0
V3_JAMBES = (0.60, 0.66, 0.50, 0.76)  # (début des jambes, fin du haut du corps, séparation gauche/droite, genou) en fraction de l'image
V3_BOTTES = 0.2125                    # écart des bottes par rapport au centre, en fraction de la largeur de l'image
V3_CANON = (0.181, 0.152, 0.206)      # (fin du canon en x, haut, bas) en fraction de l'image de base : la partie du fusil qui se raccourcit au tir
V3_ATLAS_N = 5                        # nombre de vues dans soldat_<skin>.png : dos, dos 3/4, 3/4, profil, face (les vues tournées vers la gauche sont des miroirs)
V3_ATLAS_BOUCHES = ((0.145, 0.198), (0.88, 0.169), (0.979, 0.191), (0.817, 0.185), (0.554, 0.304))     # bout du canon de chaque vue (fraction de la case)
V3_ATLAS_SEMELLES = 0.9867            # hauteur des semelles dans la case (fraction)
V3_SENS_REGARD = 0.005                # radians par pixel quand on fait glisser le doigt pour tourner la caméra
V3_QA = (1.0, 0.85, 0.72, 0.6, 0.5, 0.42, 0.35)      # échelles de résolution de la 3D : la vue baisse toute seule si le téléphone peine
V3_VIT_TOURNER = 0.05          # radians par pas de logique (1/60 s) quand le joystick est poussé à fond sur le côté
V3_FOND = (11, 16, 38)

_v3_rng = random.Random(7)
V3_VILLE = []
for _k in range(36):
    _a = _k * (2 * math.pi / 36) + _v3_rng.uniform(-0.05, 0.05)
    _fen = [(_v3_rng.uniform(0.15, 0.75), _v3_rng.uniform(0.1, 0.85), _v3_rng.randrange(3)) for _ in range(4)]
    V3_VILLE.append((_a, _v3_rng.uniform(0.07, 0.14), _v3_rng.uniform(0.10, 0.34), _fen))


def _v3_actif():
    return PARAMS.get("vue", 0) == 1 and not MP["actif"] and not DEVIL["actif"]      # multijoueur : vue du dessus uniquement


def _v3_mix(a, b, k):
    return (int(a[0] + (b[0] - a[0]) * k), int(a[1] + (b[1] - a[1]) * k), int(a[2] + (b[2] - a[2]) * k))


def _v3_mur(i, j):
    if j < 0 or i < 0 or j >= len(CARTE) or i >= len(CARTE[0]):
        return True
    return CARTE[j][i] == 1


def _v3_bloque(x, y, r):
    for j in range(int(math.floor(y - r)), int(math.floor(y + r)) + 1):
        for i in range(int(math.floor(x - r)), int(math.floor(x + r)) + 1):
            if _v3_mur(i, j):
                nx = min(max(x, i), i + 1)
                ny = min(max(y, j), j + 1)
                if (x - nx) ** 2 + (y - ny) ** 2 < r * r:
                    return True
    return False


def _v3_cap_libre(base):
    """Cap (radians) le plus proche de `base` où il y a de la place devant le joueur (évite de démarrer face à un mur)."""
    px, py = joueur_x / TAILLE_CASE, joueur_y / TAILLE_CASE
    for k in (0, 1, -1, 2, -2, 3, -3, 4):
        a = base + k * math.pi / 4
        if not _v3_bloque(px + math.cos(a) * 1.2, py + math.sin(a) * 1.2, 0.2):
            return a
    return base


def _v3_perso_hd():
    """Image du VRAI personnage (skin équipé) en grande taille, pour la 3D. Mise en cache ; None si indisponible."""
    cle = _skin_courant or ""
    if VUE["perso_cle"] == cle:
        return VUE["perso_hd"]
    img = None
    try:
        if cle in SKIN_IDS:
            planche = _planche_skins
            if planche is None:
                planche = pygame.image.load(_asset("skins_sheet.png")).convert_alpha()
            i = SKIN_IDS.index(cle)
            img = planche.subsurface(pygame.Rect((i % 6) * 160, (i // 6) * 160, 160, 160)).copy()
        else:
            if VUE["perso_def"] is None:
                VUE["perso_def"] = pygame.transform.smoothscale(pygame.image.load(_asset("perso-removebg-preview.png")).convert_alpha(), (160, 160))
            img = VUE["perso_def"]
    except Exception as e:
        print("[3D] image du personnage introuvable :", e, "| dossier courant :", os.getcwd())
        img = None
    VUE["perso_cle"], VUE["perso_hd"] = cle, img
    VUE["perso_cache"].clear()
    return img


def _v3_perso_taille(taille, miroir):
    """Le personnage à la taille voulue (par paliers de 8 px, en cache) : évite de redimensionner l'image à chaque image."""
    hd = _v3_perso_hd()
    if hd is None:
        return None
    t = min(240, max(16, (taille // 8) * 8))
    cle = (t, miroir)
    img = VUE["perso_cache"].get(cle)
    if img is None:
        if len(VUE["perso_cache"]) > 14:
            VUE["perso_cache"].clear()
        img = pygame.transform.smoothscale(hd, (t, t))
        if miroir < 0:
            img = pygame.transform.flip(img, True, False)
        VUE["perso_cache"][cle] = img
    return img


def _v3_image(nom):
    """Charge une image du jeu une seule fois (None si introuvable)."""
    if nom not in VUE["img"]:
        try:
            VUE["img"][nom] = pygame.image.load(_asset(nom)).convert_alpha()
        except Exception as e:
            print("[3D] image introuvable :", nom, "|", e)
            VUE["img"][nom] = None
    return VUE["img"][nom]


def _v3_plat(cle, src, largeur, ratio, angle, pas=6):
    """Image vue du dessus, tournée de `angle` degrés puis écrasée (`ratio`) comme si on la voyait en perspective.
    Mise en cache par paliers de taille et d'angle : on ne redimensionne pas l'image à chaque image."""
    if src is None or largeur < 6:
        return None
    lb = max(6, (int(largeur) // 6) * 6)
    ab = int(round(angle / pas)) * pas
    k = (cle, lb, ab, ratio)
    img = VUE["perso_cache"].get(k)
    if img is None:
        if len(VUE["perso_cache"]) > 90:
            VUE["perso_cache"].clear()
        base = src if ab % 360 == 0 else pygame.transform.rotate(src, ab)
        f = lb / float(src.get_width())
        img = pygame.transform.smoothscale(base, (max(2, int(base.get_width() * f)), max(2, int(base.get_height() * f * ratio))))
        VUE["perso_cache"][k] = img
    return img


def _v3_style(grp):
    """Style d'un pan de mur (0 = métal et néon, 1 = briques néon, 2 = circuits lumineux), identique sur 3 cases de suite."""
    h = (grp[0] * 73856093 ^ grp[1] * 19349663 ^ grp[2] * 83492791) & 0xFFFF
    r = h % 100
    th = V3_STYLES[niveau_actuel % 3]
    return 0 if r < th[0] else (1 if r < th[1] else 2)


def _v3_decor(rs, style, detail, fog, cm, fa, ra, fb, rb, t0, t1, half, hor, focal, seed):
    """Décor d'un mur, dessiné avec quelques lignes en perspective (très léger, sans textures lourdes)."""
    if t1 - t0 < 0.03:
        return
    H = V3_MUR_H

    def P(u, z):
        u = t0 if u < t0 else (t1 if u > t1 else u)
        sc = focal / (fa + (fb - fa) * u)
        return (int(half + (ra + (rb - ra) * u) * sc), int(hor + (V3_CAMZ - z) * sc))

    def col(c):
        return _v3_mix(c, V3_FOND, fog)

    def bande(u0, u1, z0, z1, c):
        pygame.draw.polygon(rs, c, [P(u0, z1), P(u1, z1), P(u1, z0), P(u0, z0)])

    neon = col(_v3_mix(cm, (255, 255, 255), 0.3))
    rose = col((255, 43, 214))
    sombre = col((8, 12, 26))
    if style == 0:                                   # métal et néon
        bande(0, 1, H - 0.11, H - 0.05, neon)
        bande(0, 1, 0.05, 0.10, neon)
        if detail >= 1:
            sm = col(_v3_mix(V3_FOND, cm, 0.12))
            pygame.draw.line(rs, sm, P(0.5, 0.10), P(0.5, H - 0.11), 1)
            pygame.draw.line(rs, sm, P(0, 0.58), P(1, 0.58), 1)
            if detail >= 2:
                pygame.draw.line(rs, sm, P(0, 0.30), P(1, 0.30), 1)
                for (ru, rz) in ((0.06, 0.2), (0.94, 0.2), (0.06, 1.0), (0.94, 1.0)):
                    pygame.draw.circle(rs, col(_v3_mix(V3_FOND, cm, 0.5)), P(ru, rz), 2)
            m = seed % 3
            if m == 0:                               # écran allumé
                cadre = [P(0.28, 0.95), P(0.72, 0.95), P(0.72, 0.55), P(0.28, 0.55)]
                pygame.draw.polygon(rs, sombre, cadre)
                pygame.draw.polygon(rs, rose if seed & 4 else neon, cadre, 1)
                if detail >= 2:
                    pygame.draw.line(rs, rose if seed & 4 else neon, P(0.34, 0.82), P(0.66, 0.82), 1)
                    pygame.draw.line(rs, rose if seed & 4 else neon, P(0.34, 0.70), P(0.56, 0.70), 1)
            elif m == 1:                             # grille d'aération
                for k in range(4):
                    bande(0.2, 0.8, 0.35 + k * 0.1, 0.39 + k * 0.1, sombre)
            else:                                    # tube néon
                pygame.draw.line(rs, rose if seed & 8 else neon, P(0.15, 0.72), P(0.85, 0.72), 2)
    elif style == 1:                                 # briques néon
        mort = col((34, 12, 36))
        for r in range(1, 5):
            pygame.draw.line(rs, mort, P(0, r * 0.27), P(1, r * 0.27), 1)
        if detail >= 1:
            for r in range(5):
                for u in ((0.5,) if r % 2 == 0 else (0.25, 0.75)):
                    pygame.draw.line(rs, mort, P(u, r * 0.27), P(u, r * 0.27 + 0.27), 1)
            if seed % 4 == 0:                        # une brique éclairée
                pygame.draw.polygon(rs, rose, [P(0.5, 0.81), P(1, 0.81), P(1, 0.54), P(0.5, 0.54)], 1)
            if seed % 5 == 1 and detail >= 2:        # enseigne lumineuse
                cadre = [P(0.25, 0.9), P(0.75, 0.9), P(0.75, 0.6), P(0.25, 0.6)]
                pygame.draw.polygon(rs, sombre, cadre)
                pygame.draw.polygon(rs, neon, cadre, 1)
                pygame.draw.line(rs, neon, P(0.32, 0.8), P(0.68, 0.8), 2)
                pygame.draw.line(rs, rose, P(0.32, 0.68), P(0.55, 0.68), 2)
        bande(0, 1, H - 0.05, H - 0.02, col(_v3_mix(V3_FOND, cm, 0.5)))
    else:                                            # circuits lumineux
        mir = seed & 1

        def U(u):
            return 1.0 - u if mir else u
        pygame.draw.lines(rs, neon, False, [P(U(u), z) for (u, z) in ((0, 0.30), (0.35, 0.30), (0.5, 0.5), (1, 0.5))], 1)
        pygame.draw.lines(rs, rose, False, [P(U(u), z) for (u, z) in ((0, 0.92), (0.25, 0.92), (0.4, 0.74), (0.8, 0.74), (0.9, 0.94), (1, 0.94))], 1)
        if detail >= 1:
            pygame.draw.lines(rs, neon, False, [P(U(u), z) for (u, z) in ((0.6, 0.05), (0.6, 0.2), (0.82, 0.32))], 1)
            for (u, z, c) in ((0.35, 0.30, neon), (0.8, 0.74, rose), (0.5, 0.5, neon)):
                pygame.draw.circle(rs, c, P(U(u), z), 2)
        if detail >= 2:
            chip = [P(U(0.1), 0.6), P(U(0.3), 0.6), P(U(0.3), 0.42), P(U(0.1), 0.42)]
            pygame.draw.polygon(rs, sombre, chip)
            pygame.draw.polygon(rs, neon, chip, 1)
        bande(0, 1, H - 0.05, H - 0.02, col(_v3_mix(V3_FOND, cm, 0.5)))


def _v3_coul_perso(hd, cle):
    """Couleurs du personnage (uniforme, sac, casque, arme, halo) mesurées sur son image : chaque skin a donc ses propres couleurs."""
    c = VUE["coul"].get(cle)
    if c is None:
        c = {"uni": (62, 78, 70), "sac": (95, 88, 60), "casque": (40, 42, 46), "arme": (130, 78, 40), "halo": None}
        try:
            w, h = hd.get_size()

            def moy(x0, x1, y0, y1):
                tot, n = [0, 0, 0], 0
                for iy in range(7):
                    for ix in range(7):
                        p = hd.get_at((int(w * (x0 + (x1 - x0) * ix / 6.0)), int(h * (y0 + (y1 - y0) * iy / 6.0))))
                        if p[3] > 200:
                            tot[0] += p[0]; tot[1] += p[1]; tot[2] += p[2]; n += 1
                return (tot[0] // n, tot[1] // n, tot[2] // n) if n else None
            for (nom, zone) in (("uni", (0.50, 0.76, 0.22, 0.48)), ("sac", (0.05, 0.30, 0.15, 0.45)),
                                ("casque", (0.38, 0.52, 0.50, 0.70)), ("arme", (0.40, 0.90, 0.70, 0.80))):
                m = moy(*zone)
                if m:
                    c[nom] = m
            # halo lumineux : pixels semi-transparents (bord des skins brillants)
            tot, n = [0, 0, 0], 0
            for iy in range(20):
                for ix in range(20):
                    p = hd.get_at((int(w * ix / 20.0), int(h * iy / 20.0)))
                    if 30 < p[3] < 200 and max(p[0], p[1], p[2]) - min(p[0], p[1], p[2]) > 60:
                        tot[0] += p[0]; tot[1] += p[1]; tot[2] += p[2]; n += 1
            if n >= 6:
                c["halo"] = (tot[0] // n, tot[1] // n, tot[2] // n)
            for nom, f in (("uni", 1.55), ("sac", 1.45), ("casque", 1.6), ("arme", 1.25)):
                c[nom] = tuple(min(255, int(v * f) + 14) for v in c[nom])
        except Exception:
            pass
        VUE["coul"][cle] = c
    return c


def _v3_soldat(rs, sx, yb, s, c, phase, accent):
    """Soldat debout vu de dos, dessiné avec les couleurs du skin (uniforme, sac, casque, arme, halo). Les jambes avancent à tour de rôle."""
    X = int(sx)
    noir = _v3_mix((16, 16, 26), c["halo"] or accent, 0.5)           # contour lumineux : le soldat reste lisible sur le sol sombre
    bottes = (14, 14, 20)

    def R(x0, y0, x1, y1, col, bord=True):
        if bord:
            pygame.draw.rect(rs, noir, (int(x0) - 1, int(y0) - 1, int(x1 - x0) + 3, int(y1 - y0) + 3))
        pygame.draw.rect(rs, col, (int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0))))

    if c["halo"]:
        pygame.draw.ellipse(rs, _v3_mix(V3_FOND, c["halo"], 0.55), (int(sx - 0.32 * s), int(yb - 0.92 * s), int(0.64 * s), int(0.95 * s)), 2)
    bob = abs(math.sin(phase)) * 0.015 * s
    # jambes
    for (k, sgn) in ((-1, 1), (1, -1)):
        lev = max(0.0, math.sin(phase) * sgn) * 0.05 * s
        x = sx + k * 0.065 * s
        R(x - 0.045 * s, yb - 0.38 * s - bob, x + 0.045 * s, yb - 0.03 * s - lev, _v3_mix(c["uni"], noir, 0.35))
        R(x - 0.05 * s, yb - 0.075 * s - lev, x + 0.05 * s, yb - 0.02 * s - lev, bottes, False)
    # sac à dos et torse
    h0 = yb - 0.40 * s - bob
    pygame.draw.polygon(rs, noir, [(int(sx - 0.165 * s), int(h0)), (int(sx + 0.165 * s), int(h0)), (int(sx + 0.20 * s), int(h0 - 0.28 * s)), (int(sx - 0.20 * s), int(h0 - 0.28 * s))])
    pygame.draw.polygon(rs, c["uni"], [(int(sx - 0.15 * s), int(h0 - 0.01 * s)), (int(sx + 0.15 * s), int(h0 - 0.01 * s)), (int(sx + 0.185 * s), int(h0 - 0.27 * s)), (int(sx - 0.185 * s), int(h0 - 0.27 * s))])
    R(sx - 0.115 * s, h0 - 0.255 * s, sx + 0.115 * s, h0 - 0.045 * s, c["sac"])
    pygame.draw.line(rs, _v3_mix(c["sac"], noir, 0.5), (X, int(h0 - 0.25 * s)), (X, int(h0 - 0.05 * s)), 1)
    # bras
    for k in (-1, 1):
        x = sx + k * 0.205 * s
        R(x - 0.032 * s, h0 - 0.27 * s, x + 0.032 * s, h0 - 0.06 * s, c["uni"])
        R(x - 0.036 * s, h0 - 0.075 * s, x + 0.036 * s, h0 - 0.03 * s, noir, False)
    # arme tenue à droite, pointée vers l'avant
    R(sx + 0.205 * s - 0.018 * s, h0 - 0.23 * s, sx + 0.205 * s + 0.018 * s, h0 - 0.02 * s, c["arme"])
    # casque
    ty = h0 - 0.28 * s - 0.075 * s
    pygame.draw.circle(rs, noir, (X, int(ty)), max(2, int(0.105 * s)))
    pygame.draw.circle(rs, c["casque"], (X, int(ty)), max(1, int(0.092 * s)))
    pygame.draw.circle(rs, _v3_mix(c["casque"], (255, 255, 255), 0.22), (int(sx - 0.03 * s), int(ty - 0.04 * s)), max(1, int(0.022 * s)))


def _v3_dos(cle):
    """Image du personnage vu de dos : dos_<skin>.png, sinon dos_defaut.png. Renvoie (image, exacte, nom du fichier) ; (None, False, "") si aucun."""
    k = cle or "defaut"
    if k not in VUE["dos"]:
        trouve = (None, False, "")
        for nom in ("dos_" + k + ".png", "dos_defaut.png"):
            try:
                trouve = (pygame.image.load(_asset(nom)).convert_alpha(), nom == "dos_" + k + ".png", nom)
                break
            except Exception:
                continue
        if trouve[0] is None:
            print("[3D] image du personnage de dos introuvable (dos_defaut.png) | dossier courant :", os.getcwd())
        VUE["dos"][k] = trouve
    return VUE["dos"][k]


def _v3_dos_tir(cle):
    """Image du personnage en train de tirer (arme pointée devant) : dos_<skin>_tir.png, sinon dos_defaut_tir.png. None si absente."""
    k = (cle or "defaut") + "_tir"
    if k not in VUE["dos"]:
        r = None
        for nom in ("dos_" + k + ".png", "dos_defaut_tir.png"):
            try:
                r = pygame.image.load(_asset(nom)).convert_alpha()
                break
            except Exception:
                continue
        VUE["dos"][k] = (r, True, "")
    return VUE["dos"][k][0]


def _v3_calques(cle, hauteur, tir):
    """Découpe le personnage en pièces à la bonne hauteur (en cache) : haut du corps, cuisse et tibia+botte de chaque jambe,
    canon du fusil (image de base), silhouette (pour l'ombre sur les murs). On les fait bouger comme un squelette."""
    hb = max(12, (int(hauteur) // 6) * 6)
    k = (cle or "defaut", hb, tir)
    c = VUE["dos_cache"].get(k)
    if c is None:
        if len(VUE["dos_cache"]) > 10:
            VUE["dos_cache"].clear()
        if tir:
            src, defaut = _v3_dos_tir(cle), False
        else:
            src, _ex, nom = _v3_dos(cle)
            defaut = (nom == "dos_defaut.png")
        img = pygame.transform.smoothscale(src, (max(4, int(src.get_width() * hb / float(src.get_height()))), hb))
        w, h = img.get_size()
        ys, yc, cx, yk = int(V3_JAMBES[0] * h), int(V3_JAMBES[1] * h), int(V3_JAMBES[2] * w), int(V3_JAMBES[3] * h)

        def morceau(x0, x1, y0, y1):
            return img.subsurface(pygame.Rect(x0, y0, x1 - x0, y1 - y0)).copy()
        haut = img.copy()
        haut.fill((0, 0, 0, 0), pygame.Rect(0, yc, w, h - yc))
        c = {"dim": (w, h), "ys": ys, "yk": yk, "cx": cx, "rot": {}, "canon": None, "geom": None, "sil": None,
             "cg": morceau(0, cx, ys, yk + 2), "tg": morceau(0, cx, yk, h),
             "cd": morceau(cx, w, ys, yk + 2), "td": morceau(cx, w, yk, h)}
        if defaut and not tir:
            xb, ya, yb2 = int(V3_CANON[0] * w), int(V3_CANON[1] * h), int(V3_CANON[2] * h)
            r = pygame.Rect(0, ya, xb, yb2 - ya)
            c["canon"] = img.subsurface(r).copy()
            haut.fill((0, 0, 0, 0), r)
            c["geom"] = (xb, ya, yb2 - ya)
        c["haut"] = haut
        try:
            sil = img.copy()
            sil.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)       # même forme, tout en noir
            c["sil"] = sil
        except Exception:
            c["sil"] = None
        VUE["dos_cache"][k] = c
    return c


def _v3_tourner(surf, ang, pivot):
    """Tourne une pièce de `ang` degrés autour d'un point (le bassin, par exemple). Renvoie (image, décalage x, décalage y)."""
    rot = pygame.transform.rotate(surf, ang)
    w, h = surf.get_size()
    vx, vy = w / 2.0 - pivot[0], h / 2.0 - pivot[1]
    a = math.radians(ang)
    nx = vx * math.cos(a) + vy * math.sin(a)
    ny = -vx * math.sin(a) + vy * math.cos(a)
    rw, rh = rot.get_size()
    return rot, pivot[0] + nx - rw / 2.0, pivot[1] + ny - rh / 2.0


def _v3_atlas(cle):
    """Les vues du soldat sous tous les angles : soldat_<skin>.png, sinon soldat_defaut.png. Renvoie (image, exacte) ou None."""
    k = cle or "defaut"
    if k not in VUE["atlas"]:
        r = None
        for nom in (("soldat_" + k + ".png"), "soldat_defaut.png"):
            try:
                r = (pygame.image.load(_asset(nom)).convert_alpha(), nom == "soldat_" + k + ".png")
                break
            except Exception:
                continue
        VUE["atlas"][k] = r
    return VUE["atlas"][k]


def _v3_cadre(cle, atlas, vue, miroir, hauteur):
    """Une vue du soldat à la bonne hauteur (par paliers de 6 px), éventuellement en miroir. Mise en cache."""
    hb = max(12, (int(hauteur) // 6) * 6)
    k = (cle or "defaut", vue, miroir, hb)
    c = VUE["cadres"].get(k)
    if c is None:
        if len(VUE["cadres"]) > 24:
            VUE["cadres"].clear()
            VUE["tours"].clear()
        img = atlas[0]
        cw = img.get_width() // V3_ATLAS_N
        cell = img.subsurface(pygame.Rect(vue * cw, 0, cw, img.get_height()))
        c = pygame.transform.smoothscale(cell, (max(4, int(cw * hb / float(img.get_height()))), hb))
        if miroir:
            c = pygame.transform.flip(c, True, False)
        VUE["cadres"][k] = c
    return c


def _v3_flux():
    """Distance (en cases, par les couloirs) depuis la case du joueur. Recalculé seulement quand le joueur change de case."""
    ci, cj = int(joueur_x // TAILLE_CASE), int(joueur_y // TAILLE_CASE)
    cle = (id(CARTE), ci, cj)
    if VUE["flux_cle"] == cle:
        return VUE["flux"]
    dist = {(ci, cj): 0}
    file = [(ci, cj)]
    t = 0
    while t < len(file):
        i, j = file[t]
        t += 1
        d = dist[(i, j)] + 1
        for (a, b) in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if (a, b) not in dist and not _v3_mur(a, b):
                dist[(a, b)] = d
                file.append((a, b))
    VUE["flux"], VUE["flux_cle"] = dist, cle
    return dist


def _v3_cap_ennemi(ex):
    """3e personne : le drone suit les couloirs (il ne traverse plus les murs). Renvoie son cap, ou None pour l'ancien comportement."""
    flux = _v3_flux()
    ci, cj = int(ex[0] // TAILLE_CASE), int(ex[1] // TAILLE_CASE)
    if (ci, cj) not in flux:                       # drone coincé dans un mur : on le replace sur la case libre la plus proche
        for r in range(1, 9):
            proches = [(ci + k, cj + m) for k in range(-r, r + 1) for m in range(-r, r + 1) if (ci + k, cj + m) in flux]
            if proches:
                ci, cj = min(proches, key=lambda c: (c[0] - ci) ** 2 + (c[1] - cj) ** 2)
                ex[0], ex[1] = ci * TAILLE_CASE + TAILLE_CASE / 2, cj * TAILLE_CASE + TAILLE_CASE / 2
                break
        else:
            return None
    d = flux[(ci, cj)]
    if d == 0:                                     # même case que le joueur : tout droit
        return math.atan2(joueur_y - ex[1], joueur_x - ex[0]) + random.uniform(-0.08, 0.08)
    meilleur = None
    for (a, b) in ((ci + 1, cj), (ci - 1, cj), (ci, cj + 1), (ci, cj - 1)):
        if flux.get((a, b), 9999) < d:
            meilleur = (a, b)
            break
    if meilleur is None:
        return None
    tx, ty = meilleur[0] * TAILLE_CASE + TAILLE_CASE / 2, meilleur[1] * TAILLE_CASE + TAILLE_CASE / 2
    return math.atan2(ty - ex[1], tx - ex[0]) + random.uniform(-0.03, 0.03)


def _v3_spawn_ennemi():
    """3e personne : les drones apparaissent loin dans le labyrinthe (par les couloirs) et arrivent en se montrant, jamais « BOOM » devant le joueur."""
    flux = _v3_flux()
    loin = [c for c, d in flux.items() if 9 <= d <= 18]            # assez loin pour qu'on les voie venir, assez près pour qu'ils arrivent
    if not loin:
        plus = [d for d in flux.values() if d >= 9]
        if plus:
            dmin = min(plus)
            loin = [c for c, d in flux.items() if dmin <= d <= dmin + 3]
        elif len(flux) >= 2:
            dmax = max(flux.values())
            loin = [c for c, d in flux.items() if d >= max(3, dmax - 1)]
        else:
            return None
    i, j = random.choice(loin)
    return i * TAILLE_CASE + TAILLE_CASE / 2, j * TAILLE_CASE + TAILLE_CASE / 2


def _v3_regarder(dx, dy):
    """Glisser le doigt : tourner la caméra (gauche/droite) et l'incliner un peu (haut/bas), comme dans un jeu en monde ouvert.
    Le personnage regarde et tire là où la caméra regarde."""
    VUE["cam_off"] = (VUE["cam_off"] + dx * V3_SENS_REGARD + math.pi) % (2 * math.pi) - math.pi
    VUE["look_n"] = 90
    VUE["pitch"] = max(-0.10, min(0.10, VUE["pitch"] - dy * 0.0004))


def basculer_vue():
    """Bouton 2D/3D : passe de la vue du dessus à la vue 3e personne (et inversement). Ignore le 2e événement d'un même toucher."""
    if MP["actif"] or DEVIL["actif"]:    # multijoueur et Devil : la vue du dessus reste imposée
        return
    now = pygame.time.get_ticks()
    if now - VUE["t_bascule"] < 450:
        return
    VUE["t_bascule"] = now
    PARAMS["vue"] = 0 if _v3_actif() else 1
    VUE["look_id"] = None
    if _v3_actif():
        VUE["ang"] = _v3_cap_libre(math.atan2(angle_visée_y, angle_visée_x))
        VUE["cam_d"] = 1.2
        VUE["cam_off"] = 0.0
    sauvegarder_parametres()


def _v3_controle(im):
    """Commandes en 3e personne : le joystick avance/recule (haut/bas) et tourne (gauche/droite). Renvoie dx, dy, visée x, visée y."""
    sx = sy = 0.0
    if joystick_actif:
        vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
        d = math.hypot(vx, vy)
        if d > CTRL["dz"]:
            sx, sy = vx / d, vy / d
    if im is not None:
        sx, sy = im
    VUE["ang"] += sx * V3_VIT_TOURNER
    if VUE["look_n"] > 0:
        VUE["look_n"] -= 1
    elif abs(sy) > 0.12 and VUE["look_id"] is None:
        VUE["cam_off"] *= 0.94                                  # en avançant, la caméra revient derrière le soldat
    VUE["lean"] += (sx * 20.0 - VUE["lean"]) * 0.25
    VUE["mv"] += ((1.0 if abs(sy) > 0.12 else 0.0) - VUE["mv"]) * 0.2
    VUE["marche_av"] = VUE["marche"]
    if abs(sy) > 0.12:
        VUE["marche"] += 0.22 * (-sy)
    if sx > 0.25:
        VUE["face"] = 1
    elif sx < -0.25:
        VUE["face"] = -1
    a = VUE["ang"]
    c, s = math.cos(a), math.sin(a)
    f = -sy
    v = joueur_vitesse * _facteur_vitesse()
    if f > 0.12:
        return c * f * v, s * f * v, c, s
    if f < -0.12:
        return c * f * v * 0.6, s * f * v * 0.6, c, s
    return 0, 0, c, s


def _v3_apres_deplacement(x0, y0, dx, dy):
    """Appelée juste après le déplacement réel : les jambes ne marchent plus sur place contre un mur,
    et ralentissent quand le soldat glisse le long d'un mur (la marche suit le vrai déplacement)."""
    voulu = math.hypot(dx, dy)
    if voulu <= 0.0:
        return
    reel = math.hypot(joueur_x - x0, joueur_y - y0)
    k = min(1.0, reel / voulu)
    if k >= 0.98:
        return
    av = VUE.get("marche_av", VUE["marche"])
    VUE["marche"] = av + (VUE["marche"] - av) * k
    VUE["mv"] *= 0.4 + 0.6 * k


def _v3_viser():
    """Visée en 3e personne : tout droit devant, avec une petite aide si un drone ou le boss est presque dans l'axe."""
    a = VUE["ang"]
    hx, hy = math.cos(a), math.sin(a)
    cibles = [(e[0], e[1]) for e in liste_ennemis]
    if boss_actif and not boss_vaincu:
        cibles.append((boss_x, boss_y))
    meilleur, dmin = None, 900.0
    for (x, y) in cibles:
        vx, vy = x - joueur_x, y - joueur_y
        d = math.hypot(vx, vy)
        if d < 8 or d > dmin:
            continue
        if (vx * hx + vy * hy) / d > 0.94:          # environ 20 degrés de chaque côté
            meilleur, dmin = (vx / d, vy / d), d
    return meilleur if meilleur else (hx, hy)


def _v3_preparer_faces():
    """Liste, pour chaque case de mur, les faces visibles (côtés donnant sur un couloir). Refait à chaque nouveau niveau."""
    if VUE["carte"] is CARTE:
        return
    faces = {}
    for j, ligne in enumerate(CARTE):
        for i, val in enumerate(ligne):
            if val != 1:
                continue
            f = []
            if not _v3_mur(i, j - 1):
                f.append((i, j, i + 1, j, 0, 0, -1))
            if not _v3_mur(i, j + 1):
                f.append((i, j + 1, i + 1, j + 1, 0, 0, 1))
            if not _v3_mur(i - 1, j):
                f.append((i, j, i, j + 1, 1, -1, 0))
            if not _v3_mur(i + 1, j):
                f.append((i + 1, j, i + 1, j + 1, 1, 1, 0))
            if f:
                faces[(i, j)] = f
    VUE["faces"] = faces
    VUE["carte"] = CARTE


def _v3_couvert(iv, a, b):
    """Vrai si les colonnes [a, b) de l'écran sont déjà entièrement couvertes par des murs plus proches."""
    for (x, y) in iv:
        if x <= a and y >= b:
            return True
        if x > a:
            break
    return False


def _v3_marquer(iv, a, b):
    nouveau, place = [], False
    for (x, y) in iv:
        if y < a:
            nouveau.append((x, y))
        elif x > b:
            if not place:
                nouveau.append((a, b))
                place = True
            nouveau.append((x, y))
        else:
            a, b = min(a, x), max(b, y)
    if not place:
        nouveau.append((a, b))
    iv[:] = nouveau


def _v3_clip(f1, r1, f2, r2):
    if f1 < V3_NEAR and f2 < V3_NEAR:
        return None
    if f1 < V3_NEAR:
        t = (V3_NEAR - f1) / (f2 - f1)
        r1 = r1 + (r2 - r1) * t
        f1 = V3_NEAR
    elif f2 < V3_NEAR:
        t = (V3_NEAR - f2) / (f1 - f2)
        r2 = r2 + (r1 - r2) * t
        f2 = V3_NEAR
    return f1, r1, f2, r2


def dessiner_vue_3d(t_ms):
    """Dessine tout le monde du jeu en 3e personne (à la place de la vue du dessus). Le HUD est dessiné ensuite comme d'habitude."""
    _v3_preparer_faces()
    animer_skin()
    EW, EH = ecran.get_size()
    t_debut = _time.perf_counter()
    niv = min(2, max(0, QUALITE["niveau"]))
    mode3d = PARAMS.get("qualite3d", 0)
    q = ((0.34, 0.42, 0.5)[niv] * V3_QA[VUE["qa_i"]]) if mode3d == 0 else (0.3, 0.42, 0.55)[mode3d - 1]
    RW, RH = max(160, int(EW * q)), max(90, int(EH * q))
    if VUE["dim"] != (RW, RH):
        VUE["surf"] = pygame.Surface((RW, RH))
        try:
            VUE["surf"] = VUE["surf"].convert()
        except Exception:
            pass
        VUE["dim"] = (RW, RH)
    rs = VUE["surf"]
    focal = min(RW * 0.8, RH * 1.25)
    sec = ETAT_FX["secousse"]
    tremble = random.uniform(-sec, sec) * q * 0.5 if sec > 0 else 0.0
    if VUE["look_id"] is None:
        VUE["pitch"] *= 0.94
    hor = int(RH * (0.36 + VUE["pitch"]) + tremble)
    half = RW * 0.5 + (random.uniform(-sec, sec) * q * 0.5 if sec > 0 else 0.0)

    px, py = joueur_x / TAILLE_CASE, joueur_y / TAILLE_CASE
    ang = VUE["ang"] + VUE["cam_off"]                       # cap de la caméra : celui du soldat + ce qu'on a tourné au doigt
    dirx, diry = math.cos(ang), math.sin(ang)
    cible = V3_CAM_D_MAX
    for pas_cam in range(1, 18):                      # on recule pas à pas et on s'arrête avant le premier mur (même très fin)
        dd = pas_cam * 0.1
        if dd > V3_CAM_D_MAX:
            break
        if _v3_bloque(px - dirx * dd, py - diry * dd, 0.14):
            cible = dd - 0.1
            break
    cible = max(0.35, cible)
    if cible < VUE["cam_d"]:
        VUE["cam_d"] = cible
    else:
        VUE["cam_d"] += (cible - VUE["cam_d"]) * 0.2
    cam_d = VUE["cam_d"]
    camx, camy = px - dirx * cam_d, py - diry * cam_d

    cm = tuple(COULEUR_MUR[:3])
    c_ciel = _v3_mix((16, 8, 34), cm, 0.14)
    c_ville = _v3_mix(c_ciel, cm, 0.28)
    c_base = ((_v3_mix(V3_FOND, cm, 0.34), _v3_mix(V3_FOND, cm, 0.24)),
              (_v3_mix(V3_FOND, (150, 45, 95), 0.5), _v3_mix(V3_FOND, (150, 45, 95), 0.38)),
              (_v3_mix(V3_FOND, cm, 0.17), _v3_mix(V3_FOND, cm, 0.11)))
    c_grille = _v3_mix(V3_FOND, cm, 0.38)
    c_fen = (cm, VIOLET_CYBER, JAUNE_CYBER)

    # ciel + ville au loin (défile quand on tourne)
    rs.fill(c_ciel)
    for (a, w, h, fen) in V3_VILLE:
        dxa = ((a - ang + math.pi) % (2 * math.pi)) - math.pi
        if abs(dxa) > 1.3:
            continue
        bx = half + dxa * focal
        bw = w * focal
        bh = h * RH
        rect = (int(bx - bw / 2), int(hor - bh), int(bw), int(bh) + 1)
        pygame.draw.rect(rs, c_ville, rect)
        for (ox_, oy_, ic) in fen:
            pygame.draw.rect(rs, c_fen[ic], (int(rect[0] + ox_ * rect[2]), int(rect[1] + oy_ * rect[3]),
                                             max(1, int(RW * 0.006)), max(1, int(RW * 0.006))))
    pygame.draw.rect(rs, V3_FOND, (0, hor, RW, RH - hor))
    pygame.draw.line(rs, _v3_mix(c_ciel, cm, 0.7), (0, hor), (RW, hor), 1)

    # grille au sol
    R = (-1, 5, 5)[niv]
    ix, iy = int(camx), int(camy)
    for k in range(-R, R + 1):
        for (x1, y1, x2, y2) in ((ix + k, iy - R, ix + k, iy + R), (ix - R, iy + k, ix + R, iy + k)):
            ax, ay = x1 - camx, y1 - camy
            bx2, by2 = x2 - camx, y2 - camy
            c = _v3_clip(ax * dirx + ay * diry, -ax * diry + ay * dirx, bx2 * dirx + by2 * diry, -bx2 * diry + by2 * dirx)
            if c is None:
                continue
            f1, r1, f2, r2 = c
            s1, s2 = focal / f1, focal / f2
            pygame.draw.line(rs, c_grille, (int(half + r1 * s1), int(hor + V3_CAMZ * s1)),
                             (int(half + r2 * s2), int(hor + V3_CAMZ * s2)), 1)

    # murs + objets, triés du plus loin au plus proche
    items = []
    murs = []
    maxd2 = V3_PORTEE * V3_PORTEE
    faces = VUE["faces"]
    ci, cj = int(camx), int(camy)
    Rf = int(V3_PORTEE) + 1
    for j in range(cj - Rf, cj + Rf + 1):
        for i in range(ci - Rf, ci + Rf + 1):
            fl = faces.get((i, j))
            if not fl:
                continue
            for (x1, y1, x2, y2, o, nx, ny) in fl:
                mx = (x1 + x2) * 0.5 - camx
                my = (y1 + y2) * 0.5 - camy
                d2 = mx * mx + my * my
                if d2 > maxd2 or (-mx) * nx + (-my) * ny <= 0:
                    continue
                murs.append((d2, x1, y1, x2, y2, o))

    def ajouter(genre, x, y, extra=None, portee2=maxd2):
        xc, yc = x / TAILLE_CASE, y / TAILLE_CASE
        d2 = (xc - camx) ** 2 + (yc - camy) ** 2
        if d2 <= portee2:
            items.append((d2, 1, (genre, xc, yc, extra)))

    if not partie_perdue and (ETAT_JOUEUR["invuln"] <= 0 or (t_ms // 90) % 2 == 0):
        ajouter(0, joueur_x, joueur_y, None, 1e9)
    for e in liste_ennemis:
        ajouter(1, e[0], e[1])
    if boss_actif and not boss_vaincu:
        ajouter(2, boss_x, boss_y, None, 400.0)
    for b in boules_feu:
        ajouter(3, b[0], b[1], (b[2], b[3]))
    for b in balles:
        ajouter(4, b[0], b[1], (b[2], b[3]))
    for p in liste_potions:
        ajouter(5, p[0], p[1])
    ajouter(6, pos_core_x, pos_core_y, "core")
    ajouter(6, pos_sortie_x, pos_sortie_y, "sortie")
    for o in ondes_fx:
        ajouter(7, o[0], o[1], o)
    for p in particules_fx[:40]:
        ajouter(8, p[0], p[1], p)
    if POUV.get("cfg"):
        for o in POUV["objets"]:
            ajouter(9, o["x"], o["y"], o)
        for e in POUV["explos"][:]:
            e["n"] -= 1
            if e["n"] <= 0:
                POUV["explos"].remove(e)
                continue
            ajouter(10, e["x"], e["y"], e)
        if POUV.get("ally"):
            ajouter(11, POUV["ally"][0], POUV["ally"][1])
    # murs : du plus proche au plus loin ; on ignore ceux qui sont entièrement cachés derrière un mur plus proche
    murs.sort()
    couv = []
    for (d2, x1, y1, x2, y2, o) in murs:
        ax, ay = x1 - camx, y1 - camy
        bx2, by2 = x2 - camx, y2 - camy
        fa, ra = ax * dirx + ay * diry, -ax * diry + ay * dirx
        fb, rb = bx2 * dirx + by2 * diry, -bx2 * diry + by2 * dirx
        c = _v3_clip(fa, ra, fb, rb)
        if c is None:
            continue
        f1, r1, f2, r2 = c
        s1, s2 = focal / f1, focal / f2
        X1, X2 = half + r1 * s1, half + r2 * s2
        xa, xb = max(0, int(min(X1, X2))), min(RW, int(max(X1, X2)) + 1)
        if xb <= xa or _v3_couvert(couv, xa, xb):
            continue
        _v3_marquer(couv, xa, xb)
        poly = [(int(X1), int(hor - (V3_MUR_H - V3_CAMZ) * s1)), (int(X2), int(hor - (V3_MUR_H - V3_CAMZ) * s2)),
                (int(X2), int(hor + V3_CAMZ * s2)), (int(X1), int(hor + V3_CAMZ * s1))]
        un = (V3_NEAR - fa) / (fb - fa) if fb != fa else 0.0
        t0 = 0.0 if fa >= V3_NEAR else un
        t1 = 1.0 if fb >= V3_NEAR else un
        items.append((d2, 0, (poly, o, fa, ra, fb, rb, t0, t1, x1, y1, x2, y2)))
        if len(couv) == 1 and couv[0][0] <= 0 and couv[0][1] >= RW:
            break
    items.sort(key=lambda it: -it[0])

    c_laser, c_traine = LASER["main"], LASER["trail"]
    for (d2, genre_item, data) in items:
        if genre_item == 0:
            poly, o, fa, ra, fb, rb, t0, t1, wx1, wy1, wx2, wy2 = data
            k = min(1.0, math.sqrt(d2) / V3_PORTEE) * 0.85
            style = _v3_style((int(min(wx1, wx2)) // 3, int(min(wy1, wy2)) // 3, o))
            pygame.draw.polygon(rs, _v3_mix(c_base[style][o], V3_FOND, k), poly)
            detail = 2 if d2 < 16.0 else (1 if d2 < 40.0 else 0)
            if niv == 0 and detail > 1:
                detail = 1
            seed = (int(wx1) * 7349 + int(wy1) * 1931 + o * 17 + int(wx2) * 13) & 0xFFFF
            _v3_decor(rs, style, detail, k, cm, fa, ra, fb, rb, t0, t1, half, hor, focal, seed)
            if d2 < 20.0:
                pygame.draw.polygon(rs, _v3_mix(cm, V3_FOND, k), poly, 1)
            continue

        genre, x, y, extra = data
        ax, ay = x - camx, y - camy
        f = ax * dirx + ay * diry
        if f < 0.25:
            continue
        r = -ax * diry + ay * dirx
        if genre == 0 and f < 1.9:
            f = 1.9                                  # le personnage reste bien visible même si la caméra est collée à un mur
        s = focal / f
        sx = half + r * s
        if sx < -RW * 0.4 or sx > RW * 1.4:
            continue
        yb = hor + V3_CAMZ * s
        isx = int(sx)

        if genre == 0:      # le joueur, vu de dos
            w = 0.17 * s
            cle_sk = _skin_courant or ""
            dos, exact, _nom = _v3_dos(cle_sk)
            hd = _v3_perso_hd()
            tir_on = bool(tir_maintenu or _in_tir())
            VUE["vise"] += ((1.0 if tir_on else 0.0) - VUE["vise"]) * (0.35 if tir_on else 0.07)
            aim = dos is not None and VUE["vise"] > 0.5 and _v3_dos_tir(cle_sk) is not None     # image « en train de tirer », si elle existe
            atlas = _v3_atlas(cle_sk)
            exact_a = bool(atlas[1]) if atlas else False
            cal = None
            if dos is not None and atlas is None:
                try:
                    cal = _v3_calques(cle_sk, 0.95 * s, aim)
                except Exception as e:                   # sécurité : si l'animation échoue, on revient au soldat dessiné par le code
                    print("[3D] animation du personnage indisponible :", e)
                    VUE["dos"][cle_sk or "defaut"] = (None, False, "")
            if atlas is not None:                        # les VRAIES vues du soldat : on voit son bon côté selon l'angle de la caméra
                try:
                    phi = (-VUE["cam_off"] + math.pi) % (2 * math.pi) - math.pi            # cap du soldat par rapport à la caméra (0 = de dos)
                    ap = abs(phi)
                    droite = phi >= 0.0
                    fr = 0 if ap < 0.30 else (1 if ap < 0.82 else (2 if ap < 1.31 else (3 if ap < 2.36 else 4)))
                    if fr == 0 and VUE["vise"] > 0.5:         # de dos, au tir : il tourne un peu les épaules pour montrer le fusil pointé devant
                        fr, droite = 1, VUE["face"] >= 0
                    miroir = (not droite) and fr != 0
                    img = _v3_cadre(cle_sk, atlas, fr, miroir, 0.96 * s)
                    cw_, ch_ = img.get_size()
                    mv, ph = VUE["mv"], VUE["marche"]
                    cs, sn = math.cos(ph), math.sin(ph)
                    ts = t_ms / 1000.0
                    nbb = len(balles)
                    if nbb > VUE["nb"]:
                        VUE["kick"] = 1.0                      # nouveau projectile : le soldat tire
                    VUE["nb"] = nbb
                    kick = VUE["kick"]
                    VUE["kick"] *= 0.86
                    bob = ((0.5 - 0.5 * math.cos(2 * ph)) * 0.020 * s * mv) + math.sin(ts * 2.3) * 0.004 * s * (1.0 - mv)      # rebond à chaque pas, respiration à l'arrêt
                    sway = cs * 0.012 * s * mv
                    roll = -2.4 * cs * mv + VUE["lean"] * 0.10
                    dirf = (1 if droite else -1) if fr != 0 else 0
                    ix = int(sx - cw_ / 2 + sway - dirf * 0.030 * s * kick)                  # recul au tir : en arrière par rapport à la direction du fusil
                    iy = int(yb + 0.02 * s - V3_ATLAS_SEMELLES * ch_ - bob + (0.02 * s * kick if fr in (0, 4) else 0.0))
                    # --- ombres
                    for (r_, f_) in ((1.0, 0.30), (0.78, 0.5), (0.55, 0.72)):
                        pygame.draw.ellipse(rs, _v3_mix(V3_FOND, (3, 5, 12), f_), (int(sx - 0.30 * s * r_), int(yb - 0.045 * s * r_), int(0.60 * s * r_), max(2, int(0.13 * s * r_))))
                    tmur = None
                    for pas_m in range(2, 11):
                        tm = pas_m * 0.15
                        if _v3_bloque(px + dirx * tm, py + diry * tm, 0.1):
                            tmur = tm
                            break
                    if tmur is not None:                        # ombre sur le mur derrière lui : il ne « colle » plus au mur
                        ks = ("sil", cle_sk or "defaut", fr, miroir, int(0.96 * s) // 6)
                        sil = VUE["cadres"].get(ks)
                        if sil is None:
                            try:
                                sil = img.copy()
                                sil.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
                            except Exception:
                                sil = False
                            VUE["cadres"][ks] = sil
                        if sil:
                            try:
                                sil.set_alpha(int(140 * (1.0 - tmur / 1.55)))
                                rs.blit(sil, (ix + int(0.05 * s), iy - int(0.015 * s)))
                            except Exception:
                                pass
                    # --- le soldat, légèrement balancé quand il marche
                    ar = max(-4, min(4, int(round(roll))))
                    surf, ox, oy = img, 0.0, 0.0
                    if ar != 0:
                        kt = (cle_sk or "defaut", fr, miroir, int(0.96 * s) // 6, ar)
                        kc = VUE["tours"].get(kt)
                        if kc is None:
                            if len(VUE["tours"]) > 30:
                                VUE["tours"].clear()
                            kc = _v3_tourner(img, float(ar), (cw_ / 2.0, V3_ATLAS_SEMELLES * ch_))
                            VUE["tours"][kt] = kc
                        surf, ox, oy = kc
                    if not exact_a:                              # skin sans vues propres : aura de la couleur du skin autour du soldat de base
                        aura = (_v3_coul_perso(hd, VUE["perso_cle"])["halo"] if hd is not None else None) or c_laser
                        pygame.draw.ellipse(rs, _v3_mix(V3_FOND, aura, 0.7), (isx - int(0.36 * s), iy + int(0.03 * s), int(0.72 * s), int(0.95 * s)), 2)
                    rs.blit(surf, (int(ix + ox), int(iy + oy)))
                    fx_, fy_ = V3_ATLAS_BOUCHES[fr]
                    if miroir:
                        fx_ = 1.0 - fx_
                    bout = (ix + int(fx_ * cw_), iy + int(fy_ * ch_))
                    # --- poussière des pas
                    cprev = VUE["cos_prev"]
                    if mv > 0.4 and ((cprev > 0.0 >= cs) or (cprev < 0.0 <= cs)):
                        for _ in range(4):
                            VUE["dust"].append([random.choice((-0.11, 0.11)), 0.0, random.uniform(-0.25, 0.25), random.uniform(-0.45, -0.15), 1.0])
                    VUE["cos_prev"] = cs
                    for pd in VUE["dust"][:]:
                        pd[0] += pd[2] * 0.04
                        pd[1] += pd[3] * 0.04
                        pd[3] += 0.03
                        pd[4] -= 0.06
                        if pd[4] <= 0.0:
                            VUE["dust"].remove(pd)
                            continue
                        pygame.draw.circle(rs, _v3_mix(V3_FOND, (120, 130, 150), 0.55 * pd[4]), (int(sx + pd[0] * s), int(yb + pd[1] * s)), max(1, int(0.022 * s * (1.4 - pd[4]))))
                except Exception as e:                   # sécurité : si les vues échouent, on revient à l'animation de repli
                    print("[3D] vues du soldat indisponibles :", e)
                    VUE["atlas"][cle_sk or "defaut"] = None
                    bout = (isx, int(yb - 0.5 * s))
            elif cal is not None:                        # (repli) soldat de dos découpé en squelette
                C = cal
                cw, ch = C["dim"]
                ys, yk, cxm = C["ys"], C["yk"], C["cx"]
                ix = int(sx - cw / 2)
                iy = int(yb - ch + 0.02 * s)                                           # les semelles touchent le sol
                mv, ph = VUE["mv"], VUE["marche"]
                cs, sn = math.cos(ph), math.sin(ph)
                ts = t_ms / 1000.0
                # tir : à chaque nouveau projectile, le corps recule
                nbb = len(balles)
                if nbb > VUE["nb"]:
                    VUE["kick"] = 1.0
                VUE["nb"] = nbb
                kick = VUE["kick"]
                VUE["kick"] *= 0.86
                # --- le corps : rebond (2 fois par cycle), transfert du poids, roulis, respiration à l'arrêt, recul au tir
                bob = ((0.5 - 0.5 * math.cos(2 * ph)) * 0.016 * s * mv) + math.sin(ts * 2.3) * 0.0035 * s * (1.0 - mv)
                sway = cs * 0.013 * s * mv
                roll = -2.4 * cs * mv + VUE["lean"] * 0.10 + kick * 2.2 + math.sin(ts * 1.7) * 0.5 * (1.0 - mv)
                hy0 = iy - bob + 0.028 * s * kick
                bobh = bob * 0.6
                # --- ombres
                for (r_, f_) in ((1.0, 0.30), (0.78, 0.5), (0.55, 0.72)):
                    pygame.draw.ellipse(rs, _v3_mix(V3_FOND, (3, 5, 12), f_), (int(sx - 0.30 * s * r_), int(yb - 0.045 * s * r_), int(0.60 * s * r_), max(2, int(0.13 * s * r_))))
                # ombre du personnage sur le mur devant lui (lui donne du relief quand il est près d'un mur)
                tmur = None
                for pas_m in range(2, 11):
                    tm = pas_m * 0.15
                    if _v3_bloque(px + dirx * tm, py + diry * tm, 0.1):
                        tmur = tm
                        break
                if tmur is not None and C["sil"] is not None:
                    try:
                        C["sil"].set_alpha(int(140 * (1.0 - tmur / 1.55)))
                        rs.blit(C["sil"], (ix + int(0.05 * s), iy - int(0.015 * s)))
                    except Exception:
                        pass
                # --- les jambes : cuisse + tibia/botte ; la jambe en l'air se plie, l'autre reste plantée au sol
                for (cote, sgn) in (("g", 1), ("d", -1)):
                    cj = cs * sgn
                    z = sn * sgn
                    lev = max(0.0, cj) ** 0.8
                    D = (0.055 * z + 0.080 * lev) * s * mv                              # la botte monte à l'écran (loin devant ou levée)
                    Dn = max(-0.045 * s, D) - bobh
                    x0 = ix + (0 if cote == "g" else cxm) + int((-1 if cote == "g" else 1) * 0.012 * s * lev * mv)
                    ytop = int(iy + ys - bobh)
                    cu0, ti0 = C["c" + cote], C["t" + cote]
                    hc = max(4, int(cu0.get_height() - 0.3 * Dn))
                    ht = max(4, int(ti0.get_height() - 0.7 * Dn))
                    rs.blit(pygame.transform.scale(cu0, (cu0.get_width(), hc)), (x0, ytop))
                    rs.blit(pygame.transform.scale(ti0, (ti0.get_width(), ht)), (x0, ytop + hc - 2))
                    # ombre sous la botte : plus petite et plus claire quand elle est levée
                    bx = int(sx + (-1 if cote == "g" else 1) * V3_BOTTES * cw)
                    fb = max(0.35, 1.0 - 0.6 * lev * mv)
                    pygame.draw.ellipse(rs, _v3_mix(V3_FOND, (3, 5, 12), 0.88 * fb + 0.1), (bx - int(0.085 * s * fb), int(yb - 0.015 * s), int(0.17 * s * fb), max(2, int(0.045 * s * fb))))
                    # poussière quand le pied se pose
                    cprev = VUE["cos_prev"] * sgn
                    if mv > 0.4 and cprev > 0.0 >= cj:
                        for _ in range(4):
                            VUE["dust"].append([(bx - sx) / s, 0.0, random.uniform(-0.25, 0.25), random.uniform(-0.45, -0.15), 1.0])
                VUE["cos_prev"] = cs
                # --- le haut du corps (tourné autour du bassin), puis le fusil
                haut = C["haut"]
                pivot = (cw / 2.0, 0.62 * ch)
                ar = round(roll * 2.0) / 2.0
                ar = max(-9.0, min(9.0, ar))
                if abs(ar) >= 0.5:
                    kc = C["rot"].get(ar)
                    if kc is None:
                        if len(C["rot"]) > 40:
                            C["rot"].clear()
                        kc = _v3_tourner(haut, ar, pivot)
                        C["rot"][ar] = kc
                    surf, ox, oy = kc
                else:
                    surf, ox, oy = haut, 0.0, 0.0
                hx, hy = int(ix + sway + ox), int(hy0 + oy)
                rs.blit(surf, (hx, hy))
                bout = (hx + int(cw * 0.02), hy + int(ch * 0.2))
                if C["canon"] is not None:               # le canon se raccourcit quand il tire : l'arme se tourne vers l'avant
                    xb, ya, chh = C["geom"]
                    f = 1.0 - 0.78 * VUE["vise"]
                    cc = C["canon"] if f > 0.98 else pygame.transform.scale(C["canon"], (max(2, int(xb * f)), chh))
                    cox = xb - cc.get_width()
                    if abs(ar) >= 0.5:
                        cc, ox2, oy2 = _v3_tourner(cc, ar, (pivot[0] - cox, pivot[1] - ya))
                    else:
                        ox2, oy2 = 0.0, 0.0
                    rs.blit(cc, (int(ix + sway + cox + ox2), int(hy0 + ya + oy2)))
                    a_ = math.radians(ar)
                    vx_, vy_ = (cox + 2) - pivot[0], (ya + chh / 2.0) - pivot[1]
                    bout = (int(ix + sway + pivot[0] + vx_ * math.cos(a_) + vy_ * math.sin(a_)),
                            int(hy0 + pivot[1] - vx_ * math.sin(a_) + vy_ * math.cos(a_)))
                elif aim:
                    bout = (isx, hy + int(ch * 0.22))
                if not exact and not aim:                # skin sans image propre : aura de la couleur du skin autour du soldat de base
                    aura = (_v3_coul_perso(hd, VUE["perso_cle"])["halo"] if hd is not None else None) or c_laser
                    pygame.draw.ellipse(rs, _v3_mix(V3_FOND, aura, 0.7), (isx - int(0.36 * s), iy + int(0.03 * s), int(0.72 * s), int(0.95 * s)), 2)
                # --- poussière des pas
                for pd in VUE["dust"][:]:
                    pd[0] += pd[2] * 0.04
                    pd[1] += pd[3] * 0.04
                    pd[3] += 0.03
                    pd[4] -= 0.06
                    if pd[4] <= 0.0:
                        VUE["dust"].remove(pd)
                        continue
                    pygame.draw.circle(rs, _v3_mix(V3_FOND, (120, 130, 150), 0.55 * pd[4]), (int(sx + pd[0] * s), int(yb + pd[1] * s)), max(1, int(0.022 * s * (1.4 - pd[4]))))
            elif hd is not None:
                pygame.draw.ellipse(rs, (5, 8, 20), (int(sx - 0.22 * s), int(yb - 0.03 * s), int(0.44 * s), max(2, int(0.08 * s))))
                _v3_soldat(rs, sx, yb, s, _v3_coul_perso(hd, VUE["perso_cle"]), VUE["marche"], c_laser)
                bout = (isx, int(yb - 0.5 * s))
            else:
                pygame.draw.ellipse(rs, (5, 8, 20), (int(sx - 0.22 * s), int(yb - 0.03 * s), int(0.44 * s), max(2, int(0.08 * s))))
                pygame.draw.polygon(rs, BLEU_CYBER, [(int(sx - w), int(yb)), (int(sx + w), int(yb)),
                                                     (int(sx + w * 0.75), int(yb - 0.5 * s)), (int(sx - w * 0.75), int(yb - 0.5 * s))])
                pygame.draw.line(rs, c_laser, (isx, int(yb - 0.46 * s)), (isx, int(yb - 0.06 * s)), max(1, int(0.03 * s)))
                pygame.draw.circle(rs, BLANC_NEON, (isx, int(yb - 0.62 * s)), max(2, int(0.11 * s)))
                pygame.draw.rect(rs, c_laser, (int(sx + w * 0.75), int(yb - 0.52 * s), max(2, int(0.05 * s)), max(2, int(0.28 * s))))
                bout = (isx, int(yb - 0.5 * s))
            if (tir_maintenu or _in_tir()) and ((t_ms // 80) % 2 == 0 or VUE["kick"] > 0.4):
                pygame.draw.circle(rs, c_laser, bout, max(2, int((0.05 + 0.05 * VUE["kick"]) * s)))
                pygame.draw.circle(rs, BLANC_NEON, bout, max(1, int((0.03 + 0.035 * VUE["kick"]) * s)))
            if ETAT_JOUEUR["bouclier"] > 0:
                pygame.draw.circle(rs, c_laser, (isx, int(yb - 0.34 * s)), max(3, int(0.55 * s)), 2)
            if POUV.get("t_phase", 0) > 0:
                pygame.draw.circle(rs, COUL_ACTION["fantome"], (isx, int(yb - 0.34 * s)), max(3, int(0.5 * s)), 2)
        elif genre == 1:    # drone
            cyy = hor + (V3_CAMZ - (0.55 + math.sin(t_ms / 200.0 + x * 3) * 0.04)) * s
            rad = max(2, int(0.2 * s))
            pygame.draw.ellipse(rs, (5, 8, 20), (int(sx - 0.2 * s), int(yb - 0.03 * s), int(0.4 * s), max(2, int(0.07 * s))))
            spr = _v3_plat("drone", _v3_image("drone__23_-removebg-preview.png"), 0.5 * s, 0.6, 0)
            if spr is not None:
                rs.blit(spr, (isx - spr.get_width() // 2, int(cyy - spr.get_height() / 2)))
                pygame.draw.circle(rs, ROUGE_ALERTE, (isx, int(cyy)), max(1, int(0.045 * s)))      # voyant rouge : on repère les ennemis
            else:
                pygame.draw.circle(rs, ROUGE_ALERTE, (isx, int(cyy)), rad)
                pygame.draw.line(rs, (255, 179, 192), (int(sx - 0.34 * s), int(cyy - 0.2 * s)), (int(sx + 0.34 * s), int(cyy - 0.2 * s)), max(1, int(0.04 * s)))
                pygame.draw.circle(rs, CYAN_NEON, (isx, int(cyy)), max(1, rad // 3))
        elif genre == 2:    # boss
            cyy = int(hor + (V3_CAMZ - 0.85) * s)
            rad = max(4, int(0.85 * s))
            pulse = 0.65 + 0.35 * math.sin(t_ms / 260.0)
            coul = ROUGE_ALERTE if boss_vie < boss_vie_max * 0.3 else VIOLET_CYBER
            pygame.draw.ellipse(rs, (5, 8, 20), (int(sx - 0.8 * s), int(yb - 0.05 * s), int(1.6 * s), max(2, int(0.14 * s))))
            vbx, vby = joueur_x / TAILLE_CASE - x, joueur_y / TAILLE_CASE - y
            cap = math.degrees(math.atan2(vbx * dirx + vby * diry, -vbx * diry + vby * dirx)) + 90        # le dragon regarde vers le joueur
            spr = _v3_plat("boss", _v3_image("boss.png"), min(2.0 * s, RW * 0.8), 0.7, cap, 8)
            if spr is not None:
                if boss_vie < boss_vie_max * 0.3:
                    pygame.draw.ellipse(rs, ROUGE_ALERTE, (isx - spr.get_width() // 2, cyy - spr.get_height() // 2, spr.get_width(), spr.get_height()), 2)
                rs.blit(spr, (isx - spr.get_width() // 2, cyy - spr.get_height() // 2))
            else:
                pygame.draw.circle(rs, _v3_mix(V3_FOND, coul, 0.55), (isx, cyy), rad)
                pygame.draw.circle(rs, _v3_mix(coul, BLANC_NEON, pulse * 0.5), (isx, cyy), rad, max(2, int(0.06 * s)))
                pygame.draw.circle(rs, ROUGE_ALERTE, (isx, cyy), max(2, int(0.28 * s)))
                pygame.draw.circle(rs, BLANC_NEON, (isx, cyy), max(1, int(0.1 * s)))
        elif genre == 3:    # boule de feu du boss
            cyy = int(hor + (V3_CAMZ - 0.5) * s)
            pygame.draw.circle(rs, ORANGE_MEC, (isx, cyy), max(2, int((0.18 + 0.03 * math.sin(t_ms / 90.0)) * s)))
            pygame.draw.circle(rs, JAUNE_CYBER, (isx, cyy), max(1, int(0.09 * s)))
        elif genre == 4:    # laser du joueur
            cyy = int(hor + (V3_CAMZ - 0.55) * s)
            xa, ya = x - extra[0] * 0.025, y - extra[1] * 0.025
            fa = (xa - camx) * dirx + (ya - camy) * diry
            if fa > 0.2:
                ra = -(xa - camx) * diry + (ya - camy) * dirx
                sa = focal / fa
                pygame.draw.line(rs, c_traine, (int(half + ra * sa), int(hor + (V3_CAMZ - 0.55) * sa)), (isx, cyy), max(2, int(0.06 * s)))
            pygame.draw.circle(rs, c_laser, (isx, cyy), max(1, int(0.05 * s)))
        elif genre == 5:    # potion de temps
            cyy = int(hor + (V3_CAMZ - (0.38 + 0.05 * math.sin(t_ms / 250.0))) * s)
            pygame.draw.circle(rs, JAUNE_CYBER, (isx, cyy), max(2, int(0.2 * s)))
            pygame.draw.circle(rs, V3_FOND, (isx, cyy), max(1, int(0.11 * s)))
        elif genre == 6:    # faisceau du core / de la sortie (visible au-dessus des murs)
            if extra == "core":
                coul = ROUGE_ALERTE if (boss_actif and not boss_vaincu) else (VERT_FLUO if hack_reussi else VIOLET_CYBER)
            else:
                coul = VERT_FLUO if hack_reussi else ROUGE_ALERTE
            p = 0.55 + 0.45 * math.sin(t_ms / 300.0)
            wb = max(2, int((0.16 + 0.05 * p) * s))
            haut = int(hor - (2.4 - V3_CAMZ) * s)
            pygame.draw.rect(rs, _v3_mix(V3_FOND, coul, 0.35 + 0.25 * p), (isx - wb, haut, wb * 2, int(yb) - haut))
            pygame.draw.rect(rs, coul, (isx - max(1, wb // 4), haut, max(2, wb // 2), int(yb) - haut))
            pygame.draw.ellipse(rs, coul, (int(sx - 0.45 * s), int(yb - 0.08 * s), int(0.9 * s), max(2, int(0.16 * s))), 2)
        elif genre == 7:    # onde de choc
            a = extra[5] / float(extra[6])
            pygame.draw.circle(rs, _v3_mix(V3_FOND, extra[4], a), (isx, int(hor + (V3_CAMZ - 0.4) * s)),
                               max(2, int(extra[2] / TAILLE_CASE * s)), max(1, int(3 * a)))
        elif genre == 8:    # particule
            a = extra[4] / float(extra[5])
            pygame.draw.circle(rs, _v3_mix(V3_FOND, extra[6], a), (isx, int(hor + (V3_CAMZ - 0.45) * s)), max(1, int(extra[7] * 0.015 * s * (0.5 + a))))
        elif genre == 9:    # grenade / roquette
            cyy = int(hor + (V3_CAMZ - 0.45) * s)
            if extra["t"] == "gren":
                prog = 1.0 - extra["n"] / float(extra["n0"])
                cyy = int(hor + (V3_CAMZ - (0.2 + math.sin(math.pi * prog) * 0.9)) * s)
                pygame.draw.circle(rs, (90, 110, 60), (isx, cyy), max(2, int(0.1 * s)))
            else:
                pygame.draw.circle(rs, ORANGE_MEC, (isx, cyy), max(2, int(0.12 * s)))
                pygame.draw.circle(rs, BLANC_NEON, (isx, cyy), max(1, int(0.05 * s)))
        elif genre == 10:   # explosion de pouvoir
            prog = 1.0 - extra["n"] / float(extra["n0"])
            pygame.draw.circle(rs, _v3_mix(V3_FOND, extra["c"], 1.0 - prog * 0.6), (isx, int(hor + (V3_CAMZ - 0.4) * s)),
                               max(2, int(extra["r"] / TAILLE_CASE * (0.25 + 0.75 * prog) * s)), max(2, int(0.08 * s * (1.0 - prog))))
        elif genre == 11:   # drone allié
            cyy = int(hor + (V3_CAMZ - 0.6) * s)
            pygame.draw.circle(rs, (30, 40, 58), (isx, cyy), max(2, int(0.13 * s)))
            pygame.draw.circle(rs, CYAN_NEON, (isx, cyy), max(1, int(0.06 * s)))
            pygame.draw.line(rs, (150, 200, 230), (int(sx - 0.22 * s), int(cyy - 0.1 * s)), (int(sx + 0.22 * s), int(cyy - 0.1 * s)), max(1, int(0.03 * s)))

    if VUE["scale_ok"]:
        try:
            pygame.transform.scale(rs, (EW, EH), ecran)
        except Exception:
            VUE["scale_ok"] = False
    if not VUE["scale_ok"]:
        if VUE["tmp"] is None or VUE["tmp"].get_size() != (EW, EH):
            VUE["tmp"] = pygame.Surface((EW, EH))
            try:
                VUE["tmp"] = VUE["tmp"].convert()
            except Exception:
                pass
        pygame.transform.scale(rs, (EW, EH), VUE["tmp"])
        ecran.blit(VUE["tmp"], (0, 0))

    # auto-réglage : si le dessin 3D est trop lent, la résolution baisse (et remonte si le téléphone suit)
    VUE["ema"] += ((_time.perf_counter() - t_debut) * 1000.0 - VUE["ema"]) * 0.12
    VUE["cool"] -= 1
    if VUE["cool"] <= 0 and mode3d == 0:
        if VUE["ema"] > 17.0 and VUE["qa_i"] < len(V3_QA) - 1:
            VUE["qa_i"] += 1
            VUE["cool"], VUE["ema"] = 40, 14.0
        elif VUE["ema"] < 8.0 and VUE["qa_i"] > 0:
            VUE["qa_i"] -= 1
            VUE["cool"], VUE["ema"] = 150, 12.0
# ===== VUE 3E PERSONNE FIN


async def main():
    global DRAW, ECHELLE, _cache_boss, _cache_drones, _cible, _dt_logique, _echelle_active, _ecoule, _ecran_reel, _k_logique, _maintenant, _pas, _tm0, _tm1, _tm2, _tm3, ang, ang_drone, ang_orbite, ang_q, angle_affichage_boss, angle_arrondi_boss, angle_boss, angle_visée_x, angle_visée_y, astuce, b, bh, boss_angle_precedent, boss_fx_faite, boss_surface_cache, boss_vaincu, boss_vie, boss_x, boss_y, boule, bw, bx, bx0, bx_e, bx_ecran, by, by0, by_e, by_ecran, case, cbx, cby, centre_avatar, cfx, cfy, ci, cible, clic_detecte, clic_x, clic_y, clignote, col_sortie, colonne_max, colonne_min, core_accessible, couleur_aura_boss, couleur_bordure, couleur_ligne, couleur_lueur_core, couleur_node, couleur_timer, curseur, cx, cy, d, d_boss, d_rep, db, decal_x, decal_y, defil_max, defilement_niveaux, delai_max, delai_min, demi, dernier_x_glissement_niveaux, dir_x, dir_y, dist, dist_dir, dist_min, drone_rot, dx, dy, ecran, en_pause, ennemis_restants_a_spawner, espacement_infos, est_boss_node, etat_actuel, event, ex, ex_spawn, ey_spawn, fps_bas_consecutifs, frames_total, fx_ecran, fy_ecran, glissement_niveaux_actif, gris_credit, hack_reussi, haut_piste, hauteur_contenu, hauteur_visible, id_touch_joystick, id_touch_tir, idx, idx_max_affiche, idx_max_clic, idx_min_affiche, idx_min_clic, img_joueur_actuel, index_nationalite, indication_niveaux, indice, info_drones, jauge_hack, joueur_x, joueur_y, joystick_actif, jx_e, jy_e, k_cadre, k_seg, k_traine, largeur_barre_boss, largeur_rempli, largeur_v, lc, lg, li, ligne_max, ligne_min, lignes, lignes_infos, lint, long_piste, long_pouce, lr, lueurs, lx, ly, manette_x, manette_y, masque, message_defaite, minuteur_cadence_tir, minuteur_potion, minuteur_spawn, minuteur_tir_boss, mort_fx_faite, ms, musique_lancee, nb_colonnes_carte, nb_lignes_carte, niveau_max_atteint, niveau_sauvegarde_affichage, ombres_actives, ox, oy, p_core, p_sortie, panneau_largeur, panneau_x, partie_gagnee, partie_perdue, pas, photo_profil_surface, points_chemin, police_l, police_texte, potion, pulsation, pulsation_feu, pulsation_node, pulse_boss, px_ecran, px_potion, py_ecran, py_potion, r_bouclier, ratio_vie_boss, rayon_affiche, rect_timer, rx, ry, saisie_pseudo_active, sec, secondes_restantes, surf_nat, surf_pseudo, t_ms, tag, tag_boss, tb, temps_restant_frames, texte_ligne, texte_node, texte_pseudo, texte_timer, th_hack, ti, ti_icone, til, tir_maintenu, tirer_balle, tl, tn, tp, tp5, txt_vie_boss, type_glissement_niveaux, victoire_fx_faite, vitesse_deplacement_boss, vx, vy, x_actuel_glissement, x_barre, x_barre_boss, x_node, x_node_clic, x_v, xk, y_depart_infos, y_node, y_node_clic, y_nouveau, y_pouce, y_zone, yy
    await ecran_de_demarrage()
    await ecran_connexion()
    _cache_drones = {}
    _cache_boss = {}
    frames_total = 0
    fps_bas_consecutifs = 0
    mort_fx_faite = False
    victoire_fx_faite = False
    boss_fx_faite = False

    # LOOP
    while True:
        await asyncio.sleep(0)
        _tm0 = _time.perf_counter()
        dx, dy = 0, 0
        clic_detecte, tirer_balle = False, False
        clic_x, clic_y = 0, 0
        _in_frame()

        for event in list(pygame.event.get()) + _in_evenements():
            if TRANS["actif"] and event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN, pygame.MOUSEMOTION,
                                                  pygame.FINGERMOTION, pygame.TEXTINPUT, pygame.KEYDOWN):
                continue
            if etat_actuel == ETAT_PARC and ARENE["actif"]:
                arene_evenement(event)
            elif etat_actuel == ETAT_PARC and SANTA["actif"]:
                santa_evenement(event)
            elif etat_actuel == ETAT_PARC:
                libre_evenement(event)
            if event.type == pygame.FINGERDOWN:
                IN["src"] = "touch"
                IN["t_doigt"] = pygame.time.get_ticks()
            elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN) and not getattr(event, "synth", False):
                # une vraie souris (les touchers génèrent aussi des événements de souris : on les ignore)
                if not getattr(event, "touch", False) and pygame.time.get_ticks() - IN.get("t_doigt", -9999) > 1500:
                    IN["src"] = "mouse"
                    IN["souris_ok"] = True
                    IN["souris_x"], IN["souris_y"] = pos_ev(event)
            _calibrer_souris(event)
            if event.type == pygame.QUIT:
                EXTRA["_essai"] = 0
                sauvegarder_parametres()
                pygame.quit()
                sys.exit()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_v and etat_actuel == ETAT_JEU and not partie_gagnee and not partie_perdue:
                basculer_vue()                               # touche V : vue du dessus <-> 3e personne
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3 and etat_actuel == ETAT_JEU and _v3_actif() and not en_pause:
                VUE["look_id"] = "souris"                    # PC : clic droit maintenu + déplacement = tourner la caméra
                VUE["look_x"], VUE["look_y"] = pos_ev(event)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 3:
                if VUE["look_id"] == "souris":
                    VUE["look_id"] = None
            elif event.type == pygame.MOUSEMOTION and VUE["look_id"] == "souris":
                _lx, _ly = pos_ev(event)
                _v3_regarder(_lx - VUE["look_x"], _ly - VUE["look_y"])
                VUE["look_x"], VUE["look_y"] = _lx, _ly
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                clic_detecte = True
                clic_x, clic_y = pos_ev(event)
                if etat_actuel == ETAT_JEU and rect_bouton_pause.collidepoint(clic_x, clic_y) and not partie_gagnee and not partie_perdue:
                    basculer_pause()
                elif etat_actuel == ETAT_JEU and not partie_gagnee and not partie_perdue and rect_bouton_vue.collidepoint(clic_x, clic_y):
                    basculer_vue()
                elif etat_actuel == ETAT_JEU and not en_pause and not partie_gagnee and not partie_perdue and _toucher_pouvoir(clic_x, clic_y):
                    pass
                elif etat_actuel == ETAT_JEU and not en_pause and rect_tir_tactile.collidepoint(clic_x, clic_y):
                    tirer_balle = True
                    tir_maintenu = True
                    minuteur_cadence_tir = 0
                elif etat_actuel == ETAT_JEU and not en_pause and not partie_gagnee and not partie_perdue and IN["src"] == "mouse" and not getattr(event, "synth", False):
                    tirer_balle = True                       # PC : le clic gauche tire (la visée suit la souris)
                    tir_maintenu = True
                    IN["souris_tir"] = True
                    minuteur_cadence_tir = 0
                elif etat_actuel == ETAT_NIVEAUX:
                    glissement_niveaux_actif = True
                    type_glissement_niveaux = "souris"
                    dernier_x_glissement_niveaux = clic_x
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                tir_maintenu = False
                IN["souris_tir"] = False
                if type_glissement_niveaux == "souris":
                    glissement_niveaux_actif = False
                    type_glissement_niveaux = None
            elif event.type == pygame.MOUSEMOTION and glissement_niveaux_actif and type_glissement_niveaux == "souris":
                defilement_niveaux += pos_ev(event)[0] - dernier_x_glissement_niveaux
                defilement_niveaux = min(0, defilement_niveaux)
                dernier_x_glissement_niveaux = pos_ev(event)[0]
            elif event.type == pygame.FINGERDOWN:
                clic_detecte = True
                clic_x, clic_y = event.x * LARGEUR, event.y * HAUTEUR
                if etat_actuel == ETAT_JEU and not partie_gagnee and not partie_perdue:
                    if rect_bouton_pause.collidepoint(clic_x, clic_y):
                        basculer_pause()
                    elif rect_bouton_vue.collidepoint(clic_x, clic_y):
                        basculer_vue()
                    elif not en_pause and _toucher_pouvoir(clic_x, clic_y):
                        pass
                    elif not en_pause and rect_tir_tactile.collidepoint(clic_x, clic_y):
                        tirer_balle = True
                        tir_maintenu = True
                        id_touch_tir = event.finger_id
                        minuteur_cadence_tir = 0
                    elif not en_pause and math.hypot(clic_x - JOY_CENTRE_X, clic_y - JOY_CENTRE_Y) <= JOY_RAYON_SOCLE + 40:
                        joystick_actif, id_touch_joystick = True, event.finger_id
                        placer_manette(clic_x, clic_y)
                    elif not en_pause and _v3_actif() and VUE["look_id"] is None:        # 3e personne : un doigt posé ailleurs fait tourner la caméra
                        VUE["look_id"], VUE["look_x"], VUE["look_y"] = event.finger_id, clic_x, clic_y
                elif etat_actuel == ETAT_NIVEAUX:
                    glissement_niveaux_actif = True
                    type_glissement_niveaux = event.finger_id
                    dernier_x_glissement_niveaux = clic_x
                elif etat_actuel == ETAT_PARC and math.hypot(clic_x - JOY_CENTRE_X, clic_y - JOY_CENTRE_Y) <= JOY_RAYON_SOCLE + 40:
                    joystick_actif, id_touch_joystick = True, event.finger_id
                    placer_manette(clic_x, clic_y)

            elif event.type == pygame.TEXTINPUT and saisie_pseudo_active:
                if len(profil["pseudo"]) < 14:
                    profil["pseudo"] += event.text
            elif event.type == pygame.KEYDOWN and saisie_pseudo_active:
                if event.key == pygame.K_BACKSPACE:
                    profil["pseudo"] = profil["pseudo"][:-1]
                elif event.key == pygame.K_RETURN:
                    saisie_pseudo_active = False
                    pygame.key.stop_text_input()

            if partie_gagnee and clic_detecte and fin_pret():
                if rect_bouton_rejouer.collidepoint(clic_x, clic_y):
                    lancer_transition(("rejouer",), DUREE_CHARGEMENT_RAPIDE)
                elif rect_bouton_suivant.collidepoint(clic_x, clic_y):
                    lancer_transition(("suivant",), DUREE_CHARGEMENT_RAPIDE)

            if partie_perdue and clic_detecte and fin_pret():
                if rect_bouton_rejouer_defaite.collidepoint(clic_x, clic_y):
                    lancer_transition(("rejouer",), DUREE_CHARGEMENT_RAPIDE)
                elif rect_bouton_quitter_defaite.collidepoint(clic_x, clic_y):
                    lancer_transition(("quitter_partie",))

            if en_pause and clic_detecte:
                if rect_pause_continuer.collidepoint(clic_x, clic_y):
                    en_pause = False
                elif rect_pause_rejouer.collidepoint(clic_x, clic_y):
                    lancer_transition(("rejouer",), DUREE_CHARGEMENT_RAPIDE)
                elif rect_pause_params.collidepoint(clic_x, clic_y):
                    lancer_transition(("params", ETAT_JEU), DUREE_CHARGEMENT_RAPIDE)
                elif rect_pause_quitter.collidepoint(clic_x, clic_y):
                    lancer_transition(("quitter_partie",))

            if event.type == pygame.FINGERMOTION and joystick_actif and event.finger_id == id_touch_joystick:
                placer_manette(event.x * LARGEUR, event.y * HAUTEUR)

            if event.type == pygame.FINGERMOTION and VUE["look_id"] is not None and event.finger_id == VUE["look_id"]:
                _lx, _ly = event.x * LARGEUR, event.y * HAUTEUR
                _v3_regarder(_lx - VUE["look_x"], _ly - VUE["look_y"])
                VUE["look_x"], VUE["look_y"] = _lx, _ly

            if event.type == pygame.FINGERMOTION and glissement_niveaux_actif and event.finger_id == type_glissement_niveaux:
                x_actuel_glissement = event.x * LARGEUR
                defilement_niveaux += x_actuel_glissement - dernier_x_glissement_niveaux
                defilement_niveaux = min(0, defilement_niveaux)
                dernier_x_glissement_niveaux = x_actuel_glissement

            if event.type == pygame.FINGERUP and VUE["look_id"] is not None and event.finger_id == VUE["look_id"]:
                VUE["look_id"] = None

            if event.type == pygame.FINGERUP and joystick_actif and event.finger_id == id_touch_joystick:
                joystick_actif, id_touch_joystick = False, None
                manette_x, manette_y = JOY_CENTRE_X, JOY_CENTRE_Y

            if event.type == pygame.FINGERUP and glissement_niveaux_actif and event.finger_id == type_glissement_niveaux:
                glissement_niveaux_actif = False
                type_glissement_niveaux = None

            if event.type == pygame.FINGERUP and event.finger_id == id_touch_tir:
                tir_maintenu = False
                id_touch_tir = None

            # Guide tactique : on fait défiler le texte en glissant le doigt vers le haut / le bas
            if etat_actuel == ETAT_AIDE:
                if event.type == pygame.FINGERDOWN:
                    AIDE["drag"], AIDE["id"], AIDE["y"] = True, event.finger_id, event.y * HAUTEUR
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not AIDE["drag"]:
                    AIDE["drag"], AIDE["id"], AIDE["y"] = True, "souris", pos_ev(event)[1]
                elif event.type == pygame.FINGERMOTION and AIDE["drag"] and event.finger_id == AIDE["id"]:
                    y_nouveau = event.y * HAUTEUR
                    AIDE["scroll"] += y_nouveau - AIDE["y"]
                    AIDE["y"] = y_nouveau
                elif event.type == pygame.MOUSEMOTION and AIDE["drag"] and AIDE["id"] == "souris":
                    AIDE["scroll"] += pos_ev(event)[1] - AIDE["y"]
                    AIDE["y"] = pos_ev(event)[1]
            if (event.type == pygame.MOUSEBUTTONUP and AIDE["id"] == "souris") or \
                    (event.type == pygame.FINGERUP and event.finger_id == AIDE["id"]):
                AIDE["drag"], AIDE["id"] = False, None

            # Écrans à liste (Paramètres, Boutique) : glisser = défiler, toucher = agir
            gerer_liste_tactile(PAR, event, ETAT_PARAMS, traiter_tap_parametres)
            gerer_liste_tactile(BQ, event, ETAT_BOUTIQUE, traiter_tap_boutique)
            gerer_liste_tactile(DEF, event, ETAT_DEFIS, traiter_tap_defis)
            gerer_editeur(event)

        # --- Nombre de pas de logique à effectuer ce tour (temps réel)
        _maintenant = _time.perf_counter()
        _dt_logique = min(0.25, _maintenant - LOGIQUE["t"])
        LOGIQUE["t"] = _maintenant
        _k_logique = 1
        if etat_actuel == ETAT_JEU and not en_pause and not partie_gagnee and not partie_perdue and not TRANS["actif"]:
            LOGIQUE["acc"] += _dt_logique
            _k_logique = max(1, min(4, int(round(LOGIQUE["acc"] / 0.016667))))
            LOGIQUE["acc"] -= _k_logique * 0.016667
            if abs(LOGIQUE["acc"]) > 0.05:
                LOGIQUE["acc"] = 0.0
        else:
            LOGIQUE["acc"] = 0.0
        LOGIQUE["k"] = _k_logique

        # --- Transition en cours : le rideau se ferme, l'action est appliquée derrière l'écran de chargement, puis il s'ouvre
        if TRANS["actif"]:
            _ecoule = pygame.time.get_ticks() - TRANS["t0"]
            if TRANS["phase"] == 0 and _ecoule >= DUREE_COUVRIR * 1000.0:
                TRANS["phase"], TRANS["t0"] = 1, pygame.time.get_ticks()
                _cible = TRANS["cible"]
                TRANS["cible"] = None
                if _cible is not None:
                    if _cible[0] in ("commencer", "parc", "arene", "multi", "niveau", "santa"):
                        DEVIL["actif"] = False               # on quitte le mode Devil
                    if DEVIL["musique"] and _cible[0] not in ("rejouer", "suivant", "devil_niveau", "params", "retour_jeu", "retour_parc"):
                        devil_musique(False)                 # on quitte les missions : la musique normale revient
                    if _cible[0] == "etat":
                        etat_actuel = _cible[1]
                        if etat_actuel == ETAT_AIDE:
                            AIDE["scroll"], AIDE["drag"], AIDE["id"] = 0.0, False, None
                        elif etat_actuel == ETAT_BOUTIQUE:
                            BQ.update(scroll=0.0, drag=False, id=None, msg="")
                        elif etat_actuel == ETAT_DEFIS:
                            DEF.update(scroll=0.0, drag=False, id=None)
                        elif etat_actuel == ETAT_EDITEUR:
                            ED.update(drag=False, id=None, cible=None, bouton=None, selection=None, mode="deplacer")
                    elif _cible[0] == "parc":
                        parc_demarrer(seed=libre_charger())
                        libre_reset()
                        _libre_depart()
                        etat_actuel = ETAT_PARC
                    elif _cible[0] == "santa":
                        santa_demarrer()
                        etat_actuel = ETAT_PARC
                    elif _cible[0] == "santa_zone":
                        santa_changer_zone(_cible[1], _cible[2])
                    elif _cible[0] == "arene":
                        arene_demarrer()
                        etat_actuel = ETAT_PARC
                    elif _cible[0] == "multi":
                        mp_chercher_salle()
                        etat_actuel = ETAT_MULTI
                    elif _cible[0] == "params":
                        PAR["origine"], PAR["scroll"], PAR["drag"], PAR["id"] = _cible[1], 0.0, False, None
                        etat_actuel = ETAT_PARAMS
                    elif _cible[0] == "retour_jeu":
                        etat_actuel = ETAT_JEU
                    elif _cible[0] == "retour_parc":
                        etat_actuel = ETAT_PARC
                    elif _cible[0] == "commencer":
                        niveau_max_atteint = charger_progression()
                        defilement_niveaux = min(0, LARGEUR / 2 - NIVEAU_MARGE_GAUCHE - niveau_max_atteint * NIVEAU_NODE_ESPACEMENT)
                        etat_actuel = ETAT_NIVEAUX
                    elif _cible[0] == "niveau":
                        reinitialiser_partie(False, niveau_cible=_cible[1])
                        etat_actuel = ETAT_JEU
                        en_pause = False
                        if MUSIQUE_ACTIVE and not musique_lancee:
                            musique_demarrer()
                            musique_lancee = True
                            appliquer_audio()
                    elif _cible[0] == "devil":
                        devil_ouvrir()
                        defilement_niveaux = min(0, LARGEUR / 2 - NIVEAU_MARGE_GAUCHE - DEVIL["max"] * NIVEAU_NODE_ESPACEMENT)
                        etat_actuel = ETAT_NIVEAUX
                    elif _cible[0] == "devil_niveau":
                        devil_lancer(_cible[1])
                        etat_actuel = ETAT_JEU
                        en_pause = False
                        if MUSIQUE_ACTIVE and not musique_lancee:
                            musique_demarrer()
                            musique_lancee = True
                            appliquer_audio()
                    elif _cible[0] == "quitter_partie":
                        mp_quitter()
                        reinitialiser_partie(False)
                        DEVIL["actif"] = False
                        etat_actuel = ETAT_MENU
                        en_pause = False
                    elif _cible[0] == "rejouer":
                        reinitialiser_partie(False)
                        en_pause = False
                    elif _cible[0] == "suivant":
                        reinitialiser_partie(not MP["actif"])
                        en_pause = False
            elif TRANS["phase"] == 1 and _ecoule >= TRANS["duree"]:
                TRANS["phase"], TRANS["t0"] = 2, pygame.time.get_ticks()
            elif TRANS["phase"] == 2 and _ecoule >= DUREE_REVELER * 1000.0:
                TRANS["actif"] = False

        if etat_actuel == ETAT_MENU and SANTA.get("modal") and clic_detecte:
            _santa_modal_clic(clic_x, clic_y)
        elif etat_actuel == ETAT_MENU and clic_detecte:
            if _reseaux_clic(clic_x, clic_y):
                pass
            elif rect_bouton_jouer.collidepoint(clic_x, clic_y):
                lancer_transition(("commencer",))
            elif rect_bouton_aide.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_AIDE))
            elif rect_bouton_boutique.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_BOUTIQUE))
            elif IS_WEB and rect_bouton_multi.collidepoint(clic_x, clic_y):
                if not mp_autorise():
                    _mp_bloque["t"] = pygame.time.get_ticks()
                else:
                    lancer_transition(("multi",))
            elif rect_bouton_parc.collidepoint(clic_x, clic_y):
                lancer_transition(("parc",))
            elif rect_icone_profil.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_PROFIL))
            elif rect_icone_infos.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_INFOS))
            elif rect_icone_defis.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_DEFIS))
            elif IS_WEB and rect_icone_classement.collidepoint(clic_x, clic_y):
                _ouvrir_classement()
            elif IS_WEB and rect_icone_skins.collidepoint(clic_x, clic_y):
                _ouvrir_skins()
            elif IS_WEB and _inst_visible and rect_icone_install.collidepoint(clic_x, clic_y):
                _ouvrir_install()
            elif rect_icone_devil.collidepoint(clic_x, clic_y):
                lancer_transition(("devil",))
            elif rect_icone_santa.collidepoint(clic_x, clic_y) and BOUTIQUE.get("skin_noel"):
                SANTA["modal"] = True                                  # saison terminée : on gère seulement le skin
            elif rect_icone_params.collidepoint(clic_x, clic_y):
                lancer_transition(("params", ETAT_MENU))
        elif etat_actuel == ETAT_NIVEAUX and clic_detecte:
            if rect_retour_niveaux.collidepoint(clic_x, clic_y):
                lancer_transition(("etat", ETAT_MENU))
            else:
                idx_min_clic = max(0, int((-defilement_niveaux - 150) / NIVEAU_NODE_ESPACEMENT))
                idx_max_clic = min(_niv_max() + 30, int((LARGEUR - defilement_niveaux + 150) / NIVEAU_NODE_ESPACEMENT))
                for idx in range(idx_min_clic, idx_max_clic + 1):
                    if idx > _niv_max():
                        continue
                    x_node_clic = NIVEAU_MARGE_GAUCHE + idx * NIVEAU_NODE_ESPACEMENT + defilement_niveaux
                    y_node_clic = HAUTEUR // 2 + int(60 * math.sin(idx * 0.9))
                    if math.hypot(clic_x - x_node_clic, clic_y - y_node_clic) <= NIVEAU_NODE_RAYON + 10:
                        lancer_transition(("devil_niveau" if DEVIL["actif"] else "niveau", idx))
                        break
        elif etat_actuel == ETAT_MULTI and clic_detecte and rect_retour_niveaux.collidepoint(clic_x, clic_y):
            mp_quitter()
            lancer_transition(("etat", ETAT_MENU))
        elif etat_actuel == ETAT_AIDE and clic_detecte and rect_bouton_retour.collidepoint(clic_x, clic_y):
            lancer_transition(("etat", ETAT_MENU))
        elif etat_actuel == ETAT_INFOS and clic_detecte and rect_retour_infos.collidepoint(clic_x, clic_y):
            lancer_transition(("etat", ETAT_MENU))
        elif etat_actuel == ETAT_PROFIL and clic_detecte:
            if rect_champ_pseudo.collidepoint(clic_x, clic_y):
                saisie_pseudo_active = True
                pygame.key.start_text_input()
            elif rect_fleche_gauche.collidepoint(clic_x, clic_y):
                index_nationalite = (index_nationalite - 1) % len(NATIONALITES)
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
            elif rect_fleche_droite.collidepoint(clic_x, clic_y):
                index_nationalite = (index_nationalite + 1) % len(NATIONALITES)
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
            elif rect_recharger_photo.collidepoint(clic_x, clic_y):
                photo_profil_surface = charger_photo_profil()
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
            elif rect_sauvegarder_profil.collidepoint(clic_x, clic_y):
                profil["nationalite"] = NATIONALITES[index_nationalite]
                sauvegarder_profil(profil)
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
            elif rect_retour_profil.collidepoint(clic_x, clic_y):
                if profil.get("nationalite") in NATIONALITES:
                    index_nationalite = NATIONALITES.index(profil["nationalite"])
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
                lancer_transition(("etat", ETAT_MENU))
            else:
                saisie_pseudo_active = False
                pygame.key.stop_text_input()
        elif etat_actuel == ETAT_JEU and not partie_gagnee and not partie_perdue and not en_pause and not TRANS["actif"]:
            # Chaque tour de boucle fait autant de pas de logique (1/60 s) que de temps réellement écoulé : la vitesse du jeu reste normale
            for _pas in range(_k_logique):
                if _pas > 0 and (partie_perdue or partie_gagnee):
                    break
                temps_restant_frames -= 1
                _maj_pouvoirs()
                if ETAT_JOUEUR["invuln"] > 0:
                    ETAT_JOUEUR["invuln"] -= 1
                if STATS["regen"] and STATS["bouclier"] > 0 and ETAT_JOUEUR["bouclier"] < STATS["bouclier"]:
                    ETAT_JOUEUR["regen"] += 1
                    if ETAT_JOUEUR["regen"] >= STATS["regen"]:
                        ETAT_JOUEUR["regen"] = 0
                        ETAT_JOUEUR["bouclier"] += 1
                else:
                    ETAT_JOUEUR["regen"] = 0
                if temps_restant_frames <= 0:
                    partie_perdue = True
                    message_defaite = "TEMPS ÉCOULÉ"
                    if SON_ACTIF:
                        son_echec.play()

                if niveau_actuel >= NIVEAU_APPARITION_POTIONS and not DEVIL["actif"]:
                    minuteur_potion -= 1
                    if minuteur_potion <= 0 and len(liste_potions) < 3:
                        px_potion, py_potion = position_spawn_potion(CARTE)
                        liste_potions.append([px_potion, py_potion])
                        minuteur_potion = int(random.randint(300, 600) * STATS["gen_potion"])

                for potion in liste_potions[:]:
                    if math.hypot(joueur_x - potion[0], joueur_y - potion[1]) < (TAILLE_PERSO / 2 + 25 + STATS["aimant"]):
                        liste_potions.remove(potion)
                        temps_restant_frames = min(temps_restant_frames + BONUS_POTION_FRAMES + STATS["potion"], plafond_temps_frames)

                if ennemis_restants_a_spawner > 0 and not _mp_client():
                    minuteur_spawn -= 1
                    if minuteur_spawn <= 0:
                        ex_spawn, ey_spawn = (_v3_spawn_ennemi() if _v3_actif() else None) or position_spawn_ennemi(CARTE)
                        liste_ennemis.append([ex_spawn, ey_spawn, vitesse_ennemis_niveau, _mp_id()])
                        ennemis_restants_a_spawner -= 1
                        delai_min, delai_max = calcul_delais_spawn(niveau_actuel)
                        minuteur_spawn = random.randint(delai_min, delai_max)

                if joystick_actif and not _v3_actif():
                    vx, vy = manette_x - JOY_CENTRE_X, manette_y - JOY_CENTRE_Y
                    dist = math.hypot(vx, vy)
                    if dist > CTRL["dz"]:
                        dx, dy = (vx / dist) * joueur_vitesse * _facteur_vitesse(), (vy / dist) * joueur_vitesse * _facteur_vitesse()
                        angle_visée_x, angle_visée_y = vx / dist, vy / dist

                        if MODE_GRAPHIQUE == "REALISTE":
                            if vx < -15:
                                img_joueur_actuel = img_joueur_gauche
                            elif vx > 15:
                                img_joueur_actuel = img_joueur_droite

                _im = _in_deplacement()
                if _im is not None and not _v3_actif():      # clavier (ZQSD / WASD / flèches) ou stick gauche
                    dx, dy = _im[0] * joueur_vitesse * _facteur_vitesse(), _im[1] * joueur_vitesse * _facteur_vitesse()
                    angle_visée_x, angle_visée_y = _im[0], _im[1]
                    if MODE_GRAPHIQUE == "REALISTE":
                        if _im[0] < -0.2:
                            img_joueur_actuel = img_joueur_gauche
                        elif _im[0] > 0.2:
                            img_joueur_actuel = img_joueur_droite

                if DEVIL["actif"] and DEVIL["chute"] is not None:
                    dx, dy = 0, 0                          # Devil : le joueur tombe dans le vide
                _v3_x0, _v3_y0 = joueur_x, joueur_y
                if _v3_actif():
                    dx, dy, angle_visée_x, angle_visée_y = _v3_controle(_im)
                if dx != 0 and not check_collision_murs(joueur_x + dx, joueur_y):
                    joueur_x += dx
                if dy != 0 and not check_collision_murs(joueur_x, joueur_y + dy):
                    joueur_y += dy
                if _v3_actif():
                    _v3_apres_deplacement(_v3_x0, _v3_y0, dx, dy)
                if (dx != 0 or dy != 0) and QUALITE["niveau"] >= 1:
                    creer_propulsion(joueur_x, joueur_y, dx, dy, BLEU_CYBER)

                if tir_maintenu or _in_tir():
                    if minuteur_cadence_tir <= 0:
                        tirer_balle = True
                        minuteur_cadence_tir = _cadence()
                    else:
                        minuteur_cadence_tir -= 1

                if tirer_balle and not DEVIL["actif"]:
                    if SON_ACTIF:
                        son_tir.play()
                    cible, dist_min = None, 900
                    for ex in liste_ennemis:
                        d = math.hypot(ex[0] - joueur_x, ex[1] - joueur_y)
                        if d < dist_min:
                            dist_min, cible = d, ex
                    if boss_actif and not boss_vaincu:
                        d_boss = math.hypot(boss_x - joueur_x, boss_y - joueur_y)
                        if d_boss < dist_min:
                            dist_min, cible = d_boss, [boss_x, boss_y]
                    _vm = _in_visee()
                    if _vm is not None:
                        balles.append([joueur_x, joueur_y, _vm[0] * 13 * STATS["vit_balle"], _vm[1] * 13 * STATS["vit_balle"], _perfo()])
                    elif cible:
                        bx, by = cible[0] - joueur_x, cible[1] - joueur_y
                        db = math.hypot(bx, by)
                        balles.append([joueur_x, joueur_y, (bx / db) * 13 * STATS["vit_balle"], (by / db) * 13 * STATS["vit_balle"], _perfo()])
                    else:
                        balles.append([joueur_x, joueur_y, angle_visée_x * 13 * STATS["vit_balle"], angle_visée_y * 13 * STATS["vit_balle"], _perfo()])
                    if MP["actif"] and balles:
                        _mp_tir_local(balles[-1])

                # CORRECTION DE LA FUITE DE MÉMOIRE DES BALLES
                for b in balles[:]:
                    b[0] += b[2]
                    b[1] += b[3]
                    cbx, cby = int(b[0] // TAILLE_CASE), int(b[1] // TAILLE_CASE)
                    # Suppression si hors de la carte OU si ça touche un mur
                    if not (0 <= cbx < len(CARTE[0]) and 0 <= cby < len(CARTE)):
                        balles.remove(b)
                    elif CARTE[cby][cbx] == 1:
                        creer_etincelles(b[0], b[1], LASER["main"], 5)
                        balles.remove(b)

                for ex in liste_ennemis[:]:
                    if not _mp_client():                              # en multijoueur, seul l'hôte déplace les drones
                        ang = _v3_cap_ennemi(ex) if _v3_actif() else None
                        if ang is None:
                            _cx, _cy = _mp_cible(ex[0], ex[1])
                            ang = math.atan2(_cy - ex[1], _cx - ex[0]) + random.uniform(-0.08, 0.08)
                        _fe = _facteur_ennemi(ex[0], ex[1])
                        ex[0] += math.cos(ang) * ex[2] * _fe
                        ex[1] += math.sin(ang) * ex[2] * _fe
                        if QUALITE["niveau"] >= 1 and len(liste_ennemis) <= 8 and random.random() < 0.3:
                            creer_propulsion(ex[0], ex[1], math.cos(ang) * ex[2], math.sin(ang) * ex[2], ROUGE_ALERTE)
                    for b in balles[:]:
                        if math.hypot(ex[0] - b[0], ex[1] - b[1]) < 28:
                            if ex in liste_ennemis:
                                liste_ennemis.remove(ex)
                                _mp_tuer(ex)
                                MISSION["drones"] += 1
                                creer_explosion(ex[0], ex[1], ROUGE_ALERTE, 24, 7.0, 3.0)
                                if SON_ACTIF:
                                    son_explosion.play()
                            if b in balles:
                                if b[4] > 0:
                                    b[4] -= 1          # tir perforant : le laser continue sa route
                                else:
                                    balles.remove(b)
                    if not partie_perdue and math.hypot(joueur_x - ex[0], joueur_y - ex[1]) < (TAILLE_PERSO / 2 + 16):
                        if not subir_degats("SYSTÈME CORROMPU") and ex in liste_ennemis:
                            liste_ennemis.remove(ex)          # le choc détruit le drone
                            _mp_tuer(ex)
                            MISSION["drones"] += 1
                            creer_explosion(ex[0], ex[1], ROUGE_ALERTE, 24, 7.0, 3.0)

                if boss_actif and not boss_vaincu and not partie_perdue and not partie_gagnee:
                    angle_boss = math.atan2(joueur_y - boss_y, joueur_x - boss_x) + random.uniform(-0.05, 0.05)
                    vitesse_deplacement_boss = 1.6 * _facteur_ennemi(boss_x, boss_y)
                    boss_x += math.cos(angle_boss) * vitesse_deplacement_boss
                    boss_y += math.sin(angle_boss) * vitesse_deplacement_boss

                    for b in balles[:]:
                        if math.hypot(boss_x - b[0], boss_y - b[1]) < RAYON_CORPS_BOSS:
                            _crit = bool(STATS["critique"]) and random.random() < STATS["critique"]
                            boss_vie -= STATS["degats"] * (2.0 if _crit else 1.0)
                            creer_etincelles(b[0], b[1], (255, 255, 120) if _crit else ORANGE_MEC, 14 if _crit else 7)
                            if b in balles:
                                balles.remove(b)
                            if boss_vie <= 0:
                                boss_vie = 0
                                boss_vaincu = True
                                if SON_ACTIF:
                                    son_victoire.play()

                    minuteur_tir_boss -= 0.5 if POUV.get("t_ralenti", 0) > 0 else 1
                    if minuteur_tir_boss <= 0 and not boss_vaincu:
                        dir_x, dir_y = joueur_x - boss_x, joueur_y - boss_y
                        dist_dir = math.hypot(dir_x, dir_y)
                        if dist_dir > 0:
                            boules_feu.append([boss_x, boss_y, (dir_x / dist_dir) * 5.5, (dir_y / dist_dir) * 5.5])
                        minuteur_tir_boss = random.randint(60, 90)

                    if not partie_perdue and math.hypot(joueur_x - boss_x, joueur_y - boss_y) < (TAILLE_PERSO / 2 + RAYON_CORPS_BOSS):
                        if not subir_degats("ÉCRASÉ PAR LE BOSS"):
                            d_rep = max(1.0, math.hypot(boss_x - joueur_x, boss_y - joueur_y))
                            boss_x += (boss_x - joueur_x) / d_rep * 170          # le bouclier repousse le Boss
                            boss_y += (boss_y - joueur_y) / d_rep * 170

                for boule in boules_feu[:]:
                    boule[0] += boule[2] * _facteur_boule()
                    boule[1] += boule[3] * _facteur_boule()
                    cfx, cfy = int(boule[0] // TAILLE_CASE), int(boule[1] // TAILLE_CASE)
                    if not (0 <= cfx < len(CARTE[0]) and 0 <= cfy < len(CARTE)):
                        boules_feu.remove(boule)
                        continue
                    if CARTE[cfy][cfx] == 1:
                        boules_feu.remove(boule)
                        continue
                    if not partie_perdue and math.hypot(joueur_x - boule[0], joueur_y - boule[1]) < (TAILLE_PERSO / 2 + 14):
                        if _esquive_boule(boule):
                            continue                          # Faufilé : la boule de feu rate le joueur
                        subir_degats("BRÛLÉ PAR LE BOSS")
                        boules_feu.remove(boule)

                cx, cy = int(joueur_x // TAILLE_CASE), int(joueur_y // TAILLE_CASE)
                if DEVIL["actif"]:
                    devil_pas(cx, cy)
                elif 0 <= cx < len(CARTE[0]) and 0 <= cy < len(CARTE):
                    core_accessible = (not boss_actif) or boss_vaincu
                    if CARTE[cy][cx] == 2 and not hack_reussi and core_accessible:
                        jauge_hack = min(jauge_hack + 0.7 * _hack(), 100.0)
                        if jauge_hack >= 100.0:
                            hack_reussi = True
                    elif not hack_reussi:
                        jauge_hack = max(jauge_hack - 0.3, 0.0)
                    if CARTE[cy][cx] == 3 and hack_reussi and not partie_gagnee:
                        partie_gagnee = True
                        if SON_ACTIF:
                            son_victoire.play()
                tirer_balle = False          # un appui ne tire qu'une seule fois, même s'il y a plusieurs pas

        if MP["actif"] or MP["etat"] == "recherche":
            _mp_tick()
        _tm1 = _time.perf_counter()
        if etat_actuel == ETAT_JEU:
            if DEVIL["actif"]:
                devil_hook()
            if partie_perdue and not mort_fx_faite:
                mort_fx_faite = True
                if DEVIL["actif"]:
                    devil_mort()
                else:
                    creer_explosion(joueur_x, joueur_y, ROUGE_ALERTE, 46, 9.0, 12.0)
                    demarrer_ecran_fin(False)
                    accorder_recompense(False)
            elif not partie_perdue:
                mort_fx_faite = False
            if partie_gagnee and not victoire_fx_faite:
                creer_explosion(joueur_x, joueur_y, VERT_FLUO, 50, 8.0, 4.0)
                victoire_fx_faite = True
                if DEVIL["actif"]:
                    devil_victoire()
                else:
                    demarrer_ecran_fin(True)
                    accorder_recompense(True)
            elif not partie_gagnee:
                victoire_fx_faite = False
            if boss_actif and boss_vaincu and not boss_fx_faite:
                creer_explosion(boss_x, boss_y, VIOLET_CYBER, 90, 12.0, 14.0)
                creer_explosion(boss_x, boss_y, ORANGE_MEC, 60, 8.0, 0.0)
                boss_fx_faite = True
            elif not boss_vaincu:
                boss_fx_faite = False

        # Mises à jour qui doivent avoir lieu à CHAQUE tour (même si on saute le dessin) : particules et caméra
        if etat_actuel == ETAT_JEU:
            if not en_pause:
                mettre_a_jour_fx()
            if abs(CAM["x"] - joueur_x) > 700 or abs(CAM["y"] - joueur_y) > 700:
                CAM["x"], CAM["y"] = joueur_x, joueur_y
            elif not en_pause:
                CAM["x"] += (joueur_x - CAM["x"]) * 0.2
                CAM["y"] += (joueur_y - CAM["y"]) * 0.2

        # Saut d'images : on ne dessine qu'une image sur n, le jeu garde ainsi sa vitesse normale
        if (SAUT["n"] > 1 and etat_actuel == ETAT_JEU and not en_pause and not TRANS["actif"]
                and not partie_gagnee and not partie_perdue and frames_total % SAUT["n"] != 0):
            clock.tick(60)
            adapter_qualite()
            continue

        ecran.fill(NOIR_ESPACE)
        largeur_v = 500
        x_v = (LARGEUR - largeur_v) // 2

        if etat_actuel == ETAT_MENU:
            dessiner_fond_menu()
            dessiner_panneau_neon(x_v, largeur_v, BLEU_CYBER, False, 150)

            dessiner_titre_glitch("FLEX CYBERPUNK", police_titre, LARGEUR // 2, HAUTEUR // 4)
            ti = rendu_texte(police_jeu, "MODE INFINI", True, ROSE_SYNTH)
            ecran.blit(ti, (LARGEUR // 2 - ti.get_width() // 2, HAUTEUR // 4 + 90))

            niveau_sauvegarde_affichage = niveau_max_atteint
            if niveau_sauvegarde_affichage > 0:
                tp = rendu_texte(police_petite, f"Reprise à la MISSION {niveau_sauvegarde_affichage + 1:02d}", True, BLEU_CYBER)
                ecran.blit(tp, (LARGEUR // 2 - tp.get_width() // 2, HAUTEUR // 4 + 125))

            bouton_neon(rect_bouton_jouer, ROSE_SYNTH, "COMMENCER", police_bouton, plein=True, pulse=True)
            bouton_neon(rect_bouton_aide, BLEU_CYBER, "GUIDE TACTIQUE", police_bouton)
            bouton_neon(rect_bouton_boutique, JAUNE_CYBER, "BOUTIQUE", police_bouton)
            if IS_WEB:
                if pygame.time.get_ticks() - _mp_bloque["t"] < 2500:
                    bouton_neon(rect_bouton_multi, ROUGE_ALERTE, "TEMPORAIREMENT INDISPONIBLE", police_petite)
                else:
                    bouton_neon(rect_bouton_multi, VERT_FLUO, "MULTIJOUEUR", police_bouton)
            bouton_neon(rect_bouton_parc, CYAN_NEON, "PARC", police_bouton)
            dessiner_pieces(LARGEUR // 2, 36)
            dessiner_avertissement()
            dessiner_marque(HAUTEUR - 84)
            dessiner_reseaux()

            dessiner_halo(rect_icone_profil.centerx, rect_icone_profil.centery, 60, VERT_FLUO, 0.45, 2)
            DRAW.circle(ecran, GRIS_HACKER, rect_icone_profil.center, 35)
            DRAW.circle(ecran, VERT_FLUO, rect_icone_profil.center, 35, 3)
            dessiner_icone_personne(ecran, rect_icone_profil.centerx, rect_icone_profil.centery, 52, VERT_FLUO)
            if profil.get("pseudo"):
                tag = rendu_texte(police_petite, profil["pseudo"], True, VERT_FLUO)
                ecran.blit(tag, (rect_icone_profil.centerx - tag.get_width() // 2, rect_icone_profil.bottom + 6))

            dessiner_halo(rect_icone_infos.centerx, rect_icone_infos.centery, 60, BLEU_CYBER, 0.45, 2)
            DRAW.circle(ecran, GRIS_HACKER, rect_icone_infos.center, 35)
            DRAW.circle(ecran, BLEU_CYBER, rect_icone_infos.center, 35, 3)
            ti_icone = rendu_texte(police_titre, "i", True, BLEU_CYBER)
            ecran.blit(ti_icone, (rect_icone_infos.centerx - ti_icone.get_width() // 2, rect_icone_infos.centery - ti_icone.get_height() // 2 - 4))

            dessiner_halo(rect_icone_params.centerx, rect_icone_params.centery, 60, VIOLET_CYBER, 0.45, 2)
            DRAW.circle(ecran, GRIS_HACKER, rect_icone_params.center, 35)
            DRAW.circle(ecran, VIOLET_CYBER, rect_icone_params.center, 35, 3)
            dessiner_icone_engrenage(rect_icone_params.centerx, rect_icone_params.centery, 27, VIOLET_CYBER)

            cx_d, cy_d = rect_icone_defis.center
            dessiner_halo(cx_d, cy_d, 60, VERT_FLUO, 0.45, 2)
            DRAW.circle(ecran, GRIS_HACKER, (cx_d, cy_d), 35)
            DRAW.circle(ecran, VERT_FLUO, (cx_d, cy_d), 35, 3)
            DRAW.circle(ecran, VERT_FLUO, (cx_d, cy_d), 21, 3)
            DRAW.circle(ecran, VERT_FLUO, (cx_d, cy_d), 7)
            _dd = defis_verifier()
            _reste = len(_dd["liste"]) - len(_dd["valides"])
            if _reste > 0:                                                       # pastille : défis restants
                DRAW.circle(ecran, ROSE_SYNTH, (cx_d + 27, cy_d - 27), 12)
                _tp = rendu_texte(police_petite, str(_reste), True, BLANC_NEON)
                ecran.blit(_tp, (cx_d + 27 - _tp.get_width() // 2, cy_d - 27 - _tp.get_height() // 2))
            t_de = rendu_texte(police_petite, "DÉFIS", True, VERT_FLUO)
            ecran.blit(t_de, (cx_d - t_de.get_width() // 2, rect_icone_defis.bottom + 6))

            cx_v, cy_v = rect_icone_devil.center                                 # extension : mode DEVIL
            dessiner_halo(cx_v, cy_v, 60, ROSE_SYNTH, 0.45, 2)
            DRAW.circle(ecran, GRIS_HACKER, (cx_v, cy_v), 35)
            DRAW.circle(ecran, ROSE_SYNTH, (cx_v, cy_v), 35, 3)
            DRAW.polygon(ecran, ROSE_SYNTH, [(cx_v - 25, cy_v - 12), (cx_v - 30, cy_v - 38), (cx_v - 8, cy_v - 25)])
            DRAW.polygon(ecran, ROSE_SYNTH, [(cx_v + 25, cy_v - 12), (cx_v + 30, cy_v - 38), (cx_v + 8, cy_v - 25)])
            DRAW.circle(ecran, ROSE_SYNTH, (cx_v - 10, cy_v - 4), 4)
            DRAW.circle(ecran, ROSE_SYNTH, (cx_v + 10, cy_v - 4), 4)
            pygame.draw.arc(ecran, ROSE_SYNTH, (cx_v - 14, cy_v - 4, 28, 20), math.pi + 0.35, 2 * math.pi - 0.35, 3)
            t_dv = rendu_texte(police_petite, "DEVIL", True, ROSE_SYNTH)
            ecran.blit(t_dv, (cx_v - t_dv.get_width() // 2, rect_icone_devil.bottom + 6))

            dessiner_icone_santa()                                               # mission spéciale de Noël
            dessiner_toast_santa()
            dessiner_modal_santa()

            if IS_WEB:
                cx_t, cy_t = rect_icone_classement.center
                dessiner_halo(cx_t, cy_t, 60, JAUNE_CYBER, 0.45, 2)
                DRAW.circle(ecran, GRIS_HACKER, (cx_t, cy_t), 35)
                DRAW.circle(ecran, JAUNE_CYBER, (cx_t, cy_t), 35, 3)
                DRAW.circle(ecran, JAUNE_CYBER, (cx_t - 15, cy_t - 6), 7, 3)
                DRAW.circle(ecran, JAUNE_CYBER, (cx_t + 15, cy_t - 6), 7, 3)
                DRAW.polygon(ecran, JAUNE_CYBER, [(cx_t - 13, cy_t - 15), (cx_t + 13, cy_t - 15), (cx_t + 9, cy_t + 2), (cx_t + 4, cy_t + 7), (cx_t - 4, cy_t + 7), (cx_t - 9, cy_t + 2)])
                DRAW.rect(ecran, JAUNE_CYBER, (cx_t - 3, cy_t + 7, 6, 7))
                DRAW.rect(ecran, JAUNE_CYBER, (cx_t - 11, cy_t + 14, 22, 5))
                t_top = rendu_texte(police_petite, "TOP 10", True, JAUNE_CYBER)
                ecran.blit(t_top, (cx_t - t_top.get_width() // 2, rect_icone_classement.bottom + 6))
                cx_s, cy_s = rect_icone_skins.center
                dessiner_halo(cx_s, cy_s, 60, CYAN_NEON, 0.45, 2)
                DRAW.circle(ecran, GRIS_HACKER, (cx_s, cy_s), 35)
                DRAW.circle(ecran, CYAN_NEON, (cx_s, cy_s), 35, 3)
                DRAW.circle(ecran, CYAN_NEON, (cx_s, cy_s - 8), 9)
                DRAW.ellipse(ecran, CYAN_NEON, (cx_s - 16, cy_s + 3, 32, 22))
                t_sk = rendu_texte(police_petite, "SKINS", True, CYAN_NEON)
                ecran.blit(t_sk, (cx_s - t_sk.get_width() // 2, rect_icone_skins.bottom + 6))
                if _install_visible():
                    cx_i, cy_i = rect_icone_install.center
                    VERT_INSTALL = (120, 255, 170)
                    dessiner_halo(cx_i, cy_i, 60, VERT_INSTALL, 0.5, 2)
                    DRAW.circle(ecran, GRIS_HACKER, (cx_i, cy_i), 35)
                    DRAW.circle(ecran, VERT_INSTALL, (cx_i, cy_i), 35, 3)
                    DRAW.rect(ecran, VERT_INSTALL, (cx_i - 5, cy_i - 18, 10, 18))
                    DRAW.polygon(ecran, VERT_INSTALL, [(cx_i - 14, cy_i), (cx_i + 14, cy_i), (cx_i, cy_i + 14)])
                    DRAW.rect(ecran, VERT_INSTALL, (cx_i - 17, cy_i + 19, 34, 5))
                    t_in = rendu_texte(police_petite, "INSTALLER", True, VERT_INSTALL)
                    ecran.blit(t_in, (cx_i - t_in.get_width() // 2, rect_icone_install.bottom + 6))

        elif etat_actuel == ETAT_NIVEAUX:
            dessiner_fond_menu()
            _nm = _niv_max()
            dessiner_titre_glitch("MISSIONS", police_titre, LARGEUR // 2, 50)

            idx_min_affiche = max(0, int((-defilement_niveaux - 150) / NIVEAU_NODE_ESPACEMENT))
            idx_max_affiche = min(_nm + 30, int((LARGEUR - defilement_niveaux + 150) / NIVEAU_NODE_ESPACEMENT))

            points_chemin = []
            for idx in range(idx_min_affiche, idx_max_affiche + 1):
                x_node = int(NIVEAU_MARGE_GAUCHE + idx * NIVEAU_NODE_ESPACEMENT + defilement_niveaux)
                y_node = HAUTEUR // 2 + int(60 * math.sin(idx * 0.9))
                points_chemin.append((x_node, y_node))
            if len(points_chemin) >= 2:
                DRAW.lines(ecran, (0, 40, 60), False, points_chemin, 12)
                DRAW.lines(ecran, (0, 90, 130), False, points_chemin, 6)
                DRAW.lines(ecran, (80, 200, 255), False, points_chemin, 2)

            for idx in range(idx_min_affiche, idx_max_affiche + 1):
                x_node = int(NIVEAU_MARGE_GAUCHE + idx * NIVEAU_NODE_ESPACEMENT + defilement_niveaux)
                y_node = HAUTEUR // 2 + int(60 * math.sin(idx * 0.9))
                est_boss_node = (idx + 1) % 5 == 0 and not DEVIL["actif"]
                pulsation_node = 0

                if idx < _nm:
                    couleur_node = VERT_FLUO
                elif idx == _nm:
                    pulsation_node = 4 * math.sin(pygame.time.get_ticks() / 200)
                    couleur_node = VIOLET_CYBER if est_boss_node else BLEU_CYBER
                else:
                    couleur_node = GRIS_HACKER

                rayon_affiche = NIVEAU_NODE_RAYON + int(pulsation_node)
                if idx <= _nm:
                    dessiner_halo(x_node, y_node, 65, couleur_node, 0.6)
                DRAW.circle(ecran, (8, 8, 16), (x_node, y_node), rayon_affiche)
                DRAW.circle(ecran, couleur_node, (x_node, y_node), rayon_affiche, 5 if idx == _nm else 4)

                if idx > _nm:
                    DRAW.rect(ecran, GRIS_HACKER, (x_node - 13, y_node - 4, 26, 22), border_radius=4)
                    DRAW.arc(ecran, GRIS_HACKER, (x_node - 11, y_node - 24, 22, 26), 3.4, 6.0, 3)
                else:
                    if idx < _nm:
                        DRAW.lines(ecran, NOIR_ESPACE, False, [
                            (x_node - 13, y_node),
                            (x_node - 3, y_node + 10),
                            (x_node + 15, y_node - 13)
                        ], 5)
                    else:
                        texte_node = rendu_texte(police_bouton, str(idx + 1), True, BLANC_NEON)
                        ecran.blit(texte_node, (x_node - texte_node.get_width() // 2, y_node - texte_node.get_height() // 2))
                    if est_boss_node:
                        tag_boss = rendu_texte(police_petite, "BOSS", True, ROUGE_ALERTE)
                        ecran.blit(tag_boss, (x_node - tag_boss.get_width() // 2, y_node + NIVEAU_NODE_RAYON + 10))

            indication_niveaux = rendu_texte(police_petite, "Glisse pour naviguer  •  Touche une mission débloquée pour jouer", True, BLEU_CYBER)
            ecran.blit(indication_niveaux, (LARGEUR // 2 - indication_niveaux.get_width() // 2, HAUTEUR - 112))
            dessiner_marque(HAUTEUR - 84)

            bouton_neon(rect_retour_niveaux, ROUGE_ALERTE, "< RETOUR", police_bouton)

        elif etat_actuel == ETAT_AIDE:
            dessiner_panneau_neon(x_v, largeur_v, BLEU_CYBER)
            dessiner_titre_glitch("GUIDE TACTIQUE", police_titre, LARGEUR // 2, 50)

            gris_credit = (170, 180, 210)
            lignes = [
                ("CONTRÔLES", ROSE_SYNTH),
                ("Manette gauche : déplacement", BLANC_NEON),
                ("Bouton TIR : laser avec autolock sur le", BLANC_NEON),
                ("drone (ou boss) le plus proche", BLANC_NEON),
                ("", BLANC_NEON),
                ("OBJECTIF DE CHAQUE MISSION", ROSE_SYNTH),
                ("1. Rejoins la zone violette (CORE)", BLANC_NEON),
                ("2. Reste dedans jusqu'à 100% de hack", BLANC_NEON),
                ("3. Fonce vers la sortie (zone verte)", BLANC_NEON),
                ("", BLANC_NEON),
                ("DANGERS À ÉVITER", ROUGE_ALERTE),
                ("Drones ennemis : 1 seul contact = échec", BLANC_NEON),
                ("Chrono : 130s, plus s'il y a beaucoup de drones", BLANC_NEON),
                ("Temps écoulé avant la sortie = échec", BLANC_NEON),
                ("", BLANC_NEON),
                ("BONUS", JAUNE_CYBER),
                ("Potions jaunes +5s, dès la mission 9", BLANC_NEON),
                ("", BLANC_NEON),
                ("BOSS", ROUGE_ALERTE),
                ("Toutes les 5 missions, sans drones", BLANC_NEON),
                ("Le CORE reste verrouillé tant qu'il est en vie", BLANC_NEON),
                ("Tire sans arrêt et esquive ses boules de feu", BLANC_NEON),
                ("", BLANC_NEON),
                ("MODE INFINI : la difficulté augmente sans", VIOLET_CYBER),
                ("fin, les missions n'ont pas de limite !", VIOLET_CYBER),
                ("", BLANC_NEON),
                ("BOUTIQUE ET PIÈCES", JAUNE_CYBER),
                ("Chaque mission rapporte des pièces", BLANC_NEON),
                ("Les articles sont chers : mérite-les !", BLANC_NEON),
                ("Touche un article pour lire ses détails", BLANC_NEON),
                ("ARMURE : bouclier, armure réactive,", BLANC_NEON),
                ("bouclier régénérant, seconde chance", BLANC_NEON),
                ("ARMES : cadence, puissance anti-Boss, tir", BLANC_NEON),
                ("perforant, tir critique, laser accéléré", BLANC_NEON),
                ("GADGETS : hack, potions, chrono, bottes", BLANC_NEON),
                ("turbo, brouilleur de drones, aimant à", BLANC_NEON),
                ("potions, générateur de potions", BLANC_NEON),
                ("SKINS DE LASER : des dizaines de couleurs", BLANC_NEON),
                ("", BLANC_NEON),
                ("PARC LIBRE", CYAN_NEON),
                ("Balade-toi sans stress dans la grande ville", BLANC_NEON),
                ("Parle aux habitants : bouton PARLER", BLANC_NEON),
                ("Près d'une voiture : bouton OUVRIR", BLANC_NEON),
                ("Conduite : volant à gauche, pédales à droite", BLANC_NEON),
                ("GAZ pour avancer, FREIN pour t'arrêter puis", BLANC_NEON),
                ("reculer. Bouton SORTIR pour descendre", BLANC_NEON),
                ("Les voitures contournent les places en rond", BLANC_NEON),
                ("", BLANC_NEON),
                ("TROUVAILLES ET LIEUX SECRETS", VERT_FLUO),
                ("Puces de données et clés néon brillent", BLANC_NEON),
                ("quand tu t'approches. Elles changent de", BLANC_NEON),
                ("place chaque semaine ! Des lieux secrets", BLANC_NEON),
                ("(grottes, bunkers, jardins...) t'attendent", BLANC_NEON),
                ("aussi. Les habitants t'indiquent le chemin.", BLANC_NEON),
                ("", BLANC_NEON),
                ("DÉFIS DE DÉCOUVERTE", JAUNE_CYBER),
                ("Chaque semaine, des défis te demandent de", BLANC_NEON),
                ("trouver des puces, des clés ou des lieux", BLANC_NEON),
                ("secrets dans le Parc. Retrouve-les dans", BLANC_NEON),
                ("l'icône DÉFIS du menu, avec leur récompense.", BLANC_NEON),
                ("", BLANC_NEON),
                ("SUIVEZ-NOUS", ROSE_SYNTH),
                ("Nos réseaux officiels sont en bas à gauche", BLANC_NEON),
                ("du menu, avec la page de confidentialité.", BLANC_NEON),
                ("", BLANC_NEON),
                ("---", BLANC_NEON),
                ("", BLANC_NEON),
                ("FLEX CYBERPUNK", ROSE_SYNTH),
                ("", BLANC_NEON),
                ("Un jeu créé et développé par FlexPlay.", BLANC_NEON),
                ("", BLANC_NEON),
                ("Toute modification ou redistribution doit", gris_credit),
                ("conserver les crédits du créateur original.", gris_credit),
                ("", BLANC_NEON),
            ]
            y_zone, pas = 130, 32
            hauteur_contenu = len(lignes) * pas + 20
            hauteur_visible = HAUTEUR - y_zone - 10
            defil_max = max(0, hauteur_contenu - hauteur_visible)
            AIDE["scroll"] = max(-defil_max, min(0, AIDE["scroll"]))

            ecran.set_clip(pygame.Rect(x_v - 14, y_zone, largeur_v + 28, HAUTEUR - y_zone))
            for idx, (texte_ligne, couleur_ligne) in enumerate(lignes):
                yy = int(y_zone + 8 + idx * pas + AIDE["scroll"])
                if yy < y_zone - 40 or yy > HAUTEUR:
                    continue
                if texte_ligne == "---":
                    DRAW.line(ecran, eclaircir(BLEU_CYBER, 0.35), (x_v + 40, yy + 14), (x_v + largeur_v - 40, yy + 14), 5)
                    DRAW.line(ecran, BLEU_CYBER, (x_v + 40, yy + 14), (x_v + largeur_v - 40, yy + 14), 2)
                elif texte_ligne:
                    police_l = police_jeu if texte_ligne == "FLEX CYBERPUNK" else police_aide
                    tl = rendu_texte(police_l, texte_ligne, True, couleur_ligne)
                    ecran.blit(tl, (LARGEUR // 2 - tl.get_width() // 2, yy))
            ecran.set_clip(None)

            if defil_max > 0:
                x_barre, haut_piste = x_v + largeur_v - 9, y_zone + 6
                long_piste = HAUTEUR - y_zone - 22
                long_pouce = max(30, int(long_piste * hauteur_visible / float(hauteur_contenu)))
                y_pouce = haut_piste + int((long_piste - long_pouce) * (-AIDE["scroll"]) / float(defil_max))
                DRAW.rect(ecran, (16, 20, 40), (x_barre, haut_piste, 4, long_piste), border_radius=2)
                DRAW.rect(ecran, BLEU_CYBER, (x_barre, y_pouce, 4, long_pouce), border_radius=2)
                if AIDE["scroll"] > -6:
                    indice = rendu_texte(police_petite, "Glisse pour voir la suite", True, BLEU_CYBER)
                    ecran.blit(obtenir_voile(280, 34, (5, 6, 16, 200)), (LARGEUR // 2 - 140, HAUTEUR - 50))
                    ecran.blit(indice, (LARGEUR // 2 - indice.get_width() // 2, HAUTEUR - 41))

            bouton_neon(rect_bouton_retour, ROUGE_ALERTE, "< RETOUR", police_bouton)

        elif etat_actuel == ETAT_INFOS:
            dessiner_fond_menu()
        
            panneau_largeur = 520
            panneau_x = (LARGEUR - panneau_largeur) // 2
        
            ecran.blit(obtenir_voile(panneau_largeur, HAUTEUR, (10, 10, 20, 220)), (panneau_x, 0))
        
            DRAW.line(ecran, BLEU_CYBER, (panneau_x, 0), (panneau_x, HAUTEUR), 3)
            DRAW.line(ecran, BLEU_CYBER, (panneau_x + panneau_largeur, 0), (panneau_x + panneau_largeur, HAUTEUR), 3)
        
            dessiner_titre_glitch("INFORMATIONS", police_titre, LARGEUR // 2, 50)
        
            lignes_infos = [
                ("DÉVELOPPEUR ET CRÉATEUR", VERT_FLUO),
                ("FLEXPLAY", BLANC_NEON),
                ("", BLANC_NEON),
                ("CONNAISSANCES", BLEU_CYBER),
                ("ZZED GAMING23", BLANC_NEON),
                ("GLOD'S", BLANC_NEON),
                ("GAMEPLAY PSP", BLANC_NEON),
                ("ROMULUS GAMES", BLANC_NEON),
                ("BENI TUBE", BLANC_NEON),
                ("ISHAQ GAMER", VERT_FLUO),
                ("BADLEX PRO GAMING", BLANC_NEON),
                ("GAMER REPUBLIC", BLANC_NEON),
                ("BEN GAMING23", BLANC_NEON),
                ("GAMEHUB XD", BLANC_NEON),
                ("JHONS GAMING", BLANC_NEON),
                ("DARK GAMES", BLANC_NEON),
            ]
        
            y_depart_infos = 135
            espacement_infos = min(32, max(22, (HAUTEUR - 135 - 110) // max(1, len(lignes_infos) - 1)))
            for idx, (texte_ligne, couleur_ligne) in enumerate(lignes_infos):
                if texte_ligne:
                    police_texte = police_jeu if couleur_ligne in [VERT_FLUO, BLEU_CYBER] else police_petite
                    til = rendu_texte(police_texte, texte_ligne, True, couleur_ligne)
                    ecran.blit(til, (LARGEUR // 2 - til.get_width() // 2, y_depart_infos + idx * espacement_infos))

            dessiner_marque(HAUTEUR - 84)
            bouton_neon(rect_retour_infos, ROUGE_ALERTE, "< RETOUR", police_bouton)

        elif etat_actuel == ETAT_PROFIL:
            dessiner_panneau_neon(x_v, largeur_v, BLEU_CYBER)
            dessiner_titre_glitch("MON PROFIL", police_titre, LARGEUR // 2, 60)

            centre_avatar = (LARGEUR // 2, 195)
            if photo_profil_surface:
                ecran.blit(photo_profil_surface, (centre_avatar[0] - 80, centre_avatar[1] - 80))
                DRAW.circle(ecran, VERT_FLUO, centre_avatar, 80, 3)
            else:
                DRAW.circle(ecran, NOIR_ESPACE, centre_avatar, 80)
                DRAW.circle(ecran, VERT_FLUO, centre_avatar, 80, 3)
                dessiner_icone_personne(ecran, centre_avatar[0], centre_avatar[1], 110, VERT_FLUO)

            astuce = rendu_texte(police_petite, "Depose 'photo_profil.png' dans le dossier du jeu", True, BLANC_NEON)
            ecran.blit(astuce, (LARGEUR // 2 - astuce.get_width() // 2, centre_avatar[1] + 88))

            bouton_neon(rect_recharger_photo, BLEU_CYBER, "RECHARGER LA PHOTO", police_petite)

            DRAW.rect(ecran, NOIR_ESPACE, rect_champ_pseudo, border_radius=8)
            couleur_bordure = VERT_FLUO if saisie_pseudo_active else BLEU_CYBER
            DRAW.rect(ecran, couleur_bordure, rect_champ_pseudo, border_radius=8, width=3)
            curseur = "|" if (saisie_pseudo_active and (pygame.time.get_ticks() // 500) % 2 == 0) else ""
            texte_pseudo = profil["pseudo"] if (profil["pseudo"] or saisie_pseudo_active) else "Toucher pour saisir un pseudo"
            surf_pseudo = rendu_texte(police_jeu, texte_pseudo + curseur, True, BLANC_NEON)
            ecran.blit(surf_pseudo, (rect_champ_pseudo.x + 15, rect_champ_pseudo.centery - surf_pseudo.get_height() // 2))

            bouton_neon(rect_fleche_gauche, BLEU_CYBER, "<", police_bouton)
            bouton_neon(rect_fleche_droite, BLEU_CYBER, ">", police_bouton)
            surf_nat = rendu_texte(police_jeu, NATIONALITES[index_nationalite], True, VERT_FLUO)
            ecran.blit(surf_nat, (LARGEUR // 2 - surf_nat.get_width() // 2, rect_fleche_gauche.centery - surf_nat.get_height() // 2))

            bouton_neon(rect_sauvegarder_profil, ROSE_SYNTH, "ENREGISTRER", police_bouton, plein=True, pulse=True)
            bouton_neon(rect_retour_profil, ROUGE_ALERTE, "RETOUR", police_bouton)
            dessiner_marque(HAUTEUR - 84)

        elif etat_actuel == ETAT_EDITEUR:
            dessiner_editeur()

        elif etat_actuel == ETAT_BOUTIQUE:
            dessiner_boutique()

        elif etat_actuel == ETAT_DEFIS:
            dessiner_defis()

        elif etat_actuel == ETAT_MULTI:
            dessiner_multi_attente()

        elif etat_actuel == ETAT_PARC:
            jouer_parc()

        elif etat_actuel == ETAT_PARAMS:
            dessiner_parametres()
            if PAR.get("deconnexion"):
                await ecran_connexion()

        elif etat_actuel == ETAT_JEU:
            t_ms = pygame.time.get_ticks()
            sec = ETAT_FX["secousse"]
            decal_x = random.uniform(-sec, sec) if sec > 0 else 0.0
            decal_y = random.uniform(-sec, sec) if sec > 0 else 0.0
            ox = int(LARGEUR // 2 - CAM["x"] + decal_x)
            oy = int(HAUTEUR // 2 - CAM["y"] + decal_y)

            _echelle_active = False
            if _echelle_active:
                _ecran_reel = ecran
                ecran = obtenir_cible_monde()
                DRAW = _DESSIN_ECHELLE
            if _v3_actif():
                dessiner_vue_3d(t_ms)
            else:
                if DEVIL["actif"]:
                    ecran.fill((7, 3, 14))
                else:
                    dessiner_fond_ville(ox, oy, t_ms, (ox, oy, len(CARTE[0]) * TAILLE_CASE, len(CARTE) * TAILLE_CASE))
                    dessiner_cadre_carte(ox, oy, 0)
                nb_lignes_carte, nb_colonnes_carte = len(CARTE), len(CARTE[0])
                colonne_min = max(0, int((-ox) // TAILLE_CASE) - 1)
                colonne_max = min(nb_colonnes_carte, int((LARGEUR - ox) // TAILLE_CASE) + 2)
                ligne_min = max(0, int((-oy) // TAILLE_CASE) - 1)
                ligne_max = min(nb_lignes_carte, int((HAUTEUR - oy) // TAILLE_CASE) + 2)

                lueurs = []
                demi = TAILLE_CASE // 2
                ombres_actives = bool(PARAMS["ombres"]) and QUALITE["niveau"] >= 1
                if DEVIL["actif"]:
                    lueurs += devil_dessiner_carte(ox, oy, ligne_min, ligne_max, colonne_min, colonne_max, t_ms)
                else:
                    for li in range(ligne_min, ligne_max):
                        lg = CARTE[li]
                        for ci in range(colonne_min, colonne_max):
                            case = lg[ci]
                            rx, ry = ci * TAILLE_CASE + ox, li * TAILLE_CASE + oy
                            if case == 1:
                                masque = 0
                                if li > 0 and CARTE[li - 1][ci] != 1:
                                    masque |= 1
                                if li < nb_lignes_carte - 1 and CARTE[li + 1][ci] != 1:
                                    masque |= 2
                                if ci > 0 and lg[ci - 1] != 1:
                                    masque |= 4
                                if ci < nb_colonnes_carte - 1 and lg[ci + 1] != 1:
                                    masque |= 8
                                ecran.blit(tuile_mur(COULEUR_MUR, masque, (li * 5 + ci * 3) % 3), (rx, ry))
                                continue
    
                            ms = 0
                            if ombres_actives:
                                if li > 0 and CARTE[li - 1][ci] == 1:
                                    ms |= 1
                                if li < nb_lignes_carte - 1 and CARTE[li + 1][ci] == 1:
                                    ms |= 2
                                if ci > 0 and lg[ci - 1] == 1:
                                    ms |= 4
                                if ci < nb_colonnes_carte - 1 and lg[ci + 1] == 1:
                                    ms |= 8
                            ecran.blit(tuile_sol(COULEUR_MUR, (li + ci) % 2, ms), (rx, ry))
                            if case == 2:
                                if boss_actif and not boss_vaincu:
                                    p_core = 0.6 + 0.4 * math.sin(t_ms / 180.0)
                                    DRAW.rect(ecran, eclaircir(ROUGE_ALERTE, p_core), (rx + 3, ry + 3, TAILLE_CASE - 6, TAILLE_CASE - 6), 5)
                                    DRAW.line(ecran, eclaircir(ROUGE_ALERTE, 0.35), (rx + 12, ry + 12), (rx + TAILLE_CASE - 12, ry + TAILLE_CASE - 12), 3)
                                    DRAW.line(ecran, eclaircir(ROUGE_ALERTE, 0.35), (rx + TAILLE_CASE - 12, ry + 12), (rx + 12, ry + TAILLE_CASE - 12), 3)
                                    lueurs.append((rx + demi, ry + demi, 110, ROUGE_ALERTE, 0.55 * p_core))
                                else:
                                    if MODE_GRAPHIQUE == "REALISTE":
                                        ecran.blit(img_core, (rx, ry))
                                    else:
                                        DRAW.rect(ecran, VIOLET_CYBER, (rx, ry, TAILLE_CASE, TAILLE_CASE))
                                    couleur_lueur_core = VERT_FLUO if hack_reussi else VIOLET_CYBER
                                    lueurs.append((rx + demi, ry + demi, 120, couleur_lueur_core, 0.5 + 0.2 * math.sin(t_ms / 300.0)))
                            elif case == 3:
                                col_sortie = VERT_FLUO if hack_reussi else ROUGE_ALERTE
                                p_sortie = 0.55 + 0.45 * math.sin(t_ms / (200.0 if hack_reussi else 350.0))
                                DRAW.rect(ecran, melange(NOIR_ESPACE, col_sortie, 0.18), (rx + 4, ry + 4, TAILLE_CASE - 8, TAILLE_CASE - 8))
                                for k_cadre in range(3):
                                    DRAW.rect(ecran, eclaircir(col_sortie, max(0.0, p_sortie - k_cadre * 0.2)),
                                                     (rx + 4 + k_cadre * 8, ry + 4 + k_cadre * 8,
                                                      TAILLE_CASE - 8 - k_cadre * 16, TAILLE_CASE - 8 - k_cadre * 16), 3)
                                lueurs.append((rx + demi, ry + demi, 100, col_sortie, 0.35 + 0.35 * p_sortie))

                if not DEVIL["actif"]:
                    amb_interieur(ox, oy, ligne_min, ligne_max, colonne_min, colonne_max)
                    dessiner_cadre_carte(ox, oy, 1)
                if ombres_actives:
                    if not partie_perdue:
                        dessiner_ombre(joueur_x + ox + 5, joueur_y + oy + 16, TAILLE_PERSO + 14, 22)
                    for ex in liste_ennemis:
                        dessiner_ombre(ex[0] + ox + 4, ex[1] + oy + 18, 44, 16)
                    if boss_actif and not boss_vaincu:
                        dessiner_ombre(boss_x + ox + 10, boss_y + oy + int(TAILLE_BOSS * 0.38), int(TAILLE_BOSS * 0.8), int(TAILLE_BOSS * 0.26))
                if not partie_perdue:
                    lueurs.append((joueur_x + ox, joueur_y + oy, 120, BLEU_CYBER, 0.38))
                for lx, ly, lr, lc, lint in lueurs:
                    dessiner_halo(lx, ly, lr if QUALITE["niveau"] >= 2 else int(lr * 0.7), lc, lint)

                animer_skin()
                for b in balles:
                    bx_e, by_e = int(b[0] + ox), int(b[1] + oy)
                    DRAW.line(ecran, LASER["trail"], (int(bx_e - b[2] * 3.2), int(by_e - b[3] * 3.2)), (bx_e, by_e), 9)
                    DRAW.line(ecran, LASER["main"], (int(bx_e - b[2] * 2.0), int(by_e - b[3] * 2.0)), (bx_e, by_e), 5)
                    DRAW.circle(ecran, BLANC_NEON, (bx_e, by_e), 4)
                    dessiner_halo(bx_e, by_e, 24, LASER["main"], 0.95, 0)

                _dessiner_pouvoirs_monde(ox, oy, t_ms)

                for potion in liste_potions:
                    px_ecran, py_ecran = int(potion[0] + ox), int(potion[1] + oy)
                    pulsation = 3 * math.sin(pygame.time.get_ticks() / 150)
                    dessiner_halo(px_ecran, py_ecran, 36, JAUNE_CYBER, 0.85)
                    ang_orbite = pygame.time.get_ticks() / 380.0
                    DRAW.circle(ecran, BLANC_NEON, (int(px_ecran + math.cos(ang_orbite) * 27), int(py_ecran + math.sin(ang_orbite) * 27)), 3)
                    DRAW.circle(ecran, JAUNE_CYBER, (px_ecran, py_ecran), int(18 + pulsation))
                    DRAW.circle(ecran, NOIR_ESPACE, (px_ecran, py_ecran), int(11 + pulsation))
                    tp5 = rendu_texte(police_petite, "+5", True, JAUNE_CYBER)
                    ecran.blit(tp5, (px_ecran - tp5.get_width() // 2, py_ecran - tp5.get_height() // 2))

                for ex in liste_ennemis:
                    if len(liste_ennemis) <= 10:
                        dessiner_halo(ex[0] + ox, ex[1] + oy, 30, ROUGE_ALERTE, 0.75)
                    if MODE_GRAPHIQUE == "REALISTE":
                        ang_drone = math.degrees(math.atan2(-(joueur_y - ex[1]), joueur_x - ex[0])) - 90
                        ang_q = int(round(ang_drone / 6.0)) * 6
                        drone_rot = _cache_drones.get(ang_q)
                        if drone_rot is None:
                            drone_rot = pygame.transform.rotate(img_drone, ang_q)
                            _cache_drones[ang_q] = drone_rot
                        ecran.blit(drone_rot, (int(ex[0] + ox - drone_rot.get_width() // 2), int(ex[1] + oy - drone_rot.get_height() // 2)))
                    else:
                        DRAW.circle(ecran, ROUGE_ALERTE, (int(ex[0] + ox), int(ex[1] + oy)), 16)

                if boss_actif and not boss_vaincu:
                    bx_ecran, by_ecran = int(boss_x + ox), int(boss_y + oy)
                    pulse_boss = 0.65 + 0.35 * math.sin(t_ms / 260.0)
                    couleur_aura_boss = ROUGE_ALERTE if boss_vie < boss_vie_max * 0.3 else VIOLET_CYBER
                    dessiner_halo(bx_ecran, by_ecran, 160 if QUALITE["niveau"] >= 2 else 110, couleur_aura_boss, 0.75 * pulse_boss)
                    if BOSS_IMAGE_DISPONIBLE:
                        angle_affichage_boss = math.degrees(math.atan2(-(joueur_y - boss_y), joueur_x - boss_x)) - 90
                        angle_arrondi_boss = round(angle_affichage_boss / 6) * 6
                        if boss_surface_cache is None or angle_arrondi_boss != boss_angle_precedent:
                            boss_surface_cache = _cache_boss.get(angle_arrondi_boss)
                            if boss_surface_cache is None:
                                if len(_cache_boss) >= 40:
                                    _cache_boss.pop(next(iter(_cache_boss)))
                                boss_surface_cache = pygame.transform.rotate(img_boss, angle_arrondi_boss)
                                _cache_boss[angle_arrondi_boss] = boss_surface_cache
                            boss_angle_precedent = angle_arrondi_boss
                        ecran.blit(boss_surface_cache, (bx_ecran - boss_surface_cache.get_width() // 2, by_ecran - boss_surface_cache.get_height() // 2))
                    else:
                        DRAW.circle(ecran, VIOLET_CYBER, (bx_ecran, by_ecran), int(TAILLE_BOSS / 2))
                        tb = rendu_texte(police_bouton, "BOSS", True, BLANC_NEON)
                        ecran.blit(tb, (bx_ecran - tb.get_width() // 2, by_ecran - tb.get_height() // 2))

                for boule in boules_feu:
                    fx_ecran, fy_ecran = int(boule[0] + ox), int(boule[1] + oy)
                    for k_traine in (3, 2, 1):
                        DRAW.circle(ecran, eclaircir(ORANGE_MEC, 0.22 * (4 - k_traine)),
                                           (int(fx_ecran - boule[2] * k_traine * 2.4), int(fy_ecran - boule[3] * k_traine * 2.4)),
                                           5 + (4 - k_traine) * 3)
                    dessiner_halo(fx_ecran, fy_ecran, 42, ORANGE_MEC, 1.0)
                    pulsation_feu = 3 * math.sin(pygame.time.get_ticks() / 90)
                    DRAW.circle(ecran, ORANGE_MEC, (fx_ecran, fy_ecran), int(16 + pulsation_feu))
                    DRAW.circle(ecran, JAUNE_CYBER, (fx_ecran, fy_ecran), int(9 + pulsation_feu))

                if MP["actif"]:
                    _mp_dessiner_autres(ox, oy)
                if not partie_perdue:
                    jx_e, jy_e = int(joueur_x + ox), int(joueur_y + oy) + int(3 * math.sin(t_ms / 230.0))
                    if DEVIL["chute"] is not None:
                        devil_dessiner_chute(jx_e, jy_e)
                    elif ETAT_JOUEUR["invuln"] <= 0 or (t_ms // 90) % 2 == 0:          # clignote après un coup encaissé
                        if MODE_GRAPHIQUE == "REALISTE":
                            if POUV.get("t_phase", 0) > 0:
                                img_joueur_actuel.set_alpha(120)                  # phase : le joueur devient transparent
                            ecran.blit(img_joueur_actuel, (jx_e - img_joueur_actuel.get_width() // 2, jy_e - img_joueur_actuel.get_height() // 2))
                            img_joueur_actuel.set_alpha(255)
                        else:
                            DRAW.rect(ecran, VERT_FLUO, (jx_e - TAILLE_PERSO // 2, jy_e - TAILLE_PERSO // 2, TAILLE_PERSO, TAILLE_PERSO))
                    if ETAT_JOUEUR["bouclier"] > 0:
                        r_bouclier = 36 + int(2 * math.sin(t_ms / 160.0))
                        DRAW.circle(ecran, eclaircir(LASER["main"], 0.4), (jx_e, jy_e), r_bouclier + 3, 3)
                        DRAW.circle(ecran, LASER["main"], (jx_e, jy_e), r_bouclier, 2)
                        dessiner_halo(jx_e, jy_e, 56, LASER["main"], 0.55)

                dessiner_fx(ox, oy)
                noel_neige()                                    # neige qui tombe (période de Noël)
                if QUALITE["niveau"] >= 2:
                    ecran.blit(obtenir_vignette(), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            if _echelle_active:
                ecran = _ecran_reel
                DRAW = pygame.draw
                try:
                    pygame.transform.scale(_cible_monde.surf, _ecran_reel.get_size(), _ecran_reel)
                except Exception as _err:
                    print("⚠️ Résolution réduite impossible, retour à 100% :", _err)
                    ECHELLE = 1.0
                    PARAMS["resolution"] = 1

            tn = rendu_texte(police_jeu, niveau_data["nom"], True, COULEUR_MUR)
            ecran.blit(tn, (40, 40))

            dessiner_radar()

            if not partie_gagnee and not partie_perdue:
                dessiner_halo(BTN_PAUSE_X, BTN_PAUSE_Y, 52, BLEU_CYBER, 0.5, 2)
                DRAW.circle(ecran, (10, 10, 20), (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON)
                DRAW.circle(ecran, BLEU_CYBER, (BTN_PAUSE_X, BTN_PAUSE_Y), BTN_PAUSE_RAYON, 3)
                if en_pause:
                    DRAW.polygon(ecran, BLEU_CYBER, [
                        (BTN_PAUSE_X - 8, BTN_PAUSE_Y - 12),
                        (BTN_PAUSE_X - 8, BTN_PAUSE_Y + 12),
                        (BTN_PAUSE_X + 12, BTN_PAUSE_Y)
                    ])
                else:
                    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X - 11, BTN_PAUSE_Y - 12, 7, 24))
                    DRAW.rect(ecran, BLEU_CYBER, (BTN_PAUSE_X + 4, BTN_PAUSE_Y - 12, 7, 24))

            if not partie_gagnee and not partie_perdue and not DEVIL["actif"]:
                dessiner_halo(BTN_VUE_X, BTN_VUE_Y, 52, BLEU_CYBER, 0.5, 2)
                DRAW.circle(ecran, (10, 10, 20), (BTN_VUE_X, BTN_VUE_Y), BTN_PAUSE_RAYON)
                DRAW.circle(ecran, BLEU_CYBER, (BTN_VUE_X, BTN_VUE_Y), BTN_PAUSE_RAYON, 3)
                t_vue = rendu_texte(police_petite, "2D" if _v3_actif() else "3D", True, BLEU_CYBER)
                ecran.blit(t_vue, (BTN_VUE_X - t_vue.get_width() // 2, BTN_VUE_Y - t_vue.get_height() // 2))

            if boss_actif and not boss_vaincu:
                info_drones = rendu_texte(police_petite, "BOSS ACTIF : TIRE SANS ARRÊT ET ESQUIVE LE FEU", True, ROUGE_ALERTE)
            elif boss_actif and boss_vaincu:
                info_drones = rendu_texte(police_petite, "BOSS VAINCU : REJOINS LE CORE POUR HACKER", True, VERT_FLUO)
            else:
                info_drones = rendu_texte(police_petite, 
                    f"DRONES ACTIFS : {len(liste_ennemis)}   EN APPROCHE : {ennemis_restants_a_spawner}", True, ROUGE_ALERTE)
            if not DEVIL["actif"]:                                   # Devil : pas de drones
                ecran.blit(info_drones, (40, 80))
            dessiner_hud_boutique()
            if (niveau_actuel == 0 and niveau_max_atteint == 0 and not DEVIL["actif"] and not MP["actif"]
                    and not (en_pause or partie_gagnee or partie_perdue)):
                dessiner_tuto(ox, oy, t_ms)

            if not DEVIL["actif"]:                                   # Devil : pas de chrono
                secondes_restantes = max(0, temps_restant_frames // 60)
                couleur_timer = ROUGE_ALERTE if secondes_restantes <= 10 else VERT_FLUO
                texte_timer = rendu_texte(police_bouton, f"TEMPS : {secondes_restantes:02d}s", True, couleur_timer)
                rect_timer = texte_timer.get_rect(topleft=(LARGEUR // 2 - texte_timer.get_width() // 2, 100)).inflate(44, 14)
                DRAW.rect(ecran, (8, 10, 20), rect_timer, border_radius=14)
                clignote = 1.0 if secondes_restantes > 10 else 0.6 + 0.4 * math.sin(t_ms / 110.0)
                DRAW.rect(ecran, eclaircir(couleur_timer, clignote), rect_timer, width=2, border_radius=14)
                ecran.blit(texte_timer, (LARGEUR // 2 - texte_timer.get_width() // 2, 100))
            if jauge_hack > 0 and not hack_reussi:
                bx0, by0, bw, bh = LARGEUR // 2 - 175, 45, 350, 30
                largeur_rempli = int(jauge_hack * 3.5)
                DRAW.rect(ecran, (10, 10, 22), (bx0, by0, bw, bh), border_radius=6)
                if largeur_rempli > 8:
                    DRAW.rect(ecran, VIOLET_CYBER, (bx0, by0, largeur_rempli, bh), border_radius=6)
                    DRAW.rect(ecran, (225, 120, 255), (bx0 + 3, by0 + 3, largeur_rempli - 6, bh // 3), border_radius=4)
                dessiner_halo(bx0 + largeur_rempli, by0 + bh // 2, 40, VIOLET_CYBER, 0.7, 2)
                DRAW.rect(ecran, BLEU_CYBER, (bx0, by0, bw, bh), width=2, border_radius=6)
                th_hack = rendu_texte(police_petite, f"HACK {int(jauge_hack)}%", True, BLANC_NEON)
                ecran.blit(th_hack, (LARGEUR // 2 - th_hack.get_width() // 2, by0 + bh // 2 - th_hack.get_height() // 2))

            if boss_actif and not boss_vaincu:
                largeur_barre_boss = 460
                x_barre_boss = LARGEUR // 2 - largeur_barre_boss // 2
                DRAW.rect(ecran, GRIS_HACKER, (x_barre_boss, 140, largeur_barre_boss, 28), border_radius=6)
                ratio_vie_boss = max(0.0, boss_vie / boss_vie_max)
                DRAW.rect(ecran, ROUGE_ALERTE, (x_barre_boss, 140, int(largeur_barre_boss * ratio_vie_boss), 28), border_radius=6)
                if ratio_vie_boss > 0.03:
                    DRAW.rect(ecran, (255, 120, 150), (x_barre_boss + 3, 143, max(1, int(largeur_barre_boss * ratio_vie_boss) - 6), 8), border_radius=4)
                    dessiner_halo(x_barre_boss + int(largeur_barre_boss * ratio_vie_boss), 154, 40, ROUGE_ALERTE, 0.7, 2)
                for k_seg in range(1, 10):
                    xk = x_barre_boss + largeur_barre_boss * k_seg // 10
                    DRAW.line(ecran, (20, 0, 10), (xk, 142), (xk, 166), 2)
                DRAW.rect(ecran, BLANC_NEON, (x_barre_boss, 140, largeur_barre_boss, 28), width=2, border_radius=6)
                txt_vie_boss = rendu_texte(police_petite, f"BOSS {boss_vie}/{boss_vie_max}", True, BLANC_NEON)
                ecran.blit(txt_vie_boss, (LARGEUR // 2 - txt_vie_boss.get_width() // 2, 144))

            if not _in_masquer_tactile():
                dessiner_commandes(manette_x, manette_y, tir_maintenu)
            _dessiner_pouvoirs_hud(ox, oy, t_ms)

            if DEVIL["actif"]:
                devil_dessiner_fin()
            elif partie_gagnee:
                dessiner_ecran_victoire()
            elif partie_perdue:
                dessiner_ecran_defaite()

        if etat_actuel == ETAT_JEU and en_pause and not partie_gagnee and not partie_perdue:
            ecran.blit(obtenir_voile(LARGEUR, HAUTEUR, (5, 5, 10, 205)), (0, 0))

            dessiner_titre_glitch("PAUSE", police_titre, LARGEUR // 2, HAUTEUR // 2 - 230)

            bouton_neon(rect_pause_continuer, BLEU_CYBER, "CONTINUER", police_bouton)
            bouton_neon(rect_pause_rejouer, VERT_FLUO, "REJOUER", police_bouton)
            bouton_neon(rect_pause_params, VIOLET_CYBER, "PARAMÈTRES", police_bouton)
            bouton_neon(rect_pause_quitter, ROUGE_ALERTE, "QUITTER", police_bouton)

        if TRANS["actif"]:
            dessiner_transition()

        _tm2 = _time.perf_counter()
        if VERSION_MODIFIEE:
            dessiner_filigrane()
        if PARAMS["fps"]:
            dessiner_fps()

        _dessiner_curseur()
        pygame.display.flip()
        _tm3 = _time.perf_counter()
        TMR["l"] += ((_tm1 - _tm0) * 1000.0 - TMR["l"]) * 0.1
        TMR["r"] += ((_tm2 - _tm1) * 1000.0 - TMR["r"]) * 0.1
        TMR["f"] += ((_tm3 - _tm2) * 1000.0 - TMR["f"]) * 0.1
        noel_musique_tick()                                 # playlist de Noël : enchaîne les pistes
        clock.tick(60)
        adapter_qualite()
        if EXTRA["_essai"] and pygame.time.get_ticks() > 6000:
            EXTRA["_essai"] = 0          # le démarrage a tenu : la résolution réduite est validée
            sauvegarder_parametres()


asyncio.run(main())
