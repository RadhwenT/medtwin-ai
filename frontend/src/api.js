import { useCallback, useEffect, useRef, useState } from 'react'

// Vrai dans l'application Android.
export const DANS_APP = navigator.userAgent.includes('MedTwinAndroid')

/** Appelle le serveur. Sans `corps` : lecture. Avec `corps` : envoi. Une erreur porte un texte lisible. */
export async function api(chemin, corps) {
  let r
  try {
    r = await fetch(
      '/api' + chemin,
      corps === undefined
        ? undefined
        : {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify(corps),
          },
    )
  } catch {
    throw new Error('Le serveur ne répond pas. Vérifiez que lancer.bat est ouvert.')
  }
  const d = await r.json().catch(() => ({}))
  if (!r.ok) {
    if (r.status === 401 && chemin !== '/connexion' && chemin !== '/moi')
      window.dispatchEvent(new Event('session-finie'))
    const e = new Error(typeof d.detail === 'string' ? d.detail : 'Vérifiez les champs saisis.')
    e.statut = r.status
    throw e
  }
  return d
}

/** Charge une route et la recharge à la demande. Ignore les réponses arrivées trop tard. */
export function useDonnees(chemin) {
  const [etat, setEtat] = useState({ chemin: null, donnees: null, erreur: '' })
  const tour = useRef(0)
  const recharger = useCallback(async () => {
    const n = ++tour.current
    if (!chemin) return
    try {
      const donnees = await api(chemin)
      if (n === tour.current) setEtat({ chemin, donnees, erreur: '' })
    } catch (e) {
      if (n === tour.current)
        setEtat(s => ({ chemin, donnees: s.chemin === chemin ? s.donnees : null, erreur: e.message }))
    }
  }, [chemin])
  useEffect(() => {
    recharger()
    return () => {
      tour.current++
    }
  }, [recharger])
  const actuel = etat.chemin === chemin
  return { donnees: actuel ? etat.donnees : null, erreur: actuel ? etat.erreur : '', recharger }
}

/** Temps réel : le serveur annonce un changement, l'écran recharge ses données. */
export function useTempsReel(surEvenement) {
  const f = useRef(surEvenement)
  useEffect(() => {
    f.current = surEvenement
  })
  useEffect(() => {
    let ws,
      minuterie,
      fini = false,
      coupe = false,
      dernier = 0
    // Sur ordinateur, on dit si quelqu'un est vraiment devant l'écran : sinon, c'est le téléphone qui sonne.
    const signaler = () => {
      if (ws?.readyState !== 1 || document.hidden || Date.now() - dernier < 10000) return
      dernier = Date.now()
      ws.send('actif')
    }
    const cacher = () => {
      if (document.hidden && ws?.readyState === 1) {
        dernier = 0
        ws.send('absent')
      }
    }
    const gestes = DANS_APP ? [] : ['pointermove', 'pointerdown', 'keydown', 'wheel']
    gestes.forEach(g => addEventListener(g, signaler, { passive: true }))
    if (!DANS_APP) document.addEventListener('visibilitychange', cacher)
    const ouvrir = () => {
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`)
      ws.onopen = () => {
        if (coupe) f.current({ evenement: 'reconnexion' })
        coupe = false
      }
      ws.onmessage = m => f.current(JSON.parse(m.data))
      ws.onclose = e => {
        if (!fini && e.code !== 4401) {
          coupe = true
          minuterie = setTimeout(ouvrir, 1500)
        }
      }
    }
    ouvrir()
    return () => {
      fini = true
      clearTimeout(minuterie)
      gestes.forEach(g => removeEventListener(g, signaler))
      document.removeEventListener('visibilitychange', cacher)
      ws.close()
    }
  }, [])
}

/** Une notification touchée ouvre l'app au bon endroit, par exemple « #patient=3 ». */
export function useLien(surLien) {
  const f = useRef(surLien)
  useEffect(() => {
    f.current = surLien
  })
  useEffect(() => {
    const lire = () => {
      if (location.hash.length < 2) return
      const l = new URLSearchParams(location.hash.slice(1))
      history.replaceState(null, '', location.pathname)
      f.current(l)
    }
    lire()
    addEventListener('hashchange', lire)
    return () => removeEventListener('hashchange', lire)
  }, [])
}

/** Vrai quand la page est à l'écran : une page cachée n'a rien « vu ». */
export function useVisible() {
  const [v, setV] = useState(!document.hidden)
  useEffect(() => {
    const f = () => setV(!document.hidden)
    document.addEventListener('visibilitychange', f)
    return () => document.removeEventListener('visibilitychange', f)
  }, [])
  return v
}
