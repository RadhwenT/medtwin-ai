import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import Conseils from './Conseils'
import Icone from './Icones'
import Logo from './Logo'
import MiniCourbe from './MiniCourbe'
import { COURTS, nombre } from './textes'

// Raccourcis d'accueil : icône, texte affiché, question envoyée.
const SUJETS = [
  ['frequence_cardiaque', 'Mon cœur', 'Pourquoi mon cœur bat plus vite ?'],
  ['tension', 'Ma tension', 'Que dit ma tension ?'],
  ['temperature', 'Je ne me sens pas bien', 'Je ne me sens pas bien'],
  ['sante', 'Mes conseils', 'Que puis-je faire ?'],
  ['medicament', 'Un médicament oublié', "J'ai oublié un médicament"],
  ['accords', 'Mon médecin', 'Est-ce que mon médecin a vu mes mesures ?'],
]
const ETATS = {
  stable: "Comme d'habitude",
  hausse: "Plus haut que d'habitude",
  baisse: "Plus bas que d'habitude",
  apprentissage: 'En apprentissage',
}
// Sujets où la phrase du patient est déjà un bon message pour le médecin.
const REPRENDRE = ['symptome', 'oubli', 'urgence', 'detresse', 'inconnu', 'sommeil_stress', 'traitement']
// Une voix française installée sur l'appareil, s'il y en a une.
const voix = () => window.speechSynthesis?.getVoices().find(v => v.lang.startsWith('fr'))

/** Lire à voix haute, seulement si l'appareil a une voix française. */
function Ecouter({ texte }) {
  const [possible, setPossible] = useState(() => !!voix()),
    [lit, setLit] = useState(false)
  useEffect(() => {
    const s = window.speechSynthesis,
      f = () => setPossible(!!voix())
    s?.addEventListener?.('voiceschanged', f)
    return () => {
      s?.removeEventListener?.('voiceschanged', f)
      s?.cancel()
    }
  }, [])
  if (!possible) return null
  const lire = () => {
    speechSynthesis.cancel()
    if (lit) return setLit(false)
    const p = new SpeechSynthesisUtterance(texte)
    Object.assign(p, { lang: 'fr-FR', voice: voix(), rate: 0.95, onend: () => setLit(false) })
    speechSynthesis.speak(p)
    setLit(true)
  }
  return (
    <button className="ecouter" onClick={lire}>
      <Icone nom="son" taille={18} />
      {lit ? 'Arrêter' : 'Écouter'}
    </button>
  )
}

/** Rien ne part sans que le patient relise et confirme. */
function Signaler({ depart, fermer }) {
  const [texte, setTexte] = useState(depart),
    [etat, setEtat] = useState('')
  const boite = useRef()
  useEffect(() => {
    const m = setTimeout(() => boite.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }), 80)
    return () => clearTimeout(m)
  }, [])
  const envoyer = async e => {
    e.preventDefault()
    setEtat('envoi')
    try {
      await api('/signalements', { texte })
      setEtat('ok')
    } catch (x) {
      setEtat(x.message)
    }
  }
  if (etat === 'ok')
    return (
      <p className="transmis" role="status">
        <Icone nom="accords" taille={20} />
        Envoyé. Votre médecin est prévenu. Si cela s'aggrave, appelez le 190.
      </p>
    )
  return (
    <form className="signaler" onSubmit={envoyer} ref={boite}>
      <label htmlFor="signal">Votre message au médecin</label>
      <textarea id="signal" rows="2" maxLength="500" value={texte} onChange={e => setTexte(e.target.value)} />
      {etat && etat !== 'envoi' && (
        <p className="erreur" role="alert">
          {etat}
        </p>
      )}
      <div>
        <button className="principal" disabled={!texte.trim() || etat === 'envoi'}>
          Envoyer
        </button>
        <button type="button" className="lien" onClick={fermer}>
          Annuler
        </button>
      </div>
    </form>
  )
}

