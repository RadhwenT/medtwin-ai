"""Les recommandations préventives : des conseils adaptés à ce patient, avec la raison de chacun.

Trois sources, dans cet ordre :
1. ce qui sort de sa normale aujourd'hui, et surtout ce qui bouge ensemble (poids et cœur, par exemple) ;
2. ce qu'il a répondu à la question de MedTwin (« J'ai oublié un médicament ») ;
3. ce qui approche du bord de sa zone, puis ses antécédents.

Ce sont des règles écrites, pas un modèle : un conseil de santé doit pouvoir être relu et expliqué.
Aucun conseil ne nomme un médicament, une dose ou un diagnostic. Textes à faire relire par un médecin.
"""

import unicodedata

MAX_ALERTE, MAX_CALME = 4, 3  # au-delà, personne ne lit
PROCHE = 1.5  # en nombre de dispersions : la zone habituelle s'arrête à 2,5

ZONES = dict(
    frequence_cardiaque="Votre cœur",
    poids="Votre poids",
    oxygene="Votre oxygène",
    tension="Votre tension",
    temperature="Votre température",
)

SEL = "Mangez moins salé : attention au pain, à l'harissa, aux conserves et aux plats préparés."
LEVER = "Levez-vous doucement : restez assis une minute avant de vous mettre debout."
PESER = "Pesez-vous chaque matin, avant le petit-déjeuner, et notez-le ici."
MEDICAMENTS = "Ne changez pas vos médicaments sans avis médical."


def _simple(texte: str) -> str:
    """Minuscules et sans accents, pour comparer."""
    q = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in q if unicodedata.category(c) != "Mn")


def _a_l_antecedent(antecedents: str, *mots: str) -> bool:
    """Vrai si un des mots est écrit, sauf dans une phrase négative (« pas de diabète »)."""
    for phrase in _simple(antecedents).replace(",", ".").split("."):
        negative = any(n in f" {phrase} " for n in (" pas ", " sans ", " aucun ", " aucune ", " ni "))
        if not negative and any(m in phrase for m in mots):
            return True
    return False


def _approche(p: dict) -> str | None:
    """« haut » ou « bas » si les deux derniers jours, encore normaux, vont vers le même bord de sa zone."""
    n, points = p["normale"], p["points"]
    if not n or p["etat"] != "stable" or len(points) < 9:
        return None
    ecarts = [(x["valeur"] - n["mediane"]) / n["dispersion"] for x in points[-2:]]
    if all(e >= PROCHE for e in ecarts):
        return "haut"
    return "bas" if all(e <= -PROCHE for e in ecarts) else None


