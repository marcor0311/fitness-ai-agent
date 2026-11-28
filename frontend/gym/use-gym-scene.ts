import { useEffect, useState } from 'react';

type MountScene<View> = (root: HTMLElement, signal: AbortSignal, publish: (view: View) => void) => Promise<void>;

export function useGymScene<View>(load: () => Promise<MountScene<View>>) {
  const [view, setView] = useState<View>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    const controller = new AbortController();
    const root = document.getElementById('app')!;
    void load().then(mount => {
      if (!controller.signal.aborted) return mount(root, controller.signal, view => {
        if (!controller.signal.aborted) setView(view);
      });
    }).catch(() => {
      if (!controller.signal.aborted) setError('No se pudo iniciar la vista 3D. Revisá que el navegador tenga WebGL habilitado.');
    });
    return () => controller.abort();
  }, [load]);
  return { error, view };
}
