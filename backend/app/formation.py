"""Formation : des patients fictifs sans fin, et un suivi de ce que l'étudiant maîtrise.

1. Générateur : une graine donne un patient complet (identité, normale, cause cachée, évolution).
   Un état caché x (0 = sa normale, 1 = situation grave) entraîne toutes les mesures, et les
   décisions de l'étudiant modifient x. Modèle pédagogique simplifié, écrit par nous,
   à faire relire par un enseignant en médecine.
2. Détection : le vrai moteur de MedTwin (detection.py) analyse le patient généré.
3. Tuteur : la maîtrise de chaque situation est estimée par « Bayesian Knowledge Tracing »
   (Corbett et Anderson, 1995), avec un oubli dans le temps. Le patient suivant est tiré
   surtout parmi les situations les moins maîtrisées.
"""

import math
import random
from datetime import date, datetime, timedelta

from . import detection

HISTORIQUE, DUREE = 7, 10  # jours déjà observés, puis jours simulés
TYPES = ("frequence_cardiaque", "poids", "oxygene", "tension", "temperature")
BRUIT = dict(frequence_cardiaque=1.3, poids=0.18, oxygene=0.4, tension=2.5, temperature=0.08)
ENQUETES = ("interroger", "examiner")
TRAITEMENTS = ("traiter", "alleger", "boire", "infection", "secours")

# fmt: off
# effet = variation de chaque mesure quand x = 1, dans l'ordre de TYPES.
CAUSES = dict(
    retention=dict(
        nom="Rétention d'eau", effet=(42, 3.4, -7, 14, 0), bonne="traiter", nuisible="boire",
        dit=("« Je dors avec deux oreillers, je suis essoufflé la nuit. »", "« Mes chaussures me serrent depuis quelques jours. »",
             "« Je m'essouffle dans l'escalier, avant non. »"),
        examen=("Chevilles gonflées, respiration encombrée.", "La peau des jambes garde la marque du doigt."),
        retenir="Le cœur accélère, le poids monte et l'oxygène baisse ensemble. C'est l'association qui oriente, pas une mesure isolée."),
    oubli=dict(
        nom="Oubli du traitement", effet=(20, .9, -1, 46, 0), bonne="traiter", nuisible="alleger",
        dit=("« Je n'ai plus de médicaments depuis la semaine dernière. »", "« Je me sentais bien, alors j'ai arrêté les comprimés. »",
             "« J'ai mal à la tête le matin. »"),
        examen=("Tension élevée aux deux bras. Sa boîte de comprimés est encore pleine.", "Tension élevée, reste de l'examen normal."),
        retenir="La tension monte en premier. Avant de changer un traitement, il faut demander s'il est vraiment pris."),
    deshydratation=dict(
        nom="Manque d'eau", effet=(38, -2.8, 0, -28, .8), bonne="boire", nuisible="traiter",
        dit=("« J'ai la tête qui tourne en me levant. »", "« Je n'ai pas soif, alors je bois peu. »", "« J'ai eu la diarrhée ces derniers jours. »"),
        examen=("Bouche sèche, et la tension chute au lever.", "Langue sèche, peau qui garde le pli."),
        retenir="Le cœur accélère aussi, mais le poids et la tension baissent. Le même signe peut demander la décision inverse."),
    infection=dict(
        nom="Infection", effet=(36, -.6, -6, -6, 2.3), bonne="infection", nuisible=None,
        dit=("« Je tousse et j'ai des frissons. »", "« Je suis très fatigué et j'ai froid tout le temps. »", "« Ça me brûle quand j'urine. »"),
        examen=("Il y a un foyer infectieux à l'examen.", "Peau chaude, examen en faveur d'une infection."),
        retenir="La température monte avec le cœur. Une petite hausse compte si elle sort de la normale du patient."),
    surdosage=dict(
        nom="Traitement trop fort", effet=(-19, -.3, 0, -34, 0), bonne="alleger", nuisible="traiter",
        dit=("« J'ai failli tomber en me levant. »", "« Je suis ralenti depuis le nouveau dosage. »", "« J'ai pris deux fois mes comprimés, je crois. »"),
        examen=("Pouls lent, et la tension chute au lever.", "Pouls lent et régulier, sans autre anomalie."),
        retenir="Une baisse est aussi un écart. Quand le cœur ralentit et que la tension chute, on pense au traitement lui-même."),
    stress=dict(
        nom="Stress passager", effet=(26, 0, 0, 3, 0), bonne="surveiller", nuisible="traiter",
        dit=("« Je prépare un mariage, je dors très peu. »", "« J'ai des soucis au travail en ce moment. »", "« Je bois beaucoup de café cette semaine. »"),
        examen=("Examen normal : ni gonflement, ni gêne pour respirer.", "Examen normal, patient tendu."),
        retenir="Une seule mesure a bougé, les autres sont restées dans sa normale. Savoir ne pas traiter est aussi une décision."),
    capteur=dict(
        nom="Erreur d'appareil", effet=(0, 0, -9, 0, 0), bonne="surveiller", nuisible="traiter",
        dit=("« Je me sens très bien, pourquoi ? »", "« J'ai marché une heure ce matin, sans problème. »"),
        examen=("Respiration normale. Ses doigts sont très froids.", "Respiration normale. L'oxymètre est mal placé."),
        retenir="Une mesure alarmante chez un patient qui va bien doit d'abord être refaite. L'IA ne voit pas l'appareil, vous si."),
    urgence=dict(
        nom="Urgence vitale", effet=(48, 1, -10, 18, .2), bonne="secours", nuisible="boire",
        dit=("« Je n'arrive plus à m'allonger, j'étouffe. »", "« Je suis essoufflé même assis. »"),
        examen=("Respiration très rapide, lèvres bleutées.", "Il ne peut pas finir ses phrases."),
        retenir="Ce n'est pas la valeur qui alerte, c'est la vitesse. Quand tout se dégrade en deux jours, on n'attend pas."),
)
BENINES = ("stress", "capteur")
RIEN = dict(interroger="Rien d'inhabituel pour l'instant.", examiner="Examen sans particularité.")
CONTEXTES = ("Hypertension traitée.", "Suivi après un infarctus ancien.", "Insuffisance cardiaque connue.", "Hypertension et diabète, traités.",
             "Suivi pour un cœur irrégulier.", "Hypertension traitée, vit seul(e).")
