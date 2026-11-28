import React, { useEffect, useRef, useState, type ReactNode } from 'react';
import { createLiquidOrb, ORB_DEFAULTS, type OrbParams } from './orbRenderer';

/** Ambient glass orb for the verdict header. */
export function LiquidOrb({ fallback, params = ORB_DEFAULTS }: { fallback: ReactNode; params?: OrbParams }) {
  const host = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const root = document.documentElement;
    const scheme = matchMedia('(prefers-color-scheme: dark)');
    const isDark = () => root.dataset.theme ? root.dataset.theme === 'dark' : scheme.matches;
    const orb = createLiquidOrb(el, { params, dark: isDark() });
    if (!orb) { setFailed(true); return; }
    const onTheme = () => orb.setDark(isDark());
    const themeWatch = new MutationObserver(onTheme);
    themeWatch.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    scheme.addEventListener('change', onTheme);
    return () => {
      themeWatch.disconnect();
      scheme.removeEventListener('change', onTheme);
      orb.destroy();
    };
  }, [params]);

  return failed ? <>{fallback}</> : <div ref={host} className="li-liquid-orb" role="img" aria-label="Animated glass orb."/>;
}
