"""Envoi automatique des notifications de Flex Cyberpunk (lancé par GitHub Actions).

MODE (variable d'environnement) :
  auto        : envoie les messages prévus (mission Santa + rappels humoristiques) quand c'est l'heure
  manuel      : envoie TITRE / TEXTE tout de suite à tous les joueurs inscrits
  test        : envoie TITRE / TEXTE seulement aux téléphones qui utilisent la nouvelle application
  simulation  : ne rien envoyer, affiche seulement ce qui serait envoyé et combien de joueurs sont inscrits
"""
import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
FENETRE = timedelta(hours=3)      # GitHub peut retarder un lancement : on accepte jusqu'à 3 h après l'heure prévue
OUBLI_JOURS = 90                  # une adresse pas revue depuis 90 jours est supprimée

# (année, mois, jour, heure Paris, clé, titre, texte) : envoyés à TOUS les joueurs inscrits
MISSION = [
    (2026, 12, 18, 18, "santa-j7", "🎅 Santa's Secret approche",
     "Une mission spéciale de Noël s'ouvre le 25 décembre. Prépare-toi, runner."),
    (2026, 12, 22, 18, "santa-j3", "❄️ Plus que 3 jours",
     "Santa's Secret s'ouvre le 25 décembre. Entraîne-toi, ça va être spécial."),
    (2026, 12, 24, 20, "santa-veille", "🎄 C'est cette nuit",
     "Santa's Secret s'ouvre à minuit. Dernière soirée pour te préparer, runner."),
    (2026, 12, 25, 9, "santa-ouverte", "🎁 Santa's Secret est OUVERTE",
     "Joyeux Noël, runner ! La mission spéciale t'attend. Va voir ce que Santa cache…"),
]

# Rappels humoristiques : un tous les 2 jours, vers 19 h, seulement aux joueurs qui n'ont pas encore joué ce jour-là
HUMOUR = [
    "T'as passé une mauvaise journée ? Viens la faire payer à Flex Cyberpunk 😤",
    "Tu pensais vraiment dormir sans jouer à Flex Cyberpunk ? 😈",
    "La ville néon s'ennuie sans toi, runner.",
    "Ton écran te manque. Il l'a dit. Je ne fais que transmettre 📱",
    "Une mission, juste une. (On sait tous que ce sera dix.) 🎮",
    "Les bots disent que t'as peur d'eux. Moi je dis rien… mais ils l'ont dit 🤖",
    "Ton cerveau : « Dors. » Flex Cyberpunk : « Une petite partie ? » 😏",
    "Il paraît que tu peux battre ton dernier score. À prouver 🏆",
    "Pause café ? Pause Flex Cyberpunk, tu veux dire ☕",
    "Ton chargeur est jaloux. Donne-lui de la batterie à vider 🔋",
    "Ta série de victoires prend la poussière. Dépoussière-la 🥶",
    "Ton skin préféré boude dans le placard. Sors-le un peu 👕",
]
HEURE_HUMOUR = 19


