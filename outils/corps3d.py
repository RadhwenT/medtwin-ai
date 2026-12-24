"""Fabrique le jumeau 3D : corps, organes, os et vaisseaux. Création originale, sans modèle externe.

Anatomie volontairement simplifiée, pour l'affichage seulement : python outils/corps3d.py
- Volumes : des formes simples fondues entre elles, puis transformées en surface.
- Tubes (os, vaisseaux, intestins) : un rayon qui suit une courbe.
"""
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from skimage.measure import marching_cubes

SORTIE = Path(__file__).parent.parent / "frontend" / "src" / "assets"
rng = np.random.default_rng(7)


# ---------- Volumes ----------
def ell(p, c, r):
    q = (p - np.array(c, np.float32)) / np.array(r, np.float32)
    k0 = np.linalg.norm(q, axis=-1)
    return k0 * (k0 - 1) / (np.linalg.norm(q / np.array(r, np.float32), axis=-1) + 1e-9)


def cap(p, a, b, ra, rb):
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    t = np.clip(((p - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
    return np.linalg.norm(p - (a + t[..., None] * (b - a)), axis=-1) - (ra + (rb - ra) * t)


def fondre(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def creuser(d, trou, k):
    return -fondre(-d, trou, k)


def surface(f, bornes, pas):
    axes = [np.arange(lo, hi, pas, dtype=np.float32) for lo, hi in bornes]
    p = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
    v, t, _, _ = marching_cubes(f(p), 0, spacing=(pas,) * 3)
    return v + np.array([b[0] for b in bornes]), t


def symetrie(p):
    q = p.copy()
    q[..., 0] = np.abs(q[..., 0])
    return q


def corps(p):
    q = symetrie(p)
    d = ell(q, (0, 1.30, -.005), (.152, .178, .106))
    for e, k in [
        (ell(q, (.066, 1.34, .058), (.074, .05, .04)), .03),            # pectoraux
        (cap(q, (0, 1.47, -.03), (.15, 1.425, -.02), .04, .042), .05),  # trapèzes
        (ell(q, (.18, 1.395, -.012), (.056, .07, .056)), .045),         # épaules
        (ell(q, (0, 1.11, 0), (.126, .16, .088)), .06),                 # taille
        (ell(q, (0, .965, -.005), (.152, .11, .102)), .06),             # bassin
        (ell(q, (.07, .925, -.05), (.078, .085, .068)), .04),
        (cap(q, (0, 1.44, -.022), (0, 1.57, -.004), .056, .05), .03),   # cou
        (ell(q, (0, 1.688, -.01), (.073, .086, .092)), .02),            # crâne
        (ell(q, (0, 1.618, .026), (.052, .058, .056)), .035),           # mâchoire
        (ell(q, (0, 1.578, .062), (.022, .016, .018)), .02),            # menton
        (ell(q, (.024, 1.686, .068), (.026, .009, .014)), .012),        # arcades
        (cap(q, (0, 1.672, .08), (0, 1.644, .096), .007, .0115), .01),  # nez
        (ell(q, (0, 1.612, .079), (.021, .009, .01)), .008),            # lèvres
    ]:
        d = fondre(e, d, k)
    d = creuser(d, ell(q, (.029, 1.665, .088), (.016, .009, .012)), .012)  # yeux
    d = fondre(ell(q, (.076, 1.655, -.008), (.009, .028, .016)), d, .008)  # oreilles
    for e, k in [
        (cap(q, (.187, 1.40, -.012), (.272, 1.14, -.02), .05, .037), .035),
        (ell(q, (.226, 1.28, .0), (.04, .075, .043)), .03),
        (cap(q, (.272, 1.14, -.02), (.298, 1.06, -.004), .037, .041), .02),
        (cap(q, (.298, 1.06, -.004), (.343, .905, .03), .041, .0235), .02),
        (ell(q, (.359, .853, .04), (.0165, .05, .038)), .02),
        (cap(q, (.352, .885, .062), (.356, .835, .09), .0125, .0095), .012),
        (cap(q, (.356, .835, .09), (.364, .80, .097), .0095, .0075), .004),
        (cap(q, (.09, .90, 0), (.104, .505, .008), .083, .05), .045),
        (ell(q, (.10, .70, .022), (.066, .17, .06)), .03),
        (cap(q, (.104, .505, .008), (.108, .36, -.024), .048, .05), .02),
        (cap(q, (.108, .36, -.024), (.112, .09, -.018), .05, .031), .025),
        (ell(q, (.112, .045, -.035), (.032, .042, .038)), .025),        # talon
        (cap(q, (.113, .05, -.01), (.122, .028, .095), .033, .024), .025),
    ]:
        d = fondre(e, d, k)
    for i, (y, l) in enumerate([(.815, .07), (.812, .078), (.813, .073), (.82, .058)]):  # doigts
        z = .066 - .0185 * i
        zt = .044 + (z - .044) * 1.45
        m = (.368, y - l * .5, (z + zt) / 2 + .002)
        d = fondre(cap(q, (.363, y + .012, z), m, .0095, .0082), d, .006)
        d = fondre(cap(q, m, (.366, y - l, zt + .006), .0082, .0064), d, .003)
    for i in range(5):  # orteils
        x = .102 + i * .0128
        d = fondre(cap(q, (x, .022, .10 - .004 * i), (x + .002, .015, .142 - .0075 * i), .0125 - .0012 * i, .0115 - .0013 * i), d, .006)
    return np.maximum(d, -(q[..., 1] - .003))


def poumons(p):
    q = symetrie(p)
    d = fondre(ell(q, (.078, 1.27, -.012), (.052, .10, .062)), ell(q, (.062, 1.35, -.012), (.038, .075, .046)), .03)
    return np.maximum(d, -ell(p, (.02, 1.27, .04), (.062, .075, .055)))


def coeur(p):
    d = cap(p, (.014, 1.283, .035), (.05, 1.222, .055), .046, .017)
    d = fondre(d, ell(p, (-.02, 1.3, .03), (.031, .034, .03)), .012)
    d = fondre(d, ell(p, (.046, 1.305, .034), (.03, .031, .029)), .01)
    return fondre(d, cap(p, (.014, 1.32, .028), (.004, 1.368, .012), .014, .012), .008)


def cerveau(p):
    q = symetrie(p)
    plis = np.sin(p[..., 0] * 190 + 2.2 * np.sin(p[..., 1] * 150)) * np.sin(p[..., 1] * 170 + 2 * np.sin(p[..., 2] * 130)) * np.sin(p[..., 2] * 165)
    d = ell(q, (.031, 1.70, -.012), (.0295, .052, .072)) + .0042 * plis
    c = ell(p, (0, 1.648, -.055), (.04, .021, .027)) + .0012 * np.sin(p[..., 1] * 900)
    return np.minimum(np.minimum(d, c), cap(p, (0, 1.655, -.025), (0, 1.60, -.03), .011, .008))


def foie(p):
    d = fondre(ell(p, (-.052, 1.165, .012), (.074, .05, .062)), ell(p, (.022, 1.178, .03), (.055, .024, .036)), .03)
    return np.maximum(d, (p[..., 1] - 1.205) - .25 * (p[..., 0] + .05))


def estomac(p):
    d = cap(p, (.05, 1.18, .005), (.066, 1.125, .02), .029, .032)
    return fondre(d, cap(p, (.066, 1.125, .02), (.012, 1.088, .036), .027, .014), .02)


# ---------- Tubes ----------
def lisser(pts, n):
    pts = np.array(pts, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    return CubicSpline(s, pts)(np.linspace(0, s[-1], n))


def tube(pts, rayon, cotes=7):
    """rayon : nombre, ou fonction de l'avancement (0 à 1)."""
    pts = np.asarray(pts, float)
    n = len(pts)
    r = np.array([rayon(i / (n - 1)) if callable(rayon) else rayon for i in range(n)])
    tan = np.gradient(pts, axis=0)
    tan /= np.linalg.norm(tan, axis=1, keepdims=True) + 1e-12
    u = np.cross(tan[0], [0, 0, 1] if abs(tan[0][2]) < .9 else [1, 0, 0])
    v = []
    a = np.linspace(0, 2 * np.pi, cotes, endpoint=False)
    for i in range(n):
        u = u - tan[i] * (u @ tan[i])
        u /= np.linalg.norm(u) + 1e-12
        v.append(pts[i] + r[i] * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * np.cross(tan[i], u)))
    i, j = np.meshgrid(np.arange(n - 1), np.arange(cotes), indexing="ij")
    A, B = i * cotes + j, i * cotes + (j + 1) % cotes
    t = np.concatenate([np.stack([A, B, A + cotes], -1).reshape(-1, 3), np.stack([B, B + cotes, A + cotes], -1).reshape(-1, 3)])
    return np.concatenate(v), t


def assembler(morceaux):
    vs, ts, k = [], [], 0
    for v, t in morceaux:
        vs.append(v)
        ts.append(t + k)
        k += len(v)
    return np.concatenate(vs), np.concatenate(ts)


def miroir(pts):
    return np.array(pts, float) * [-1, 1, 1]


def deux(pts, n, r, cotes=7):
    return [tube(lisser(x, n), r, cotes) for x in (pts, miroir(pts))]


def os_long(a, b, r, tete):
    """Un os : fin au milieu, renflé aux deux bouts."""
    f = lambda s: r + (tete - r) * (np.exp(-(s / .07) ** 2) + np.exp(-((1 - s) / .07) ** 2))
    a, b = np.array(a, float), np.array(b, float)
    pts = [a + (b - a) * s for s in np.linspace(0, 1, 26)]
    return [tube(pts, f, 8), tube(miroir(pts), f, 8)]


def squelette():
    m = []
    colonne = lisser([(0, .97, -.055), (0, 1.08, -.035), (0, 1.22, -.062), (0, 1.36, -.066), (0, 1.47, -.036), (0, 1.60, -.022)], 220)
    m.append(tube(colonne, lambda s: (.016 - .006 * s) * (.72 + .28 * abs(np.sin(s * 24 * np.pi))), 9))
    for i in range(10):  # côtes
        y, large = 1.425 - .031 * i, [.075, .098, .112, .12, .126, .128, .128, .124, .116, .104][i]
        fin = np.pi * (.93 if i < 7 else .80 - .1 * (i - 7))
        c = [(large * np.sin(a), y - .05 * (a / np.pi) ** 1.2 + .012 * np.sin(a), .008 - (.074 + .012 * min(i, 5) / 5) * np.cos(a)) for a in np.linspace(.12, fin, 26)]
        m += [tube(c, .0042, 6), tube(miroir(c), .0042, 6)]
    m.append(tube(lisser([(0, 1.415, .072), (0, 1.33, .09), (0, 1.235, .094)], 16), lambda s: .010 - .003 * s, 7))
    m += deux([(.008, 1.42, .066), (.08, 1.432, .045), (.165, 1.43, -.005)], 18, .0062)   # clavicules
    m += deux([(.05, 1.40, -.092), (.12, 1.415, -.075), (.165, 1.425, -.02)], 14, .005)    # omoplates
    m += deux([(.05, 1.40, -.092), (.075, 1.29, -.098), (.13, 1.37, -.07), (.165, 1.41, -.02)], 20, .0045)
    m += deux([(.012, .985, -.065), (.06, 1.045, -.06), (.115, 1.035, -.01), (.118, .99, .035), (.085, .93, .035), (.012, .905, .05)], 40, .0085)  # bassin
    m += deux([(.085, .93, .03), (.062, .875, .0), (.05, .86, -.02), (.012, .905, .045)], 20, .006)
    m += os_long((.176, 1.40, -.012), (.27, 1.15, -.022), .0075, .017)
    m += os_long((.268, 1.135, -.012), (.336, .915, .038), .0045, .009) + os_long((.28, 1.14, -.028), (.35, .912, .022), .0045, .009)
    m += os_long((.098, .905, 0), (.104, .52, .004), .0115, .026)
    m += os_long((.10, .485, .004), (.106, .09, -.014), .0095, .021) + os_long((.128, .46, -.012), (.128, .09, -.022), .004, .007)
    for i in range(4):
        z = .066 - .0185 * i
        m += deux([(.348, .893, .042 + (z - .042) * .4), (.36, .83, z), (.367, .79, .044 + (z - .044) * 1.25), (.366, .752 + .006 * abs(i - 1), .05 + (z - .044) * 1.4)], 14, .0028, 5)
    for i in range(5):
        m += deux([(.112, .06, .01), (.106 + .011 * i, .035, .06), (.103 + .0128 * i, .02, .125 - .006 * i)], 10, .0036, 5)
    # Crâne : orbites et mandibule, pour suggérer sans surcharger le visage
    m += deux([(0, 1.585, .055), (.035, 1.60, .035), (.052, 1.63, -.002)], 14, .004, 6)
    return assembler(m)


def intestins():
    colon = lisser([(-.07, .985, .02), (-.078, 1.03, .02), (-.076, 1.085, .015), (-.035, 1.078, .04), (.03, 1.068, .045), (.076, 1.095, .01), (.082, 1.04, .01), (.075, .985, .015), (.035, .96, .02), (.0, .93, -.01)], 190)
    m = [tube(colon, lambda s: .0165 * (.80 + .20 * abs(np.sin(s * 30 * np.pi))), 10)]
    pts = []
    for i in range(8):  # intestin grêle : des boucles serrées
        xs = [-.048, -.02, .02, .048] if i % 2 == 0 else [.048, .02, -.02, -.048]
        for x in xs:
            pts.append((x * (1 - .04 * i), 1.048 - .0125 * i + .004 * np.sin(x * 120 + i), .036 + .014 * np.sin(i * 2.1 + x * 40)))
    m.append(tube(lisser(pts, 420), .0082, 8))
    return assembler(m)


def bronches():
    m = [tube(lisser([(0, 1.56, .012), (0, 1.47, -.002), (0, 1.375, -.012)], 60), lambda s: .0085 * (.88 + .12 * abs(np.sin(s * 26 * np.pi))), 9)]

    def branche(a, d, l, r, n):
        b = a + d * l
        milieu = (a + b) / 2 + rng.normal(0, l * .06, 3)
        if poumons(b[None].astype(np.float32))[0] > -.004 and n < 6:
            return
        m.append(tube(lisser([a, milieu, b], 7), lambda s: r * (1 - .3 * s), 5))
        if n:
            for _ in range(3 if n > 3 else 2):
                e = d + rng.normal(0, .55, 3)
                branche(b, e / np.linalg.norm(e), l * .74, r * .66, n - 1)

    for s in (-1, 1):
        branche(np.array([0, 1.375, -.012]), np.array([.80 * s, -.56, -.05]) / .98, .062, .0058, 6)
    return assembler(m)


def rameaux(tronc, m, combien, longueur, r):
    """Petits vaisseaux qui partent d'un tronc et le suivent en s'écartant."""
    for i in rng.integers(8, len(tronc) - 12, combien):
        d = tronc[min(i + 10, len(tronc) - 1)] - tronc[i]
        d = d / (np.linalg.norm(d) + 1e-9)
        e = d + rng.normal(0, .33, 3)
        a = tronc[i]
        b = a + e / np.linalg.norm(e) * longueur * rng.uniform(.6, 1.2)
        c = b + (d + rng.normal(0, .3, 3)) * longueur * .5
        pts = np.array([a, b, c])
        if corps(pts.astype(np.float32)).max() < -.006:
            m.append(tube(lisser(pts, 10), lambda s: r * (1 - .7 * s), 4))


def vaisseaux(dx, dz, r):
    """Artères, ou veines avec un léger décalage."""
    m = []
    D = np.array([dx, 0, dz])
    aorte = lisser(np.array([(.012, 1.32, .025), (.006, 1.385, .012), (.016, 1.395, -.015), (.018, 1.33, -.04), (.008, 1.18, -.03), (.004, 1.035, -.012)]) + D, 90)
    m.append(tube(aorte, lambda s: r * 2.1 * (1 - .35 * s), 8))
    for s in (-1, 1):
        S, E = np.array([s, 1, 1]), D * [1, 1, 1]
        jambe = lisser(np.array([(.004, 1.035, -.012), (.045, .975, .01), (.085, .90, .035), (.098, .70, .012), (.103, .50, -.022), (.106, .36, -.022), (.112, .09, .0), (.118, .045, .06)]) * S + E, 170)
        bras = lisser(np.array([(.012, 1.385, .0), (.07, 1.43, .012), (.15, 1.405, .008), (.20, 1.33, .008), (.262, 1.15, .004), (.30, 1.05, .018), (.342, .91, .045), (.358, .86, .05)]) * S + E, 120)
        cou = lisser(np.array([(.01, 1.39, .0), (.024, 1.46, .008), (.03, 1.55, .012), (.036, 1.62, .0), (.045, 1.68, .02), (.04, 1.735, .01)]) * S + E, 60)
        m += [tube(jambe, lambda t: r * 1.35 * (1 - .55 * t), 6), tube(bras, lambda t: r * 1.15 * (1 - .5 * t), 6), tube(cou, lambda t: r * 1.0 * (1 - .5 * t), 6)]
        rameaux(jambe, m, 60, .075, r * .42)
        rameaux(bras, m, 42, .055, r * .4)
        rameaux(cou, m, 16, .035, r * .35)
    return assembler(m)


def ecrire(nom, maillage):
    v, t = maillage
    with open(SORTIE / nom, "wb") as s:
        s.write(np.array([len(v), len(t)], "<u4").tobytes() + np.asarray(v, "<f4").tobytes() + np.asarray(t, "<u4").tobytes())
    print(f"{nom:<14}{len(v):>8} points {len(t):>8} triangles")


if __name__ == "__main__":
    ecrire("corps.bin", surface(corps, [(-.41, .41), (-.01, 1.79), (-.15, .16)], .0056))
    ecrire("poumons.bin", surface(poumons, [(-.16, .16), (1.13, 1.47), (-.1, .1)], .005))
    ecrire("coeur.bin", surface(coeur, [(-.07, .1), (1.17, 1.4), (-.03, .11)], .004))
    ecrire("cerveau.bin", surface(cerveau, [(-.075, .075), (1.58, 1.77), (-.1, .075)], .0024))
    ecrire("digestif.bin", assembler([surface(foie, [(-.14, .09), (1.09, 1.24), (-.07, .09)], .0045),
                                      surface(estomac, [(-.02, .11), (1.06, 1.22), (-.04, .07)], .004), intestins()]))
    ecrire("os.bin", squelette())
    ecrire("bronches.bin", bronches())
    ecrire("arteres.bin", vaisseaux(0, 0, .0042))
    ecrire("veines.bin", vaisseaux(-.012, -.008, .0036))
