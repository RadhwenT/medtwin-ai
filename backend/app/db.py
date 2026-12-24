"""Base SQLite : une connexion par requête, chaque écriture est validée aussitôt."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateurs(
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, mdp_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','medecin','patient','etudiant')),
  nom TEXT NOT NULL, echecs INTEGER NOT NULL DEFAULT 0, bloque_jusqua REAL NOT NULL DEFAULT 0,
  etat TEXT NOT NULL DEFAULT 'actif', reference TEXT NOT NULL DEFAULT '', garde INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  jeton_hash TEXT PRIMARY KEY, utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id), expire REAL NOT NULL);
CREATE TABLE IF NOT EXISTS patients(
  id INTEGER PRIMARY KEY, medecin_id INTEGER NOT NULL REFERENCES utilisateurs(id),
  utilisateur_id INTEGER UNIQUE REFERENCES utilisateurs(id),
  prenom TEXT NOT NULL, nom TEXT NOT NULL, age INTEGER NOT NULL, antecedents TEXT NOT NULL DEFAULT '',
  consentement INTEGER NOT NULL DEFAULT 0, consentement_date TEXT);
CREATE TABLE IF NOT EXISTS consentements(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id), accord INTEGER NOT NULL, quand TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invitations(
  code_hash TEXT PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
  expire REAL NOT NULL, utilisee INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS mesures(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id), type TEXT NOT NULL,
  valeur REAL NOT NULL, source TEXT NOT NULL, jour TEXT NOT NULL, horodatage TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS mesures_patient ON mesures(patient_id, type, jour);
CREATE TABLE IF NOT EXISTS alertes(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id), jour TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'ouverte' CHECK(statut IN ('ouverte','validee','rejetee','arretee')),
  niveau TEXT NOT NULL, details TEXT NOT NULL, reponse TEXT, reponse_date TEXT,
  message TEXT, decision_date TEXT);
CREATE TABLE IF NOT EXISTS journal(
  id INTEGER PRIMARY KEY, quand TEXT NOT NULL, utilisateur_id INTEGER, action TEXT NOT NULL,
  patient_id INTEGER, autorise INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS formation(
  id INTEGER PRIMARY KEY, utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
  graine INTEGER NOT NULL, cause TEXT NOT NULL, niveau INTEGER NOT NULL, fini TEXT, reussi INTEGER);
CREATE TABLE IF NOT EXISTS invitations_personnel(
  code_hash TEXT PRIMARY KEY, utilisateur_id INTEGER UNIQUE NOT NULL REFERENCES utilisateurs(id), expire REAL NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY, utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id), cle TEXT NOT NULL,
  type TEXT NOT NULL, priorite TEXT NOT NULL CHECK(priorite IN ('urgent','important','info')),
  titre TEXT NOT NULL, corps TEXT NOT NULL, public TEXT NOT NULL, lien TEXT NOT NULL, patient_id INTEGER,
  cree REAL NOT NULL, du REAL NOT NULL, tel REAL, vue REAL, relances INTEGER NOT NULL DEFAULT 0,
  annoncee INTEGER NOT NULL DEFAULT 0, retiree INTEGER NOT NULL DEFAULT 0, annulee INTEGER NOT NULL DEFAULT 0,
  UNIQUE(utilisateur_id, cle));
CREATE TABLE IF NOT EXISTS signalements(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id), texte TEXT NOT NULL, quand TEXT NOT NULL,
  reponse TEXT, reponse_quand TEXT);
CREATE TABLE IF NOT EXISTS transferts(
  code_hash TEXT PRIMARY KEY, patient_id INTEGER UNIQUE NOT NULL REFERENCES patients(id), expire REAL NOT NULL);
CREATE INDEX IF NOT EXISTS formation_etudiant ON formation(utilisateur_id, id);
"""


def chemin() -> str:
    """Emplacement de la base, modifiable pour les tests."""
    return os.environ.get("MEDTWIN_DB", str(Path(__file__).parent.parent / "medtwin.db"))


def ouvrir() -> sqlite3.Connection:
    """Une connexion à la base, avec les liens entre tables vérifiés."""
    db = sqlite3.connect(chemin(), isolation_level=None, check_same_thread=False, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def creer_tables() -> None:
    """Crée ce qui manque. Sans effet si tout existe déjà."""
    db = ouvrir()
    db.executescript(SCHEMA)
    colonnes = {c["name"] for c in db.execute("PRAGMA table_info(utilisateurs)")}
    # Base créée avant l'ajout de ces colonnes : on la complète sans rien perdre.
    for nom, definition in (
        ("etat", "TEXT NOT NULL DEFAULT 'actif'"),
        ("reference", "TEXT NOT NULL DEFAULT ''"),
        ("garde", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if nom not in colonnes:
            db.execute(f"ALTER TABLE utilisateurs ADD COLUMN {nom} {definition}")
    db.close()


@contextmanager
def transaction(db: sqlite3.Connection):
    """Tout réussit, ou rien n'est enregistré."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def maintenant() -> str:
    """Heure universelle, enregistrée partout de la même façon."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
