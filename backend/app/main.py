"""API MedTwin. Chaque route vérifie le rôle, le lien avec le patient et son accord."""

import asyncio
import json
import logging
import mimetypes
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import assistant, conseils, detection, formation, notifications, rapport, simulateur
from .db import creer_tables, maintenant, ouvrir, transaction
from .securite import (
    COOKIE,
    DUREE_SESSION,
    acces_patient,
    creer_invitation,
    creer_transfert,
    empreinte,
    get_db,
    hacher,
    inviter_personnel,
    journaliser,
    ouvrir_session,
    role,
    utilisateur,
    utilisateur_du_jeton,
    verifier_identifiants,
)


@asynccontextmanager
async def demarrage(app):
    """Au démarrage : crée les tables et entraîne les modèles, pour que rien ne soit lent pendant l'utilisation."""
    creer_tables()
    app.state.boucle = asyncio.get_running_loop()
    await asyncio.to_thread(detection.rarete, 0.0)  # entraînés au démarrage, pas pendant la démo
    await asyncio.to_thread(assistant.modele)
    horloge = asyncio.create_task(battre())
    yield
    horloge.cancel()


async def battre():
    """L'horloge des notifications : relances chaque seconde, rappels chaque minute."""
    db, n = ouvrir(), 0
    try:
        while True:
            try:
                if n % 60 == 0:
                    notifications.rappels(db)
                qui = notifications.tourner(db)
                if qui:
                    await _envoyer(qui, dict(evenement="notification", patient_id=None))
            except Exception:  # une erreur ne doit jamais arrêter les alertes suivantes
                logging.exception("notifications")
            n += 1
            await asyncio.sleep(1)
    finally:
        db.close()


# Sous Windows, le registre peut déclarer .js en texte simple : le navigateur refuserait la page.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

app = FastAPI(title="MedTwin AI", lifespan=demarrage)
connexions: dict[int, set[WebSocket]] = {}
essais_code: dict[str, list[float]] = {}


# ---------- Temps réel ----------
async def _envoyer(destinataires, message):
    """Envoie un message aux écrans ouverts de ces utilisateurs. Une connexion coupée est oubliée."""
    for uid in destinataires:
        for ws in list(connexions.get(uid, ())):
            try:
                await ws.send_json(message)
            except Exception:
                connexions.get(uid, set()).discard(ws)


def prevenir(p, evenement: str):
    """Annonce qu'il y a du nouveau, sans donnée de santé : l'écran redemande ensuite à l'API."""
    qui = [x for x in (p["medecin_id"], p["utilisateur_id"]) if x]
    asyncio.run_coroutine_threadsafe(_envoyer(qui, dict(evenement=evenement, patient_id=p["id"])), app.state.boucle)


@app.websocket("/api/ws")
async def ws(socket: WebSocket):
    """Temps réel. Le serveur annonce les changements ; l'ordinateur dit si quelqu'un est devant l'écran."""
    db = ouvrir()
    u = utilisateur_du_jeton(db, socket.cookies.get(COOKIE))
    db.close()
    if not u:
        await socket.close(code=4401)
        return
    await socket.accept()
    connexions.setdefault(u["id"], set()).add(socket)
    try:
        while True:
            texte = await socket.receive_text()
            if texte in ("actif", "absent"):  # ordinateur seulement : décide si le téléphone doit sonner
                notifications.presents[u["id"]] = time.time() if texte == "actif" else 0
    except WebSocketDisconnect:
        pass
    finally:
        connexions.get(u["id"], set()).discard(socket)
        if not connexions.get(u["id"]):
            notifications.presents.pop(u["id"], None)


# ---------- Comptes ----------
class Connexion(BaseModel):
    """Ce que le formulaire de connexion envoie."""

    email: str = Field(max_length=200)
    mot_de_passe: str = Field(max_length=200)


EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class NouveauCompte(BaseModel):
    """Compte de médecin ou d'étudiant, créé par l'administrateur."""

    nom: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=200, pattern=EMAIL)
    role: Literal["medecin", "etudiant"]
    reference: str = Field("", max_length=80)  # n° à l'Ordre pour un médecin, groupe pour un étudiant


class Code(BaseModel):
    """Code d'invitation à 6 caractères."""

    code: str = Field(min_length=6, max_length=6)


class Activation(Code):
    """Le code, plus le mot de passe choisi par la personne elle-même."""

    mot_de_passe: str = Field(min_length=10, max_length=200)
    email: str | None = Field(None, max_length=200, pattern=EMAIL)  # demandé au patient, déjà connu pour le personnel


def poser_cookie(reponse: Response, jeton: str):
    """Cookie de session illisible par le JavaScript et jamais envoyé depuis un autre site."""
    reponse.set_cookie(
        COOKIE,
        jeton,
        max_age=DUREE_SESSION,
        httponly=True,
        samesite="strict",
        secure=os.environ.get("MEDTWIN_HTTPS") == "1",
        path="/",
    )


def moi_json(db, u):
    """Ce que l'écran a besoin de savoir sur la personne connectée."""
    p = db.execute("SELECT id FROM patients WHERE utilisateur_id=?", (u["id"],)).fetchone()
    return dict(id=u["id"], nom=u["nom"], role=u["role"], patient_id=p["id"] if p else None)


@app.post("/api/connexion")
def connexion(c: Connexion, reponse: Response, db=Depends(get_db)):
    """Ouvre une session. Le message d'erreur ne dit jamais si l'adresse existe."""
    u = verifier_identifiants(db, c.email, c.mot_de_passe)
    poser_cookie(reponse, ouvrir_session(db, u["id"]))
    journaliser(db, u["id"], "connexion")
    return moi_json(db, u)


