"""Compare MedTwin à des règles classiques sur des patients simulés : python evaluation.py

Limite : les données viennent de notre simulateur, pas de vrais patients.
"""

import numpy as np

from app import detection as d

N, JOURS, DEBUT_DERIVE = 500, 28, 14
BRUIT = dict(frequence_cardiaque=2.0, poids=0.22, oxygene=0.45, tension=4.0, temperature=0.12)


def patient(rng, derive):
    base = dict(
        frequence_cardiaque=rng.uniform(52, 85),
        poids=rng.uniform(55, 95),
        oxygene=rng.uniform(96, 98),
        tension=rng.uniform(110, 140),
        temperature=rng.uniform(36.3, 36.9),
    )
    pente = dict(
        frequence_cardiaque=rng.uniform(1, 3),
        poids=rng.uniform(0.1, 0.4),
        oxygene=-rng.uniform(0.15, 0.5),
        tension=0,
        temperature=0,
    )
    s = {}
    for t in d.TYPES:
        j = np.arange(JOURS)
        v = (
            base[t]
            + rng.normal(0, BRUIT[t], JOURS)
            + (pente[t] * np.clip(j - DEBUT_DERIVE + 1, 0, None) if derive else 0)
        )
        if t == "oxygene":
            v = np.minimum(v, 100)
        s[t] = v.round(1 if t in ("poids", "temperature") else 0)
    return s


def medtwin(s):
    series = {t: {f"{i:02d}": float(v) for i, v in enumerate(x)} for t, x in s.items()}
    return next((int(a["jour"]) for a in d.analyser(series)["jours"] if a["niveau"] != "normal"), None)


def seuils_fixes(s):
    ok = (
        (s["frequence_cardiaque"] > 100)
        | (s["oxygene"] < 92)
        | (s["temperature"] > 38)
        | (s["tension"] > 160)
        | (s["tension"] < 90)
    )
    j = np.flatnonzero(ok)
    j = j[j >= d.JOURS_REFERENCE]
    return int(j[0]) if len(j) else None


def resume(nom, f, stables, derives):
    # Fausse alerte : une alerte chez un patient stable, ou avant le début réel de la dérive.
    fausses = np.mean([f(s) is not None for s in stables]) * 100
    r = [f(s) for s in derives]
    vus = [x - DEBUT_DERIVE for x in r if x is not None and x >= DEBUT_DERIVE]
    avant = np.mean([x is not None and x < DEBUT_DERIVE for x in r]) * 100
    delai = f"{np.median(vus):.0f} j" if vus else "-"
    print(
        f"{nom:<16} dérives vues {len(vus) / len(r) * 100:5.1f} %  délai médian {delai:>5}  "
        f"patients stables alertés à tort en 21 j {fausses:5.1f} %  alertes trop tôt {avant:4.1f} %"
    )


if __name__ == "__main__":
    rng = np.random.default_rng(2026)
    st, de = [patient(rng, False) for _ in range(N)], [patient(rng, True) for _ in range(N)]
    print(f"{N} patients stables et {N} patients en dérive, tous simulés, {JOURS} jours\n")
    resume("MedTwin", medtwin, st, de)
    resume("Seuils fixes", seuils_fixes, st, de)
