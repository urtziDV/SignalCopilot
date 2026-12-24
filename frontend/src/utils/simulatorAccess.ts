import { useEffect, useState } from 'react';
import { useProjectStore } from '../store/stores';

export function isDemoProjectName(name?: string | null): boolean {
  return Boolean(name && /demo/i.test(name));
}

export function useShowSimulatorControls(): boolean {
  const [isMobile, setIsMobile] = useState(() =>
    typeof window === 'undefined' ? false : window.matchMedia('(max-width: 767px)').matches,
  );
  const projects = useProjectStore((state) => state.projects);
  const activeProjectId = useProjectStore((state) => state.activeProjectId);

  useEffect(() => {
    const media = window.matchMedia('(max-width: 767px)');
    const onChange = (event: MediaQueryListEvent) => setIsMobile(event.matches);
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);

  const activeProject = projects.find((project) => project.id === activeProjectId);
  return !isMobile || isDemoProjectName(activeProject?.name);
}