@app.post("/api/deconnexion")
def deconnexion(requete: Request, reponse: Response, db=Depends(get_db)):
    """Ferme la session côté serveur, pas seulement dans le navigateur."""
    jeton = requete.cookies.get(COOKIE)
    if jeton:
        db.execute("DELETE FROM sessions WHERE jeton_hash=?", (empreinte(jeton),))
    reponse.delete_cookie(COOKIE, path="/")
    return dict(ok=True)


@app.get("/api/moi")
def moi(u=Depends(utilisateur), db=Depends(get_db)):
    """Dit à l'écran qui est connecté."""
    return moi_json(db, u)


def inserer_compte(db, email, mdp_hash, role_, nom):
    """Ajoute un compte, ou refuse sans expliquer que l'adresse est déjà prise."""
    email = email.strip().lower()
    if db.execute("SELECT 1 FROM utilisateurs WHERE email=?", (email,)).fetchone():
        raise HTTPException(409, "Cette adresse ne peut pas être utilisée.")
    return db.execute(
        "INSERT INTO utilisateurs(email,mdp_hash,role,nom) VALUES(?,?,?,?)", (email, mdp_hash, role_, nom)
    ).lastrowid


@app.post("/api/comptes", status_code=201)
def creer_compte(c: NouveauCompte, u=Depends(role("admin")), db=Depends(get_db)):
    """Le compte reste inutilisable tant que la personne n'a pas choisi son mot de passe avec le code."""
    if c.role == "medecin" and not c.reference.strip():
        raise HTTPException(422, "Indiquez le numéro d'inscription à l'Ordre des médecins.")
    with transaction(db):
        nouveau = inserer_compte(db, c.email, "", c.role, c.nom.strip())
        db.execute("UPDATE utilisateurs SET etat='invite', reference=? WHERE id=?", (c.reference.strip(), nouveau))
        code = inviter_personnel(db, nouveau)
        journaliser(db, u["id"], f"création compte {c.role}")
    return dict(id=nouveau, code=code)


@app.get("/api/comptes")
def comptes(u=Depends(role("admin")), db=Depends(get_db)):
    """L'administrateur gère les comptes du personnel. Il ne voit ni patients ni mesures, seulement un nombre."""
    return [
        dict(r)
        for r in db.execute(
            "SELECT id, nom, email, role, etat, reference, (SELECT COUNT(*) FROM patients WHERE medecin_id=u.id) AS patients, "
            "(SELECT MAX(quand) FROM journal WHERE utilisateur_id=u.id AND action IN ('connexion','activation du compte') AND autorise=1) AS vu "
            "FROM utilisateurs u WHERE role!='patient' ORDER BY id DESC"
        )
    ]


def compte_du_personnel(db, i):
    """Un médecin ou un étudiant, jamais un patient : l'administrateur n'y a pas accès."""
    c = db.execute("SELECT * FROM utilisateurs WHERE id=? AND role IN ('medecin','etudiant')", (i,)).fetchone()
    if not c:
        raise HTTPException(404, "Compte introuvable.")
    return c


@app.post("/api/comptes/{i}/code")
def renvoyer_code(i: int, u=Depends(role("admin")), db=Depends(get_db)):
    """Code perdu ou mot de passe oublié. L'ancien mot de passe marche jusqu'à l'utilisation du code."""
    if compte_du_personnel(db, i)["etat"] == "desactive":
        raise HTTPException(409, "Réactivez d'abord ce compte.")
    with transaction(db):
        code = inviter_personnel(db, i)
        journaliser(db, u["id"], f"nouveau code pour le compte {i}")
    return dict(code=code)


class Etat(BaseModel):
    """Activer ou désactiver un compte."""

    actif: bool


@app.post("/api/comptes/{i}/etat")
def changer_etat(i: int, e: Etat, u=Depends(role("admin")), db=Depends(get_db)):
    """Désactiver coupe l'accès tout de suite, sans rien effacer."""
    c = compte_du_personnel(db, i)
    etat = "desactive" if not e.actif else "actif" if c["mdp_hash"] else "invite"
    with transaction(db):
        db.execute("UPDATE utilisateurs SET etat=? WHERE id=?", (etat, i))
        if not e.actif:
            db.execute("DELETE FROM sessions WHERE utilisateur_id=?", (i,))
            db.execute("DELETE FROM invitations_personnel WHERE utilisateur_id=?", (i,))
        journaliser(db, u["id"], f"compte {i} : {etat}")
    return dict(etat=etat)


def verifier_essais(requete: Request) -> str:
    """Au plus 10 codes faux en 10 minutes par adresse, pour empêcher de les deviner."""
    ip = requete.client.host if requete.client else "?"
    essais_code[ip] = [t for t in essais_code.get(ip, []) if t > time.time() - 600]
    if len(essais_code[ip]) >= 10:
        raise HTTPException(429, "Trop d'essais. Réessayez dans quelques minutes.")
    return ip