def conseiller(parametres: list[dict], antecedents: str, alerte: dict | None) -> list[dict]:
    """Renvoie des conseils {texte, raison}. `parametres` et `alerte` : comme dans le dossier du patient."""
    if not parametres:
        return []
    suivie = bool(alerte) and alerte["statut"] in ("ouverte", "validee")
    # Pendant une alerte, on part de ce qui l'a causée ; sinon, de l'état du jour.
    ecarts = (
        {x["type"]: x["sens"] for x in alerte["details"]["parametres"]}
        if suivie
        else {p["type"]: p["etat"] for p in parametres if p["etat"] in ("hausse", "baisse")}
    )
    conseils: list[dict] = []

    def ajouter(texte: str, raison: str):
        """Ajoute un conseil, sauf s'il est déjà dans la liste."""
        if all(c["texte"] != texte for c in conseils):  # le même conseil peut avoir plusieurs raisons
            conseils.append(dict(texte=texte, raison=raison))

    hausse, baisse = (lambda t: ecarts.get(t) == "hausse"), (lambda t: ecarts.get(t) == "baisse")
    reponse = _simple((alerte or {}).get("reponse") or "") if suivie else ""

    # 1. Sa réponse passe d'abord : c'est l'information la plus précise.
    if "oublie" in reponse:
        ajouter(
            "Ne prenez pas de double dose pour rattraper. Appelez votre pharmacien ou votre médecin.",
            "Vous avez oublié un médicament",
        )
    if "essouffl" in reponse:
        ajouter("Si vous êtes essoufflé assis ou allongé, appelez le 190 sans attendre.", "Vous êtes essoufflé")

    # 2. Ce qui bouge ensemble en dit plus qu'une mesure seule.
    if hausse("poids") and (hausse("frequence_cardiaque") or baisse("oxygene")):
        raison = "Votre poids monte en même temps que " + (
            "votre cœur accélère" if hausse("frequence_cardiaque") else "votre oxygène baisse"
        )
        ajouter(SEL, raison)
        ajouter(PESER, "Une prise rapide vient souvent de l'eau que le corps garde")
        ajouter("Ne vous forcez pas à boire plus que d'habitude, demandez d'abord à votre médecin.", raison)
    elif baisse("poids") and (baisse("tension") or hausse("frequence_cardiaque")):
        ajouter("Buvez un peu, souvent, sauf si votre médecin a limité l'eau.", "Votre poids baisse vite")
        ajouter(LEVER, "Votre poids baisse vite, vous pouvez avoir la tête qui tourne")

    # 3. Puis chaque mesure hors de sa zone.
    if baisse("oxygene"):
        ajouter(
            "Réchauffez vos mains, enlevez le vernis, puis reprenez la mesure.",
            "Votre oxygène est plus bas que d'habitude",
        )
    if hausse("frequence_cardiaque"):
        ajouter(
            "Évitez le café et les efforts intenses, et mesurez-vous au calme.",
            "Votre cœur bat plus vite que d'habitude",
        )
    if baisse("frequence_cardiaque"):
        ajouter(
            "Si vous avez la tête qui tourne, asseyez-vous et prévenez votre médecin.",
            "Votre cœur bat plus lentement que d'habitude",
        )
    if hausse("temperature"):
        ajouter(
            "Reposez-vous et reprenez votre température ce soir.", "Votre température est plus haute que d'habitude"
        )
    if baisse("temperature"):
        ajouter("Vérifiez la pile du thermomètre et recommencez.", "Votre température est plus basse que d'habitude")
    if hausse("tension"):
        ajouter(
            "Reposez-vous 5 minutes, le bras posé sur une table, puis remesurez.",
            "Votre tension est plus haute que d'habitude",
        )
        ajouter(SEL, "Votre tension est plus haute que d'habitude")
    if baisse("tension"):
        ajouter(LEVER, "Votre tension est plus basse que d'habitude")
    if hausse("poids"):
        ajouter(PESER, "Votre poids monte plus que d'habitude")
        ajouter(SEL, "Votre poids monte plus que d'habitude")
    if baisse("poids"):
        ajouter(PESER, "Votre poids baisse plus que d'habitude")
    if suivie or ecarts:
        # La sécurité garde toujours sa place, même quand la liste est longue.
        return conseils[: MAX_ALERTE - 1] + [dict(texte=MEDICAMENTS, raison="Votre médecin décide avec vous")]

    # 4. Tout va bien : prévenir avant l'écart, puis selon ses antécédents.
    for p in parametres:
        bord = _approche(p)
        if bord and not (p["type"] == "oxygene" and bord == "haut"):
            ajouter(
                f"{ZONES[p['type']]} approche du {bord} de votre zone. Reprenez la mesure demain, à la même heure.",
                "Rien d'anormal, mais deux jours de suite dans le même sens",
            )
    if _a_l_antecedent(antecedents, "hypertension", "tension", "cardiaque", "coeur", "infarctus"):
        ajouter(SEL, "Vous avez un suivi pour le cœur ou la tension")
    if _a_l_antecedent(antecedents, "diabet"):
        ajouter(
            "Regardez vos pieds chaque soir, et montrez toute plaie à votre médecin.",
            "Vous avez un suivi pour le diabète",
        )
    if _a_l_antecedent(antecedents, "asthme", "bpco", "respiratoire", "poumon"):
        ajouter("Évitez la fumée, la chicha et la poussière.", "Vous avez un suivi pour la respiration")
    if _a_l_antecedent(antecedents, "tabac", "fumeu"):
        ajouter(
            "Parlez de l'arrêt du tabac à votre médecin : il peut vous aider, à tout âge.",
            "Le tabac fatigue le cœur et les poumons",
        )
    if _a_l_antecedent(antecedents, "cholesterol"):
        ajouter(
            "Remplacez la friture par le four ou la vapeur, et mangez des légumes à chaque repas.",
            "Vous avez un suivi pour le cholestérol",
        )
    ajouter(
        "Marchez un peu chaque jour, à votre rythme. Arrêtez-vous si vous êtes essoufflé.", "Vos mesures sont calmes"
    )
    ajouter(
        "Mesurez-vous chaque matin, à la même heure.", "Votre jumeau vous connaît mieux avec des mesures régulières"
    )
    return conseils[:MAX_CALME]
