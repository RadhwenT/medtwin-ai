import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, useDonnees } from './api'
import Logo from './Logo'
import { nombre } from './textes'

const Jumeau3D = lazy(() => import('./Jumeau3D'))
// Type, nom, unité, marge autour de la normale pour dessiner la courbe.
const VITALES = [
  ['frequence_cardiaque', 'Cœur', 'bpm', 18],
  ['poids', 'Poids', 'kg', 1.6],
  ['oxygene', 'Oxygène', '%', 4],
  ['tension', 'Tension', 'mmHg', 20],
  ['temperature', 'Température', '°C', 0.8],
]
// Toutes les décisions possibles. Les mêmes noms existent dans formation.py.
const GESTES = {
  interroger: "L'interroger",
  examiner: "L'examiner",
  traiter: 'Renforcer ou reprendre le traitement',
  alleger: 'Alléger le traitement',
  boire: 'Faire boire davantage',
  infection: "Traiter l'infection",
  secours: 'Appeler les secours',
  surveiller: 'Refaire les mesures et surveiller',
}
const ENQUETE = ['interroger', 'examiner'],
  SOINS = ['traiter', 'alleger', 'boire', 'infection', 'surveiller', 'secours']
// RYTHME : durée d'un jour simulé, en millisecondes.
const RYTHME = 2600,
  rien = () => {},
  STABLE = {}

/** Le temps avance en continu entre deux jours : les courbes glissent au lieu de sauter. */
function useGlisse(cible) {
  const [v, setV] = useState(cible),
    actuel = useRef(cible)
  useEffect(() => {
    const depart = actuel.current
    if (cible <= depart || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      actuel.current = cible
      setV(cible)
      return
    }
    let image, debut
    const pas = t => {
      debut ??= t
      const k = Math.min(1, (t - debut) / 1300)
      actuel.current = depart + (cible - depart) * k
      setV(actuel.current)
      if (k < 1) image = requestAnimationFrame(pas)
    }
    image = requestAnimationFrame(pas)
    return () => cancelAnimationFrame(image)
  }, [cible])
  return v
}

// Valeur entre deux jours, pour que la courbe glisse.
const entre = (s, i) => {
  const a = Math.min(Math.floor(i), s.length - 1),
    b = Math.min(a + 1, s.length - 1)
  return s[a] + (s[b] - s[a]) * (i - a)
}

/** Une mesure du patient fictif, avec sa courbe et sa normale. */
function Vitale({ type, nom, unite, marge, serie, normale, etat, i, total }) {
  const L = 200,
    H = 60,
    t = Math.min(i, serie.length - 1),
    v = entre(serie, t)
  const bas = Math.min(normale[0] - marge, ...serie),
    haut = Math.max(normale[1] + marge, ...serie)
  const x = k => (k / (total - 1)) * L,
    y = z => H - 4 - ((z - bas) / (haut - bas)) * (H - 8)
  const hors = etat !== 'stable'
  const points = serie.slice(0, Math.floor(t) + 1).map((z, k) => `${x(k)},${y(z)}`)
  return (
    <div className={'vitale' + (hors ? ' hors' : '')}>
      <div>
        <span>{nom}</span>
        <strong>
          {nombre(v, type)}{' '}
          <small>
            {unite} {hors && (etat === 'hausse' ? '↑' : '↓')}
          </small>
        </strong>
      </div>
      <svg viewBox={`0 0 ${L} ${H}`} role="img" aria-label={`${nom} : ${nombre(serie.at(-1), type)} ${unite}, ${etat}`}>
        <rect width={L} y={y(normale[1])} height={y(normale[0]) - y(normale[1])} fill="#7FE3FF" opacity=".15" rx="3" />
        <polyline
          points={[...points, `${x(t)},${y(v)}`].join(' ')}
          fill="none"
          stroke={hors ? '#FF8A4C' : '#7FE3FF'}
          strokeWidth="2.2"
          strokeLinejoin="round"
        />
        <circle cx={x(t)} cy={y(v)} r="4" fill="#fff" />
      </svg>
    </div>
  )
}