def lire_code(db, code: str, ip: str):
    """Renvoie (invitation patient, None) ou (None, compte du personnel)."""
    cle = (empreinte(code.upper()), time.time())
    inv = db.execute("SELECT * FROM invitations WHERE code_hash=? AND utilisee=0 AND expire>?", cle).fetchone()
    pro = (
        None
        if inv
        else db.execute(
            "SELECT u.* FROM invitations_personnel i JOIN utilisateurs u ON u.id=i.utilisateur_id "
            "WHERE i.code_hash=? AND i.expire>? AND u.etat!='desactive'",
            cle,
        ).fetchone()
    )
    if not inv and not pro:
        essais_code[ip].append(time.time())
        raise HTTPException(400, "Code invalide, expiré ou déjà utilisé.")
    return inv, pro


@app.post("/api/activation/code")
def verifier_code(c: Code, requete: Request, db=Depends(get_db)):
    """Première étape : à qui appartient ce code ?"""
    _, pro = lire_code(db, c.code, verifier_essais(requete))
    return dict(role=pro["role"], nom=pro["nom"], email=pro["email"]) if pro else dict(role="patient")


@app.post("/api/activation", status_code=201)
def activation(a: Activation, requete: Request, reponse: Response, db=Depends(get_db)):
    """Deuxième étape : le mot de passe est choisi, le code est détruit, la session s'ouvre."""
    ip = verifier_essais(requete)
    lire_code(db, a.code, ip)  # avant le hachage, qui est coûteux
    h = hacher(a.mot_de_passe)
    with transaction(db):
        inv, pro = lire_code(db, a.code, ip)
        if pro:
            db.execute(
                "UPDATE utilisateurs SET mdp_hash=?, etat='actif', echecs=0, bloque_jusqua=0 WHERE id=?", (h, pro["id"])
            )
            db.execute("DELETE FROM invitations_personnel WHERE utilisateur_id=?", (pro["id"],))
            db.execute("DELETE FROM sessions WHERE utilisateur_id=?", (pro["id"],))
            uid, retour = pro["id"], dict(patient_id=None, prenom=pro["nom"])
        else:
            if not a.email:
                raise HTTPException(422, "Indiquez votre adresse e-mail.")
            p = db.execute("SELECT * FROM patients WHERE id=?", (inv["patient_id"],)).fetchone()
            uid = inserer_compte(db, a.email, h, "patient", f"{p['prenom']} {p['nom']}")
            db.execute("UPDATE patients SET utilisateur_id=? WHERE id=?", (uid, p["id"]))
            db.execute("UPDATE invitations SET utilisee=1 WHERE code_hash=?", (inv["code_hash"],))
            retour = dict(patient_id=p["id"], prenom=p["prenom"])
        journaliser(db, uid, "activation du compte", retour["patient_id"])
        jeton = ouvrir_session(db, uid)
    poser_cookie(reponse, jeton)
    return retour


# ---------- Patients ----------
class NouveauPatient(BaseModel):
    """Profil créé par le médecin."""

    prenom: str = Field(min_length=1, max_length=60)
    nom: str = Field(min_length=1, max_length=60)
    age: int = Field(ge=0, le=120)
    antecedents: str = Field("", max_length=1000)


def lire_series(db, pid):
    """Dernière valeur de chaque jour, par paramètre."""
    series = {}
    for r in db.execute("SELECT type,jour,valeur FROM mesures WHERE patient_id=? ORDER BY id", (pid,)):
        series.setdefault(r["type"], {})[r["jour"]] = r["valeur"]
    return series


def alerte_json(a):
    """Une ligne de la base transformée en alerte lisible par l'écran."""
    return None if a is None else {**dict(a), "details": json.loads(a["details"])}


