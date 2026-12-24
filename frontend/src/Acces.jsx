import { lazy, Suspense, useState } from 'react'
import { api, DANS_APP } from './api'
import Logo from './Logo'

const Jumeau3D = lazy(() => import('./Jumeau3D'))
// Références fixes : un objet recréé à chaque affichage relancerait la scène 3D pour rien.
const AUCUN = {},
  rien = () => {},
  MOBILES = ['patient', 'medecin'] // rôles acceptés dans l'application Android

/** Le même formulaire sert sur le téléphone et sur l'ordinateur. */
const formulaire = (erreur, occupe, envoyer, versCode) => (
  <form className="formulaire" onSubmit={envoyer}>
    <h2>Se connecter</h2>
    <div className="champ">
      <label htmlFor="email">Adresse e-mail</label>
      <input id="email" name="email" type="email" autoComplete="username" required />
    </div>
    <div className="champ">
      <label htmlFor="mdp">Mot de passe</label>
      <input id="mdp" name="mdp" type="password" autoComplete="current-password" required />
    </div>
    {erreur && (
      <p className="erreur" role="alert">
        {erreur}
      </p>
    )}
    <button className="principal" disabled={occupe}>
      Se connecter
    </button>
    <button type="button" className="secondaire" onClick={versCode}>
      J'ai un code d'invitation
    </button>
  </form>
)

/** Page de connexion. Sur grand écran, le jumeau 3D présente le projet pendant ce temps. */
export function Connexion({ surConnexion, versCode }) {
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const envoyer = async e => {
    e.preventDefault()
    setOccupe(true)
    setErreur('')
    const f = new FormData(e.currentTarget)
    try {
      const u = await api('/connexion', { email: f.get('email'), mot_de_passe: f.get('mdp') })
      if (DANS_APP && !MOBILES.includes(u.role)) {
        await api('/deconnexion', {})
        throw new Error(
          'Cette application est réservée aux patients et aux médecins. Utilisez MedTwin sur un ordinateur.',
        )
      }
      surConnexion(u)
    } catch (x) {
      setErreur(x.message)
      setOccupe(false)
    }
  }
  if (DANS_APP)
    return (
      <div className="mobile accueil">
        <header>
          <Logo taille={84} />
          <h1>MedTwin</h1>
          <p>Chaque patient comparé à lui-même.</p>
        </header>
        <main>{formulaire(erreur, occupe, envoyer, versCode)}</main>
      </div>
    )
  return (
    <div className="connexion">
      <section>
        {matchMedia('(min-width: 800px)').matches && (
          <div className="scene">
            <Suspense fallback={null}>
              <Jumeau3D vitrine etats={AUCUN} bpm={64} surChoix={rien} />
            </Suspense>
          </div>
        )}
        <strong className="marque">
          <Logo taille={44} />
          MedTwin AI
        </strong>
        <h1>Chaque patient comparé à lui-même</h1>
        <p>Prototype. Tous les patients sont fictifs.</p>
      </section>
      <main>{formulaire(erreur, occupe, envoyer, versCode)}</main>
    </div>
  )
}

/** Première venue : la personne prouve qu'elle a reçu le code, puis choisit elle-même son mot de passe. */
export function Activation({ codeInitial, surActivation, retour }) {
  const [code, setCode] = useState(codeInitial)
  const [pour, setPour] = useState(null) // à qui appartient ce code
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const faire = async action => {
    setErreur('')
    setOccupe(true)
    try {
      await action()
    } catch (x) {
      setErreur(x.message)
    } finally {
      setOccupe(false)
    }
  }
  const verifier = e => {
    e.preventDefault()
    faire(async () => {
      const r = await api('/activation/code', { code })
      if (DANS_APP && !MOBILES.includes(r.role)) throw new Error('Ce compte s’utilise sur un ordinateur.')
      setPour(r)
    })
  }
  const activer = e => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    if (f.get('mdp') !== f.get('mdp2')) return setErreur('Les deux mots de passe sont différents.')
    faire(async () => {
      await api('/activation', {
        code,
        mot_de_passe: f.get('mdp'),
        ...(pour.role === 'patient' && { email: f.get('email') }),
      })
      surActivation(await api('/moi'))
    })
  }
  const pro = pour && pour.role !== 'patient'
  return (
    <div className="mobile">
      <header>
        <strong className="marque">
          <Logo />
          MedTwin AI
        </strong>
        <h1>
          {!pour ? "Saisissez votre code d'invitation" : pro ? `Bienvenue, ${pour.nom}` : 'Protégez votre compte'}
        </h1>
        <p>
          {!pour
            ? 'Votre médecin ou votre administrateur vous l’a remis.'
            : pro
              ? 'Choisissez votre mot de passe. Vous seul le connaîtrez, pas même l’administrateur.'
              : 'Vous seul connaissez ce mot de passe, pas même votre médecin.'}
        </p>
      </header>
      <main>
        {!pour ? (
          <form className="formulaire" onSubmit={verifier}>
            <div className="champ">
              <label htmlFor="code">Code à 6 caractères</label>
              <input
                id="code"
                className="grandCode"
                autoCapitalize="characters"
                autoComplete="off"
                required
                minLength="6"
                maxLength="6"
                value={code}
                onChange={e => setCode(e.target.value.toUpperCase().trim())}
              />
            </div>
            {erreur && (
              <p className="erreur" role="alert">
                {erreur}
              </p>
            )}
            <button className="principal" disabled={occupe}>
              Continuer
            </button>
            <button type="button" className="secondaire" onClick={retour}>
              J'ai déjà un compte
            </button>
          </form>
        ) : (
          <form className="formulaire" onSubmit={activer}>
            <div className="champ">
              <label htmlFor="email">Votre e-mail</label>
              <input
                key={pour.role}
                id="email"
                name="email"
                type="email"
                autoComplete="username"
                required
                readOnly={pro}
                defaultValue={pour.email}
              />
            </div>
            <div className="champ">
              <label htmlFor="mdp">Mot de passe, 10 caractères minimum</label>
              <input id="mdp" name="mdp" type="password" autoComplete="new-password" minLength="10" required />
            </div>
            <div className="champ">
              <label htmlFor="mdp2">Confirmer le mot de passe</label>
              <input id="mdp2" name="mdp2" type="password" autoComplete="new-password" minLength="10" required />
            </div>
            {erreur && (
              <p className="erreur" role="alert">
                {erreur}
              </p>
            )}
            <button className="principal" disabled={occupe}>
              Activer mon compte
            </button>
            <button
              type="button"
              className="secondaire"
              onClick={() => {
                setErreur('')
                setPour(null)
              }}
            >
              Changer le code
            </button>
          </form>
        )}
      </main>
    </div>
  )
}
