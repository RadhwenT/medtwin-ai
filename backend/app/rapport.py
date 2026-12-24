"""Le rapport de santé du patient, en PDF : ce qu'un autre médecin doit savoir, même sans MedTwin.

Le fichier est écrit ici, sans bibliothèque de plus : du texte, des traits et des rectangles suffisent.
Aucun diagnostic : des mesures, la normale du patient, ce que MedTwin a signalé et ce que le médecin a décidé.
"""

import zlib
from datetime import date, datetime

L, H, MARGE = 595, 842, 42  # page A4, en points
BAS = 62  # place gardée pour le pied de page
NUIT, SARCELLE, GRIS, ALERTE = (0.04, 0.23, 0.25), (0.06, 0.42, 0.42), (0.36, 0.43, 0.45), (0.66, 0.2, 0.04)
ZONE, FILET, FOND = (0.83, 0.93, 0.94), (0.82, 0.88, 0.9), (0.95, 0.975, 0.98)
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
NOMS = dict(
    frequence_cardiaque="Cœur au repos",
    poids="Poids",
    oxygene="Oxygène",
    tension="Tension du haut",
    temperature="Température",
)
ETATS = dict(stable="Dans sa normale", hausse="Au-dessus", baisse="En dessous", apprentissage="En apprentissage")

# Largeur de chaque lettre (Helvetica, codes 32 à 255), pour couper les lignes au bon endroit.
_NORMAL = [
    int(x)
    for x in """
    278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 278
    278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 722 667 611 722
    667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 556
    556 333 500 278 556 500 722 500 500 500 334 260 334 584 350 556 350 222 556 333 1000 556 556 333 1000 667
    333 1000 350 611 350 350 222 222 333 333 350 556 1000 333 1000 500 333 944 350 500 667 278 333 556 556 556
    556 260 556 333 737 370 556 584 333 737 333 400 584 333 333 333 556 537 278 333 333 365 556 834 834 834 611
    667 667 667 667 667 667 1000 722 667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722
    722 722 667 667 611 556 556 556 556 556 556 889 500 556 556 556 556 278 278 278 278 556 556 556 556 556 556
    556 584 611 556 556 556 556 500 556 500
    """.split()
]
_GRAS = [
    int(x)
    for x in """
    278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 333
    333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 667 778 722 667 611 722
    667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 611
    611 389 556 333 611 556 778 556 556 500 389 280 389 584 350 556 350 278 556 500 1000 556 556 333 1000 667
    333 1000 350 611 350 350 278 278 500 500 350 556 1000 333 1000 556 333 944 350 500 667 278 333 556 556 556
    556 280 556 333 737 370 556 584 333 737 333 400 584 333 333 333 611 556 278 333 333 365 556 834 834 834 611
    722 722 722 722 722 722 1000 722 667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722
    722 722 667 667 611 556 556 556 556 556 556 889 556 556 556 556 556 278 278 278 278 611 611 611 611 611 611
    611 584 611 611 611 611 611 556 611 556
    """.split()
]


def _octets(t) -> bytes:
    """Le texte dans l'alphabet du PDF. Les espaces fines deviennent des espaces simples."""
    return str(t).replace("\u202f", " ").replace("\u2212", "-").encode("cp1252", "replace")


def largeur(t, taille, gras=False) -> float:
    """Largeur d'un texte, en points."""
    table = _GRAS if gras else _NORMAL
    return sum(table[c - 32] for c in _octets(t) if c >= 32) * taille / 1000


def couper(t, taille, place, gras=False) -> list[str]:
    """Coupe un texte en lignes qui tiennent dans la place donnée."""
    lignes = []
    for morceau in str(t).split("\n"):
        ligne = ""
        for mot in morceau.split():
            while largeur(mot, taille, gras) > place:  # un mot plus long que la ligne est coupé
                n = next(i for i in range(len(mot), 0, -1) if i == 1 or largeur(mot[:i], taille, gras) <= place)
                if ligne:
                    lignes.append(ligne)
                    ligne = ""
                lignes.append(mot[:n])
                mot = mot[n:]
            essai = f"{ligne} {mot}".strip()
            if ligne and largeur(essai, taille, gras) > place:
                lignes.append(ligne)
                ligne = mot
            else:
                ligne = essai
        lignes.append(ligne)
    return lignes