def derniere_alerte(db, pid):
    """L'alerte la plus récente de ce patient, ou None."""
    return db.execute("SELECT * FROM alertes WHERE patient_id=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()


@app.get("/api/patients")
def liste(u=Depends(role("medecin")), db=Depends(get_db)):
    """Les patients de ce médecin, les alertes à traiter en premier."""
    sortie = []
    for p in db.execute("SELECT * FROM patients WHERE medecin_id=? ORDER BY nom", (u["id"],)).fetchall():
        a = derniere_alerte(db, p["id"])
        statut = (
            "accord retiré"
            if not p["consentement"] and p["consentement_date"]
            else "en attente d'accord"
            if not p["consentement"]
            else "alerte à traiter"
            if a and a["statut"] == "ouverte"
            else "alerte validée"
            if a and a["statut"] == "validee"
            else "suivi"
        )
        sortie.append(
            dict(
                id=p["id"],
                prenom=p["prenom"],
                nom=p["nom"],
                age=p["age"],
                statut=statut,
                niveau=a["niveau"] if a and a["statut"] == "ouverte" else None,
                attend=bool(p["consentement"])
                and db.execute(
                    "SELECT 1 FROM signalements WHERE patient_id=? AND reponse IS NULL AND quand>?",
                    (p["id"], datetime.fromtimestamp(time.time() - 7 * 86400, timezone.utc).isoformat()),
                ).fetchone()
                is not None,
            )
        )
    return sorted(sortie, key=lambda x: x["statut"] != "alerte à traiter")


@app.post("/api/patients", status_code=201)
def creer_patient(n: NouveauPatient, u=Depends(role("medecin")), db=Depends(get_db)):
    """Crée le dossier et le code d'invitation. Le patient crée lui-même son compte."""
    with transaction(db):
        pid = db.execute(
            "INSERT INTO patients(medecin_id,prenom,nom,age,antecedents) VALUES(?,?,?,?,?)",
            (u["id"], n.prenom, n.nom, n.age, n.antecedents),
        ).lastrowid
        code = creer_invitation(db, pid)
        journaliser(db, u["id"], "création du dossier", pid)
    return dict(id=pid, code=code)


@app.post("/api/patients/{pid}/invitation")
def nouvelle_invitation(pid: int, u=Depends(role("medecin")), db=Depends(get_db)):
    """Remplace un code perdu ou expiré, tant que le patient n'a pas de compte."""
    p = acces_patient(db, u, pid, "invitation")
    if p["utilisateur_id"]:
        raise HTTPException(409, "Ce patient a déjà un compte.")
    return dict(code=creer_invitation(db, pid))


@app.get("/api/patients/{pid}")
def dossier(pid: int, u=Depends(utilisateur), db=Depends(get_db)):
    """Tout ce que montre l'écran d'un patient : mesures, normales, alerte, conseils et messages."""
    p = acces_patient(db, u, pid, "consultation")
    vu = db.execute(
        "SELECT quand FROM journal WHERE utilisateur_id=? AND patient_id=? AND action='consultation' "
        "AND autorise=1 AND quand > ? ORDER BY id DESC LIMIT 1",
        (u["id"], pid, time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 600))),
    ).fetchone()
    if not vu:  # une ligne par quart d'heure environ, pas une par rafraîchissement
        journaliser(db, u["id"], "consultation", pid)
    series = lire_series(db, pid)
    analyse = detection.analyser(series)
    sources = {
        r["type"]: r["source"]
        for r in db.execute("SELECT type,source FROM mesures WHERE patient_id=? ORDER BY id", (pid,))
    }
    parametres = []
    for t in detection.TYPES:
        if t not in series:
            continue
        j = max(series[t])
        n = analyse["normales"].get(t)
        v = series[t][j]
        etat = "apprentissage" if n is None else "hausse" if v > n["haut"] else "baisse" if v < n["bas"] else "stable"
        parametres.append(
            dict(
                type=t,
                nom=detection.PARAMETRES[t]["nom"],
                unite=detection.PARAMETRES[t]["unite"],
                valeur=v,
                jour=j,
                normale=n,
                etat=etat,
                source=sources[t],
                points=[dict(jour=k, valeur=series[t][k]) for k in sorted(series[t])],
            )
        )
    alerte = alerte_json(derniere_alerte(db, pid))
    if alerte and alerte["statut"] == "rejetee" and u["role"] == "patient":
        alerte["message"] = None  # le motif du rejet reste entre médecins
    if alerte:  # le patient sait si son médecin est prévenu, et s'il a vu
        n = db.execute(
            "SELECT MIN(du) du, MAX(vue) vue FROM notifications WHERE utilisateur_id=? AND cle LIKE ?",
            (p["medecin_id"], f"alerte:{alerte['id']}:%"),
        ).fetchone()
        alerte.update(prevenu=n["du"], vue=n["vue"])
    return dict(
        id=pid,
        prenom=p["prenom"],
        nom=p["nom"],
        age=p["age"],
        antecedents=p["antecedents"],
        consentement=bool(p["consentement"]),
        consentement_date=p["consentement_date"],
        compte_actif=p["utilisateur_id"] is not None,
        parametres=parametres,
        alerte=alerte,
        conseils=conseils.conseiller(parametres, p["antecedents"], alerte),
        signalements=[
            dict(r)
            for r in db.execute(
                "SELECT id, texte, quand, reponse, reponse_quand FROM signalements WHERE patient_id=? AND quand>? ORDER BY id DESC LIMIT 5",
                (pid, datetime.fromtimestamp(time.time() - 7 * 86400, timezone.utc).isoformat()),
            )
        ],
    )


# ---------- Mesures et alertes ----------
class Mesure(BaseModel):
    """Une mesure saisie. Les types possibles sont limités à cinq."""

    type: Literal["frequence_cardiaque", "poids", "oxygene", "tension", "temperature"]
    valeur: float


def enregistrer(db, p, valeurs: dict[str, float], source, jour: str):
    """Enregistre les mesures puis relance le jumeau. Le simulateur et le patient passent tous deux par ici."""
    for t, v in valeurs.items():
        bas, haut = detection.PARAMETRES[t]["limites"]
        if not bas <= v <= haut:
            raise HTTPException(422, f"{detection.PARAMETRES[t]['nom']} : valeur impossible, vérifiez la saisie.")
    with transaction(db):
        for t, v in valeurs.items():
            db.execute(
                "INSERT INTO mesures(patient_id,type,valeur,source,jour,horodatage) VALUES(?,?,?,?,?,?)",
                (p["id"], t, v, source if isinstance(source, str) else source[t], jour, maintenant()),
            )
        nouvelle = actualiser_alerte(db, p["id"], jour)
        notifications.annuler(db, p["id"], ["rappel", "silence"])
        if nouvelle:
            a = derniere_alerte(db, p["id"])
            notifications.alerte(db, p, a, json.loads(a["details"]))
    prevenir(p, "alerte" if nouvelle else "mesure")
    return nouvelle


