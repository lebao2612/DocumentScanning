import React from 'react';
import { Clock, Sparkles } from 'lucide-react';

interface MascotEarthLoaderProps {
  visible: boolean;
  stageLabel: string;
  elapsedText: string;
  subtitle?: string;
}

export const MascotEarthLoader: React.FC<MascotEarthLoaderProps> = ({
  visible,
  stageLabel,
  elapsedText,
  subtitle,
}) => {
  if (!visible) return null;

  return (
    <div className="fixed inset-0 z-[120] flex items-center justify-center bg-slate-900/40 backdrop-blur-md p-4">
      <div className="relative w-full max-w-md rounded-3xl bg-gradient-to-b from-[#EEF4FF] via-[#F5F8FF] to-white border border-white/80 shadow-2xl overflow-hidden">
        {/* Illustrated Sky + Walking Chibi Mascot + Spinning Earth */}
        <div className="relative pt-4 pb-1 px-4 flex justify-center overflow-hidden">
          <svg
            viewBox="0 0 360 315"
            className="w-72 sm:w-80 h-auto select-none"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-label="Mascot dễ thương đang đi bộ trên Trái Đất xoay tròn"
          >
            <defs>
              <radialGradient id="oceanGrad" cx="40%" cy="32%" r="70%">
                <stop offset="0%" stopColor="#93C5FD" />
                <stop offset="55%" stopColor="#60A5FA" />
                <stop offset="100%" stopColor="#3B82F6" />
              </radialGradient>
              <radialGradient id="haloGrad" cx="50%" cy="50%" r="50%">
                <stop offset="72%" stopColor="#BFDBFE" stopOpacity="0.45" />
                <stop offset="100%" stopColor="#C7D2FE" stopOpacity="0" />
              </radialGradient>
              <linearGradient id="rainbowR" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#FB7185" />
                <stop offset="50%" stopColor="#FBBF24" />
                <stop offset="100%" stopColor="#34D399" />
              </linearGradient>
              <clipPath id="earthClip">
                <circle cx="180" cy="218" r="82" />
              </clipPath>
            </defs>

            {/* Soft Twinkling Sparkles in Sky */}
            <g className="star-twinkle" style={{ animationDelay: '0s' }}>
              <path
                d="M72 52 L74.4 58.6 L81 61 L74.4 63.4 L72 70 L69.6 63.4 L63 61 L69.6 58.6 Z"
                fill="#FBBF24"
              />
            </g>
            <g className="star-twinkle" style={{ animationDelay: '0.8s' }}>
              <path
                d="M286 44 L288 49.5 L293.5 51.5 L288 53.5 L286 59 L284 53.5 L278.5 51.5 L284 49.5 Z"
                fill="#818CF8"
              />
            </g>
            <circle
              cx="114"
              cy="34"
              r="3"
              fill="#F472B6"
              className="star-twinkle"
              style={{ animationDelay: '0.4s' }}
            />
            <circle
              cx="252"
              cy="86"
              r="2.8"
              fill="#38BDF8"
              className="star-twinkle"
              style={{ animationDelay: '1.2s' }}
            />

            {/* Fluffy Drifting Clouds */}
            <g className="cloud-drift-slow" opacity="0.9">
              <path
                d="M52 104 C52 97 58 92 65 92 C68 85 78 82 86 86 C93 84 102 89 102 97 C107 98 110 102 110 107 C110 112 105 115 99 115 H58 C53 115 52 110 52 104 Z"
                fill="#FFFFFF"
              />
            </g>
            <g className="cloud-drift-fast" opacity="0.88">
              <path
                d="M242 74 C242 68 247 64 253 64 C256 58 265 56 271 60 C277 58 284 63 284 69 C289 70 292 74 292 78 C292 82 288 85 283 85 H248 C243 85 242 80 242 74 Z"
                fill="#FFFFFF"
              />
            </g>
            <g className="cloud-drift-slow" opacity="0.65" style={{ animationDelay: '1.1s' }}>
              <path
                d="M276 132 C276 128 280 125 284 125 C287 121 294 121 297 125 C302 125 306 128 306 132 C306 136 303 138 298 138 H281 C277 138 276 135 276 132 Z"
                fill="#FFFFFF"
              />
            </g>

            {/* Atmospheric Halo Around Earth */}
            <circle cx="180" cy="218" r="106" fill="url(#haloGrad)" />

            {/* ================= SPINNING EARTH GROUP ================= */}
            <g className="earth-spin-ccw">
              {/* Surface Landmarks Perched Around the Globe Perimeter */}

              {/* 1. Top Mini Pastel City Buildings */}
              <g transform="translate(180, 136)">
                <rect x="-24" y="-17" width="12" height="19" rx="2.5" fill="#6366F1" />
                <rect x="-21" y="-13" width="2.6" height="3" rx="0.6" fill="#FDE047" />
                <rect x="-16.5" y="-13" width="2.6" height="3" rx="0.6" fill="#FDE047" />
                <rect x="-21" y="-8" width="2.6" height="3" rx="0.6" fill="#BFDBFE" />
                <rect x="-16.5" y="-8" width="2.6" height="3" rx="0.6" fill="#FDE047" />

                <rect x="-9" y="-23" width="14" height="25" rx="3" fill="#3B82F6" />
                <rect x="-5.5" y="-18.5" width="3" height="3.2" rx="0.7" fill="#FEF08A" />
                <rect x="-0.5" y="-18.5" width="3" height="3.2" rx="0.7" fill="#FEF08A" />
                <rect x="-5.5" y="-12.5" width="3" height="3.2" rx="0.7" fill="#FEF08A" />
                <rect x="-0.5" y="-12.5" width="3" height="3.2" rx="0.7" fill="#DBEAFE" />

                <rect x="8" y="-15" width="12" height="17" rx="2.5" fill="#EC4899" />
                <rect x="11" y="-11" width="2.5" height="2.8" rx="0.6" fill="#FEF08A" />
                <rect x="15" y="-11" width="2.5" height="2.8" rx="0.6" fill="#FEF08A" />
              </g>

              {/* 2. Right Side: Cute Snow-Capped Mountain + Pine Tree */}
              <g transform="rotate(88, 180, 218) translate(180, 136)">
                <path d="M-16 3 L-2 -18 L12 3 Z" fill="#64748B" />
                <path d="M-6.8 -11 L-2 -18 L2.8 -11 L0 -12.8 L-2 -10.5 L-4.5 -12.5 Z" fill="#FFFFFF" />
                <rect x="14" y="-6" width="3" height="8" rx="1" fill="#92400E" />
                <path d="M15.5 -18 L9 -6 L22 -6 Z" fill="#16A34A" />
                <path d="M15.5 -23 L10.5 -13 L20.5 -13 Z" fill="#22C55E" />
              </g>

              {/* 3. Bottom: Cute Little Lighthouse / Book Stack */}
              <g transform="rotate(180, 180, 218) translate(180, 136)">
                <rect x="-14" y="-8" width="24" height="7" rx="2.5" fill="#F59E0B" />
                <rect x="-11" y="-14" width="20" height="6.5" rx="2.5" fill="#EC4899" />
                <rect x="-8" y="-19.5" width="16" height="6" rx="2" fill="#3B82F6" />
              </g>

              {/* 4. Left Side: Cute Mini Rainbow + Trees */}
              <g transform="rotate(-92, 180, 218) translate(180, 136)">
                <path
                  d="M-18 2 A 16 16 0 0 1 14 2"
                  stroke="url(#rainbowR)"
                  strokeWidth="5"
                  strokeLinecap="round"
                  fill="none"
                />
                <rect x="14" y="-6" width="3" height="8" rx="1" fill="#92400E" />
                <circle cx="15.5" cy="-12" r="7" fill="#4ADE80" />
                <rect x="-24" y="-5" width="3" height="7" rx="1" fill="#92400E" />
                <circle cx="-22.5" cy="-10" r="6" fill="#22C55E" />
              </g>

              {/* Earth Ocean Sphere */}
              <circle cx="180" cy="218" r="82" fill="url(#oceanGrad)" />

              {/* Continents & Cute Ocean Swirls Clipped Inside Earth */}
              <g clipPath="url(#earthClip)">
                {/* Top Green Continent */}
                <path
                  d="M126 144 C144 128 214 128 232 146 C236 154 220 164 202 161 C186 158 176 168 160 165 C142 162 122 156 126 144 Z"
                  fill="#4ADE80"
                />
                <path
                  d="M138 142 C154 134 202 134 218 144"
                  stroke="#86EFAC"
                  strokeWidth="3.5"
                  strokeLinecap="round"
                  opacity="0.7"
                />

                {/* Center-Left Island */}
                <path
                  d="M124 205 C135 190 158 194 162 212 C166 228 152 246 135 244 C118 242 114 218 124 205 Z"
                  fill="#22C55E"
                />
                {/* Cute Mini Palm on Island */}
                <path d="M136 220 Q138 210 134 204" stroke="#92400E" strokeWidth="2.2" strokeLinecap="round" />
                <path d="M134 204 Q127 202 125 206" stroke="#15803D" strokeWidth="2.2" strokeLinecap="round" />
                <path d="M134 204 Q140 199 143 204" stroke="#15803D" strokeWidth="2.2" strokeLinecap="round" />
                <path d="M134 204 Q134 198 139 198" stroke="#16A34A" strokeWidth="2" strokeLinecap="round" />

                {/* Right-Bottom Continent */}
                <path
                  d="M214 206 C232 192 264 198 268 228 C272 258 244 294 216 290 C196 286 202 262 214 248 C222 238 202 216 214 206 Z"
                  fill="#4ADE80"
                />

                {/* Bottom-Left Continent */}
                <path
                  d="M96 248 C114 244 128 262 146 278 C156 288 148 304 126 304 C102 304 88 274 96 248 Z"
                  fill="#22C55E"
                />

                {/* Soft Ocean Shimmer Swirls */}
                <path
                  d="M174 204 C178 199 186 200 187 206 C188 211 182 214 178 212"
                  stroke="#BFDBFE"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  opacity="0.7"
                />
                <path
                  d="M174 256 C178 251 186 252 187 258 C188 263 182 266 178 264"
                  stroke="#BFDBFE"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  opacity="0.65"
                />

                {/* Subtle Bottom-Right Shading for 3D Softness */}
                <path
                  d="M236 154 A 82 82 0 0 1 124 282 A 86 86 0 0 0 236 154 Z"
                  fill="#1D4ED8"
                  opacity="0.14"
                />
              </g>

              {/* Soft Specular Highlight Arc on Top-Left of Globe */}
              <path
                d="M122 174 A 68 68 0 0 1 168 148"
                stroke="#FFFFFF"
                strokeWidth="4.5"
                strokeLinecap="round"
                opacity="0.45"
              />
            </g>

            {/* ================= CUTE CHIBI SCHOLAR MASCOT WALKING ON TOP ================= */}
            {/* Soft contact shadow on top of Earth */}
            <ellipse cx="180" cy="136.5" rx="22" ry="4.5" fill="#1E3A8A" opacity="0.18" />

            <g className="mascot-bob">
              {/* Back Leg + Cute White Sneaker */}
              <g className="mascot-leg-back">
                <path
                  d="M182 114 L184 129"
                  stroke="#334155"
                  strokeWidth="7.5"
                  strokeLinecap="round"
                />
                <rect x="179" y="126.5" width="14" height="7" rx="3.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="1.2" />
                <path d="M189 129.5 H192" stroke="#3B82F6" strokeWidth="1.8" strokeLinecap="round" />
              </g>

              {/* Front Leg + Cute White Sneaker */}
              <g className="mascot-leg-front">
                <path
                  d="M176 114 L175 129"
                  stroke="#475569"
                  strokeWidth="7.5"
                  strokeLinecap="round"
                />
                <rect x="170" y="126.5" width="14.5" height="7" rx="3.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="1.2" />
                <path d="M180 129.5 H183.5" stroke="#F59E0B" strokeWidth="1.8" strokeLinecap="round" />
              </g>

              {/* Cute Little Tail (Chibi Cat-Bear Mascot) */}
              <path
                d="M159 108 Q148 103 151 94"
                stroke="#FDBA74"
                strokeWidth="5.5"
                strokeLinecap="round"
              />

              {/* Chibi Body: Cozy Orange-Coral Sweater Vest over Cream Shirt */}
              <rect x="160" y="84" width="38" height="34" rx="16" fill="#FFF7ED" stroke="#FDBA74" strokeWidth="1.5" />
              <path
                d="M164 89 C164 86 168 85 179 85 C190 85 194 86 194 89 L195 112 C195 116 190 118 179 118 C168 118 163 116 163 112 Z"
                fill="#F97316"
              />
              {/* Cute White Collar V */}
              <path d="M174 85 L181 94 L187 85 Z" fill="#FFFFFF" />
              {/* Tiny Academic Scarf / Tie */}
              <path d="M179 91 L182.5 91 L183.5 103 L180.7 106 L178 103 Z" fill="#3B82F6" />

              {/* Big Cute Round Chibi Head */}
              <g>
                {/* Cute Round Ears */}
                <circle cx="163" cy="51" r="9" fill="#FFEDD5" stroke="#FB923C" strokeWidth="2" />
                <circle cx="163" cy="51" r="4.5" fill="#FDA4AF" />
                <circle cx="195" cy="51" r="9" fill="#FFEDD5" stroke="#FB923C" strokeWidth="2" />
                <circle cx="195" cy="51" r="4.5" fill="#FDA4AF" />

                {/* Head Circle */}
                <circle cx="179" cy="66" r="24" fill="#FFF7ED" stroke="#FB923C" strokeWidth="2" />

                {/* Cute Forehead Tuft / Hair */}
                <path
                  d="M168 45 Q176 37 183 44 Q188 39 191 46"
                  stroke="#EA580C"
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  fill="none"
                />

                {/* Cute Little Graduation / Scholar Beret Cap Tilted on Head */}
                <path
                  d="M159 47 L179 38 L199 47 L179 53 Z"
                  fill="#1E3A8A"
                />
                <circle cx="179" cy="45" r="2.2" fill="#FBBF24" />
                <path d="M197 47 L199 56" stroke="#FBBF24" strokeWidth="2" strokeLinecap="round" />
                <circle cx="199" cy="57" r="2.3" fill="#F59E0B" />

                {/* Sparkly Happy Eyes (looking forward-right) */}
                <circle cx="174" cy="66" r="3.6" fill="#0F172A" />
                <circle cx="175.3" cy="64.7" r="1.3" fill="#FFFFFF" />
                <circle cx="190" cy="66" r="3.6" fill="#0F172A" />
                <circle cx="191.3" cy="64.7" r="1.3" fill="#FFFFFF" />

                {/* Cute Round Glasses */}
                <circle cx="174" cy="66" r="6.5" stroke="#3B82F6" strokeWidth="1.6" fill="#FFFFFF" fillOpacity="0.18" />
                <circle cx="190" cy="66" r="6.5" stroke="#3B82F6" strokeWidth="1.6" fill="#FFFFFF" fillOpacity="0.18" />
                <line x1="180.5" y1="66" x2="183.5" y2="66" stroke="#3B82F6" strokeWidth="1.6" />

                {/* Rosy Pink Cheeks */}
                <ellipse cx="166" cy="73" rx="4.2" ry="2.4" fill="#FDA4AF" opacity="0.75" />
                <ellipse cx="196" cy="73" rx="4.2" ry="2.4" fill="#FDA4AF" opacity="0.75" />

                {/* Happy Little Smile */}
                <path
                  d="M178 73.5 Q182 77.5 186 73.5"
                  stroke="#9A3412"
                  strokeWidth="2"
                  strokeLinecap="round"
                  fill="none"
                />
              </g>

              {/* Cute Arm Hugging a Book / Presentation Notebook */}
              <g className="mascot-arm-book">
                {/* Book / Slide Folder */}
                <rect
                  x="189"
                  y="85"
                  width="18"
                  height="24"
                  rx="3.5"
                  transform="rotate(-12 189 85)"
                  fill="#2563EB"
                  stroke="#1E3A8A"
                  strokeWidth="1.5"
                />
                {/* Book Pages & Golden Sparkle on Cover */}
                <line
                  x1="193"
                  y1="88"
                  x2="197"
                  y2="106"
                  stroke="#93C5FD"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
                <circle cx="201" cy="95" r="2.6" fill="#FDE047" />

                {/* Little Paw/Arm Wrapping Around Book */}
                <path
                  d="M173 95 Q183 103 195 99"
                  stroke="#FFF7ED"
                  strokeWidth="7.5"
                  strokeLinecap="round"
                />
                <path
                  d="M173 95 Q183 103 195 99"
                  stroke="#FB923C"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  fill="none"
                />
                <circle cx="196" cy="99" r="4.2" fill="#FFF7ED" stroke="#FB923C" strokeWidth="1.4" />
              </g>
            </g>
          </svg>
        </div>

        {/* Live Status & Timer Footer Card */}
        <div className="bg-white px-6 pt-3 pb-6 text-center space-y-3 border-t border-blue-100/80">
          <div className="inline-flex items-center space-x-2 px-3.5 py-1 rounded-full bg-blue-50 border border-blue-200/80 text-blue-700 text-xs font-extrabold font-mono shadow-xs">
            <Clock className="w-3.5 h-3.5 text-blue-600" />
            <span>Đã chạy: {elapsedText}</span>
          </div>

          <div className="space-y-1">
            <h3 className="text-sm sm:text-base font-extrabold text-slate-900 flex items-center justify-center space-x-1.5">
              <Sparkles className="w-4 h-4 text-amber-500 flex-shrink-0" />
              <span>{stageLabel}</span>
            </h3>
            {subtitle && (
              <p className="text-xs text-slate-500 leading-relaxed">{subtitle}</p>
            )}
          </div>

          {/* Smooth Indeterminate Shimmer Progress Bar */}
          <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
            <div className="h-full w-2/5 rounded-full bg-gradient-to-r from-blue-500 via-indigo-500 to-amber-400 loader-shimmer" />
          </div>
        </div>
      </div>
    </div>
  );
};
