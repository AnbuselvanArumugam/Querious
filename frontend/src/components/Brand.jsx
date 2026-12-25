// The Q of the wordmark (Bricolage Grotesque, 800) as an outline.
const Q_PATH =
  'M681 -157Q606 -172 554 -176Q501 -180 460 -176Q420 -172 382 -164Q344 -156 300 -148Q256 -140 196 -136Q136 -132 49 -136V-5Q76 -7 116 -6Q157 -6 204 -2Q250 1 296 7Q342 13 380 22Q419 32 441 45V58Q359 34 294 35Q230 36 182 58Q135 80 105 120Q75 160 60 214Q45 268 45 332Q45 405 65 468Q85 530 125 576Q165 622 225 648Q285 674 366 674Q466 674 536 633Q607 592 644 516Q682 440 682 334Q682 238 655 174Q628 109 580 69Q533 29 468 8Q404 -14 329 -23V-37Q384 -43 429 -47Q474 -51 515 -51Q556 -51 596 -46Q636 -41 681 -29ZM367 111Q419 111 453 134Q487 158 504 205Q520 252 520 323Q520 396 502 445Q485 494 450 520Q414 545 361 545Q311 545 276 520Q242 496 225 448Q208 400 208 328Q208 256 226 208Q243 159 279 135Q315 111 367 111Z'

/** The logo. It takes the text colour of whatever it is placed in. */
export function QMark({ className = '' }) {
  return (
    <svg viewBox="45 -674 637 852" aria-hidden="true" className={className}>
      <path d={Q_PATH} transform="scale(1 -1)" fill="currentColor" />
    </svg>
  )
}

export function Wordmark({ className = 'text-[40px]' }) {
  return (
    <span className={`font-display leading-none font-extrabold tracking-tight ${className}`}>
      Querious<span className="text-lime">.</span>
    </span>
  )
}

/** The assistant's avatar. It pulses while an answer is being prepared. */
export function Avatar({ busy = false }) {
  return (
    <span
      aria-hidden="true"
      className={`relative grid size-8 shrink-0 place-items-center rounded-full bg-coal text-cream sm:size-10 ${busy ? 'pulse-gently' : ''}`}
    >
      <QMark className="h-4 sm:h-5" />
      <span className="absolute -right-0.5 -bottom-0.5 size-2 rounded-full bg-lime ring-2 ring-panel sm:size-2.5" />
    </span>
  )
}
