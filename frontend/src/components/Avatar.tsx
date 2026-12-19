/**
 * Avatar 2D (SVG) de l'assistante, identique au prototype de référence
 * (/prototype/prototype_assistante.html) : cheveux bouclés, tailleur vert,
 * boucles d'oreilles dorées, léger balancement, hochement de tête et clignement des yeux.
 *
 * La bouche est pilotée par `mouthOpen` (0..1), calculé à partir du niveau de la voix
 * (voir hooks/useLipSync.ts). Au repos, elle garde un léger sourire.
 * L'identité visuelle (tenue, nom, voix) doit être validée par la BEAC.
 */
export type AvatarState = "idle" | "listening" | "thinking" | "speaking";

interface Props {
  mouthOpen: number; // 0..1
  state: AvatarState;
}

/** Bouche : sourire au repos ; en parlant, les lèvres s'écartent en gardant le sourire. */
function Mouth({ open: o }: { open: number }) {
  const yu = 4 - 7 * o;
  const yl = 4 + 9 * o;
  const W = 16;
  return (
    <g transform="translate(150 207)">
      {o > 0.05 && <path d={`M${-W} -2.5 Q0 ${yu} ${W} -2.5 Q0 ${yl} ${-W} -2.5 Z`} fill="#3a1014" />}
      {o > 0.28 && (
        <path
          d={`M-11 ${yu * 0.5 - 1} Q0 ${yu + 0.5} 11 ${yu * 0.5 - 1} L10 ${yu * 0.5 + 2.2} Q0 ${yu + 3.6} -10 ${yu * 0.5 + 2.2} Z`}
          fill="#f7f2ea"
        />
      )}
      <path d={`M${-W - 1} -3 Q-8 -9 0 -6 Q8 -9 ${W + 1} -3 Q0 ${yu} ${-W - 1} -3 Z`} fill="#9a3446" />
      <path d={`M${-W} -2.5 Q0 ${yl} ${W} -2.5 Q0 ${yl + 9} ${-W} -2.5 Z`} fill="#b04a5e" />
      <path
        d={`M${-W - 1} -3 q-2 -.6 -3.4 -3 M${W + 1} -3 q2 -.6 3.4 -3`}
        stroke="#6e3a26"
        strokeWidth="1.4"
        fill="none"
        strokeLinecap="round"
      />
      <ellipse cx="2" cy={yl + 4.5} rx="5" ry="1.3" fill="#f1b3bc" opacity=".55" />
    </g>
  );
}