PRENOMS = dict(F=("Nadia", "Samia", "Rym", "Fatma", "Zohra", "Monia", "Sonia", "Latifa", "Amel", "Habiba"),
               M=("Mongi", "Ridha", "Hatem", "Nejib", "Lotfi", "Taoufik", "Moncef", "Slim", "Faouzi", "Tarek"))

# fmt: on


def patient(graine: int, cause: str, niveau: int) -> dict:
    """La même graine redonne toujours le même patient."""
    h = random.Random(graine)
    sexe, age = h.choice("FM"), h.randint(41, 84)
    base = (
        h.randint(58, 74),
        round(h.uniform(54, 70) if sexe == "F" else h.uniform(66, 92), 1),
        h.choice((96, 97, 98)),
        h.randint(118, 136),
        round(h.uniform(36.4, 36.8), 1),
    )
    ampleur = {1: 1, 2: 0.9, 3: 0.82}[niveau]
    return dict(
        nom=f"{'Mme' if sexe == 'F' else 'M.'} {h.choice(PRENOMS[sexe])}, {age} ans",
        contexte=h.choice(CONTEXTES).replace("(e)", "e" if sexe == "F" else ""),
        base=base,
        effet=[e * ampleur for e in CAUSES[cause]["effet"]],
        debut=h.choice((0, 1, 1, 2)),
        pente=h.uniform(0.24, 0.3) if cause == "urgence" else h.uniform(0.095, 0.13),
        bruit={1: 1, 2: 1.25, 3: 1.5}[niveau],
        dit=h.choice(CAUSES[cause]["dit"]),
        examen=h.choice(CAUSES[cause]["examen"]),
    )


def _etats_caches(p, cause, decisions):
    """x de chaque jour, de 0 à DUREE. Une décision agit à partir du lendemain."""
    c, quand = CAUSES[cause], {a: j for j, a in reversed(decisions)}
    x, suite = 0.0, [0.0]
    for jour in range(1, DUREE + 1):
        soigne, aggrave = quand.get(c["bonne"], 99) < jour, quand.get(c["nuisible"], 99) < jour
        k = jour - p["debut"]
        if cause == "stress":  # monte, puis passe tout seul
            x = (0, 0.4, 0.75, 1, 0.9, 0.7, 0.45, 0.25, 0.1, 0.05, 0)[max(0, min(k, 10))]
        elif cause == "capteur":  # faux jusqu'à ce qu'on refasse la mesure
            x = float(k > 0 and not soigne)
        elif soigne:
            x *= 0.66
        elif k > 0:
            x += p["pente"] * (2.1 if aggrave else 1)
        suite.append(x)
    return suite


