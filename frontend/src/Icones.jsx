// Icônes dessinées pour le projet, toutes sur une grille de 24 sur 24.
const T = {
  frequence_cardiaque: (
    <path d="M12 20C7 16.200 3 12.900 3 8.700 3 6 5 4.200 7.400 4.200c1.900 0 3.600 1 4.600 2.700 1-1.700 2.700-2.700 4.600-2.700C19 4.200 21 6 21 8.700c0 4.200-4 7.500-9 11.300ZM3.600 11.500h4.200l1.700-3 2.700 5.500 1.700-2.500h2.600" />
  ),
  poids: (
    <>
      <rect x="3.500" y="4" width="17" height="16.500" rx="4" />
      <path d="M8 9.500a5.600 5.600 0 0 1 8 0M12 12.500l2-3.200" />
    </>
  ),
  oxygene: (
    <path d="M12 3.500c3.800 4.300 6 7.300 6 10.400a6 6 0 0 1-12 0c0-3.100 2.200-6.100 6-10.400ZM9.300 14.200a2.800 2.800 0 0 0 2.600 2.800" />
  ),
  tension: (
    <>
      <path d="M4.200 17.500a9 9 0 1 1 15.600 0" />
      <path d="M12 13.500l3.800-4.200M7 13h.01M12 7.700h.01" />
      <circle cx="12" cy="13.500" r="1.300" />
    </>
  ),
  temperature: <path d="M14.500 13.800V6a2.500 2.500 0 0 0-5 0v7.800a4.300 4.300 0 1 0 5 0ZM12 9v8" />,
  sante: <path d="M3.500 11.500 12 4.200l8.500 7.300M6 9.800V20h12V9.800M9 15h2l1-2.500 1.400 4L14.300 15H15" />,
  mesurer: <path d="M12 5v14M5 12h14" />,
  assistant: (
    <path d="M4 6.500A2.500 2.500 0 0 1 6.500 4h11A2.500 2.500 0 0 1 20 6.500v7a2.500 2.500 0 0 1-2.500 2.500H11l-4.500 4v-4A2.500 2.500 0 0 1 4 13.500ZM8.500 8.500h7M8.500 12h4.500" />
  ),
  accords: (
    <path d="M12 3.500 19 6v5.500c0 4.300-2.900 7.500-7 9-4.100-1.500-7-4.700-7-9V6ZM8.800 12l2.300 2.300 4.200-4.600" />
  ),
  medicament: (
    <>
      <rect x="3" y="8.300" width="18" height="7.400" rx="3.700" transform="rotate(-40 12 12)" />
      <path d="M9.700 9.200l4.700 5.600" />
    </>
  ),
  rapport: (
    <path d="M6.500 3.500h7.500l4 4v13H6.500ZM14 3.500v4h4M12.200 10.500v6M9.700 14.200l2.500 2.500 2.500-2.500" />
  ),
  envoyer: <path d="M4 12h15M13 6l6 6-6 6" />,
  retour: <path d="M15 5l-7 7 7 7" />,
  son: <path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500ZM15.500 9a4.300 4.300 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11" />,
  telephone: (
    <path d="M6.500 3.800 9.300 4l1.500 4-2 1.700a12.500 12.500 0 0 0 5.500 5.500l1.700-2 4 1.500.2 2.800a2.400 2.400 0 0 1-2.500 2.500C10.500 19.500 4.500 13.500 4 6.300a2.400 2.400 0 0 1 2.500-2.500Z" />
  ),
}
/** Affiche une icône par son nom, dans la couleur du texte qui l'entoure. */
export default function Icone({ nom, taille = 24 }) {
  return (
    <svg
      width={taille}
      height={taille}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {T[nom]}
    </svg>
  )
}
