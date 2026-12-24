import { useEffect, useRef, useState } from 'react'
import { api, useDonnees, useLien, useTempsReel, useVisible } from './api'
import Assistant from './Assistant'
import Conseils from './Conseils'
import CoeurJumeau from './CoeurJumeau'
import Icone from './Icones'
import Logo from './Logo'
import Journal from './Journal'
import MiniCourbe from './MiniCourbe'
import SaisieMesures from './SaisieMesures'
import { ChangerDeMedecin, MonRapport } from './Transfert'
import { aujourdhui, COMPRENDRE, COURTS, nombre, depuis, duree, heureOuJour, moment, PATIENT } from './textes'

// Réponses toutes prêtes : un seul geste pour un patient fatigué.
const REPONSES = [
  'Je suis essoufflé la nuit',
  "J'ai oublié un médicament",
  "J'ai fait plus d'efforts",
  'Non, rien de particulier',
]
const ONGLETS = ['Ma santé', 'Mesurer', 'Assistant', 'Accords']
const ICONES = ['sante', 'mesurer', 'assistant', 'accords']
const ANNONCES = [['question', 'message', 'vu', 'attente'], ['rappel'], [], []] // ce que chaque onglet montre

/** Espace du patient : quatre onglets et, toujours visible, l'appel au 190. */
export default function Patient({ moi, quitter }) {
  const [onglet, setOnglet] = useState(0)
  const [fil, setFil] = useState([]) // la conversation reste sur cet écran, jamais sur le serveur
  const { donnees: d, erreur, recharger } = useDonnees(`/patients/${moi.patient_id}`)
  const notifs = useDonnees('/notifications'),
    visible = useVisible()
  const [version, setVersion] = useState(0) // change quand le patient a un nouveau médecin
  useTempsReel(e => {
    if (e.evenement === 'transfert') setVersion(v => v + 1)
    recharger()
    notifs.recharger()
  })
  useLien(l => l.has('onglet') && setOnglet(Number(l.get('onglet')) || 0))
  useEffect(() => {
    // ce qui est affiché est vu : inutile de laisser sonner le téléphone
    if (d && visible && ANNONCES[onglet].length)
      api('/notifications/vues', { patient_id: d.id, types: ANNONCES[onglet] }).then(
        r => r.vues && notifs.recharger(),
        () => {},
      )
  }, [d, visible, onglet])
  if (!d)
    return (
      <div className="mobile">
        <main>
          <p>{erreur || 'Chargement…'}</p>
        </main>
      </div>
    )
  if (!d.consentement && !d.consentement_date) return <Accord d={d} recharger={recharger} quitter={quitter} />
  const nonVues = i => notifs.donnees?.liste.some(n => !n.vue && !n.prevue && ANNONCES[i].includes(n.type))
  const attente = notifs.donnees?.liste.find(n => n.type === 'attente')
  const Vue = [Sante, Mesurer, Assistant, Accords][onglet]
  return (
    <div className="mobile patientApp">
      <div className="defile" key={onglet}>
        <Vue
          d={d}
          version={version}
          recharger={recharger}
          quitter={quitter}
          attente={attente}
          mesurer={() => setOnglet(1)}
          fini={() => setOnglet(0)}
          fil={fil}
          setFil={setFil}
          aller={setOnglet}
        />
      </div>
      <div className="urgence">
        <a href="tel:190">
          <Icone nom="telephone" taille={20} />
          Je me sens très mal : appeler le 190
        </a>
      </div>
      <nav aria-label="Navigation">
        {ONGLETS.map((o, i) => (
          <button key={o} aria-current={i === onglet ? 'page' : undefined} onClick={() => setOnglet(i)}>
            <span>
              <Icone nom={ICONES[i]} />
            </span>
            {o}
            {i !== onglet && nonVues(i) && <i aria-label="nouveau" />}
          </button>
        ))}
      </nav>
    </div>
  )
}