def actualiser_alerte(db, pid, jour) -> bool:
    """Analyse le jour donné, puis crée ou complète l'alerte. Renvoie True s'il faut prévenir quelqu'un."""
    series = lire_series(db, pid)
    analyse = detection.analyser(series)
    etat = next((a for a in analyse["jours"] if a["jour"] == jour), None)
    if not etat or etat["niveau"] == "normal":
        return False  # une alerte ouverte le reste : seul le médecin la ferme
    details = json.dumps(
        dict(parametres=detection.expliquer(series, analyse, jour), raisons=etat["raisons"], rarete=etat["rarete"]),
        ensure_ascii=False,
    )
    a = derniere_alerte(db, pid)
    if a and a["statut"] == "ouverte":
        niveau = "urgent" if "urgent" in (a["niveau"], etat["niveau"]) else "alerte"
        db.execute("UPDATE alertes SET details=?, niveau=? WHERE id=?", (details, niveau, a["id"]))
        return niveau != a["niveau"]
    if a and a["statut"] in ("validee", "rejetee"):
        # Déjà traitée : on ne relance que si la situation s'est aggravée.
        avant = {x["type"] for x in json.loads(a["details"])["parametres"]}
        apres = {x["type"] for x in json.loads(details)["parametres"]}
        if apres <= avant and not (etat["niveau"] == "urgent" and a["niveau"] != "urgent"):
            return False
    db.execute(
        "INSERT INTO alertes(patient_id,jour,niveau,details) VALUES(?,?,?,?)", (pid, jour, etat["niveau"], details)
    )
    return True


def dernier_jour(db, pid) -> str | None:
    """Date de la dernière mesure."""
    return db.execute("SELECT MAX(jour) j FROM mesures WHERE patient_id=?", (pid,)).fetchone()["j"]


@app.post("/api/patients/{pid}/mesures", status_code=201)
def ajouter_mesures(pid: int, mesures: list[Mesure], u=Depends(role("patient", "medecin")), db=Depends(get_db)):
    """Le patient saisit chez lui, le médecin en consultation avec ses appareils. La source est toujours gardée."""
    p = acces_patient(db, u, pid, "ajout de mesures", exiger_accord=True)
    if not mesures:
        raise HTTPException(422, "Saisissez au moins une mesure.")
    jour = date.today().isoformat()
    source = "saisie du médecin" if u["role"] == "medecin" else "saisie du patient"
    nouvelle = enregistrer(db, p, {m.type: m.valeur for m in mesures}, source, jour)
    if u["role"] == "medecin":
        journaliser(db, u["id"], "ajout de mesures", pid)
        notifications.vues(db, u["id"], pid)  # il vient de les saisir lui-même : inutile de le faire sonner
    return dict(nouvelle_alerte=nouvelle)


class Texte(BaseModel):
    """Un texte court écrit par le patient ou le médecin."""

    texte: str = Field(min_length=1, max_length=500)


class Decision(BaseModel):
    """Le médecin valide ou rejette, toujours avec un message ou un motif."""

    decision: Literal["validee", "rejetee"]
    message: str = Field(min_length=1, max_length=1000)


def lire_alerte(db, aid):
    """L'alerte et son patient. -1 si elle n'existe pas : l'accès sera alors refusé."""
    a = db.execute("SELECT * FROM alertes WHERE id=?", (aid,)).fetchone()
    return a, (a["patient_id"] if a else -1)


@app.post("/api/alertes/{aid}/reponse")
def repondre(aid: int, t: Texte, u=Depends(role("patient")), db=Depends(get_db)):
    """La réponse du patient à la question de MedTwin."""
    a, pid = lire_alerte(db, aid)
    p = acces_patient(db, u, pid, "réponse à une alerte", exiger_accord=True)
    # La réponse ajoute du contexte. Elle ne change jamais le statut : le médecin décide.
    n = db.execute(
        "UPDATE alertes SET reponse=?, reponse_date=? WHERE id=? AND statut='ouverte'", (t.texte, maintenant(), aid)
    ).rowcount
    if not n:
        raise HTTPException(409, "Cette alerte est déjà traitée.")
    notifications.reponse(db, p, aid, t.texte)
    prevenir(p, "reponse")
    return dict(ok=True)


@app.post("/api/alertes/{aid}/decision")
def decider(aid: int, d: Decision, u=Depends(role("medecin")), db=Depends(get_db)):
    """La décision revient toujours au médecin. Elle est enregistrée et le patient est prévenu."""
    a, pid = lire_alerte(db, aid)
    p = acces_patient(db, u, pid, "décision", exiger_accord=True)
    n = db.execute(
        "UPDATE alertes SET statut=?, message=?, decision_date=? WHERE id=? AND statut='ouverte'",
        (d.decision, d.message, maintenant(), aid),
    ).rowcount
    if not n:
        raise HTTPException(409, "Cette alerte est déjà traitée.")
    if d.decision == "validee":  # ce message répond aussi à ce que le patient avait écrit
        db.execute(
            "UPDATE signalements SET reponse=?, reponse_quand=? WHERE patient_id=? AND reponse IS NULL",
            (d.message, maintenant(), pid),
        )
    journaliser(db, u["id"], "alerte validée" if d.decision == "validee" else "alerte rejetée", pid)
    notifications.decision(db, p, aid, d.decision == "validee", d.message, a["niveau"] == "urgent")
    prevenir(p, "decision")
    return dict(ok=True)


# ---------- Notifications ----------
class Vues(BaseModel):
    """Ce que la personne vient de voir."""

    patient_id: int | None = None
    types: list[str] | None = Field(None, max_length=10)


class Telephone(BaseModel):
    """Ce que le téléphone confirme avoir affiché ou retiré."""

    recues: list[int] = Field(default=[], max_length=100)
    retirees: list[int] = Field(default=[], max_length=100)


class Garde(BaseModel):
    """Interrupteur « Je suis de garde »."""

    active: bool


