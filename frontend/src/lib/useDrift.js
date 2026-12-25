import { useMotionValue, useReducedMotion, useSpring } from 'motion/react'
import { useEffect, useRef } from 'react'

const REACH = 130 // how near the cursor has to be, in pixels
const SPRING = { stiffness: 140, damping: 18, mass: 0.6 }

/**
 * A card drifts a few pixels and tilts slightly toward a nearby cursor.
 * It keeps still on touch screens, with reduced motion, and while the cursor
 * is over anything marked data-still, such as a chart.
 */
export function useDrift() {
  const ref = useRef(null)
  const reduced = useReducedMotion()
  const x = useSpring(useMotionValue(0), SPRING)
  const y = useSpring(useMotionValue(0), SPRING)
  const rotateX = useSpring(useMotionValue(0), SPRING)
  const rotateY = useSpring(useMotionValue(0), SPRING)

  useEffect(() => {
    if (reduced || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    const set = (dx, dy) => {
      x.set(dx * 5)
      y.set(dy * 5)
      rotateY.set(dx * 3)
      rotateX.set(-dy * 3)
    }
    const follow = (event) => {
      const box = ref.current?.getBoundingClientRect()
      if (!box) return
      const outsideX = Math.max(box.left - event.clientX, 0, event.clientX - box.right)
      const outsideY = Math.max(box.top - event.clientY, 0, event.clientY - box.bottom)
      const near = 1 - Math.hypot(outsideX, outsideY) / REACH
      if (near <= 0 || event.target.closest?.('[data-still]')) return set(0, 0)
      const clamp = (n) => Math.max(-1, Math.min(1, n)) * near
      set(
        clamp((event.clientX - box.left - box.width / 2) / (box.width / 2)),
        clamp((event.clientY - box.top - box.height / 2) / (box.height / 2)),
      )
    }
    const rest = () => set(0, 0)
    window.addEventListener('pointermove', follow, { passive: true })
    document.documentElement.addEventListener('pointerleave', rest)
    return () => {
      window.removeEventListener('pointermove', follow)
      document.documentElement.removeEventListener('pointerleave', rest)
    }
  }, [reduced, x, y, rotateX, rotateY])

  return { ref, style: { x, y, rotateX, rotateY, transformPerspective: 700 } }
}
