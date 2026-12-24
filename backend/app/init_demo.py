"""Recrée la base de démo : python -m app.init_demo"""

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from . import simulateur
from .db import chemin, creer_tables, ouvrir, transaction
from .main import actualiser_alerte
from .securite import hacher

MOT_DE_PASSE = "MedTwin-demo-2026"  # comptes fictifs, uniquement pour la démo locale

GRAINE_DEMO = 5
AUTRES_PATIENTS = [
    ("Amine", "Gharbi", 57, "Diabète de type 2, hypertension.", 72.0, 88.0),
    ("Mariem", "Chaabane", 39, "Asthme.", 76.0, 61.0),
    ("Sonia", "Mabrouk", 66, "Insuffisance cardiaque.", 68.0, 70.0),
    ("Youssef", "Hamdi", 51, "Tabac, cholestérol.", 74.0, 81.0),
    ("Zohra", "Belhadj", 74, "Hypertension.", 66.0, 67.0),
]
ENTRAINEMENT = [
    (35, "stress", 0),
    (34, "retention", 0),
    (32, "infection", 1),
    (28, "stress", 1),
    (27, "deshydratation", 0),
    (22, "infection", 1),
    (21, "stress", 1),
    (17, "oubli", 0),
    (14, "infection", 1),
    (13, "capteur", 0),
    (9, "stress", 1),
    (6, "deshydratation", 1),
    (5, "oubli", 1),
    (2, "surdosage", 0),
]


def a_l_heure(jour: str, h: int, m: int = 0) -> str:
    """Heure locale du PC, enregistrée en temps universel comme le reste."""
    return datetime.combine(date.fromisoformat(jour), time(h, m)).astimezone(timezone.utc).isoformat(timespec="seconds")


def remplir(debut: date | None = None, jours_salah: int | None = None):
    """Efface la base de démo et la reconstruit, patients et historique compris."""
    debut = debut or simulateur.debut_demo()
    for suffixe in ("", "-wal", "-shm", "-journal"):
        Path(chemin() + suffixe).unlink(missing_ok=True)
    creer_tables()
    db, h = ouvrir(), hacher(MOT_DE_PASSE)
    with transaction(db):

        def compte(email, role, nom):
            """Crée un compte de démo et renvoie son numéro."""
            return db.execute(
                "INSERT INTO utilisateurs(email,mdp_hash,role,nom) VALUES(?,?,?,?)", (email, h, role, nom)
            ).lastrowid

        compte("admin@medtwin.test", "admin", "Administrateur")
        etudiant = compte("etudiant@medtwin.test", "etudiant", "Étudiant démo")
        # Cinq semaines d'entraînement fictif, puis un patient prêt pour la présentation.
        for n, (il_y_a, cause, reussi) in enumerate(ENTRAINEMENT):
            jour = (date.today() - timedelta(days=il_y_a)).isoformat()
            db.execute(
                "INSERT INTO formation(utilisateur_id,graine,cause,niveau,fini,reussi) VALUES(?,?,?,1,?,?)",
                (etudiant, n, cause, a_l_heure(jour, 18, n), reussi),
            )
        db.execute(
            "INSERT INTO formation(utilisateur_id,graine,cause,niveau) VALUES(?,?,'retention',1)",
            (etudiant, GRAINE_DEMO),
        )
        medecin = compte("medecin@medtwin.test", "medecin", "Dr Démo")
        autre = compte("medecin2@medtwin.test", "medecin", "Dr Autre")
        db.execute("UPDATE utilisateurs SET garde=1 WHERE id=?", (medecin,))  # la démo marche à toute heure
        for uid, reference in (
            (etudiant, "Groupe démo"),
            (medecin, "DEMO-001"),
            (autre, "DEMO-002"),
        ):  # numéros fictifs
            db.execute("UPDATE utilisateurs SET reference=? WHERE id=?", (reference, uid))

        def patient(m, prenom, nom, age, antecedents, email, series):
            """Crée un patient fictif et rejoue ses mesures jour après jour."""
            accord = a_l_heure(simulateur.jour_iso(0, debut), 7, 30)  # l'accord précède la première mesure
            uid = compte(email, "patient", f"{prenom} {nom}")
            pid = db.execute(
                "INSERT INTO patients(medecin_id,utilisateur_id,prenom,nom,age,antecedents,consentement,consentement_date) "
                "VALUES(?,?,?,?,?,?,1,?)",
                (m, uid, prenom, nom, age, antecedents, accord),
            ).lastrowid
            db.execute("INSERT INTO consentements(patient_id,accord,quand) VALUES(?,1,?)", (pid, accord))
            # Jour après jour, comme si les mesures arrivaient : le jumeau crée lui-même ses alertes.
            for i in range(max(map(len, series.values()))):
                jour = simulateur.jour_iso(i, debut)
                for t, valeurs in series.items():
                    db.execute(
                        "INSERT INTO mesures(patient_id,type,valeur,source,jour,horodatage) VALUES(?,?,?,?,?,?)",
                        (pid, t, valeurs[i], simulateur.SOURCES[t], jour, a_l_heure(jour, 8)),
                    )
                actualiser_alerte(db, pid, jour)

        def stable(graine, **base):
            """Deux semaines ordinaires autour de la base de ce patient."""
            b = {**simulateur.BASE, **base}
            jours = [simulateur.valeurs_du_jour(b, i, 0, graine) for i in range(simulateur.NB_JOURS)]
            return {t: [j[t] for j in jours] for t in b}

        # M. Salah va bien jusqu'à hier. Il saisit ses mesures du jour sur son téléphone pendant la démo,
        # et l'alerte naît en direct.
        patient(
            medecin,
            "Salah",
            "Bouzid",
            62,
            "Hypertension traitée depuis 8 ans.",
            "salah@medtwin.test",
            {t: v[:jours_salah] for t, v in simulateur.SALAH.items()} if jours_salah else simulateur.SALAH_DEMO,
        )
        patient(
            medecin,
            "Leïla",
            "Mansour",
            48,
            "Aucun.",
            "leila@medtwin.test",
            stable(2, frequence_cardiaque=74.0, poids=64.0),
        )
        patient(
            medecin,
            "Karim",
            "Tounsi",
            35,
            "Sportif.",
            "karim@medtwin.test",
            stable(3, frequence_cardiaque=54.0, poids=78.0),
        )
        # Quelques patients de plus : la recherche par nom n'a de sens que dans une vraie liste.
        for graine, (prenom, nom, age, antecedents, coeur, poids) in enumerate(AUTRES_PATIENTS, 10):
            patient(
                medecin,
                prenom,
                nom,
                age,
                antecedents,
                f"{prenom.lower()}@medtwin.test",
                stable(graine, frequence_cardiaque=coeur, poids=poids),
            )
        patient(
            autre,
            "Hédia",
            "Rekik",
            71,
            "Diabète de type 2.",
            "hedia@medtwin.test",
            stable(4, frequence_cardiaque=71.0, poids=69.0),
        )
    db.close()


if __name__ == "__main__":
    remplir()
    print(
        "Base de démo prête, du",
        simulateur.debut_demo().strftime("%d/%m/%Y"),
        "à aujourd'hui. Relancez ce script le jour de la présentation.",
    )
    print(" Mot de passe de tous les comptes :", MOT_DE_PASSE)
    print("admin@ medecin@ etudiant@ salah@ leila@ karim@ ... medtwin.test")