class Pdf:
    """Des pages A4 remplies de haut en bas. `y` est la hauteur où l'on écrit, depuis le bas de la page."""

    def __init__(self):
        """Commence avec une première page vide."""
        self.pages, self.y = [], 0
        self.page()

    def page(self):
        """Ouvre une nouvelle page."""
        self.pages.append([])
        self.y = H - MARGE

    def place(self, hauteur):
        """Passe à la page suivante s'il ne reste pas assez de place."""
        if self.y - hauteur < BAS:
            self.page()

    def _op(self, texte):
        """Ajoute une instruction de dessin à la page."""
        self.pages[-1].append(texte.encode("ascii"))

    def texte(self, x, y, t, taille=10, gras=False, couleur=NUIT):
        """Écrit une ligne."""
        t = _octets(t).replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
        r, v, b = couleur
        self.pages[-1].append(
            f"BT {r} {v} {b} rg /F{2 if gras else 1} {taille} Tf {x:.1f} {y:.1f} Td (".encode() + t + b") Tj ET"
        )

    def paragraphe(self, t, taille=10, gras=False, couleur=NUIT, x=MARGE, place=L - 2 * MARGE, apres=4):
        """Écrit un texte sur plusieurs lignes et descend."""
        for ligne in couper(t, taille, place, gras):
            self.place(taille * 1.4)
            self.y -= taille * 1.38
            self.texte(x, self.y, ligne, taille, gras, couleur)
        self.y -= apres

    def titre(self, t, suite=60):
        """Un titre de partie, jamais seul en bas d'une page."""
        self.place(30 + suite)
        self.y -= 24
        self.texte(MARGE, self.y, t, 13, True, SARCELLE)
        self.y -= 8

    def rectangle(self, x, y, l, h, couleur):
        """Un rectangle plein."""
        self._op("{} {} {} rg {:.1f} {:.1f} {:.1f} {:.1f} re f".format(*couleur, x, y, l, h))

    def trait(self, points, couleur=FILET, epais=0.7):
        """Une ligne brisée."""
        chemin = " ".join(f"{x:.1f} {y:.1f} {'l' if i else 'm'}" for i, (x, y) in enumerate(points))
        self._op("{} {} {} RG {} w 1 j 1 J {} S".format(*couleur, epais, chemin))

    def octets(self, titre) -> bytes:
        """Assemble le fichier."""
        n = len(self.pages)
        objets = [
            b"<< /Type /Catalog /Pages 2 0 R /Lang (fr) /ViewerPreferences << /DisplayDocTitle true >> >>",
            f"<< /Type /Pages /Count {n} /Kids [{' '.join(f'{6 + 2 * i} 0 R' for i in range(n))}] >>".encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            b"<< /Title <" + (b"\xfe\xff" + titre.encode("utf-16-be")).hex().encode() + b"> /Creator (MedTwin AI) >>",
        ]
        for i, ops in enumerate(self.pages):
            contenu = zlib.compress(b"\n".join(ops))
            objets.append(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {L} {H}] /Contents {7 + 2 * i} 0 R "
                "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode()
            )
            objets.append(
                f"<< /Length {len(contenu)} /Filter /FlateDecode >>\nstream\n".encode() + contenu + b"\nendstream"
            )
        sortie, debuts = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, o in enumerate(objets, 1):
            debuts.append(len(sortie))
            sortie += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
        table = len(sortie)
        sortie += f"xref\n0 {len(objets) + 1}\n0000000000 65535 f \n".encode()
        sortie += b"".join(f"{d:010d} 00000 n \n".encode() for d in debuts)
        sortie += (
            f"trailer\n<< /Size {len(objets) + 1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()
        )
        return bytes(sortie)


def jour(iso) -> str:
    """« 22 décembre 2026 »."""
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


def jour_local(iso) -> str:
    """Le jour, à l'heure de l'ordinateur, d'un moment enregistré en heure universelle."""
    return jour(datetime.fromisoformat(iso).astimezone().date().isoformat())


def nombre(v, type_) -> str:
    """Une décimale pour le poids et la température, aucune sinon."""
    return (f"{v:.1f}" if type_ in ("poids", "temperature") else str(int(v + 0.5))).replace(".", ",")


def _logo(pdf, x, y):
    """Le cœur de MedTwin, en deux moitiés : une pleine, une en lignes."""
    c = "1 1 1 rg {0} {1} m {2} {3} {4} {3} {4} {5} c {4} {6} {0} {7} {0} {8} c h f"
    pdf._op(c.format(x + 14, y + 19, x + 11, y + 26, x, y + 17, y + 9, y + 4, y - 1))
    for i, (g, d) in enumerate(((0, 11), (0, 13), (0, 12.5), (0, 9.5), (0, 5))):
        pdf.rectangle(x + 16 + g, y + 18.5 - i * 4.3, d, 2.4, (0.5, 0.89, 1))