def planifier(maintenant):
    """Retourne la liste des messages à envoyer maintenant :
    [(clé, titre, texte, seulement_ceux_qui_nont_pas_joue_aujourdhui)]"""
    maintenant = maintenant.astimezone(PARIS)
    a_envoyer = []
    jours_mission = set()
    for (an, mo, jo, h, cle, titre, texte) in MISSION:
        creneau = datetime(an, mo, jo, h, 0, tzinfo=PARIS)
        jours_mission.add(creneau.date())
        if creneau <= maintenant < creneau + FENETRE:
            a_envoyer.append((cle, titre, texte, False))
    jour = maintenant.date()
    creneau = datetime(jour.year, jour.month, jour.day, HEURE_HUMOUR, 0, tzinfo=PARIS)
    if jour not in jours_mission and jour.toordinal() % 2 == 0 and creneau <= maintenant < creneau + FENETRE:
        texte = HUMOUR[(jour.toordinal() // 2) % len(HUMOUR)]
        a_envoyer.append(("humour-" + jour.isoformat(), "Flex Cyberpunk", texte, True))
    return a_envoyer


def est_appli(d):
    return (d.to_dict() or {}).get("l") == "fr-app"


def sans_doublons(docs):
    """Un joueur connecté qui a la nouvelle application ne reçoit pas en plus la notification du site."""
    avec_appli = {(d.to_dict() or {}).get("uid") for d in docs if est_appli(d)} - {None, ""}
    return [d for d in docs if est_appli(d) or (d.to_dict() or {}).get("uid") not in avec_appli]


def main():
    import firebase_admin
    from firebase_admin import credentials, firestore, messaging

    brut = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip()
    if not brut:
        sys.exit("❌ Le secret FIREBASE_SERVICE_ACCOUNT est vide ou absent dans GitHub (Settings > Secrets and variables > Actions).")
    try:
        cle_compte = json.loads(brut)
    except ValueError:
        sys.exit("❌ Le secret FIREBASE_SERVICE_ACCOUNT n'est pas un JSON valide : recopie le fichier en entier, de { jusqu'à }.")
    firebase_admin.initialize_app(credentials.Certificate(cle_compte))
    db = firestore.client()

    mode = os.environ.get("MODE", "auto").strip() or "auto"
    maintenant = datetime.now(PARIS)
    print(f"Mode : {mode} | Il est {maintenant:%d/%m/%Y %H:%M} à Paris")

    # --- lecture des joueurs inscrits + nettoyage des adresses abandonnées
    inscrits = []
    for d in db.collection("notif_tokens").stream():
        maj = (d.to_dict() or {}).get("maj")
        if maj is not None and (maintenant - maj.astimezone(PARIS)).days > OUBLI_JOURS:
            if mode != "simulation":
                d.reference.delete()
            continue
        inscrits.append(d)
    print(f"{len(inscrits)} téléphone(s) inscrit(s), dont {sum(map(est_appli, inscrits))} avec la nouvelle application")

    def a_joue_aujourdhui(d):
        maj = (d.to_dict() or {}).get("maj")
        return maj is not None and maj.astimezone(PARIS).date() == maintenant.date()

    # --- quoi envoyer ?
    if mode in ("manuel", "test"):
        titre = os.environ.get("TITRE", "").strip() or "Flex Cyberpunk"
        texte = os.environ.get("TEXTE", "").strip()
        if not texte and mode == "test":
            texte = "Test de notification"
        if not texte:
            sys.exit("❌ Mode manuel : remplis le champ « texte ».")
        taches = [(mode + "-" + maintenant.strftime("%Y%m%d%H%M%S"), titre, texte, False)]
    else:
        taches = planifier(maintenant)
        if not taches:
            print("Rien de prévu pour le moment.")
            return

    for (cle, titre, texte, sans_joueurs_du_jour) in taches:
        ref_log = db.collection("notif_log").document(cle)
        if mode == "auto" and ref_log.get().exists:
            print(f"« {cle} » déjà envoyé, on passe.")
            continue
        cibles = [d for d in sans_doublons(inscrits) if not (sans_joueurs_du_jour and a_joue_aujourdhui(d))]
        if mode == "test":
            cibles = [d for d in inscrits if est_appli(d)]
        print(f"« {cle} » : {titre} | {texte} → {len(cibles)} destinataire(s)")
        if mode == "simulation":
            continue
        ok = ko = 0
        morts = []
        donnees = {"titre": titre, "texte": texte, "tag": cle, "url": "./?source=notif"}
        # site : message « données » affiché par sw.js ; application : vraie notification Android
        for appli in (False, True):
            tokens = [d.id for d in cibles if est_appli(d) == appli]
            for i in range(0, len(tokens), 500):
                lot = tokens[i:i + 500]
                if appli:
                    msg = messaging.MulticastMessage(
                        tokens=lot,
                        data=donnees,
                        notification=messaging.Notification(title=titre, body=texte),
                        android=messaging.AndroidConfig(
                            priority="high", ttl=timedelta(days=1),
                            notification=messaging.AndroidNotification(tag=cle)),
                    )
                else:
                    msg = messaging.MulticastMessage(
                        tokens=lot,
                        data=donnees,
                        webpush=messaging.WebpushConfig(headers={"Urgency": "high", "TTL": "86400"}),
                    )
                rep = messaging.send_each_for_multicast(msg)
                for t, r in zip(lot, rep.responses):
                    if r.success:
                        ok += 1
                    else:
                        ko += 1
                        print("   échec :", r.exception)
                        if isinstance(r.exception, (messaging.UnregisteredError, messaging.SenderIdMismatchError)):
                            morts.append(t)
        for t in morts:
            db.collection("notif_tokens").document(t).delete()
        print(f"   ✅ {ok} envoyé(s) · ❌ {ko} échec(s) · 🧹 {len(morts)} adresse(s) supprimée(s)")
        if mode == "auto":
            ref_log.set({"envoye": firestore.SERVER_TIMESTAMP, "ok": ok, "ko": ko})


if __name__ == "__main__":
    main()
