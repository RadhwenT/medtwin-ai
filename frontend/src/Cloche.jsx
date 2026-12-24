import { useEffect, useRef, useState } from 'react'
import { api, useDonnees, useTempsReel } from './api'
import { heure } from './textes'

/** Ce que devient une notification, en une phrase : le médecin sait pourquoi son téléphone sonne ou non. */
export const etatNotification = n =>
  n.prevue
    ? `Partira à ${heure(n.du)}, après vos heures de repos`
    : n.vue
      ? `Vue à ${heure(n.vue)}`
      : n.tel
        ? `Sur votre téléphone depuis ${heure(n.tel)}${n.relances ? `, relancée ${n.relances} fois` : ''}`
        : `Arrivée à ${heure(n.du)}`

/** Interrupteur « de garde » : tout passe, même la nuit. */
export function Garde({ active, recharger }) {
  const changer = e => api('/notifications/garde', { active: e.target.checked }).then(recharger, recharger)
  return (
    <label className="garde">
      <input type="checkbox" role="switch" checked={active} onChange={changer} />
      <span>
        <strong>{active ? 'Vous êtes de garde' : 'Je suis de garde'}</strong>
        {active
          ? 'Tout arrive tout de suite, même la nuit.'
          : 'Entre 21 h et 7 h, seules les urgences vous réveillent.'}
      </span>
    </label>
  )
}

/** Les notifications du médecin sur son ordinateur. */
export default function Cloche() {
  const { donnees, recharger } = useDonnees('/notifications')
  const [ouverte, setOuverte] = useState(false),
    [droit, setDroit] = useState(() => ('Notification' in window ? Notification.permission : 'denied'))
  const boite = useRef(),
    deja = useRef(null)
  useTempsReel(recharger)
  const liste = donnees?.liste ?? [],
    nouvelles = liste.filter(n => !n.vue && !n.prevue)
  useEffect(() => {
    // onglet caché : une bulle Windows, sans rien de personnel
    if (!donnees) return
    const ids = nouvelles.map(n => n.id)
    if (deja.current && document.hidden && droit === 'granted' && ids.some(i => !deja.current.includes(i))) {
      const b = new Notification('MedTwin', { body: 'Un patient a besoin de votre avis.', tag: 'medtwin' })
      b.onclick = () => {
        window.focus()
        setOuverte(true)
        b.close()
      }
    }
    deja.current = ids
  }, [donnees])
  useEffect(() => {
    if (!ouverte) return
    const f = e => {
      if (e.key === 'Escape' || (e.type === 'pointerdown' && !boite.current.contains(e.target))) setOuverte(false)
    }
    addEventListener('pointerdown', f)
    addEventListener('keydown', f)
    return () => {
      removeEventListener('pointerdown', f)
      removeEventListener('keydown', f)
    }
  }, [ouverte])
  return (
    <div className="cloche" ref={boite}>
      <button
        aria-expanded={ouverte}
        aria-label={`Notifications, ${nouvelles.length} non vues`}
        onClick={() => setOuverte(!ouverte)}
      >
        <svg
          width="24"
          height="24"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M6 10a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 16 6 10M10 20.5a2.2 2.2 0 0 0 4 0" />
        </svg>
        {nouvelles.length > 0 && <b>{nouvelles.length}</b>}
      </button>
      {ouverte && (
        <section className="tiroir" aria-label="Notifications">
          {donnees && <Garde active={donnees.garde} recharger={recharger} />}
          {droit === 'default' && (
            <button className="lien" onClick={() => Notification.requestPermission().then(setDroit)}>
              M'avertir aussi sur cet ordinateur
            </button>
          )}
          {!liste.length && (
            <p className="discret">Rien pour l'instant. Vous serez prévenu ici et sur votre téléphone.</p>
          )}
          <ul>
            {liste.map(n => (
              <li key={n.id} className={(n.vue ? 'vue ' : '') + n.priorite}>
                <button
                  onClick={() => {
                    if (n.patient_id) location.hash = `patient=${n.patient_id}`
                    setOuverte(false)
                  }}
                >
                  <strong>{n.titre}</strong>
                  <span>{n.corps}</span>
                  <small>{etatNotification(n)}</small>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