@app.get("/api/notifications")
def mes_notifications(u=Depends(utilisateur), db=Depends(get_db)):
    """Les notifications de la personne connectée."""
    return dict(
        garde=bool(u["garde"]),
        ouverture=notifications.OUVERTURE,
        fermeture=notifications.FERMETURE,
        liste=notifications.liste(db, u["id"]),
    )


@app.post("/api/notifications/vues")
def marquer_vues(v: Vues, u=Depends(utilisateur), db=Depends(get_db)):
    """Marque comme vu, et dit au patient que son médecin regarde."""
    n = notifications.vues(db, u["id"], v.patient_id, v.types)
    if n and v.patient_id and u["role"] == "medecin":
        p = db.execute("SELECT * FROM patients WHERE id=? AND medecin_id=?", (v.patient_id, u["id"])).fetchone()
        if p:
            prevenir(p, "vue")
    return dict(vues=n)


@app.post("/api/notifications/garde")
def changer_garde(g: Garde, u=Depends(role("medecin")), db=Depends(get_db)):
    """De garde : tout arrive tout de suite, même la nuit. Ce qui attendait 7 h part aussi."""
    db.execute("UPDATE utilisateurs SET garde=? WHERE id=?", (int(g.active), u["id"]))
    if g.active:
        db.execute(
            "UPDATE notifications SET du=? WHERE utilisateur_id=? AND du>? AND priorite='important'",
            (time.time(), u["id"], time.time()),
        )
    return dict(garde=g.active)


@app.post("/api/notifications/telephone")
async def telephone(c: Telephone, requete: Request):
    """Le téléphone attend ici jusqu'à 25 secondes : la réponse part dès qu'il y a du nouveau."""
    db = ouvrir()
    try:
        u = utilisateur_du_jeton(db, requete.cookies.get(COOKIE))
        if not u:
            raise HTTPException(401, "Connectez-vous pour continuer.")
        notifications.confirmer(db, u["id"], c.recues, c.retirees)
        for _ in range(25):
            r = notifications.pour_telephone(db, u["id"])
            if r["notifications"] or r["retirer"] or await requete.is_disconnected():
                return r
            await asyncio.sleep(1)
        return r
    finally:
        db.close()


# ---------- Accord du patient et journal ----------
class Accord(BaseModel):
    """Le patient donne ou retire son accord."""

    accord: bool


@app.post("/api/patients/{pid}/consentement")
def consentement(pid: int, c: Accord, u=Depends(role("patient")), db=Depends(get_db)):
    """L'accord du patient commande tout : sans lui, aucune collecte et aucune alerte."""
    p = acces_patient(db, u, pid, "consentement")
    with transaction(db):
        db.execute(
            "UPDATE patients SET consentement=?, consentement_date=? WHERE id=?", (int(c.accord), maintenant(), pid)
        )
        db.execute(
            "INSERT INTO consentements(patient_id,accord,quand) VALUES(?,?,?)", (pid, int(c.accord), maintenant())
        )
        if not c.accord:  # la collecte et les alertes s'arrêtent, l'historique reste en lecture seule
            db.execute("UPDATE alertes SET statut='arretee' WHERE patient_id=? AND statut='ouverte'", (pid,))
            notifications.annuler(db, pid)
        journaliser(db, u["id"], "accord donné" if c.accord else "accord retiré", pid)
    prevenir(p, "consentement")
    return dict(consentement=c.accord)


@app.get("/api/patients/{pid}/journal")
def journal(pid: int, u=Depends(utilisateur), db=Depends(get_db)):
    """Qui a ouvert ce dossier, et qui a essayé sans en avoir le droit."""
    acces_patient(db, u, pid, "lecture du journal")
    return [
        dict(r)
        for r in db.execute(
            "SELECT j.quand, j.action, j.autorise, COALESCE(u.role,'inconnu') role FROM journal j "
            "LEFT JOIN utilisateurs u ON u.id=j.utilisateur_id WHERE j.patient_id=? ORDER BY j.id DESC LIMIT 50",
            (pid,),
        )
    ]


# ---------- Rapport du patient et changement de médecin ----------
def nom_du_medecin(db, p) -> str:
    """Le médecin qui suit ce patient en ce moment."""
    return db.execute("SELECT nom FROM utilisateurs WHERE id=?", (p["medecin_id"],)).fetchone()["nom"]


@app.get("/api/patients/{pid}/rapport")
def telecharger_rapport(pid: int, u=Depends(role("patient")), db=Depends(get_db)):
    """Le PDF que le patient garde ou donne à un autre médecin. Il reste possible sans accord : ce sont ses données."""
    p = acces_patient(db, u, pid, "rapport téléchargé")
    alertes = []
    for a in db.execute("SELECT * FROM alertes WHERE patient_id=? ORDER BY id DESC LIMIT 5", (pid,)).fetchall():
        alertes.append({**dict(a), "parametres": json.loads(a["details"])["parametres"]})
    contenu = rapport.creer(dossier(pid, u, db), nom_du_medecin(db, p), alertes)
    journaliser(db, u["id"], "rapport téléchargé", pid)
    return Response(
        contenu,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="Rapport_MedTwin_{date.today().isoformat()}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/patients/{pid}/transfert")
def etat_transfert(pid: int, u=Depends(role("patient")), db=Depends(get_db)):
    """Le médecin actuel, et l'heure de fin du code en cours s'il y en a un."""
    p = acces_patient(db, u, pid, "changement de médecin")
    x = db.execute("SELECT expire FROM transferts WHERE patient_id=? AND expire>?", (pid, time.time())).fetchone()
    return dict(medecin=nom_du_medecin(db, p), expire=x["expire"] if x else None)


