"""Le jumeau : il apprend la normale d'un patient, puis repère ce qui s'en éloigne.

1. Normale : médiane et dispersion des 7 premiers jours, pour chaque paramètre.
2. Écart  : z = (valeur - médiane) / dispersion. Normale : |z| < 2,5. Écart retenu si |z| > 3.
3. Écart sérieux : deux paramètres hors normale le même jour, ou un écart de même sens deux jours de suite.
4. Confirmation : un modèle de machine learning (Isolation Forest) vérifie que l'ensemble des
   mesures du jour est vraiment inhabituel. Sans sa confirmation, pas d'alerte.
5. Deux sécurités n'attendent jamais le modèle : un seuil dangereux dépassé, et un écart
   sérieux dont la force totale (tous paramètres réunis) dépasse 5.
"""

from datetime import date, timedelta
from functools import lru_cache

import numpy as np
from sklearn.ensemble import IsolationForest

JOURS_REFERENCE = 7
Z_LIMITE = 2.5  # bornes de la normale affichée
Z_ALERTE = 3.0  # petite marge : une valeur juste au bord ne déclenche rien
FORCE_NETTE = 5.0  # écart si net que la confirmation du modèle n'est pas nécessaire

# dispersion_min évite une normale trop étroite quand les premiers jours sont très stables.
# Les seuils de sécurité sont des valeurs de prototype, à valider par un médecin.
PARAMETRES = {
    "frequence_cardiaque": dict(
        nom="Fréquence cardiaque", unite="bpm", dispersion_min=1.6, bas=40, haut=130, limites=(20, 250)
    ),
    "poids": dict(nom="Poids", unite="kg", dispersion_min=0.2, bas=None, haut=None, limites=(20, 350)),
    "oxygene": dict(nom="Saturation en oxygène", unite="%", dispersion_min=0.4, bas=90, haut=None, limites=(50, 100)),
    "tension": dict(nom="Tension systolique", unite="mmHg", dispersion_min=3.0, bas=90, haut=180, limites=(50, 280)),
    "temperature": dict(nom="Température", unite="°C", dispersion_min=0.1, bas=35, haut=39, limites=(30, 44)),
}
TYPES = list(PARAMETRES)


def normale(valeurs, type_):
    """Normale du patient, ou None s'il n'y a pas encore assez de jours."""
    if len(valeurs) < JOURS_REFERENCE:
        return None
    ref = np.array(valeurs[:JOURS_REFERENCE], dtype=float)
    mediane = float(np.median(ref))
    dispersion = max(1.4826 * float(np.median(np.abs(ref - mediane))), PARAMETRES[type_]["dispersion_min"])
    return dict(
        mediane=mediane,
        dispersion=dispersion,
        bas=round(mediane - Z_LIMITE * dispersion, 1),
        haut=round(mediane + Z_LIMITE * dispersion, 1),
    )


@lru_cache(maxsize=1)
def foret() -> IsolationForest:
    """Apprend à quoi ressemblent des variations ordinaires (écarts simulés, sans patient réel)."""
    ecarts = np.random.default_rng(42).normal(0, 1, size=(3000, len(TYPES)))
    return IsolationForest(n_estimators=100, contamination=0.005, random_state=42).fit(ecarts)


@lru_cache(maxsize=1)
def _scores_ordinaires() -> np.ndarray:
    """Scores de 5 000 jours ordinaires simulés, triés : ils servent d'échelle à la rareté."""
    ecarts = np.random.default_rng(43).normal(0, 1, size=(5000, len(TYPES)))
    return np.sort(foret().score_samples(ecarts))


def rarete(score: float) -> float:
    """Part des variations ordinaires simulées qui sont moins inhabituelles que ce jour (en %)."""
    ref = _scores_ordinaires()
    return round(float(100 * (1 - np.searchsorted(ref, score) / len(ref))), 1)