/** Bilan : le patient de l'étudiant, sans rien faire, et avec la bonne décision. */
function Comparer({ p }) {
  const b = p.bilan,
    [, nom, unite] = VITALES.find(v => v[0] === b.vedette),
    n = p.normales[b.vedette],
    moi = p.mesures[b.vedette]
  const lignes = [
    [b.sans_agir, '#FF8A4C', 'Sans rien faire', '5 4'],
    b.ideal && [b.ideal, '#8FA9B8', 'Bonne décision dès le début', '2 4'],
    [moi, '#fff', 'Votre patient'],
  ].filter(Boolean)
  const tous = [...lignes.flatMap(l => l[0]), ...n],
    bas = Math.min(...tous),
    haut = Math.max(...tous)
  const x = i => (i / 16) * 300,
    y = v => 130 - ((v - bas) / (haut - bas || 1)) * 120
  return (
    <>
      <h2>
        {nom}, {unite}
      </h2>
      <svg
        className="comparer"
        viewBox="0 0 300 140"
        role="img"
        aria-label={`${nom} : votre patient finit à ${nombre(moi.at(-1), b.vedette)}, contre ${nombre(b.sans_agir.at(-1), b.vedette)} sans rien faire`}
      >
        <rect width="300" y={y(n[1])} height={y(n[0]) - y(n[1])} fill="#7FE3FF" opacity=".15" rx="3" />
        {lignes.map(([s, c, l, tirets]) => (
          <polyline
            key={l}
            points={s.map((v, i) => `${x(i)},${y(v)}`).join(' ')}
            fill="none"
            stroke={c}
            strokeWidth={tirets ? 2 : 3}
            strokeDasharray={tirets}
            strokeLinejoin="round"
          />
        ))}
      </svg>
      <div className="legende">
        {lignes.map(([, c, l]) => (
          <span key={l} style={{ '--c': c }}>
            {l}
          </span>
        ))}
        <span style={{ '--c': '#2B6E88' }}>Sa normale</span>
      </div>
    </>
  )
}

/** Ce que l'étudiant maîtrise, situation par situation. */
function Progression({ g }) {
  return (
    <>
      <h1>Votre formation</h1>
      <div className="chiffres">
        <div>
          <b>{g.suivis}</b>patients suivis
        </div>
        <div>
          <b>{g.reussis}</b>réussis
        </div>
        <div>
          <b>{g.serie}</b>de suite
        </div>
      </div>
      <h2>Ce que vous maîtrisez</h2>
      {g.maitrises.map(m => (
        <div className="maitrise" key={m.cause}>
          <span>{m.nom}</span>
          <small>{m.vus ? `${m.score} %` : 'jamais vu'}</small>
          <i style={{ '--l': (m.vus ? m.score : 0) + '%' }} />
        </div>
      ))}
    </>
  )
}

/** Qui a vu le problème en premier : l'étudiant ou MedTwin ? */
function Duel({ b }) {
  if (b.benin)
    return (
      <p className="duel">
        MedTwin a lancé une alerte{b.jour_ia ? ` au jour ${b.jour_ia}` : ''}. L'IA signale un écart, c'est à vous de
        juger s'il faut traiter.
      </p>
    )
  if (!b.jour_ia) return null
  return (
    <p className="duel">
      MedTwin a donné l'alerte au jour {b.jour_ia}.{' '}
      {b.decision === null
        ? "Vous n'avez pas agi."
        : `Vous avez agi au jour ${b.decision}${b.rapide && b.reussi ? ', avant l’IA.' : '.'}`}
    </p>
  )
}