@app.post("/api/patients/{pid}/transfert", status_code=201)
def preparer_transfert(pid: int, u=Depends(role("patient")), db=Depends(get_db)):
    """Seul le patient peut lancer un changement de médecin. Rien ne change tant que le code n'est pas utilisé."""
    acces_patient(db, u, pid, "changement de médecin", exiger_accord=True)
    with transaction(db):
        code = creer_transfert(db, pid)
        journaliser(db, u["id"], "code de changement de médecin créé", pid)
    return dict(code=code, expire=time.time() + 24 * 3600)


@app.post("/api/patients/{pid}/transfert/annuler")
def annuler_transfert(pid: int, u=Depends(role("patient")), db=Depends(get_db)):
    """Le patient change d'avis : le code ne marche plus."""
    acces_patient(db, u, pid, "changement de médecin")
    db.execute("DELETE FROM transferts WHERE patient_id=?", (pid,))
    journaliser(db, u["id"], "changement de médecin annulé", pid)
    return dict(ok=True)


@app.post("/api/transferts")
def recevoir_patient(c: Code, requete: Request, u=Depends(role("medecin")), db=Depends(get_db)):
    """Le nouveau médecin saisit le code du patient : il reçoit le dossier, l'ancien médecin perd l'accès."""
    ip = verifier_essais(requete)
    with transaction(db):
        x = db.execute(
            "SELECT p.* FROM transferts t JOIN patients p ON p.id=t.patient_id WHERE t.code_hash=? AND t.expire>?",
            (empreinte(c.code.upper()), time.time()),
        ).fetchone()
        if x and x["medecin_id"] == u["id"]:
            raise HTTPException(409, "Vous suivez déjà ce patient.")
        if x and x["consentement"]:
            ancien = nom_du_medecin(db, x)
            db.execute("UPDATE patients SET medecin_id=? WHERE id=?", (u["id"], x["id"]))
            db.execute("DELETE FROM transferts WHERE patient_id=?", (x["id"],))
            p = db.execute("SELECT * FROM patients WHERE id=?", (x["id"],)).fetchone()
            journaliser(db, u["id"], f"dossier repris par {u['nom']}", p["id"])
            notifications.changement(db, x, p, ancien, u["nom"])
            a = derniere_alerte(db, p["id"])
            if a and a["statut"] == "ouverte":  # une alerte en cours ne se perd pas pendant le changement
                notifications.alerte(db, p, a, json.loads(a["details"]))
    if not x or not x["consentement"]:
        essais_code[ip].append(time.time())
        raise HTTPException(400, "Code invalide, expiré ou déjà utilisé.")
    prevenir({**dict(x), "utilisateur_id": None}, "depart")  # l'ancien médecin ferme le dossier
    prevenir(p, "transfert")
    return dict(id=p["id"], prenom=p["prenom"], nom=p["nom"])


# ---------- Formation et assistant ----------
class Geste(BaseModel):
    """Une décision de l'étudiant, un jour donné."""

    jour: int = Field(ge=0, le=formation.DUREE)
    action: Literal["interroger", "examiner", "traiter", "alleger", "boire", "infection", "secours", "surveiller"]


class Partie(BaseModel):
    """Le jour affiché et toutes les décisions prises jusque-là."""

    jour: int = Field(ge=0, le=formation.DUREE)
    decisions: list[Geste] = Field(default=[], max_length=60)


apprenant = role("etudiant")  # espace séparé : le médecin n'y a pas accès


def parcours(db, u):
    """Les patients terminés par cet étudiant, du plus ancien au plus récent."""
    lignes = db.execute(
        "SELECT cause, fini, reussi FROM formation WHERE utilisateur_id=? AND fini IS NOT NULL ORDER BY fini, id",
        (u["id"],),
    ).fetchall()
    return lignes, datetime.now(timezone.utc)


@app.get("/api/formation/progression")
def progression(u=Depends(apprenant), db=Depends(get_db)):
    """Ce que l'étudiant maîtrise déjà."""
    return formation.progression(*parcours(db, u))


@app.post("/api/formation/patients")
def patient_suivant(u=Depends(apprenant), db=Depends(get_db)):
    """Reprend le patient en cours, ou en crée un nouveau selon les points à retravailler."""
    with transaction(db):
        x = db.execute(
            "SELECT id FROM formation WHERE utilisateur_id=? AND fini IS NULL ORDER BY id LIMIT 1", (u["id"],)
        ).fetchone()
        if x:
            return dict(id=x["id"])
        cause, niveau = formation.choisir(*parcours(db, u))
        return dict(
            id=db.execute(
                "INSERT INTO formation(utilisateur_id,graine,cause,niveau) VALUES(?,?,?,?)",
                (u["id"], secrets.randbelow(10**9), cause, niveau),
            ).lastrowid
        )


@app.post("/api/formation/patients/{i}")
def simuler(i: int, s: Partie, u=Depends(apprenant), db=Depends(get_db)):
    """Recalcule le patient fictif selon les décisions prises."""
    x = db.execute("SELECT * FROM formation WHERE id=? AND utilisateur_id=?", (i, u["id"])).fetchone()
    if not x:
        raise HTTPException(404, "Patient introuvable.")
    r = formation.simuler(x["graine"], x["cause"], x["niveau"], s.jour, [(d.jour, d.action) for d in s.decisions])
    if r["fini"] and not x["fini"]:  # seul le premier essai compte dans la progression
        db.execute(
            "UPDATE formation SET fini=?, reussi=? WHERE id=? AND fini IS NULL",
            (maintenant(), int(r["bilan"]["reussi"]), i),
        )
    return r


