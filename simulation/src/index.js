import React, { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';

export { createSimulation, defineMockBindings, SIMULATION_VERSION } from './store.js';
const h = React.createElement;
const Context = createContext(null);

export function SimulationProvider({ store, children }) {
  if (!store || typeof store.getSnapshot !== 'function') throw new TypeError('SimulationProvider requires a project-owned simulation store');
  return h(Context.Provider, { value: store }, children);
}

export function useSimulation() {
  const store = useContext(Context);
  if (!store) throw new Error('useSimulation requires SimulationProvider');
  const snapshot = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
  return { store, ...snapshot };
}

/** Explicitly fall back to clean, non-simulated UI when off or a field is absent. */
export function useMockValue(id, cleanValue) {
  const { store, mockData } = useSimulation();
  if (!store.bindings.some(binding => binding.id === id && binding.kind !== 'action')) {
    throw new Error('Undeclared mock value: ' + id);
  }
  return mockData && Object.hasOwn(mockData, id) ? mockData[id] : cleanValue;
}

const labelsDefault = {
  title: 'סימולציה', open: 'פתח כלי סימולציה', close: 'סגור כלי סימולציה',
  switch: 'מצב סימולציה', on: 'נתוני דמה פעילים', off: 'ממשק נקי — סימולציה כבויה',
  clear: 'נקה נתוני דמה', reset: 'אפס לברירת המחדל', scenarios: 'תרחישים',
  move: 'גרור או השתמש בחיצים כדי להזיז', closePanel: 'סגור'
};
const SIZE = 36, EDGE = 5;
const clamp = (n, max) => Math.min(Math.max(0, max - SIZE), Math.max(Math.min(EDGE, Math.max(0, max - SIZE)), n));
const positionIn = (position, win) => ({
  x: clamp(position.x, win.innerWidth), y: clamp(position.y, win.innerHeight)
});
const startPosition = win => positionIn({ x: win.innerWidth - SIZE - 12, y: win.innerHeight - SIZE - 12 }, win);

function SimIcon() {
  return h('svg', { viewBox: '0 0 24 24', width: 19, height: 19, fill: 'none', stroke: 'currentColor', strokeWidth: 1.7,
    strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true },
    h('path', { d: 'M9 3h6M10 3v7l-5.5 8.6A1.5 1.5 0 0 0 5.8 21h12.4a1.5 1.5 0 0 0 1.3-2.4L14 10V3M8 16h8' }),
    h('path', { d: 'M10 18h.01M14 14h.01' }));
}

/** One small nonmodal launcher. All project-specific content is supplied as children/scenarios. */
export function SimulationToolbar({ children, labels: customLabels, dir = 'rtl', portalTarget }) {
  const { store, enabled } = useSimulation();
  const labels = { ...labelsDefault, ...customLabels };
  const labelId = useId(), panelId = useId(), hintId = useId();
  const [mounted, setMounted] = useState(false), [open, setOpen] = useState(false);
  const [position, setPosition] = useState(null);
  const launcher = useRef(null), panel = useRef(null), switchRef = useRef(null);
  const drag = useRef(null), suppressClick = useRef(false);

  useEffect(() => {
    setPosition(startPosition(window));
    setMounted(true);
    const resize = () => setPosition(p => positionIn(p || startPosition(window), window));
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, []);

  useLayoutEffect(() => {
    if (open) switchRef.current?.focus({ preventScroll: true });
  }, [open]);

  function close() {
    setOpen(false);
    launcher.current?.focus({ preventScroll: true });
  }

  useEffect(() => {
    if (!open) return;
    const onKey = event => {
      // Do not steal Escape from an unrelated application dialog.
      if (event.key === 'Escape' && (panel.current?.contains(document.activeElement) || launcher.current === document.activeElement)) {
        event.preventDefault();
        close();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  if (!mounted || !position) return null;
  const onDown = event => {
    if (!event.isPrimary || event.button !== 0) return;
    suppressClick.current = false;
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, start: position, moved: false };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const onMove = event => {
    const d = drag.current;
    if (!d || event.pointerId !== d.id) return;
    const dx = event.clientX - d.x, dy = event.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 5) return;
    d.moved = true;
    suppressClick.current = true;
    setPosition(positionIn({ x: d.start.x + dx, y: d.start.y + dy }, window));
  };
  const onUp = event => {
    if (drag.current?.id !== event.pointerId) return;
    const tap = !drag.current.moved && event.type !== 'pointercancel' && event.pointerType !== 'mouse';
    suppressClick.current = drag.current.moved || event.type === 'pointercancel' || tap;
    drag.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
    // Touch/pen capture may suppress the browser's synthetic click. Activate once
    // on pointerup and consume any subsequent pointer-generated click.
    if (tap) {
      if (open) close(); else setOpen(true);
    }
  };
  const onClick = event => {
    if (suppressClick.current && event.detail !== 0) { suppressClick.current = false; return; }
    suppressClick.current = false;
    if (open) close(); else setOpen(true);
  };
  const launcherKey = event => {
    const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!delta) return;
    event.preventDefault();
    const step = event.shiftKey ? 40 : 12;
    setPosition(p => positionIn({ x: p.x + delta[0] * step, y: p.y + delta[1] * step }, window));
  };
  const side = position.x + SIZE / 2 >= window.innerWidth / 2 ? 'left' : 'right';

  return createPortal(h(React.Fragment, null,
    h('button', { ref: launcher, className: 'dc-sim-launcher', type: 'button',
      style: { left: position.x, top: position.y }, 'data-active': enabled ? 'true' : 'false',
      title: labels.move, 'aria-label': open ? labels.close : labels.open, 'aria-describedby': hintId,
      'aria-expanded': open, 'aria-controls': open ? panelId : undefined,
      onPointerDown: onDown, onPointerMove: onMove, onPointerUp: onUp, onPointerCancel: onUp,
      onLostPointerCapture: () => { if (drag.current) { suppressClick.current = drag.current.moved; drag.current = null; } },
      onClick, onKeyDown: launcherKey },
      h(SimIcon), h('span', { className: 'dc-sim-indicator', 'aria-hidden': true })),
    h('span', { id: hintId, className: 'dc-sim-sr' }, labels.move),
    open && h('aside', { id: panelId, ref: panel, dir, className: 'dc-sim-panel', 'data-side': side, 'aria-labelledby': labelId },
      h('header', { className: 'dc-sim-header' },
        h('h2', { id: labelId }, labels.title),
        h('button', { type: 'button', className: 'dc-sim-close', onClick: close, 'aria-label': labels.closePanel }, '×')),
      h('div', { className: 'dc-sim-switch-row' },
        h('span', null, labels.switch),
        h('button', { type: 'button', role: 'switch', className: 'dc-sim-switch', ref: switchRef,
          'aria-label': labels.switch, 'aria-checked': enabled, onClick: () => store.setEnabled(!enabled) },
          h('span', { 'aria-hidden': true }))),
      h('p', { className: 'dc-sim-status', role: 'status' }, enabled ? labels.on : labels.off),
      h('div', { className: 'dc-sim-actions' },
        h('button', { type: 'button', onClick: () => store.clear() }, labels.clear),
        h('button', { type: 'button', onClick: () => store.reset() }, labels.reset)),
      (store.scenarios.length > 0 || children != null) && h('fieldset', { className: 'dc-sim-project', disabled: !enabled },
        store.scenarios.length > 0 && h('div', { className: 'dc-sim-scenarios' },
          h('h3', null, labels.scenarios),
          store.scenarios.map(s => h('button', { key: s.id, type: 'button', onClick: () => store.applyScenario(s.id) }, s.label))),
        children)
    )), portalTarget ?? document.body);
}
