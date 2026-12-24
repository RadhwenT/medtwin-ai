"""La bonne notification, à la bonne personne, au bon moment.

1. Urgence   : seuil de sécurité dépassé. Part tout de suite, jour et nuit, sur le téléphone.
2. Important : alerte, réponse, message. Part tout de suite entre 7 h et 21 h, sinon à 7 h.
               Exceptions : la personne est devant l'écran, ou le médecin est « de garde ».
3. Information : jamais la nuit, et regroupée avec le reste.

Rien ne se perd : une notification non vue est relancée. Si une urgence n'est toujours pas vue,
le patient est prévenu qu'il ne doit pas attendre. Rien ne se répète : une clé par événement.
Ce qui est vu sur l'ordinateur disparaît du téléphone.
"""

import os
import statistics
import time
from datetime import date, datetime, timedelta

OUVERTURE, FERMETURE = 7, 21  # en dehors : heures de repos
GRACE = 20  # au poste : 20 s pour voir l'écran avant de faire sonner le téléphone
PRESENCE = 60  # sans clic ni clavier depuis 60 s, on considère que la personne est partie
RELANCES = dict(urgent=(120, 240), important=(2 * 3600, 6 * 3600), info=())
RELANCE_URGENTE, MAX_RELANCES = 300, 12  # ensuite, une urgence non vue sonne toutes les 5 minutes
PATIENT_PREVENU = 300  # urgence non vue après 5 minutes : on le dit au patient
RETARD_RAPPEL = 60  # minutes après l'heure habituelle du patient
JOURS_SILENCE = 3

presents: dict[int, float] = {}  # utilisateur -> dernière activité devant un écran d'ordinateur


def acceleration() -> float:
    """Pour la démo, les délais de relance sont divisés par 10 (MEDTWIN_DEMO=1 dans lancer.bat)."""
    return 10 if os.environ.get("MEDTWIN_DEMO") == "1" else 1


def present(uid: int, t: float) -> bool:
    """Vrai si la personne est devant son ordinateur en ce moment."""
    return t - presents.get(uid, 0) < PRESENCE


def moment_permis(t: float) -> float:
    """t si on est en journée, sinon la prochaine ouverture."""
    d = datetime.fromtimestamp(t)
    if OUVERTURE <= d.hour < FERMETURE:
        return t
    jour = d.date() + timedelta(days=d.hour >= FERMETURE)
    return datetime(jour.year, jour.month, jour.day, OUVERTURE).timestamp()


def creer(db, uid, type_, priorite, cle, titre, corps, public, lien, pid=None, reveille=False, t=None) -> bool:
    """Crée la notification une seule fois par clé. `reveille` : la personne vient d'agir, elle est éveillée."""
    if not uid:
        return False
    t = t or time.time()
    garde = db.execute("SELECT garde FROM utilisateurs WHERE id=?", (uid,)).fetchone()["garde"]
    libre = priorite == "urgent" or (priorite == "important" and (garde or reveille or present(uid, t)))
    du = t if libre else moment_permis(t)
    return (
        db.execute(
            "INSERT OR IGNORE INTO notifications(utilisateur_id,cle,type,priorite,titre,corps,public,lien,patient_id,cree,du) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (uid, cle, type_, priorite, titre, corps, public, lien, pid, t, du),
        ).rowcount
        > 0
    )