@app.post("/api/assistant")
def demander(t: Texte, u=Depends(role("patient")), db=Depends(get_db)):
    """La question n'est ni enregistrée, ni envoyée ailleurs."""
    p = db.execute("SELECT id FROM patients WHERE utilisateur_id=?", (u["id"],)).fetchone()
    return assistant.repondre(t.texte, dossier(p["id"], u, db))


@app.post("/api/signalements", status_code=201)
def signaler(t: Texte, u=Depends(role("patient")), db=Depends(get_db)):
    """Le patient transmet lui-même ses mots à son médecin."""
    p = db.execute("SELECT id FROM patients WHERE utilisateur_id=?", (u["id"],)).fetchone()
    p = acces_patient(db, u, p["id"], "message au médecin", exiger_accord=True)
    recents = db.execute(
        "SELECT COUNT(*) n FROM signalements WHERE patient_id=? AND quand>?",
        (p["id"], datetime.fromtimestamp(time.time() - 3600, timezone.utc).isoformat()),
    ).fetchone()["n"]
    if recents >= 10:
        raise HTTPException(429, "Vous avez envoyé beaucoup de messages. Si c'est grave, appelez le 190.")
    with transaction(db):
        sid = db.execute(
            "INSERT INTO signalements(patient_id,texte,quand) VALUES(?,?,?)", (p["id"], t.texte.strip(), maintenant())
        ).lastrowid
        journaliser(db, u["id"], "message au médecin", p["id"])
        notifications.signalement(db, p, sid, t.texte.strip(), assistant.grave(t.texte))
    prevenir(p, "signalement")
    return dict(ok=True)


@app.post("/api/signalements/{sid}/reponse")
def repondre_signalement(sid: int, t: Texte, u=Depends(role("medecin")), db=Depends(get_db)):
    """Le médecin répond au message du patient."""
    x = db.execute("SELECT * FROM signalements WHERE id=?", (sid,)).fetchone()
    p = acces_patient(db, u, x["patient_id"] if x else -1, "réponse à un message", exiger_accord=True)
    n = db.execute(
        "UPDATE signalements SET reponse=?, reponse_quand=? WHERE id=? AND reponse IS NULL",
        (t.texte.strip(), maintenant(), sid),
    ).rowcount
    if not n:
        raise HTTPException(409, "Vous avez déjà répondu à ce message.")
    journaliser(db, u["id"], "réponse à un message", p["id"])
    notifications.reponse_medecin(db, p, sid, t.texte.strip(), assistant.grave(x["texte"]))
    prevenir(p, "message")
    return dict(ok=True)


# ---------- Simulateur, réservé aux tests (désactivé par défaut) ----------
def simulateur_actif() -> bool:
    """Le simulateur n'existe que si on l'a demandé au lancement."""
    return os.environ.get("MEDTWIN_SIMULATEUR") == "1"


class Avance(BaseModel):
    """Nombre de jours à simuler."""

    scenario: Literal["stable", "degradation"]


@app.post("/api/demo/patients/{pid}/jour")
def jour_suivant(pid: int, s: Avance, u=Depends(role("medecin")), db=Depends(get_db)):
    """Ajoute un jour simulé. Sert aux tests automatiques, l'interface ne l'utilise pas."""
    if not simulateur_actif():
        raise HTTPException(404, "Indisponible.")
    p = acces_patient(db, u, pid, "simulation", exiger_accord=True)
    series = lire_series(db, pid)
    dernier = dernier_jour(db, pid)
    premier = db.execute("SELECT MIN(jour) j FROM mesures WHERE patient_id=?", (pid,)).fetchone()["j"]
    # Le scénario suit les dates du patient. Un nouveau patient commence aujourd'hui.
    debut = date.fromisoformat(premier) if premier else date.today()
    i = (date.fromisoformat(dernier) - debut).days + 1 if dernier else 0
    jour = simulateur.jour_iso(i, debut)
    if p["prenom"] == "Salah" and s.scenario == "degradation" and simulateur.JOURS_AVANT_DERIVE <= i < 14:
        valeurs = {t: v[i] for t, v in simulateur.SALAH.items()}
    else:
        base = {
            t: (detection.normale([series[t][k] for k in sorted(series[t])], t) or dict(mediane=simulateur.BASE[t]))[
                "mediane"
            ]
            if t in series
            else simulateur.BASE[t]
            for t in simulateur.BASE
        }
        a = derniere_alerte(db, pid)
        debut = date.fromisoformat(a["jour"]) if a else date.fromisoformat(jour)
        derive = max(1, (date.fromisoformat(jour) - debut).days + 1) if s.scenario == "degradation" else 0
        valeurs = simulateur.valeurs_du_jour(base, i, derive, pid)
    return dict(jour=jour, nouvelle_alerte=enregistrer(db, p, valeurs, simulateur.SOURCES, jour))


# Une fois React compilé, tout est servi sur un seul port.
_dist = Path(__file__).parent.parent.parent / "frontend" / "dist"
if _dist.exists():
    from fastapi.responses import FileResponse

    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{chemin:path}", include_in_schema=False)
    def page(chemin: str):
        """Toute autre adresse affiche l'application web."""
        if chemin.startswith("api/"):
            raise HTTPException(404, "Introuvable.")
        return FileResponse(_dist / "index.html")
