"""Mots de passe, sessions, invitations et contrôle d'accès."""

import hashlib
import secrets
import sqlite3
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import Cookie, Depends, HTTPException

from .db import maintenant, ouvrir

COOKIE = "medtwin_session"
DUREE_SESSION = 12 * 3600
MAX_ECHECS, DUREE_BLOCAGE = 5, 5 * 60
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # sans 0/O ni 1/I/L

_argon = PasswordHasher()
_HASH_LEURRE = _argon.hash("compte-inexistant")


def hacher(mdp: str) -> str:
    """Empreinte argon2 : le mot de passe lui-même n'est jamais enregistré."""
    return _argon.hash(mdp)


def empreinte(secret: str) -> str:
    """Jetons et codes sont stockés hachés : lire la base ne suffit pas pour se connecter."""
    return hashlib.sha256(secret.encode()).hexdigest()


def get_db():
    """Une connexion à la base par requête, toujours refermée."""
    db = ouvrir()
    try:
        yield db
    finally:
        db.close()


def journaliser(db, utilisateur_id, action, patient_id=None, autorise=True):
    """Note qui fait quoi, sur quel dossier, et si c'était permis."""
    db.execute(
        "INSERT INTO journal(quand,utilisateur_id,action,patient_id,autorise) VALUES(?,?,?,?,?)",
        (maintenant(), utilisateur_id, action, patient_id, int(autorise)),
    )


def verifier_identifiants(db, email: str, mdp: str) -> sqlite3.Row:
    """Vérifie le mot de passe et bloque un moment après plusieurs échecs."""
    u = db.execute("SELECT * FROM utilisateurs WHERE email=?", (email.strip().lower(),)).fetchone()
    if u and u["bloque_jusqua"] > time.time():
        raise HTTPException(429, "Trop d'essais. Réessayez dans quelques minutes.")
    try:
        # On calcule toujours un hachage, pour ne pas révéler si l'e-mail existe.
        _argon.verify(u["mdp_hash"] if u else _HASH_LEURRE, mdp)
        valide = u is not None
    except (VerificationError, InvalidHashError):
        valide = False
    if not valide:
        if u:
            echecs = u["echecs"] + 1
            bloque = echecs >= MAX_ECHECS
            db.execute(
                "UPDATE utilisateurs SET echecs=?, bloque_jusqua=? WHERE id=?",
                (0 if bloque else echecs, time.time() + DUREE_BLOCAGE if bloque else 0, u["id"]),
            )
            journaliser(db, u["id"], "connexion", autorise=False)
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    if u["etat"] != "actif":
        journaliser(db, u["id"], "connexion à un compte désactivé", autorise=False)
        raise HTTPException(403, "Ce compte est désactivé. Contactez votre administrateur.")
    db.execute("UPDATE utilisateurs SET echecs=0, bloque_jusqua=0 WHERE id=?", (u["id"],))
    return u


def ouvrir_session(db, utilisateur_id: int) -> str:
    """Crée une session. La base ne garde que l'empreinte du jeton."""
    jeton = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expire<?", (time.time(),))
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (empreinte(jeton), utilisateur_id, time.time() + DUREE_SESSION))
    return jeton


def utilisateur_du_jeton(db, jeton: str | None):
    """La personne à qui appartient ce jeton, si la session est encore valable."""
    if not jeton:
        return None
    return db.execute(
        "SELECT u.* FROM sessions s JOIN utilisateurs u ON u.id=s.utilisateur_id WHERE s.jeton_hash=? AND s.expire>? AND u.etat='actif'",
        (empreinte(jeton), time.time()),
    ).fetchone()


def utilisateur(db=Depends(get_db), medtwin_session: str | None = Cookie(None)):
    """La personne connectée, ou une erreur 401."""
    u = utilisateur_du_jeton(db, medtwin_session)
    if not u:
        raise HTTPException(401, "Connectez-vous pour continuer.")
    return u


def role(*roles):
    """Vérification n° 1 : le rôle."""

    def controle(u=Depends(utilisateur), db=Depends(get_db)):
        """Refuse la requête si le rôle n'est pas le bon."""
        if u["role"] not in roles:
            journaliser(db, u["id"], "rôle insuffisant", autorise=False)
            raise HTTPException(403, "Accès refusé.")
        return u

    return controle


def acces_patient(db, u, patient_id: int, action: str, exiger_accord=False) -> sqlite3.Row:
    """Vérification n° 2 : le lien avec ce patient. Vérification n° 3 : son consentement."""
    p = db.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()
    lie = p is not None and (
        (u["role"] == "medecin" and p["medecin_id"] == u["id"])
        or (u["role"] == "patient" and p["utilisateur_id"] == u["id"])
    )
    if not lie:  # même réponse si le dossier n'existe pas : on ne révèle rien
        journaliser(db, u["id"], action, patient_id, autorise=False)
        raise HTTPException(403, "Accès refusé.")
    if exiger_accord and not p["consentement"]:
        journaliser(db, u["id"], action + " sans accord", patient_id, autorise=False)
        raise HTTPException(409, "Le patient n'a pas donné son accord, ou l'a retiré.")
    return p


def nouveau_code() -> str:
    """Code de 6 caractères, tiré au hasard, sans lettres qui se confondent."""
    return "".join(secrets.choice(ALPHABET) for _ in range(6))


def inviter_personnel(db, utilisateur_id: int) -> str:
    """Un seul code valable à la fois. L'administrateur ne connaît jamais le mot de passe."""
    code = nouveau_code()
    db.execute(
        "INSERT INTO invitations_personnel VALUES(?,?,?) ON CONFLICT(utilisateur_id) DO UPDATE SET code_hash=excluded.code_hash, expire=excluded.expire",
        (empreinte(code), utilisateur_id, time.time() + 24 * 3600),
    )
    return code


def creer_invitation(db, patient_id: int) -> str:
    """Code d'invitation d'un patient. L'ancien ne marche plus."""
    code = nouveau_code()
    db.execute("DELETE FROM invitations WHERE patient_id=? AND utilisee=0", (patient_id,))
    db.execute(
        "INSERT INTO invitations(code_hash,patient_id,expire) VALUES(?,?,?)",
        (empreinte(code), patient_id, time.time() + 24 * 3600),
    )
    return code


def creer_transfert(db, patient_id: int) -> str:
    """Code que le patient donne à son nouveau médecin. Un seul à la fois, valable 24 heures."""
    code = nouveau_code()
    db.execute("DELETE FROM transferts WHERE patient_id=? OR expire<?", (patient_id, time.time()))
    db.execute("INSERT INTO transferts VALUES(?,?,?)", (empreinte(code), patient_id, time.time() + 24 * 3600))
    return code
