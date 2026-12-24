/** Un cœur en deux moitiés : à gauche le patient, à droite son jumeau numérique. */
export default function Logo({ taille = 30, plein = '#fff', jumeau = '#6FDDF5' }) {
  return (
    <svg width={taille} height={taille} viewBox="0 0 64 64" aria-hidden="true" className="logo">
      <path fill={plein} d="M30 17.5C27.4 11.6 22 8 16.6 8 8.9 8 3 14.1 3 22.3 3 36.6 17 46.400 30 57Z" />
      <path
        fill={jumeau}
        d="M37.400 13.500A15 15 0 0 1 47.400 8 15 15 0 0 1 57.300 13.500ZM34 17.500H59.700A15.500 15.500 0 0 1 61 23H34ZM34 27H60.600A21 21 0 0 1 58.300 32.500H34ZM34 36.500H55.800A40 40 0 0 1 50.800 42H34ZM34 46H46.600L40 51.500H34Z"
      />
    </svg>
  )
}
