import { useEffect } from 'react'

// Safari scrolls the focused field into view itself. Never respond to visualViewport
// scrolling by moving the document or resizing its scrollable area.
export function useAppViewport() {
  useEffect(() => {
    const viewport = window.visualViewport
    if (!viewport) return
    const root = document.documentElement
    let frame = 0
    function measure() {
      if (!viewport) return
      const field = document.activeElement
      const focused =
        field instanceof HTMLElement &&
        field.matches(
          'textarea,input:not([type=checkbox],[type=radio],[type=range],[type=file],[type=submit],[type=button]),[contenteditable=true]',
        )
      const layout = Math.max(root.clientHeight, window.innerHeight)
      const active = root.hasAttribute('data-keyboard')
      const open =
        focused && Math.abs(viewport.scale - 1) < 0.05 && layout - viewport.height > (active ? 70 : 110)
      if (open !== active) root.toggleAttribute('data-keyboard', open)
      // Only floating elements need to follow a panned viewport.
      const composer = open && field.closest('.coach-input')
      const modal = open && field.closest('.modal')
      const top = Math.max(0, viewport.offsetTop)
      const values = {
        '--keyboard-offset': composer
          ? Math.max(0, Math.round(layout - top - viewport.height)) + 'px'
          : '0px',
        '--visual-top': modal ? Math.round(top) + 'px' : '0px',
        '--visible-height': modal ? Math.round(viewport.height) + 'px' : '100dvh',
      }
      for (const [key, value] of Object.entries(values)) {
        if (root.style.getPropertyValue(key) !== value) root.style.setProperty(key, value)
      }
    }
    function schedule() {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        measure()
      })
    }
    const listeners: [EventTarget, string][] = [
      [viewport, 'resize'],
      [viewport, 'scroll'],
      [window, 'resize'],
      [window, 'pageshow'],
      [document, 'focusin'],
      [document, 'focusout'],
    ]
    for (const [source, name] of listeners) source.addEventListener(name, schedule)
    schedule()
    return () => {
      cancelAnimationFrame(frame)
      for (const [source, name] of listeners) source.removeEventListener(name, schedule)
    }
  }, [])
}
