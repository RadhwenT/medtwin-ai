// Tous les textes et formats partagés par les écrans.

/** Nombre à la française : une décimale pour le poids et la température, aucune sinon. */
export const nombre = (v, type) =>
  v.toLocaleString('fr-FR', {
    minimumFractionDigits: ['poids', 'temperature'].includes(type) ? 1 : 0,
    maximumFractionDigits: ['poids', 'temperature'].includes(type) ? 1 : 0,
  })
export const ROLES = {
  admin: 'Administrateur',
  medecin: 'Médecin',
  patient: 'Patient',
  etudiant: 'Étudiant',
  inconnu: 'Inconnu',
}
// Dates et durées en français.
export const jourCourt = iso => new Date(iso + 'T12:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
export const moment = iso =>
  new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
export const duree = (de, a) => Math.round((new Date(a) - new Date(de)) / 864e5) + 1
export const depuis = n => (n > 1 ? `depuis ${n} jours` : "aujourd'hui")

// Noms courts, pour les tableaux et les tuiles.
export const COURTS = {
  frequence_cardiaque: 'Fréquence cardiaque',
  poids: 'Poids',
  oxygene: 'Oxygène',
  tension: 'Tension',
  temperature: 'Température',
}
// Les seuils fixes classiques auxquels MedTwin se compare (les mêmes que dans evaluation.py).
export const SEUILS = { frequence_cardiaque: 100, oxygene: 92, tension: 160, temperature: 38 }

// La même mesure ne se dit pas pareil au médecin et au patient.
export const MEDECIN = {
  frequence_cardiaque: 'Son cœur au repos',
  poids: 'Son poids',
  oxygene: 'Son oxygène',
  tension: 'Sa tension',
  temperature: 'Sa température',
}
export const PATIENT = {
  frequence_cardiaque: {
    hausse: "Votre cœur bat plus vite que d'habitude",
    baisse: "Votre cœur bat plus lentement que d'habitude",
  },
  poids: { hausse: "Votre poids augmente plus que d'habitude", baisse: "Votre poids baisse plus que d'habitude" },
  oxygene: {
    hausse: "Votre oxygène est plus haut que d'habitude",
    baisse: "Votre oxygène est plus bas que d'habitude",
  },
  tension: {
    hausse: "Votre tension est plus haute que d'habitude",
    baisse: "Votre tension est plus basse que d'habitude",
  },
  temperature: {
    hausse: "Votre température est plus haute que d'habitude",
    baisse: "Votre température est plus basse que d'habitude",
  },
}
// Pistes de prototype, à faire valider par un médecin.
export const PISTES = {
  frequence_cardiaque: 'Examen clinique, ECG si besoin',
  poids: 'Œdèmes, apports en sel',
  oxygene: 'Auscultation, nouvelle saturation',
  tension: 'Nouvelle mesure au repos',
  temperature: "Recherche d'une infection",
}

/** Compare sans accents ni majuscules, et dans n'importe quel ordre : « mansour lei » trouve Leïla Mansour. */
const simple = t =>
  t
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
export const trouve = (p, recherche) =>
  simple(recherche)
    .split(/\s+/)
    .filter(Boolean)
    .every(mot =>
      simple(`${p.prenom} ${p.nom}`)
        .split(/[\s-]+/)
        .some(x => x.startsWith(mot)),
    )

// Heures des notifications, données en secondes par le serveur.
export const heure = t => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
export const heureOuJour = t =>
  new Date(t * 1000).toDateString() === new Date().toDateString()
    ? heure(t)
    : new Date(t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
export const aujourdhui = () => {
  const d = new Date()
  return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10)
}

// Explications au patient : informer sans poser de diagnostic. À faire relire par un médecin.
export const COMPRENDRE = {
  frequence_cardiaque: {
    quoi: 'Au repos, votre cœur bat presque toujours au même rythme.',
    hausse:
      "Il peut accélérer après un effort, un café, une mauvaise nuit ou une fièvre. S'il reste rapide, votre médecin doit savoir pourquoi.",
    baisse:
      'Il peut ralentir pendant le repos ou avec certains traitements. Votre médecin vérifie que c’est normal pour vous.',
  },
  poids: {
    quoi: 'Votre poids varie peu d’un jour à l’autre.',
    hausse: 'Une prise rapide, en quelques jours, vient souvent de l’eau que le corps garde, pas de la nourriture.',
    baisse: 'Une perte rapide peut venir d’un manque d’eau. Pensez à boire normalement et signalez-le.',
  },
  oxygene: {
    quoi: 'C’est la part d’oxygène transportée par votre sang.',
    hausse: 'Une valeur haute n’est pas un souci.',
    baisse:
      'Des doigts froids peuvent fausser la mesure : réchauffez-les et recommencez. Si elle reste basse, votre médecin doit le savoir.',
  },
  tension: {
    quoi: 'C’est la pression du sang dans vos artères.',
    hausse: 'Elle monte avec le stress, le sel ou un médicament oublié. Reposez-vous 5 minutes et remesurez.',
    baisse: 'Elle peut baisser avec la chaleur, le manque d’eau ou un traitement. Levez-vous doucement.',
  },
  temperature: {
    quoi: 'Votre corps reste presque toujours à la même température.',
    hausse: 'Elle monte souvent quand le corps se défend contre une infection.',
    baisse: 'Vérifiez le thermomètre et recommencez.',
  },
}