def _mesures(p, graine, cause, decisions):
    """Jours observés puis simulés. Le bruit ne dépend que de la graine : deux essais restent comparables."""
    h = random.Random(graine * 7919 + 1)
    x = [0.0] * (HISTORIQUE - 1) + _etats_caches(p, cause, decisions)
    inutile = next((j for j, a in decisions if a == "traiter"), None) if cause in BENINES else None
    lignes = []
    for i, etat in enumerate(x):
        ligne = {}
        for t, base, effet in zip(TYPES, p["base"], p["effet"]):
            v = base + effet * etat + h.uniform(-1, 1) * BRUIT[t] * p["bruit"]
            if t == "tension" and inutile is not None and i - HISTORIQUE + 1 > inutile:
                v -= min(22, 8 * (i - HISTORIQUE + 1 - inutile))  # un traitement inutile fait chuter la tension
            ligne[t] = round(min(v, 100) if t == "oxygene" else v, 1 if t in ("poids", "temperature") else 0)
        lignes.append(ligne)
    return lignes


JOURS = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(HISTORIQUE + DUREE)]


def _analyser(lignes):
    """Le moteur de MedTwin, sans rien changer. Renvoie les normales, le premier signe et le jour de son alerte."""
    a = detection.analyser({t: {j: x[t] for j, x in zip(JOURS, lignes)} for t in TYPES})
    simules = {j["jour"]: j for j in a["jours"]}
    numero = lambda j: JOURS.index(j) - HISTORIQUE + 1
    signe = next((numero(j) for j in JOURS if j in simules and simules[j]["hors"]), None)
    alerte = next((numero(j) for j in JOURS if j in simules and simules[j]["niveau"] != "normal"), None)
    return a["normales"], signe, alerte


def _grave(ligne, cause):
    """Vrai si l'état de ce jour demande une prise en charge immédiate."""
    return cause not in BENINES and (
        ligne["oxygene"] < 90
        or not 94 <= ligne["tension"] <= 178
        or not 44 <= ligne["frequence_cardiaque"] <= 112
        or ligne["temperature"] > 39.3
    )


def _bilan(p, graine, cause, decisions, grave):
    """Compare ce que l'étudiant a fait, ce qui serait arrivé sans rien faire, et la bonne décision."""
    c, sans = CAUSES[cause], _mesures(p, graine, cause, [])
    _, _, alerte = _analyser(sans)
    x = _etats_caches(p, cause, [])
    signe = next(j for j in range(DUREE + 1) if x[j] > 0)
    soins = [(j, a) for j, a in decisions if a in TRAITEMENTS]
    premier = soins[0] if soins else None
    if cause in BENINES:
        reussi = not soins
        verdict = "Vous avez eu raison de ne pas traiter" if reussi else "Ce patient n'avait pas besoin de traitement"
    elif not soins:
        reussi, verdict = False, "Sans décision adaptée, la dérive a continué"
    elif premier[1] == c["nuisible"]:
        reussi, verdict = False, "Cette décision a aggravé son état"
    elif premier[1] != c["bonne"]:
        reussi, verdict = False, "Cette décision ne traitait pas la cause"
    else:
        reussi = premier[0] <= signe + (2 if cause == "urgence" else 4) and not grave
        verdict = "Bonne décision, au bon moment" if reussi else "Bonne décision, mais tardive"
    # La mesure à comparer est celle que la cause déplace le plus, à l'échelle de sa variation ordinaire.
    vedette = max(zip(TYPES, p["effet"]), key=lambda t: abs(t[1]) / BRUIT[t[0]])[0]
    ideal = [(signe + 1, c["bonne"])]
    return dict(
        reussi=reussi,
        verdict=verdict,
        cause=c["nom"],
        a_retenir=c["retenir"],
        jour_ia=alerte,
        decision=premier[0] if premier else None,
        rapide=bool(premier and alerte and premier[0] < alerte),
        sans_enquete=bool(premier) and not any(a in ENQUETES and j <= premier[0] for j, a in decisions),
        benin=cause in BENINES,
        vedette=vedette,
        sans_agir=[m[vedette] for m in sans],
        ideal=None if cause == "stress" else [m[vedette] for m in _mesures(p, graine, cause, ideal)],
    )


