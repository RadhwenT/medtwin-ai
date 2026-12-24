"""Remplace les capteurs pendant la démo. Tous les patients sont fictifs."""

from datetime import date, timedelta

import numpy as np

NB_JOURS = 14  # la démo s'étend sur deux semaines et se termine le jour où on la prépare
SOURCES = {
    "frequence_cardiaque": "montre",
    "poids": "balance",
    "oxygene": "oxymètre",
    "tension": "tensiomètre",
    "temperature": "thermomètre",
}

# Scénario de M. Salah sur 14 jours. La dérive commence le 10e jour, donc 4 jours avant le dernier.
SALAH = {
    "frequence_cardiaque": [61, 63, 62, 61, 64, 62, 63, 62, 65, 67, 70, 72, 75, 78],
    "poids": [82.4, 82.5, 82.6, 82.5, 82.5, 82.6, 82.4, 82.7, 83.0, 83.2, 83.5, 83.9, 84.2, 84.6],
    "oxygene": [97, 97, 98, 96, 97, 97, 97, 96, 97, 96, 96, 95, 95, 94],
    "tension": [131, 133, 132, 134, 132, 133, 132, 131, 134, 135, 133, 136, 135, 134],
    "temperature": [36.6, 36.7, 36.6, 36.7, 36.6, 36.7, 36.6, 36.6, 36.7, 36.6, 36.7, 36.7, 36.6, 36.7],
}
JOURS_AVANT_DERIVE = 9

# Pour la présentation : 13 jours calmes jusqu'à hier. L'alerte naît en direct quand il saisit
# ses valeurs du jour (le dernier jour de SALAH).
SALAH_DEMO = {
    t: v[:8] + suite
    for (t, v), suite in zip(
        SALAH.items(),
        (
            [63, 61, 62, 64, 65],
            [82.5, 82.6, 82.5, 82.7, 83.0],
            [97, 98, 97, 97, 97],
            [133, 131, 134, 132, 133],
            [36.6, 36.7, 36.6, 36.6, 36.7],
        ),
    )
}

BASE = {"frequence_cardiaque": 70.0, "poids": 72.0, "oxygene": 97.5, "tension": 125.0, "temperature": 36.6}
BRUIT = {"frequence_cardiaque": 1.6, "poids": 0.2, "oxygene": 0.4, "tension": 3.0, "temperature": 0.1}
DERIVE = {"frequence_cardiaque": 2.6, "poids": 0.32, "oxygene": -0.5, "tension": 0.4, "temperature": 0.0}


def debut_demo() -> date:
    """Premier jour de l'historique : la démo se termine toujours aujourd'hui."""
    return date.today() - timedelta(days=NB_JOURS - 1)


def jour_iso(i: int, debut: date) -> str:
    """Date du i-ème jour, au format AAAA-MM-JJ."""
    return (debut + timedelta(days=i)).isoformat()


def valeurs_du_jour(base: dict, i: int, jours_de_derive: int, graine: int) -> dict:
    """Un jour simulé : la base du patient, un bruit naturel et, si demandé, une dérive lente."""
    rng = np.random.default_rng([graine, i])
    v = {t: base[t] + rng.normal(0, BRUIT[t]) + DERIVE[t] * jours_de_derive for t in BASE}
    v["oxygene"] = min(v["oxygene"], 100)
    return {t: round(float(x), 1 if t in ("poids", "temperature") else 0) for t, x in v.items()}