/** Titre d'un onglet. */
function Entete({ titre, children, haut }) {
  return (
    <header>
      {haut}
      <h1>{titre}</h1>
      {children && <p>{children}</p>}
    </header>
  )
}

/** Premier écran du patient : rien ne commence avant son accord. */
function Accord({ d, recharger, quitter }) {
  const [ok, setOk] = useState(false)
  const [erreur, setErreur] = useState('')
  return (
    <div className="mobile patientApp seul">
      <Entete titre="Votre accord, avant toute mesure">Vous pourrez le retirer à tout moment dans « Accords ».</Entete>
      <main>
        <label className="case">
          <input type="checkbox" checked={ok} onChange={e => setOk(e.target.checked)} />
          <span>J'accepte que MedTwin collecte mes mesures de santé et les montre à mon médecin.</span>
        </label>
        <section>
          <h2>Ce que cela signifie</h2>
          <p>Seul votre médecin voit votre dossier. Chaque consultation est enregistrée.</p>
          <p>Un programme signale les changements. C'est toujours un médecin qui décide.</p>
          <p>MedTwin ne remplace pas les urgences : en cas de malaise, appelez le 190.</p>
        </section>
        {erreur && (
          <p className="erreur" role="alert">
            {erreur}
          </p>
        )}
        <button
          className="principal"
          disabled={!ok}
          onClick={() =>
            api(`/patients/${d.id}/consentement`, { accord: true }).then(recharger, e => setErreur(e.message))
          }
        >
          Donner mon accord
        </button>
        <button className="secondaire" onClick={quitter}>
          Je refuse
        </button>
      </main>
    </div>
  )
}

/** Une mesure en un coup d'œil : la valeur, et sa place dans la zone habituelle. */
function Tuile({ p, active, choisir }) {
  const n = p.normale,
    l = n && (n.haut - n.bas || 1),
    hors = ['hausse', 'baisse'].includes(p.etat)
  const place = n ? Math.max(4, Math.min(96, 50 + ((p.valeur - (n.bas + n.haut) / 2) / l) * 40)) : 50
  return (
    <button className={'tuile' + (hors ? ' hors' : '')} aria-pressed={active} onClick={choisir}>
      <span>
        <Icone nom={p.type} taille={20} />
        {COURTS[p.type].replace('Fréquence cardiaque', 'Cœur')}
      </span>
      <strong>
        {nombre(p.valeur, p.type)} <small>{p.unite}</small>
      </strong>
      {n && <i style={{ '--place': place + '%' }} aria-hidden="true" />}
      <em>
        {!n
          ? 'En apprentissage'
          : hors
            ? p.etat === 'hausse'
              ? "Plus haut que d'habitude"
              : "Plus bas que d'habitude"
            : "Comme d'habitude"}
      </em>
    </button>
  )
}

/** Où en est la demande : le patient n'attend jamais sans savoir. */
function Suivi({ a }) {
  const etapes = [
    ['Mesure enregistrée', true],
    [a.prevenu ? `Médecin prévenu, ${heureOuJour(a.prevenu)}` : 'Médecin prévenu', true],
    [
      a.vue || a.statut === 'validee'
        ? `Vu par votre médecin${a.vue ? `, ${heureOuJour(a.vue)}` : ''}`
        : 'Pas encore vu par votre médecin',
      !!a.vue || a.statut === 'validee',
    ],
    [a.statut === 'validee' ? 'Il vous a répondu' : 'Réponse à venir', a.statut === 'validee'],
  ]
  const actuelle = etapes.findIndex(e => !e[1])
  return (
    <ol className="suiviDemande" aria-label="Suivi de votre alerte">
      {etapes.map(([t, fait], i) => (
        <li key={i} className={fait ? 'fait' : i === actuelle ? 'actuel' : ''}>
          {t}
        </li>
      ))}
    </ol>
  )
}