def simuler(graine: int, cause: str, niveau: int, jour: int, decisions: list[tuple[int, str]]) -> dict:
    """Ce que l'étudiant peut voir ce jour-là. La cause et le bilan ne sortent qu'à la fin."""
    p = patient(graine, cause, niveau)
    decisions = sorted((d for d in decisions if d[0] <= jour), key=lambda d: d[0])
    lignes = _mesures(p, graine, cause, decisions)
    jour_grave = next((j for j in range(1, DUREE + 1) if _grave(lignes[HISTORIQUE - 1 + j], cause)), None)
    jour = min(jour, jour_grave or DUREE)
    fini, grave = jour >= DUREE or jour == jour_grave, jour == jour_grave
    vues = lignes[: HISTORIQUE + jour]
    normales, _, alerte = _analyser(vues)
    x = _etats_caches(p, cause, decisions)
    textes = dict(interroger=p["dit"], examiner=p["examen"])
    return dict(
        nom=p["nom"],
        contexte=p["contexte"],
        niveau=niveau,
        jour=jour,
        duree=DUREE,
        historique=HISTORIQUE,
        mesures={t: [m[t] for m in vues] for t in TYPES},
        normales={t: [n["bas"], min(n["haut"], 100) if t == "oxygene" else n["haut"]] for t, n in normales.items()},
        etats={
            t: "hausse" if vues[-1][t] > n["haut"] else "baisse" if vues[-1][t] < n["bas"] else "stable"
            for t, n in normales.items()
        },
        alerte_ia=alerte,
        reponses=[
            dict(jour=j, action=a, texte=(textes[a] if x[j] > 0.12 else RIEN[a]) if a in ENQUETES else None)
            for j, a in decisions
            if j <= jour
        ],
        fini=fini,
        grave=grave,
        bilan=_bilan(p, graine, cause, decisions, grave) if fini else None,
    )


# ---------- Le tuteur ----------
DEPART, APPREND, ETOURDERIE, HASARD, OUBLI_JOURS = 0.2, 0.15, 0.1, 0.2, 45


def maitrise(essais: list[tuple[str, bool]], maintenant: datetime) -> float:
    """Probabilité que la situation soit maîtrisée, d'après (date ISO, réussi) du plus ancien au plus récent."""

    def oublier(p, avant, apres):
        """Sans pratique, la maîtrise redescend doucement vers son niveau de départ."""
        return (
            DEPART + (p - DEPART) * math.exp(-max(0, (apres - avant).total_seconds()) / 86400 / OUBLI_JOURS)
            if avant
            else p
        )

    p, avant = DEPART, None
    for quand, reussi in essais:
        q = datetime.fromisoformat(quand)
        p = oublier(p, avant, q)
        juste, faux = (1 - ETOURDERIE, HASARD) if reussi else (ETOURDERIE, 1 - HASARD)
        p = p * juste / (p * juste + (1 - p) * faux)
        p, avant = p + (1 - p) * APPREND, q
    return oublier(p, avant, maintenant)


def progression(lignes, maintenant: datetime) -> dict:
    """lignes = patients terminés (cause, fini, reussi), du plus ancien au plus récent."""
    par_cause = {c: [(x["fini"], bool(x["reussi"])) for x in lignes if x["cause"] == c] for c in CAUSES}
    serie = next((i for i, x in enumerate(reversed(lignes)) if not x["reussi"]), len(lignes))
    return dict(
        suivis=len(lignes),
        reussis=sum(bool(x["reussi"]) for x in lignes),
        serie=serie,
        maitrises=[
            dict(cause=c, nom=CAUSES[c]["nom"], score=round(100 * maitrise(e, maintenant)), vus=len(e))
            for c, e in par_cause.items()
        ],
    )


def choisir(lignes, maintenant: datetime, h=random) -> tuple[str, int]:
    """La situation et la difficulté du patient suivant : surtout ce qui est le moins maîtrisé."""
    derniere = lignes[-1]["cause"] if lignes else None
    scores = {
        m["cause"]: m["score"] / 100 for m in progression(lignes, maintenant)["maitrises"] if m["cause"] != derniere
    }
    if not lignes:
        return "retention", 1
    cause = h.choices(list(scores), [(1 - s) ** 2 + 0.05 for s in scores.values()])[0]
    return cause, 1 if scores[cause] < 0.45 else 2 if scores[cause] < 0.75 else 3
