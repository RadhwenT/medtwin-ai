import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/hanken-grotesk'
import './style.css'
import { api, DANS_APP } from './api'
import { Activation, Connexion } from './Acces'
import Admin from './Admin'
import Cloche from './Cloche'
import Formation from './Formation'
import Logo from './Logo'
import Medecin from './Medecin'
import MedecinMobile from './MedecinMobile'
import Patient from './Patient'

const codeDuLien = new URLSearchParams(location.hash.slice(1)).get('invitation')?.slice(0, 6).toUpperCase() ?? ''
if (codeDuLien) history.replaceState(null, '', location.pathname) // le code ne reste pas dans l'adresse

/** Choisit l'écran selon le rôle et l'appareil. Le serveur vérifie de toute façon chaque accès. */
function App() {
  const [moi, setMoi] = useState(undefined)
  const [activation, setActivation] = useState(!!codeDuLien)
  const [panne, setPanne] = useState('')
  useEffect(() => {
    api('/moi').then(setMoi, e => {
      setMoi(null)
      if (e.statut !== 401) setPanne(e.message)
    })
    const fin = () => setMoi(null)
    addEventListener('session-finie', fin)
    return () => removeEventListener('session-finie', fin)
  }, [])
  const quitter = () =>
    api('/deconnexion', {})
      .catch(() => {})
      .finally(() => setMoi(null))
  if (moi === undefined) return <p className="attente">Chargement…</p>
  const entrer = u => {
    setMoi(u)
    setActivation(false)
    setPanne('')
  }
  if (!moi || (activation && codeDuLien))
    return (
      <>
        {panne && (
          <p className="erreur bandeau" role="alert">
            {panne}
          </p>
        )}
        {activation ? (
          <Activation codeInitial={codeDuLien} surActivation={entrer} retour={() => setActivation(false)} />
        ) : (
          <Connexion surConnexion={entrer} versCode={() => setActivation(true)} />
        )}
      </>
    )
  if (moi.role === 'patient') return <Patient moi={moi} quitter={quitter} />
  if (moi.role === 'etudiant') return <Formation quitter={quitter} />
  if (moi.role === 'medecin' && (DANS_APP || matchMedia('(max-width: 700px)').matches))
    return <MedecinMobile moi={moi} quitter={quitter} />
  return (
    <div className="page">
      <header className="barre">
        <strong className="marque">
          <Logo />
          MedTwin AI
        </strong>
        {moi.role === 'medecin' && <Cloche />}
        <button className="quitter" onClick={quitter}>
          Se déconnecter
        </button>
      </header>
      {moi.role === 'admin' ? <Admin /> : <Medecin />}
    </div>
  )
}

createRoot(document.getElementById('root')).render(<App />)