def vues(db, uid, pid=None, types=None, t=None) -> int:
    """La personne a ouvert le dossier concerné : tout ce qui en parle est considéré comme vu."""
    t = t or time.time()
    filtre, valeurs = "", []
    if pid is not None:
        filtre, valeurs = " AND patient_id=?", [pid]
    if types:
        filtre += f" AND type IN ({','.join('?' * len(types))})"
        valeurs += types
    urgentes = db.execute(
        "SELECT patient_id, cle FROM notifications WHERE utilisateur_id=? AND vue IS NULL AND annulee=0 "
        "AND priorite='urgent' AND type='alerte'" + filtre,
        (uid, *valeurs),
    ).fetchall()
    # En ouvrant un dossier, on voit aussi ce qui était prévu pour demain matin à son sujet.
    n = db.execute(
        "UPDATE notifications SET vue=? WHERE utilisateur_id=? AND vue IS NULL AND annulee=0 AND du<=?" + filtre,
        (t, uid, t if pid is None else t + 86400, *valeurs),
    ).rowcount
    for u in urgentes:  # une personne inquiète a besoin de savoir que quelqu'un regarde
        p = db.execute("SELECT utilisateur_id FROM patients WHERE id=?", (u["patient_id"],)).fetchone()
        db.execute("UPDATE notifications SET annulee=1 WHERE cle=? AND vue IS NULL", (f"attente:{u['cle']}",))
        creer(
            db,
            p["utilisateur_id"],
            "vu",
            "important",
            f"vu:{u['cle']}",
            "Votre médecin regarde vos mesures",
            "Si vous vous sentez mal, n'attendez pas : appelez le 190.",
            "Nouvelles de votre médecin",
            "onglet=0",
            u["patient_id"],
            True,
            t,
        )
    return n


def annuler(db, pid, types=None):
    """Annule ce qui n'a plus de raison d'être, avant que le téléphone sonne."""
    filtre = f" AND type IN ({','.join('?' * len(types))})" if types else ""
    db.execute("UPDATE notifications SET annulee=1 WHERE patient_id=? AND vue IS NULL" + filtre, (pid, *(types or [])))


# ---------- Ce qui se passe -> qui prévenir ----------
NOMS = dict(frequence_cardiaque="cœur", poids="poids", oxygene="oxygène", tension="tension", temperature="température")


def _mesure(x) -> str:
    """Une mesure en quelques mots, par exemple « cœur 78 bpm »."""
    v = f"{x['valeur']:.1f}".replace(".", ",") if x["type"] in ("poids", "temperature") else f"{x['valeur']:.0f}"
    return f"{NOMS[x['type']]} {v} {x['unite']}"


def alerte(db, p, a, details, t=None):
    """Nouvelle alerte ou aggravation : le médecin, et une question au patient pour l'aider à comprendre."""
    qui, params = f"{p['prenom']} {p['nom']}", details["parametres"]
    urgent = a["niveau"] == "urgent"
    corps = ", ".join(_mesure(x) for x in params[:3])
    corps = corps[:1].upper() + corps[1:] + (". Seuil de sécurité dépassé." if urgent else ". Hors de sa normale.")
    if urgent:  # l'urgence remplace l'alerte simple déjà envoyée
        db.execute(
            "UPDATE notifications SET annulee=1 WHERE utilisateur_id=? AND cle=? AND vue IS NULL",
            (p["medecin_id"], f"alerte:{a['id']}:alerte"),
        )
    creer(
        db,
        p["medecin_id"],
        "alerte",
        "urgent" if urgent else "important",
        f"alerte:{a['id']}:{a['niveau']}",
        f"Urgent : {qui}" if urgent else f"{qui} s'éloigne de sa normale",
        corps,
        "Un patient a besoin de vous maintenant" if urgent else "Un patient a besoin de votre avis",
        f"patient={p['id']}",
        p["id"],
        t=t,
    )
    if not a["reponse"]:
        creer(
            db,
            p["utilisateur_id"],
            "question",
            "important",
            f"question:{a['id']}",
            "MedTwin a une question pour vous",
            "Avez-vous remarqué un changement ces derniers jours ?",
            "MedTwin a une question pour vous",
            "onglet=0",
            p["id"],
            present_patient(db, p, t),
            t,
        )


def present_patient(db, p, t=None) -> bool:
    """Le patient vient d'enregistrer une mesure : il est éveillé, on peut lui parler."""
    r = db.execute(
        "SELECT MAX(horodatage) h FROM mesures WHERE patient_id=? AND source='saisie du patient'", (p["id"],)
    ).fetchone()["h"]
    return bool(r) and (t or time.time()) - datetime.fromisoformat(r).timestamp() < 1800