def analyser(series: dict[str, dict[str, float]]) -> dict:
    """series = {type: {jour ISO: valeur}}. Renvoie normales, jours analysés et première alerte."""
    normales, z = {}, {}
    for t, points in series.items():
        jours = sorted(points)
        n = normale([points[j] for j in jours], t)
        if n is None:
            continue
        normales[t] = n
        for j in jours[JOURS_REFERENCE:]:
            z.setdefault(j, {})[t] = (points[j] - n["mediane"]) / n["dispersion"]

    # Les seuils de sécurité fonctionnent dès le premier jour, même sans normale connue.
    securite = {}
    for t, points in series.items():
        p = PARAMETRES[t]
        for j, v in points.items():
            if (p["bas"] is not None and v < p["bas"]) or (p["haut"] is not None and v > p["haut"]):
                securite.setdefault(j, []).append(t)

    jours_z = sorted(z)
    inhabituel, rare = {}, {}
    if jours_z:
        x = np.array([[z[j].get(t, 0.0) for t in TYPES] for j in jours_z])
        inhabituel = dict(zip(jours_z, foret().predict(x) == -1))
        rare = dict(zip(jours_z, map(rarete, foret().score_samples(x))))

    resultat, sens_veille = [], {}
    for j in sorted(set(jours_z) | set(securite)):
        sens = {t: e > 0 for t, e in z.get(j, {}).items() if abs(e) > Z_ALERTE}
        hors = set(sens)
        ia = bool(inhabituel.get(j, False))
        raisons = []
        durent = [t for t, haut in sens.items() if sens_veille.get(t) == haut]
        fort = float(np.sqrt(sum(e * e for e in z.get(j, {}).values()))) > FORCE_NETTE
        if len(hors) >= 2:
            raisons.append("plusieurs paramètres hors normale")
        if durent:
            raisons.append("écart qui dure")
        if raisons and not (ia or fort):
            raisons = []  # le modèle juge ce jour ordinaire : pas d'alerte
        if raisons and ia:
            raisons.append("confirmé par le modèle")
        if j in securite:
            raisons.insert(0, "seuil de sécurité dépassé")
        resultat.append(
            dict(
                jour=j,
                rarete=rare.get(j),
                hors=sorted(hors | set(securite.get(j, []))),
                raisons=raisons,
                niveau="urgent" if j in securite else "alerte" if raisons else "normal",
            )
        )
        # Un paramètre non mesuré ce jour garde son dernier état.
        sens_veille = {**{t: h for t, h in sens_veille.items() if t not in z.get(j, {})}, **sens}
    return dict(normales=normales, jours=resultat)


def expliquer(series, analyse, jour) -> list[dict]:
    """Pour chaque paramètre hors normale : combien, dans quel sens et depuis quand.

    Un paramètre non mesuré ce jour garde son dernier état connu, pendant 3 jours au plus.
    """
    par_jour = {a["jour"]: a["hors"] for a in analyse["jours"]}
    limite = (date.fromisoformat(jour) - timedelta(days=3)).isoformat()
    details = []
    for t, points in series.items():
        mesures = sorted((k for k in points if k <= jour), reverse=True)
        if not mesures or mesures[0] < limite or t not in par_jour.get(mesures[0], []):
            continue
        depuis = mesures[0]
        for j in mesures[1:]:
            if t not in par_jour.get(j, []):
                break
            depuis = j
        v, n, p = points[mesures[0]], analyse["normales"].get(t), PARAMETRES[t]
        reference = n["mediane"] if n else (p["haut"] if p["haut"] is not None and v > p["haut"] else p["bas"])
        details.append(
            dict(
                type=t,
                nom=p["nom"],
                unite=p["unite"],
                valeur=v,
                normale=n,
                sens="hausse" if v > reference else "baisse",
                depuis=depuis,
                jour=mesures[0],
            )
        )
    return sorted(details, key=lambda d: TYPES.index(d["type"]))