/** Espace étudiant : un patient fictif évolue en continu, l'étudiant enquête et décide. */
export default function Formation({ quitter }) {
  const { donnees: g, recharger } = useDonnees('/formation/progression')
  const [id, setId] = useState(null),
    [p, setP] = useState(null)
  const [decisions, setDecisions] = useState([]),
    [phase, setPhase] = useState('accueil') // accueil, cours, fin
  const [marche, setMarche] = useState(false),
    [erreur, setErreur] = useState('')
  const tour = useRef(0)
  const demander = useCallback(
    async (i, jour, d) => {
      const n = ++tour.current
      try {
        const r = await api(`/formation/patients/${i}`, { jour, decisions: d })
        if (n !== tour.current) return
        setP(r)
        setErreur('')
        if (r.fini) {
          setMarche(false)
          setPhase('fin')
          recharger()
        }
      } catch (e) {
        if (n === tour.current) {
          setErreur(e.message)
          setMarche(false)
        }
      }
    },
    [recharger],
  )
  const suivant = useCallback(async () => {
    setMarche(false)
    setDecisions([])
    setPhase('accueil')
    try {
      const r = await api('/formation/patients', {})
      setId(r.id)
      demander(r.id, 0, [])
    } catch (e) {
      setErreur(e.message)
    }
  }, [demander])
  useEffect(() => {
    suivant()
  }, [suivant])
  useEffect(() => {
    // un jour passe toutes les 2,6 secondes
    if (!marche || !p || p.fini) return
    const m = setTimeout(() => demander(id, p.jour + 1, decisions), RYTHME)
    return () => clearTimeout(m)
  }, [marche, p, id, decisions, demander])
  const i = useGlisse(p ? p.historique + p.jour - 1 : 0)
  const agir = a => {
    const d = [...decisions, { jour: p.jour, action: a }]
    setDecisions(d)
    setMarche(!ENQUETE.includes(a))
    demander(id, p.jour, d) // le temps s'arrête pour lire une réponse
  }
  const lancer = () => {
    setPhase('cours')
    setMarche(true)
  }
  const rejouer = () => {
    setDecisions([])
    setPhase('cours')
    setMarche(true)
    demander(id, 0, [])
  }
  const fait = a => decisions.some(d => d.action === a)
  const bouton = a => (
    <button
      key={a}
      className={fait(a) ? 'fait' : ''}
      disabled={SOINS.includes(a) ? fait(a) : decisions.some(d => d.action === a && d.jour === p.jour)}
      onClick={() => agir(a)}
    >
      {GESTES[a]}
    </button>
  )
  const b = p?.bilan

  return (
    <div className="salle">
      <header>
        <strong className="marque">
          <Logo />
          MedTwin Formation
        </strong>
        <p>Patients fictifs, générés pour vous</p>
        <button className="quitter" onClick={quitter}>
          Se déconnecter
        </button>
      </header>
      {!p || !g ? (
        <p className="attente">{erreur || 'Préparation du patient…'}</p>
      ) : (
        <main className="plateau">
          <section aria-label={phase === 'accueil' ? 'Progression' : 'Mesures'}>
            {phase === 'accueil' ? (
              <Progression g={g} />
            ) : phase === 'fin' ? (
              <>
                <Comparer p={p} />
                <Duel b={b} />
              </>
            ) : (
              VITALES.map(([t, nom, unite, marge]) => (
                <Vitale
                  key={t}
                  type={t}
                  nom={nom}
                  unite={unite}
                  marge={marge}
                  serie={p.mesures[t]}
                  normale={p.normales[t]}
                  etat={p.etats[t]}
                  i={i}
                  total={p.historique + p.duree}
                />
              ))
            )}
          </section>
          <div className="centre">
            <div className="corps3d">
              <Suspense fallback={null}>
                <Jumeau3D
                  etats={phase === 'accueil' ? STABLE : p.etats}
                  bpm={p.mesures.frequence_cardiaque.at(-1)}
                  surChoix={rien}
                />
              </Suspense>
            </div>
            {phase !== 'accueil' && p.alerte_ia && (
              <p className="annonceIA" role="status">
                L'IA de MedTwin alerte depuis le jour {p.alerte_ia}
              </p>
            )}
            <div className="temps">
              <button
                aria-label={marche ? 'Mettre le temps en pause' : 'Faire avancer le temps'}
                disabled={phase === 'fin'}
                onClick={() => (phase === 'accueil' ? lancer() : setMarche(!marche))}
              >
                <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                  {marche ? <path d="M4 2h4v16H4zM12 2h4v16h-4z" /> : <path d="M5 2l13 8-13 8z" />}
                </svg>
              </button>
              <div>
                <b>{phase === 'accueil' ? 'Prêt' : `Jour ${p.jour} sur ${p.duree}`}</b>
                <div className="piste">
                  <i style={{ width: (Math.max(0, i - p.historique + 1) / p.duree) * 100 + '%' }} />
                </div>
              </div>
            </div>
          </div>
          <section>
            {phase === 'accueil' ? (
              <>
                <p className="doux">Votre prochain patient</p>
                <h1>{p.nom}</h1>
                <p>{p.contexte}</p>
                <p>
                  Le temps va défiler. Surveillez ses mesures, interrogez-le, examinez-le, puis décidez au bon moment.
                </p>
                <button className="clair" onClick={lancer}>
                  Commencer le suivi
                </button>
                <p className="doux">
                  Difficulté {p.niveau} sur 3. Patient choisi selon ce que vous devez retravailler.
                </p>
              </>
            ) : phase === 'cours' ? (
              <>
                <div>
                  <h1>{p.nom}</h1>
                  <p className="doux">{p.contexte}</p>
                </div>
                <h2>Comprendre</h2>
                <div className="gestes">{ENQUETE.map(bouton)}</div>
                <h2>Décider</h2>
                <div className="gestes">{SOINS.map(bouton)}</div>
                <ul className="carnet" aria-live="polite">
                  {[...p.reponses].reverse().map((r, k) => (
                    <li key={p.reponses.length - k}>
                      <b>Jour {r.jour}.</b> {r.texte ?? GESTES[r.action]}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <div role="status" className="carnet">
                <p className="doux">{p.nom}</p>
                <h1>{b.verdict}</h1>
                {p.grave && <p>Son état est devenu grave au jour {p.jour}.</p>}
                <p>
                  <b>La cause : {b.cause.toLowerCase()}.</b> {b.a_retenir}
                </p>
                {b.sans_enquete && <p className="doux">Vous avez décidé sans l'interroger ni l'examiner.</p>}
                <button className="clair" onClick={suivant}>
                  Patient suivant
                </button>
                <button className="sombre" onClick={rejouer}>
                  Rejouer ce patient autrement
                </button>
                <p className="doux">
                  Seul le premier essai compte. Modèle pédagogique simplifié, à faire relire par un enseignant.
                </p>
              </div>
            )}
            {erreur && (
              <p className="erreur" role="alert">
                {erreur}
              </p>
            )}
          </section>
        </main>
      )}
    </div>
  )
}
