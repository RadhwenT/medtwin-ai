/** Le cœur du logo, vivant : à gauche le patient d'aujourd'hui, à droite sa normale.
 *  Il bat au rythme mesuré. Les deux moitiés s'écartent quand le patient sort de sa normale. */
export default function CoeurJumeau({ bpm, ecart }) {
  return (
    <div className={'coeurJumeau' + (ecart ? ' ecart' : '')} style={{ '--battement': `${60 / (bpm || 60)}s` }}>
      <svg viewBox="-18 -18 100 100" aria-hidden="true">
        <circle className="onde" cx="32" cy="32" r="34" />
        <circle className="onde deux" cx="32" cy="32" r="34" />
        <circle className="anneau" cx="32" cy="32" r="45" strokeDasharray="2 5" />
        <g className="bat">
          <path
            className="moi"
            d="M30 17.500C27.400 11.600 22 8 16.600 8 8.900 8 3 14.100 3 22.300 3 36.600 17 46.400 30 57Z"
          />
          <path
            className="lui"
            d="M37.400 13.500A15 15 0 0 1 47.400 8 15 15 0 0 1 57.300 13.500ZM34 17.500H59.700A15.500 15.500 0 0 1 61 23H34ZM34 27H60.600A21 21 0 0 1 58.300 32.500H34ZM34 36.500H55.800A40 40 0 0 1 50.800 42H34ZM34 46H46.600L40 51.500H34Z"
          />
        </g>
      </svg>
      {bpm && (
        <p>
          <b>{Math.round(bpm)}</b> bpm
        </p>
      )}
    </div>
  )
}