/** Onglet « Ma santé » : ce qui a changé, où en est l'alerte, quoi faire en attendant. */
function Sante({ d, recharger, mesurer, attente }) {
  const [erreur, setErreur] = useState('')
  const a = d.alerte
  const suivie = a && ['ouverte', 'validee'].includes(a.statut) && d.consentement
  const p = suivie ? a.details.parametres[0] : null
  const urgent = suivie && a.niveau === 'urgent'
  const [choisi, setChoisi] = useState(null)
  const courbe = useRef()
  const montre = d.parametres.find(x => x.type === (choisi ?? p?.type ?? 'frequence_cardiaque')) ?? d.parametres[0]
  const coeur = d.parametres.find(x => x.type === 'frequence_cardiaque')
  const appris = d.parametres.some(x => x.normale)
  const faite = d.parametres.some(x => x.jour === aujourdhui())
  const titre = !d.consentement
    ? 'Votre suivi est arrêté'
    : p
      ? PATIENT[p.type][p.sens]
      : !d.parametres.length
        ? 'Ajoutez votre première mesure'
        : appris
          ? "Vos mesures sont comme d'habitude"
          : 'MedTwin apprend à vous connaître'
  const sous = !d.consentement
    ? "Vous avez retiré votre accord. Plus aucune mesure n'est collectée."
    : urgent && a.statut === 'ouverte'
      ? 'Refaites cette mesure. Si vous vous sentez mal, appelez le 190.'
      : p
        ? `Constaté ${depuis(duree(p.depuis, p.jour))}. ${a.statut === 'validee' ? 'Votre médecin vous a répondu.' : 'Votre médecin est prévenu.'}`
        : appris
          ? faite
            ? 'Merci, vos mesures du jour sont enregistrées.'
            : 'Il manque vos mesures du jour.'
          : 'Il faut 7 jours de mesures pour calculer votre normale.'
  const reponse = d.signalements?.find(
    s => s.reponse && s.reponse !== d.alerte?.message && Date.now() - new Date(s.reponse_quand) < 2 * 864e5,
  )
  const repondre = texte => api(`/alertes/${a.id}/reponse`, { texte }).then(recharger, e => setErreur(e.message))
  const sens = ['hausse', 'baisse'].includes(montre?.etat) ? montre.etat : null,
    texte = montre && COMPRENDRE[montre.type]
  return (
    <>
      <header className="heros">
        <div className="ligne">
          <strong className="marque">
            <Logo taille={26} />
            Bonjour {d.prenom}
          </strong>
          <span>{new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}</span>
        </div>
        <div className="etatDuJour">
          <div>
            <h1>{titre}</h1>
            <p>{sous}</p>
          </div>
          {d.consentement && <CoeurJumeau bpm={coeur?.valeur} ecart={!!p} />}
        </div>
        {!faite && d.consentement && (
          <button className="clair" onClick={mesurer}>
            <Icone nom="mesurer" taille={22} />
            Saisir mes mesures du jour
          </button>
        )}
      </header>
      <main className={suivie || reponse ? 'sante' : 'sante calme'}>
        <div className="colonneA">
          {reponse && (
            <section className="message" role="status">
              <h2>Votre médecin vous répond</h2>
              <p>{reponse.reponse}</p>
              <p className="discret">Votre message : « {reponse.texte} »</p>
            </section>
          )}
          {suivie && a.statut === 'validee' && (
            <section className="message" role="status">
              <h2>Message de votre médecin</h2>
              <p>{a.message}</p>
            </section>
          )}
          {suivie && a.statut === 'ouverte' && !a.vue && attente && (
            <p className="attendre" role="alert">
              <strong>Votre médecin n'a pas encore vu votre mesure.</strong> N'attendez pas sa réponse : au moindre
              malaise, appelez le 190.
            </p>
          )}
          {suivie && a.statut === 'ouverte' && !a.reponse && (
            <section className="carte">
              <h2 className="question">Avez-vous remarqué un changement ces derniers jours ?</h2>
              <div className="choix">
                {REPONSES.map(r => (
                  <button key={r} onClick={() => repondre(r)}>
                    {r}
                  </button>
                ))}
              </div>
            </section>
          )}
          {erreur && (
            <p className="erreur" role="alert">
              {erreur}
            </p>
          )}
          {suivie && a.reponse && a.statut === 'ouverte' && (
            <p className="maReponse">
              Vous avez répondu : <strong>« {a.reponse} »</strong>
            </p>
          )}
          {suivie && (
            <section className="carte">
              <h2>Suivi de votre alerte</h2>
              <Suivi a={a} />
            </section>
          )}
          {suivie && <Conseils titre="Vos conseils, d'ici là" liste={d.conseils} />}
          {!suivie && d.consentement && <Conseils titre="Vos conseils du jour" liste={d.conseils} />}
        </div>
        <div className="colonneB">
          {montre && (
            <section className="carte" ref={courbe}>
              <MiniCourbe p={montre} />
              <details className="comprendre">
                <summary>Qu'est-ce que ça veut dire ?</summary>
                <p>
                  {texte.quoi}{' '}
                  {sens
                    ? texte[sens]
                    : 'La zone colorée montre vos valeurs habituelles, calculées avec vos propres mesures.'}
                </p>
                <p className="discret">Une explication, pas un diagnostic.</p>
              </details>
            </section>
          )}
          {d.parametres.length > 1 && (
            <section>
              <h2>Vos mesures</h2>
              <div className="tuiles">
                {/* Les mesures gardent toujours leur place : seule la couleur montre celle de la courbe. */}
                {d.parametres.map(x => (
                  <Tuile
                    key={x.type}
                    p={x}
                    active={x === montre}
                    choisir={() => {
                      setChoisi(x.type)
                      courbe.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                    }}
                  />
                ))}
              </div>
            </section>
          )}
        </div>
      </main>
    </>
  )
}

