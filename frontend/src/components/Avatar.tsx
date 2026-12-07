/**
 * Avatar 2D (SVG) d'une femme africaine, animé par le niveau de la voix.
 *
 * Volontairement simple et sans dépendance : il sert de base au prototype.
 * Pour aller plus loin, remplacer ce composant par :
 *  - un modèle 3D (.glb, Ready Player Me ou Blender) animé avec Three.js / react-three-fiber,
 *    en pilotant les blendshapes de la bouche avec `mouthOpen` ou des visèmes ;
 *  - ou un service d'avatar vidéo (HeyGen, D-ID, Simli) qui gère lui-même le lip-sync.
 * L'identité visuelle (tenue, nom, voix) doit être validée par la BEAC.
 */
type State = "idle" | "listening" | "thinking" | "speaking";

interface Props {
  mouthOpen: number; // 0..1
  state: State;
}

export default function Avatar({ mouthOpen, state }: Props) {
  const open = Math.max(0, Math.min(1, mouthOpen));
  const mouthH = 1.5 + open * 11;
  const mouthW = 22 - open * 4;

  return (
    <div className={`avatar avatar--${state}`}>
      <svg viewBox="0 0 300 340" role="img" aria-label="Assistante virtuelle">
        <defs>
          <pattern id="wax" width="24" height="24" patternUnits="userSpaceOnUse">
            <rect width="24" height="24" fill="#0f7a5c" />
            <circle cx="12" cy="12" r="7" fill="#f2a516" />
            <circle cx="12" cy="12" r="3" fill="#c0392b" />
            <circle cx="0" cy="0" r="4" fill="#f6e3b4" />
            <circle cx="24" cy="24" r="4" fill="#f6e3b4" />
          </pattern>
          <radialGradient id="skin" cx="50%" cy="40%" r="60%">
            <stop offset="0%" stopColor="#9a6337" />
            <stop offset="100%" stopColor="#6e4220" />
          </radialGradient>
        </defs>

        {/* Épaules et tenue en pagne wax */}
        <path d="M40 340 C50 270 100 250 150 250 C200 250 250 270 260 340 Z" fill="url(#wax)" />
        <path d="M118 250 L150 290 L182 250 Z" fill="url(#skin)" />
        {/* Cou */}
        <rect x="128" y="200" width="44" height="58" rx="18" fill="url(#skin)" />

        {/* Visage */}
        <ellipse cx="150" cy="160" rx="62" ry="74" fill="url(#skin)" />
        {/* Oreilles et boucles d'oreilles dorées */}
        <ellipse cx="89" cy="168" rx="9" ry="15" fill="#7a4a25" />
        <ellipse cx="211" cy="168" rx="9" ry="15" fill="#7a4a25" />
        <circle cx="89" cy="192" r="8" fill="none" stroke="#e0b100" strokeWidth="3" />
        <circle cx="211" cy="192" r="8" fill="none" stroke="#e0b100" strokeWidth="3" />

        {/* Foulard (attaché) */}
        <path
          d="M82 140 C70 60 120 30 160 34 C215 38 238 80 222 140 C205 110 180 100 150 100 C120 100 98 112 82 140 Z"
          fill="#c0392b"
        />
        <path d="M100 96 C130 70 180 68 210 98" stroke="#f2a516" strokeWidth="7" fill="none" />
        <path d="M95 118 C130 92 175 90 215 118" stroke="#0f7a5c" strokeWidth="5" fill="none" />
        <path d="M205 50 C240 30 255 60 236 78 C226 66 214 60 205 50 Z" fill="#a93226" />

        {/* Sourcils */}
        <path d="M112 136 Q126 128 140 135" stroke="#2b1a0e" strokeWidth="4" fill="none" strokeLinecap="round" />
        <path d="M160 135 Q174 128 188 136" stroke="#2b1a0e" strokeWidth="4" fill="none" strokeLinecap="round" />

        {/* Yeux (clignement en CSS) */}
        <g className="eyes">
          <ellipse cx="127" cy="152" rx="10" ry="7" fill="#fff" />
          <ellipse cx="173" cy="152" rx="10" ry="7" fill="#fff" />
          <circle cx="127" cy="152" r="5" fill="#2b1a0e" />
          <circle cx="173" cy="152" r="5" fill="#2b1a0e" />
          <circle cx="129" cy="150" r="1.5" fill="#fff" />
          <circle cx="175" cy="150" r="1.5" fill="#fff" />
        </g>

        {/* Nez */}
        <path d="M150 158 Q146 178 140 184 Q150 190 160 184 Q154 178 150 158" fill="#5e3818" opacity="0.6" />

        {/* Bouche animée */}
        <g transform="translate(150 206)">
          <ellipse rx={mouthW} ry={mouthH} fill="#3a1410" />
          {open > 0.3 && <ellipse cy={-mouthH + 3} rx={mouthW * 0.6} ry="2.5" fill="#f4f1ea" />}
          <path
            d={`M${-mouthW - 2} 0 Q0 ${-mouthH - 6} ${mouthW + 2} 0`}
            stroke="#8e3b2e"
            strokeWidth="5"
            fill="none"
            strokeLinecap="round"
          />
          <path
            d={`M${-mouthW - 2} 0 Q0 ${mouthH + 7} ${mouthW + 2} 0`}
            stroke="#9c4535"
            strokeWidth="6"
            fill="none"
            strokeLinecap="round"
          />
        </g>
      </svg>
    </div>
  );
}
