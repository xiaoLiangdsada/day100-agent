import { useId } from 'react'
export function Mark() {
  return (
    <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden>
      <rect width="40" height="40" rx="12" fill="#18674f" />
      <path
        d="M7 28 18 10l4.5 7.5M15 28l9.5-14L33 28Z"
        stroke="white"
        strokeWidth="2.8"
        fill="none"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <circle cx="28" cy="9" r="2.6" fill="#eacf8c" />
    </svg>
  )
}
export function Landscape({ tall = false }: { tall?: boolean }) {
  const id = useId()
  const sky = id + 'sky',
    mist = id + 'mist',
    tree = id + 'tree',
    grain = id + 'grain'
  return (
    <svg
      className="landscape"
      viewBox={tall ? '0 0 780 480' : '0 126 780 354'}
      preserveAspectRatio={tall ? 'xMidYMax slice' : 'none'}
      aria-hidden
    >
      <defs>
        <linearGradient id={sky} x1="0" x2=".2" y2="1">
          <stop stopColor="#cee4db" />
          <stop offset=".74" stopColor="#f7f1db" />
        </linearGradient>
        <linearGradient id={mist} x1=".5" x2=".5" y2="1">
          <stop stopColor="#789d90" />
          <stop offset="1" stopColor="#e0eddf" />
        </linearGradient>
        <filter id={grain}>
          <feTurbulence type="fractalNoise" baseFrequency=".62" numOctaves="3" stitchTiles="stitch" />
        </filter>
        <path id={tree} d="M0 0v-5l-8 2 5-6-4 1 5-8-3 1 5-13 5 13-3-1 5 8-4-1 5 6-7-2v5z" />
      </defs>
      <path fill={'url(#' + sky + ')'} d="M0 0h780v480H0z" />
      <circle cx="534" cy="224" r="53" fill="#f5cf82" />
      <path
        fill="#fff9e9"
        opacity=".75"
        d="M391 236q31-10 56-6t59 6q-61 4-115 0M546 210q44-15 78-4l99 6-91 2zM210 196q46-17 87-7l51 7z"
      />
      <path
        fill="#c3d8c9"
        d="m0 246 142-80 60 21 90 53 60-9 35 7 44-19 68 43 40-10 42-24 51 2 44-24 46 17 58-27v284H0z"
      />
      <path
        fill={'url(#' + mist + ')'}
        d="m0 336 99-27 53 4 82-41 45 6 73-25 38 6 44 23 38-6 26 10 58-32 37-13 49-47 23-13 27 24 29 6 59 37v232H0z"
      />
      <path fill="#e9efe2" opacity=".65" d="m586 246 52-49 27-16-12 28-13 1-5 11-16 2-5 11z" />
      <path
        fill="#739d8a"
        d="M0 245q72-6 141 23t125 29q31-4 73 12l94 32q78-20 114-49 62-42 85-37l45 18q51-35 103-39v246H0Z"
      />
      <path fill="#ccddcb" d="M0 328q89-15 157-9t95 22q43-1 102 0t101-6l133 3q-37 21-97 26L0 421Z" />
      <path fill="#f5f3dc" d="M302 347q33-4 121 0t117-1q-45 8-119 4zM377 362l103-1q-57 6-103 1" />
      <path fill="#457d69" d="M780 252q-57-1-115 40-28 18-74 23l-108 46-80 15-195 6v98h572z" />
      {Array.from({ length: 86 }, (_, i) => {
        const r = (i * 137) % 351,
          x = 430 + r,
          y = 380 - r * 0.34 + Math.sin(i * 3.3) * 4
        return (
          <use
            key={i}
            href={'#' + tree}
            transform={'translate(' + x + ' ' + y + ') scale(' + (0.2 + (i % 11) / 29) + ')'}
            fill="#457d69"
          />
        )
      })}
      <path fill="#285e51" d="M0 316q79-1 153 32t142 27q59-7 139 20 64 22 149 3l197-48v130H0z" />
      <path fill="#94ae78" d="M149 480q120-51 217-53t195-35q83-22 134-4l85 55v37z" />
      <path
        fill="#f5dfaf"
        d="M465 480q94-25 145-58t-43-30q-45 1-24-7 30-13 73-11-52 4-65 12-7 4 37 3 122-3 32 39-40 20-80 52z"
      />
      <path fill="#154b40" d="m780 334-84 30-40 42-31 74h155zM0 348q172-4 281 75l64 57H0z" />
      {Array.from({ length: 35 }, (_, i) => {
        const x = 620 + i * 5
        return (
          <use
            key={i}
            href={'#' + tree}
            transform={
              'translate(' + x + ' ' + (464 - i * 3.3) + ') scale(' + (1 + ((i * 31) % 11) / 6) + ')'
            }
            fill="#154b40"
          />
        )
      })}
      <g stroke="#426958" fill="none" strokeWidth="2" strokeLinecap="round">
        <path d="M399 191q6-2 9 3 2-6 8-6M418 174q5-1 8 3 2-5 7-5M435 190q4-1 6 2 2-4 6-4" />
      </g>
      <path filter={'url(#' + grain + ')'} d="M0 0h780v480H0z" opacity=".14" />
    </svg>
  )
}