def reponse(db, p, aid, texte, t=None):
    """Le patient a répondu à la question : le médecin le sait."""
    vues(db, p["utilisateur_id"], p["id"], ["question"], t)
    creer(
        db,
        p["medecin_id"],
        "reponse",
        "important",
        f"reponse:{aid}:{texte}",
        f"{p['prenom']} {p['nom']} a répondu",
        f"« {texte} »",
        "Un patient vous a répondu",
        f"patient={p['id']}",
        p["id"],
        t=t,
    )


def signalement(db, p, sid, texte, grave, t=None):
    """Le patient a choisi de transmettre ce qu'il a écrit à l'assistant."""
    creer(
        db,
        p["medecin_id"],
        "signalement",
        "urgent" if grave else "important",
        f"signalement:{sid}",
        f"{'Urgent : ' if grave else ''}{p['prenom']} {p['nom']} vous écrit",
        f"« {texte} »",
        "Un patient vous écrit",
        f"patient={p['id']}",
        p["id"],
        t=t,
    )


def reponse_medecin(db, p, sid, texte, grave, t=None):
    """Le médecin a répondu à un message : le patient le sait."""
    vues(db, p["medecin_id"], p["id"], t=t)
    r = db.execute("SELECT MAX(quand) q FROM signalements WHERE patient_id=?", (p["id"],)).fetchone()["q"]
    eveille = (t or time.time()) - datetime.fromisoformat(r).timestamp() < 1800  # il vient d'écrire
    creer(
        db,
        p["utilisateur_id"],
        "message",
        "urgent" if grave else "important",
        f"reponse_medecin:{sid}",
        "Votre médecin vous répond",
        texte,
        "Message de votre médecin",
        "onglet=0",
        p["id"],
        eveille,
        t,
    )


def decision(db, p, aid, validee, message, urgent=False, t=None):
    """Le médecin a décidé : le patient est prévenu, avec le message ou une simple nouvelle rassurante."""
    vues(db, p["medecin_id"], p["id"], t=t)
    annuler(db, p["id"], ["question", "attente"])
    if validee:
        creer(
            db,
            p["utilisateur_id"],
            "message",
            "urgent" if urgent else "important",
            f"message:{aid}",
            "Message de votre médecin",
            message,
            "Message de votre médecin",
            "onglet=0",
            p["id"],
            present_patient(db, p, t),
            t,
        )
    else:
        creer(
            db,
            p["utilisateur_id"],
            "message",
            "info",
            f"message:{aid}",
            "Votre médecin a vu vos mesures",
            "Il ne demande rien de plus. Continuez vos mesures.",
            "Nouvelles de votre médecin",
            "onglet=0",
            p["id"],
            t=t,
        )


