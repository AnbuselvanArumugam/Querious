const TONES = { panel: 'text-panel', card: 'text-card', white: 'text-white' }

/**
 * A folder: the title sits in a tab, and anything in `aside` sits beside the
 * tab, outside the folder. The colour comes from `tone`.
 */
export default function Folder({ tab, aside, children, tone = 'card', size = 'md', className = '', bodyClass = '' }) {
  const large = size === 'lg'
  return (
    <div className={`flex min-w-0 flex-col ${TONES[tone]} ${className}`}>
      <div className="flex items-stretch">
        <div className={`flex min-w-0 items-center bg-current ${large ? 'min-h-14 rounded-tl-[30px] pt-2 pl-6 sm:min-h-16 sm:pl-9' : 'min-h-12 rounded-tl-3xl pt-2.5 pl-5 sm:pl-6'}`}>
          <div className="min-w-0 text-ink">{tab}</div>
        </div>
        {/* The curve that runs from the tab down to the folder. */}
        <svg viewBox="0 0 80 56" preserveAspectRatio="none" aria-hidden="true" className={`-ml-px h-auto shrink-0 ${large ? 'w-20 sm:w-24' : 'w-14 sm:w-16'}`}>
          <path d="M0 0H6C28 0 35 13 43 28S60 56 80 56V57H0Z" fill="currentColor" />
        </svg>
        <div className="flex min-w-8 flex-1 items-center justify-end gap-2 pb-2 text-ink">{aside}</div>
      </div>
      <div className={`-mt-px min-h-0 flex-1 bg-current ${large ? 'rounded-[30px]' : 'rounded-3xl'} rounded-tl-none`}>
        <div className={`h-full text-ink ${bodyClass}`}>{children}</div>
      </div>
    </div>
  )
}