/** Onglet « Mesurer ». */
function Mesurer({ d, recharger, fini }) {
  return (
    <>
      <Entete titre="Ajouter une mesure">Pas besoin de montre connectée. Remplissez ce que vous avez.</Entete>
      <main>
        <SaisieMesures
          riche
          id={d.id}
          actif={d.consentement}
          parametres={d.parametres}
          surEnvoi={() => {
            recharger()
            fini()
          }}
        />
      </main>
    </>
  )
}

/** Onglet « Accords » : retirer son accord, et voir qui a ouvert le dossier. */
function Accords({ d, version, recharger, quitter }) {
  const [erreur, setErreur] = useState('')
  return (
    <>
      <Entete titre={d.consentement ? 'Votre accord est actif' : 'Votre accord est retiré'}>
        Depuis le {moment(d.consentement_date)}.
      </Entete>
      <main>
        <p className="carte">
          {d.consentement
            ? 'Vos mesures sont collectées et visibles par votre médecin.'
            : "Plus aucune mesure n'est collectée et les alertes sont arrêtées. L'historique reste en lecture seule."}
        </p>
        <button
          className="secondaire"
          onClick={() =>
            api(`/patients/${d.id}/consentement`, { accord: !d.consentement }).then(recharger, e =>
              setErreur(e.message),
            )
          }
        >
          {d.consentement ? 'Retirer mon accord' : 'Donner à nouveau mon accord'}
        </button>
        {erreur && (
          <p className="erreur" role="alert">
            {erreur}
          </p>
        )}
        <MonRapport d={d} />
        <ChangerDeMedecin d={d} key={version} />
        <Journal id={d.id} />
        <p className="discret">Prototype : les patients et leurs mesures sont fictifs.</p>
        <button className="secondaire bas" onClick={quitter}>
          Se déconnecter
        </button>
      </main>
    </>
  )
}