export default function Avatar({ mouthOpen, state }: Props) {
  const open = Math.max(0, Math.min(1, mouthOpen));
  return (
    <div className={`avatar ${state === "idle" ? "" : state}`}>
      <svg viewBox="0 0 300 340" role="img" aria-label="Assistante virtuelle">
        <defs>
          <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f7ead8"/><stop offset="1" stopColor="#e9cfae"/></linearGradient>
          <radialGradient id="skin" cx="46%" cy="40%" r="62%"><stop offset="0" stopColor="#bd8150"/><stop offset=".65" stopColor="#9a6036"/><stop offset="1" stopColor="#7a4626"/></radialGradient>
          <linearGradient id="neck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#6e3f22"/><stop offset=".45" stopColor="#93593a"/></linearGradient>
          <linearGradient id="blazer" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#16795f"/><stop offset="1" stopColor="#0b4a3a"/></linearGradient>
          <radialGradient id="blush" cx="50%" cy="50%" r="50%"><stop offset="0" stopColor="#e46a6e" stopOpacity=".22"/><stop offset="1" stopColor="#e0606a" stopOpacity="0"/></radialGradient>
          <radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stopColor="#ffe2c2" stopOpacity=".5"/><stop offset="1" stopColor="#ffe2c2" stopOpacity="0"/></radialGradient>
          <pattern id="wax" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="10" height="10" fill="#f2a516"/><circle cx="5" cy="5" r="3" fill="#c0392b"/><circle cx="5" cy="5" r="1.2" fill="#f6e3b4"/></pattern>
        </defs>
        <rect width="300" height="340" fill="url(#bg)"/>
        <circle cx="232" cy="70" r="70" fill="#fff4e2" opacity=".6"/>
        <g className="figure">
        <g className="hairback"><path d="M80 150 C74 80 120 52 150 52 C182 52 228 78 222 150 C226 186 218 214 204 226 C196 232 188 228 184 220 L116 220 C112 228 104 232 96 226 C82 214 74 186 80 150 Z" fill="#1c100a"/><circle cx="205.3" cy="202.6" r="13.3" fill="#1a0f09"/><circle cx="213.0" cy="195.7" r="12.9" fill="#2a180e"/><circle cx="211.3" cy="188.9" r="12.1" fill="#1a0f09"/><circle cx="213.0" cy="184.5" r="14.1" fill="#1a0f09"/><circle cx="222.1" cy="178.7" r="12.9" fill="#1a0f09"/><circle cx="220.8" cy="169.3" r="14.9" fill="#1a0f09"/><circle cx="221.8" cy="159.4" r="12.1" fill="#2a180e"/><circle cx="218.9" cy="153.0" r="14.1" fill="#1a0f09"/><circle cx="218.8" cy="147.2" r="10.9" fill="#1a0f09"/><circle cx="221.8" cy="135.3" r="10.3" fill="#1a0f09"/><circle cx="220.3" cy="131.2" r="13.9" fill="#21130b"/><circle cx="219.5" cy="123.0" r="11.5" fill="#1a0f09"/><circle cx="218.2" cy="113.9" r="12.9" fill="#2a180e"/><circle cx="214.0" cy="107.5" r="12.2" fill="#2a180e"/><circle cx="214.7" cy="98.9" r="12.1" fill="#21130b"/><circle cx="204.5" cy="95.4" r="10.2" fill="#2a180e"/><circle cx="199.9" cy="89.9" r="13.9" fill="#21130b"/><circle cx="197.5" cy="82.6" r="12.5" fill="#21130b"/><circle cx="190.5" cy="75.5" r="11.3" fill="#2a180e"/><circle cx="190.1" cy="70.7" r="13.5" fill="#2a180e"/><circle cx="184.0" cy="71.7" r="12.2" fill="#2a180e"/><circle cx="176.7" cy="68.3" r="10.1" fill="#21130b"/><circle cx="170.6" cy="65.1" r="12.5" fill="#1a0f09"/><circle cx="167.8" cy="59.2" r="11.2" fill="#21130b"/><circle cx="162.8" cy="60.7" r="10.8" fill="#21130b"/><circle cx="153.5" cy="63.2" r="14.1" fill="#2a180e"/><circle cx="145.1" cy="59.4" r="11.8" fill="#21130b"/><circle cx="144.2" cy="58.0" r="10.9" fill="#1a0f09"/><circle cx="135.6" cy="58.2" r="14.2" fill="#1a0f09"/><circle cx="126.4" cy="60.2" r="12.1" fill="#21130b"/><circle cx="123.2" cy="65.5" r="10.6" fill="#2a180e"/><circle cx="120.2" cy="71.5" r="13.7" fill="#21130b"/><circle cx="114.4" cy="76.4" r="14.4" fill="#2a180e"/><circle cx="105.2" cy="77.9" r="10.5" fill="#2a180e"/><circle cx="100.4" cy="81.3" r="14.9" fill="#21130b"/><circle cx="94.1" cy="88.1" r="10.3" fill="#1a0f09"/><circle cx="93.3" cy="95.8" r="14.7" fill="#2a180e"/><circle cx="85.3" cy="104.9" r="13.1" fill="#1a0f09"/><circle cx="87.1" cy="112.4" r="13.0" fill="#21130b"/><circle cx="80.3" cy="118.7" r="15.0" fill="#21130b"/><circle cx="81.1" cy="121.9" r="10.7" fill="#2a180e"/><circle cx="78.4" cy="129.1" r="14.1" fill="#1a0f09"/><circle cx="78.7" cy="136.4" r="14.8" fill="#21130b"/><circle cx="75.2" cy="147.0" r="10.1" fill="#2a180e"/><circle cx="76.5" cy="155.6" r="10.5" fill="#21130b"/><circle cx="78.8" cy="165.6" r="11.8" fill="#1a0f09"/><circle cx="80.1" cy="172.3" r="11.6" fill="#1a0f09"/><circle cx="82.4" cy="180.0" r="13.8" fill="#1a0f09"/><circle cx="86.1" cy="187.6" r="13.7" fill="#1a0f09"/><circle cx="84.0" cy="192.1" r="13.7" fill="#1a0f09"/><circle cx="91.9" cy="198.8" r="11.0" fill="#2a180e"/><circle cx="96.9" cy="205.0" r="14.7" fill="#21130b"/><circle cx="211.8" cy="153.1" r="5.7" fill="#2e1b10"/><circle cx="209.8" cy="141.8" r="6.4" fill="#2e1b10"/><circle cx="209.5" cy="132.6" r="7.4" fill="#2e1b10"/><circle cx="210.2" cy="118.4" r="6.2" fill="#2e1b10"/><circle cx="205.5" cy="108.1" r="7.4" fill="#352013"/><circle cx="199.5" cy="102.7" r="7.2" fill="#352013"/><circle cx="196.7" cy="93.4" r="7.2" fill="#2e1b10"/><circle cx="194.6" cy="79.6" r="6.8" fill="#352013"/><circle cx="187.1" cy="73.2" r="7.5" fill="#352013"/><circle cx="179.1" cy="68.5" r="6.6" fill="#2e1b10"/><circle cx="167.6" cy="66.6" r="7.2" fill="#2e1b10"/><circle cx="162.6" cy="64.3" r="6.3" fill="#2e1b10"/><circle cx="156.1" cy="58.5" r="5.8" fill="#352013"/><circle cx="145.8" cy="61.8" r="6.0" fill="#352013"/><circle cx="139.5" cy="59.1" r="7.2" fill="#352013"/><circle cx="130.5" cy="66.7" r="6.6" fill="#2e1b10"/><circle cx="122.0" cy="69.5" r="5.1" fill="#352013"/><circle cx="116.4" cy="75.9" r="7.3" fill="#2e1b10"/><circle cx="106.4" cy="82.3" r="7.2" fill="#2e1b10"/><circle cx="101.7" cy="90.9" r="6.7" fill="#2e1b10"/><circle cx="100.3" cy="97.3" r="5.6" fill="#2e1b10"/><circle cx="96.0" cy="110.1" r="6.7" fill="#2e1b10"/><circle cx="91.4" cy="121.3" r="6.5" fill="#2e1b10"/><circle cx="91.5" cy="131.4" r="6.6" fill="#352013"/><circle cx="90.1" cy="141.3" r="6.6" fill="#352013"/><circle cx="93.4" cy="156.2" r="5.6" fill="#352013"/></g>
        <path d="M134 206 C134 228 131 242 125 252 Q150 264 175 252 C169 242 166 228 166 206 Z" fill="url(#neck)"/>
        <path d="M28 340 C34 288 76 262 124 254 L150 292 L176 254 C224 262 266 288 272 340 Z" fill="url(#blazer)"/>
        <path d="M124 254 L150 312 L176 254 L168 252 L150 286 L132 252 Z" fill="#f8f2e8"/>
        <path d="M132 252 L150 286 L168 252 Z" fill="url(#neck)"/>
        <path d="M124 254 L104 294 L138 284 L150 312 Z" fill="#0d5a47"/>
        <path d="M176 254 L196 294 L162 284 L150 312 Z" fill="#0d5a47"/>
        <path d="M206 290 L232 286 L230 297 Z" fill="url(#wax)"/>
        <path d="M138 260 Q150 278 162 260" stroke="#e2bd5c" strokeWidth="1.6" fill="none"/>
        <circle cx="150" cy="271" r="2.8" fill="#f0cc66"/>
        <g className="head">
        <ellipse cx="104" cy="162" rx="7" ry="12" fill="#86502c"/>
        <ellipse cx="196" cy="162" rx="7" ry="12" fill="#86502c"/>
        <circle cx="103" cy="182" r="7" fill="none" stroke="#f0cc66" strokeWidth="2.2"/>
        <circle cx="197" cy="182" r="7" fill="none" stroke="#f0cc66" strokeWidth="2.2"/>
        <path d="M105 148 C105 102 195 102 195 148 C195 192 180 226 150 230 C120 226 105 192 105 148 Z" fill="url(#skin)"/>
        <ellipse cx="150" cy="128" rx="30" ry="14" fill="url(#glow)"/>
        <ellipse cx="121" cy="186" rx="15" ry="10" fill="url(#blush)"/>
        <ellipse cx="179" cy="186" rx="15" ry="10" fill="url(#blush)"/>
        <g className="hairfront"><circle cx="195.5" cy="129.3" r="8.3" fill="#1a0f09"/><circle cx="195.4" cy="124.6" r="7.6" fill="#21130b"/><circle cx="192.9" cy="120.8" r="7.5" fill="#2a180e"/><circle cx="188.9" cy="113.5" r="7.8" fill="#1a0f09"/><circle cx="186.2" cy="108.1" r="9.9" fill="#21130b"/><circle cx="181.4" cy="103.7" r="9.0" fill="#1a0f09"/><circle cx="173.6" cy="101.2" r="8.5" fill="#21130b"/><circle cx="169.5" cy="98.0" r="7.3" fill="#21130b"/><circle cx="162.4" cy="96.6" r="8.3" fill="#1a0f09"/><circle cx="158.2" cy="94.9" r="7.9" fill="#1a0f09"/><circle cx="151.4" cy="95.8" r="7.7" fill="#1a0f09"/><circle cx="145.4" cy="93.2" r="9.7" fill="#1a0f09"/><circle cx="140.4" cy="93.4" r="8.3" fill="#2a180e"/><circle cx="136.9" cy="95.4" r="7.4" fill="#2a180e"/><circle cx="130.5" cy="99.4" r="7.3" fill="#1a0f09"/><circle cx="126.2" cy="100.2" r="9.7" fill="#21130b"/><circle cx="121.9" cy="105.6" r="9.4" fill="#1a0f09"/><circle cx="116.1" cy="108.2" r="7.8" fill="#1a0f09"/><circle cx="111.5" cy="113.4" r="8.7" fill="#21130b"/><circle cx="108.7" cy="117.4" r="9.1" fill="#1a0f09"/><circle cx="107.2" cy="123.9" r="7.5" fill="#21130b"/><circle cx="103.5" cy="131.0" r="7.6" fill="#21130b"/><circle cx="193.5" cy="125.9" r="3.0" fill="#2e1b10"/><circle cx="189.0" cy="113.8" r="2.5" fill="#2e1b10"/><circle cx="178.3" cy="105.4" r="3.2" fill="#352013"/><circle cx="168.3" cy="100.0" r="3.8" fill="#352013"/><circle cx="156.8" cy="98.4" r="3.0" fill="#2e1b10"/><circle cx="143.6" cy="95.8" r="2.6" fill="#2e1b10"/><circle cx="130.3" cy="100.3" r="3.8" fill="#352013"/><circle cx="120.4" cy="104.7" r="3.8" fill="#352013"/><circle cx="113.3" cy="116.5" r="2.6" fill="#2e1b10"/><circle cx="105.1" cy="127.0" r="2.9" fill="#352013"/></g>
        <path d="M113 136 Q126 125 141 131" stroke="#1a0f09" strokeWidth="3" fill="none" strokeLinecap="round"/>
        <path d="M159 131 Q174 125 187 136" stroke="#1a0f09" strokeWidth="3" fill="none" strokeLinecap="round"/>
        <g transform="translate(150 153) scale(1.1) translate(-150 -153)"><g className="eyes">
          <path d="M116 155 Q128 144 140 154 Q128 159 116 155 Z" fill="#fdf8f2"/>
          <path d="M160 154 Q172 144 184 155 Q172 159 160 154 Z" fill="#fdf8f2"/>
          <circle cx="128" cy="153" r="5.2" fill="#4a2a16"/><circle cx="172" cy="153" r="5.2" fill="#4a2a16"/>
          <circle cx="128" cy="153" r="2.5" fill="#0d0705"/><circle cx="172" cy="153" r="2.5" fill="#0d0705"/>
          <circle cx="130" cy="151" r="1.5" fill="#fff"/><circle cx="174" cy="151" r="1.5" fill="#fff"/>
          <path d="M114 155 Q128 141 142 153" stroke="#120a06" strokeWidth="2.6" fill="none" strokeLinecap="round"/>
          <path d="M158 153 Q172 141 186 155" stroke="#120a06" strokeWidth="2.6" fill="none" strokeLinecap="round"/>
          <path d="M141 152 l3.5 -3 M186 155 l3 -3.2" stroke="#120a06" strokeWidth="1.6" strokeLinecap="round"/>
        </g></g>
        <path d="M117 148 Q128 139 140 146" stroke="#7a3d55" strokeWidth="2.2" fill="none" opacity=".3"/>
        <path d="M160 146 Q172 139 183 148" stroke="#7a3d55" strokeWidth="2.2" fill="none" opacity=".3"/>
        <path d="M141 186 Q145 191 150 189 Q155 191 159 186" stroke="#5e3319" strokeWidth="2" fill="none" strokeLinecap="round"/>
        <ellipse cx="150" cy="176" rx="2.6" ry="7" fill="#e0a070" opacity=".28"/>
        <Mouth open={open} />
        </g>
        </g>
      </svg>
    </div>
  );
}