def _courbe(pdf, p, x, y, l, h):
    """La courbe d'une mesure avec la zone habituelle du patient. (x, y) : coin en bas à gauche."""
    points, n, hors = p["points"][-30:], p["normale"], p["etat"] in ("hausse", "baisse")
    pdf.texte(x, y + h + 8, NOMS[p["type"]], 10, True)
    valeur = f"{nombre(p['valeur'], p['type'])} {p['unite']}"
    pdf.texte(x + l - largeur(valeur, 10, True), y + h + 8, valeur, 10, True, ALERTE if hors else NUIT)
    valeurs = [q["valeur"] for q in points] + ([n["bas"], n["haut"]] if n else [])
    bas, haut = min(valeurs), max(valeurs)
    marge = (haut - bas or 1) * 0.12
    bas, haut = bas - marge, haut + marge
    vers = lambda v: y + (v - bas) / (haut - bas) * h
    pdf.rectangle(x, y, l, h, FOND)
    if n:
        pdf.rectangle(x, vers(n["bas"]), l, vers(n["haut"]) - vers(n["bas"]), ZONE)
    trace = [(x + 5 + i * (l - 10) / max(1, len(points) - 1), vers(q["valeur"])) for i, q in enumerate(points)]
    if len(trace) > 1:
        pdf.trait(trace, SARCELLE, 1.5)
    pdf.rectangle(trace[-1][0] - 2.4, trace[-1][1] - 2.4, 4.8, 4.8, ALERTE if hors else SARCELLE)
    pdf.texte(x, y - 11, jour(points[0]["jour"]).rsplit(" ", 1)[0], 8, False, GRIS)
    fin = jour(points[-1]["jour"]).rsplit(" ", 1)[0]
    pdf.texte(x + l - largeur(fin, 8), y - 11, fin, 8, False, GRIS)
    if n:
        zone = f"Sa normale : {nombre(n['bas'], p['type'])} à {nombre(n['haut'], p['type'])}"
        pdf.texte(x + (l - largeur(zone, 8)) / 2, y - 11, zone, 8, False, SARCELLE)


def synthese(d) -> str:
    """Ce qu'il faut retenir, en une ou deux phrases. Des faits, jamais un diagnostic."""
    hors = [p for p in d["parametres"] if p["etat"] in ("hausse", "baisse")]
    if not d["parametres"]:
        return "Aucune mesure n'a encore été enregistrée."
    if all(p["normale"] is None for p in d["parametres"]):
        return "MedTwin apprend encore la normale de ce patient. Il faut 7 jours de mesures."
    if not hors:
        return "Les dernières mesures sont dans la normale habituelle de ce patient."
    liste = ", ".join(
        f"{NOMS[p['type']].lower()} {nombre(p['valeur'], p['type'])} {p['unite']} "
        f"(sa normale : {nombre(p['normale']['bas'], p['type'])} à {nombre(p['normale']['haut'], p['type'])})"
        for p in hors
    )
    debut = "Une mesure est sortie" if len(hors) == 1 else f"{len(hors)} mesures sont sorties"
    return f"{debut} de la normale habituelle de ce patient : {liste}."