# ---------- Le temps qui passe ----------
def tourner(db, t=None) -> set[int]:
    """Appelé chaque seconde. Renvoie les utilisateurs dont l'écran doit se mettre à jour."""
    t, k = t or time.time(), acceleration()
    changes = set()
    for n in db.execute(
        "SELECT n.*, u.garde FROM notifications n JOIN utilisateurs u ON u.id=n.utilisateur_id "
        "WHERE n.vue IS NULL AND n.annulee=0 AND n.du<=? AND n.type!='vu'",
        (t,),
    ).fetchall():
        attente = (t - n["du"]) * k
        etapes = RELANCES[n["priorite"]]
        prevues = sum(attente >= e for e in etapes)
        if n["priorite"] == "urgent" and attente > etapes[-1]:
            prevues += int((attente - etapes[-1]) // RELANCE_URGENTE)
        prevues = min(prevues, MAX_RELANCES)
        if prevues > n["relances"] and (n["priorite"] == "urgent" or n["garde"] or moment_permis(t) == t):
            db.execute("UPDATE notifications SET relances=?, tel=NULL WHERE id=?", (prevues, n["id"]))
        if n["type"] == "alerte" and n["priorite"] == "urgent" and attente >= PATIENT_PREVENU:
            p = db.execute("SELECT id, utilisateur_id FROM patients WHERE id=?", (n["patient_id"],)).fetchone()
            creer(
                db,
                p["utilisateur_id"],
                "attente",
                "urgent",
                f"attente:{n['cle']}",
                "Votre médecin n'a pas encore vu votre mesure",
                "N'attendez pas sa réponse : au moindre malaise, appelez le 190.",
                "Message important de MedTwin",
                "onglet=0",
                p["id"],
                t=t,
            )
    for n in db.execute(
        "SELECT id, utilisateur_id FROM notifications WHERE annoncee=0 AND annulee=0 AND du<=?", (t,)
    ).fetchall():
        db.execute("UPDATE notifications SET annoncee=1 WHERE id=?", (n["id"],))
        changes.add(n["utilisateur_id"])
    return changes


def heure_habituelle(db, pid) -> int:
    """Minute de la journée où ce patient se mesure d'habitude, d'après ses 14 derniers jours. 8 h par défaut."""
    premieres = {}
    for r in db.execute(
        "SELECT jour, MIN(horodatage) h FROM mesures WHERE patient_id=? AND source!='saisie du médecin' GROUP BY jour ORDER BY jour DESC LIMIT 14",
        (pid,),
    ):
        d = datetime.fromisoformat(r["h"]).astimezone()
        premieres[r["jour"]] = d.hour * 60 + d.minute
    return int(statistics.median(premieres.values())) if len(premieres) >= 3 else 8 * 60


def rappels(db, t=None):
    """Appelé chaque minute : un rappel par jour au plus, à l'heure du patient, et seulement s'il n'a rien mesuré."""
    t = t or time.time()
    d = datetime.fromtimestamp(t)
    jour = d.date().isoformat()
    for p in db.execute("SELECT * FROM patients WHERE consentement=1 AND utilisateur_id IS NOT NULL").fetchall():
        dernier = db.execute(
            "SELECT MAX(jour) j FROM mesures WHERE patient_id=? AND source!='saisie du médecin'", (p["id"],)
        ).fetchone()["j"]
        if dernier == jour:
            annuler(db, p["id"], ["rappel"])
            continue
        if (
            not dernier
            or moment_permis(t) != t
            or d.hour * 60 + d.minute < min(heure_habituelle(db, p["id"]) + RETARD_RAPPEL, FERMETURE * 60 - 30)
        ):
            continue
        db.execute(
            "UPDATE notifications SET annulee=1 WHERE patient_id=? AND type='rappel' AND vue IS NULL AND cle!=?",
            (p["id"], f"rappel:{p['id']}:{jour}"),
        )  # celui d'hier ne sert plus
        creer(
            db,
            p["utilisateur_id"],
            "rappel",
            "info",
            f"rappel:{p['id']}:{jour}",
            f"Bonjour {p['prenom']}, et vos mesures du jour ?",
            "Deux minutes suffisent. Votre jumeau compare avec vos jours habituels.",
            "Pensez à vos mesures du jour",
            "onglet=1",
            p["id"],
            t=t,
        )
        silence = (d.date() - date.fromisoformat(dernier)).days
        if silence >= JOURS_SILENCE:  # un silence peut aussi être un signe
            creer(
                db,
                p["medecin_id"],
                "silence",
                "info",
                f"silence:{p['id']}:{dernier}",
                f"{p['prenom']} {p['nom']} ne se mesure plus",
                f"Dernière mesure il y a {silence} jours.",
                "Un patient ne se mesure plus",
                f"patient={p['id']}",
                p["id"],
                t=t,
            )


def changement(db, avant, p, ancien, nouveau, t=None):
    """Le patient a changé de médecin : l'ancien le sait, et ce qui l'attendait encore est annulé."""
    qui, cle = f"{p['prenom']} {p['nom']}", f"changement:{p['id']}:{t or time.time()}"
    db.execute(
        "UPDATE notifications SET annulee=1 WHERE patient_id=? AND utilisateur_id=?", (p["id"], avant["medecin_id"])
    )
    creer(
        db,
        avant["medecin_id"],
        "changement",
        "info",
        cle,
        f"{qui} a changé de médecin",
        "Vous n'avez plus accès à son dossier.",
        "Un patient a changé de médecin",
        "",
        t=t,
    )
    creer(
        db,
        p["utilisateur_id"],
        "message",
        "important",
        cle,
        f"{nouveau} suit maintenant votre dossier",
        f"{ancien} n'y a plus accès.",
        "Nouvelles de votre médecin",
        "onglet=3",
        p["id"],
        True,
        t,
    )


# ---------- Le téléphone ----------
def pour_telephone(db, uid, t=None) -> dict:
    """Ce que le téléphone doit faire sonner et ce qu'il doit retirer. Il confirme ensuite (`recues`)."""
    t = t or time.time()
    retirer = [
        r["id"]
        for r in db.execute(
            "SELECT id FROM notifications WHERE utilisateur_id=? AND tel IS NOT NULL AND retiree=0 AND (vue IS NOT NULL OR annulee=1)",
            (uid,),
        )
    ]
    limite = t - GRACE / acceleration() if present(uid, t) else t
    lignes = db.execute(
        "SELECT * FROM notifications WHERE utilisateur_id=? AND tel IS NULL AND vue IS NULL AND annulee=0 AND (du<=? OR (priorite='urgent' AND du<=?)) ORDER BY id",
        (uid, limite, t),
    ).fetchall()
    sortie = [
        dict(
            id=n["id"],
            ids=[n["id"]],
            priorite=n["priorite"],
            titre=n["titre"],
            corps=n["corps"],
            public=n["public"],
            lien=n["lien"],
            relance=n["relances"] > 0,
        )
        for n in lignes
    ]
    calmes = [n for n in sortie if n["priorite"] != "urgent"]
    if len(calmes) > 2:  # au réveil, un seul résumé au lieu d'une rafale
        dossiers = len({n["patient_id"] for n in lignes if n["priorite"] != "urgent"})
        sortie = [n for n in sortie if n["priorite"] == "urgent"] + [
            dict(
                id=calmes[0]["id"],
                ids=[n["id"] for n in calmes],
                priorite="important",
                titre=f"{len(calmes)} nouvelles, {dossiers} dossier{'s' if dossiers > 1 else ''}",
                corps="\n".join(n["titre"] for n in calmes),
                public=f"{len(calmes)} nouvelles dans MedTwin",
                lien="",
                relance=False,
            )
        ]
    return dict(notifications=sortie, retirer=retirer)


def confirmer(db, uid, recues, retirees, t=None):
    """Le téléphone dit ce qu'il a affiché ou retiré : on ne l'envoie plus."""
    for i in recues:
        db.execute("UPDATE notifications SET tel=? WHERE id=? AND utilisateur_id=?", (t or time.time(), i, uid))
    for i in retirees:
        db.execute("UPDATE notifications SET retiree=1 WHERE id=? AND utilisateur_id=?", (i, uid))


def liste(db, uid, t=None) -> list[dict]:
    """Les 30 dernières notifications, avec leur état (prévue, envoyée, vue)."""
    t = t or time.time()
    return [
        dict(
            id=n["id"],
            type=n["type"],
            priorite=n["priorite"],
            titre=n["titre"],
            corps=n["corps"],
            patient_id=n["patient_id"],
            du=n["du"],
            prevue=n["du"] > t,
            tel=n["tel"],
            vue=n["vue"],
            relances=n["relances"],
        )
        for n in db.execute(
            "SELECT * FROM notifications WHERE utilisateur_id=? AND annulee=0 ORDER BY du DESC LIMIT 30", (uid,)
        )
    ]