/** Une réponse et ce qu'elle permet de faire : appeler, prévenir, se mesurer, voir la courbe ou les conseils. */
function Reponse({ m, d, dernier, demander, aller }) {
  const [signal, setSignal] = useState(false)
  const courbe = m.mesure && d.parametres.find(p => p.type === m.mesure)
  const boutons = {
    appeler: (
      <a key="a" className="appel" href="tel:190">
        <Icone nom="telephone" taille={20} />
        Appeler le 190
      </a>
    ),
    signaler: d.consentement && !signal && (
      <button key="s" onClick={() => setSignal(true)}>
        <Icone nom="envoyer" taille={20} />
        Prévenir mon médecin
      </button>
    ),
    mesurer: (
      <button key="m" onClick={() => aller(1)}>
        <Icone nom="mesurer" taille={20} />
        Me mesurer
      </button>
    ),
    accords: (
      <button key="c" onClick={() => aller(3)}>
        <Icone nom="accords" taille={20} />
        Voir mes accords
      </button>
    ),
  }
  return (
    <div className={'tour' + (m.urgence ? ' alarme' : '')}>
      <span className="avatar">
        <Logo taille={22} />
      </span>
      <div className="bulle">
        <p>{m.reponse}</p>
        {m.bilan && (
          <ul className="bilan">
            {d.parametres.map(p => (
              <li key={p.type} className={['hausse', 'baisse'].includes(p.etat) ? 'hors' : ''}>
                <Icone nom={p.type} taille={22} />
                <span>
                  {COURTS[p.type]}
                  <small>{ETATS[p.etat]}</small>
                </span>
                <strong>
                  {nombre(p.valeur, p.type)} <small>{p.unite}</small>
                </strong>
              </li>
            ))}
          </ul>
        )}
        {m.conseils && <Conseils liste={m.conseils} />}
        {courbe && <MiniCourbe p={courbe} petite />}
        {m.actions?.length > 0 && <div className="faire">{m.actions.map(a => boutons[a])}</div>}
        {signal && <Signaler depart={REPRENDRE.includes(m.sujet) ? m.texte : ''} fermer={() => setSignal(false)} />}
        {!m.erreur && <Ecouter texte={m.reponse} />}
      </div>
      {dernier && m.suggestions?.length > 0 && (
        <div className="suggestions">
          {m.suggestions.map(s => (
            <button key={s} onClick={() => demander(s)}>
              {s}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/** L'assistant du patient. La conversation vit dans cet écran et disparaît avec lui. */
export default function Assistant({ d, fil, setFil, aller }) {
  const [q, setQ] = useState(''),
    [attente, setAttente] = useState('')
  const fin = useRef()
  useEffect(() => {
    // Une réponse se lit depuis le début : on remonte à la question, même si la réponse est longue.
    if (fil.length || attente)
      fin.current?.previousElementSibling?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [fil.length, attente])
  const demander = async texte => {
    if (!texte.trim() || attente) return
    setQ('')
    setAttente(texte)
    const [r] = await Promise.all([
      api('/assistant', { texte }).catch(e => ({ reponse: e.message, erreur: true })),
      new Promise(f => setTimeout(f, 450)),
    ])
    setFil(f => [...f, { texte, ...r }])
    setAttente('')
  }
  return (
    <>
      <header className="heros assistant">
        <span className="avatar grand">
          <Logo taille={40} />
        </span>
        <div>
          <h1>Votre assistant</h1>
          <p>Je connais vos mesures. Je vous explique, votre médecin décide.</p>
        </div>
      </header>
      <main className="conversation">
        {!fil.length && !attente && (
          <>
            <button className="bilanDuJour" onClick={() => demander('Fais mon bilan du jour')}>
              <span>
                <strong>Mon bilan du jour</strong>Vos cinq mesures, expliquées simplement
              </span>
              <Icone nom="envoyer" />
            </button>
            <h2>De quoi voulez-vous parler ?</h2>
            <div className="sujets">
              {SUJETS.map(([i, l, x]) => (
                <button key={l} onClick={() => demander(x)}>
                  <span className="pictogramme">
                    <Icone nom={i} />
                  </span>
                  {l}
                </button>
              ))}
            </div>
            <p className="discret">
              Écrivez comme vous parlez, même avec des fautes ou en tunisien. Cette conversation n'est pas enregistrée.
            </p>
          </>
        )}
        <div role="log" className="echanges">
          {fil.map((m, i) => (
            <div key={i} className="echange">
              <p className="moi">{m.texte}</p>
              <Reponse m={m} d={d} dernier={i === fil.length - 1 && !attente} demander={demander} aller={aller} />
            </div>
          ))}
          {attente && (
            <div className="echange">
              <p className="moi">{attente}</p>
              <div className="tour">
                <span className="avatar">
                  <Logo taille={22} />
                </span>
                <div className="bulle points" aria-label="L'assistant répond">
                  <i />
                  <i />
                  <i />
                </div>
              </div>
            </div>
          )}
          <div ref={fin} className="finDuFil" />
        </div>
      </main>
      <form
        className="composer"
        onSubmit={e => {
          e.preventDefault()
          demander(q)
        }}
      >
        <input
          aria-label="Votre question"
          placeholder="Écrivez votre question"
          maxLength="500"
          autoComplete="off"
          value={q}
          onChange={e => setQ(e.target.value)}
        />
        <button aria-label="Envoyer" disabled={!q.trim()}>
          <Icone nom="envoyer" />
        </button>
      </form>
    </>
  )
}