def creer(d, medecin, alertes) -> bytes:
    """Le PDF complet. `d` : le dossier affiché au patient. `alertes` : les plus récentes en premier."""
    pdf, nom = Pdf(), f"{d['prenom']} {d['nom']}"
    # En-tête
    pdf.rectangle(0, H - 96, L, 96, NUIT)
    _logo(pdf, MARGE, H - 54)
    pdf.texte(MARGE + 42, H - 42, "Rapport de santé", 19, True, (1, 1, 1))
    pdf.texte(MARGE + 42, H - 60, "MedTwin AI : chaque patient comparé à lui-même", 10, False, (0.75, 0.91, 0.93))
    quand = f"Créé le {jour(date.today().isoformat())}, à la demande du patient"
    pdf.texte(MARGE + 42, H - 80, quand, 9, False, (0.75, 0.91, 0.93))
    pdf.y = H - 104
    # Le patient
    pdf.paragraphe(f"{nom}, {d['age']} ans", 16, True, apres=2)
    pdf.paragraphe(f"Médecin actuel sur MedTwin : {medecin}", 10, couleur=GRIS, apres=2)
    pdf.titre("À retenir")
    pdf.paragraphe(synthese(d), 11)
    pdf.titre("Antécédents et traitement")
    pdf.paragraphe(d["antecedents"] or "Rien n'est renseigné.", 10)
    # Les mesures
    if d["parametres"]:
        pdf.titre("Dernières mesures", 120)
        colonnes = [MARGE, 165, 255, 365, 470]
        pdf.y -= 12
        for x, t in zip(colonnes, ("Mesure", "Valeur", "Sa normale", "Écart", "Date")):
            pdf.texte(x, pdf.y, t, 9, True, GRIS)
        pdf.y -= 6
        for p in d["parametres"]:
            pdf.trait([(MARGE, pdf.y), (L - MARGE, pdf.y)])
            pdf.y -= 14
            hors, n = p["etat"] in ("hausse", "baisse"), p["normale"]
            pdf.texte(colonnes[0], pdf.y, NOMS[p["type"]], 10)
            pdf.texte(colonnes[1], pdf.y, f"{nombre(p['valeur'], p['type'])} {p['unite']}", 10, True)
            zone = f"{nombre(n['bas'], p['type'])} à {nombre(n['haut'], p['type'])}" if n else "-"
            pdf.texte(colonnes[2], pdf.y, zone, 10)
            pdf.texte(colonnes[3], pdf.y, ETATS[p["etat"]], 10, hors, ALERTE if hors else NUIT)
            pdf.texte(colonnes[4], pdf.y, jour(p["jour"]).rsplit(" ", 1)[0], 10)
            pdf.y -= 7
    # Les alertes et les décisions
    pdf.titre("Alertes et décisions du médecin")
    if not alertes:
        pdf.paragraphe("Aucune alerte.", 10)
    for a in alertes:
        pdf.place(60)
        noms = [
            NOMS[x["type"]].lower() + (" en hausse" if x["sens"] == "hausse" else " en baisse") for x in a["parametres"]
        ]
        urgent = "Urgent. " if a["niveau"] == "urgent" else ""
        pdf.paragraphe(f"{jour(a['jour'])} : {urgent}{', '.join(noms)}", 10, True, apres=0)
        if a["reponse"]:
            pdf.paragraphe(f"Le patient a répondu : « {a['reponse']} »", 10, apres=0)
        suite = dict(
            ouverte="En attente de la décision du médecin.",
            validee=f"Alerte validée par le médecin. Son message : « {a['message']} »",
            rejetee="Alerte écartée par le médecin.",
            arretee="Alerte arrêtée : le patient avait retiré son accord.",
        )
        pdf.paragraphe(suite[a["statut"]], 10, couleur=GRIS, apres=6)
    if d["signalements"]:
        pdf.titre("Messages récents du patient")
        for s in d["signalements"]:
            pdf.paragraphe(f"{jour_local(s['quand'])} : « {s['texte']} »", 10, apres=0)
            if s["reponse"]:
                pdf.paragraphe(f"Réponse du médecin : « {s['reponse']} »", 10, couleur=GRIS, apres=4)
    # Les courbes, deux par ligne et toutes sur la même page
    if d["parametres"]:
        l, h = (L - 2 * MARGE - 26) / 2, 110
        pdf.titre("Évolution", (h + 46) * ((len(d["parametres"]) + 1) // 2))
        for i in range(0, len(d["parametres"]), 2):
            pdf.place(h + 46)
            pdf.y -= h + 24
            for k, p in enumerate(d["parametres"][i : i + 2]):
                _courbe(pdf, p, MARGE + k * (l + 26), pdf.y, l, h)
            pdf.y -= 22
    pdf.titre("Comment lire ce rapport")
    pdf.paragraphe(
        "La normale est calculée avec les 7 premiers jours de mesures du patient lui-même. Une mesure hors de sa normale "
        "n'est pas forcément grave : elle demande un avis médical. Les mesures viennent d'appareils ou ont été saisies "
        "par le patient ou son médecin.",
        9.5,
        couleur=GRIS,
    )
    # Pied de chaque page
    total = len(pdf.pages)
    for i in range(total):
        pied = Pdf()
        pied.trait([(MARGE, 46), (L - MARGE, 46)])
        pied.texte(MARGE, 33, "Ce document n'est pas un diagnostic. En cas de malaise, appelez le 190.", 8, True, GRIS)
        pied.texte(MARGE, 22, "Prototype : les patients et leurs mesures sont fictifs.", 8, False, GRIS)
        numero = f"{nom}, page {i + 1} sur {total}"
        pied.texte(L - MARGE - largeur(numero, 8), 33, numero, 8, False, GRIS)
        pdf.pages[i] += pied.pages[0]
    return pdf.octets(f"Rapport de santé de {nom}")
