import { useEffect, useState } from "react";

import { fetchSystemMetrics } from "../services/api";
import type { SystemMetrics } from "../types";

const INTERVAL_MS = 3000;

// Lê o estado do computador de 3 em 3 segundos enquanto estiver ativo.
// Pára quando "enabled" é falso (backend offline, widgets escondidos)
// e não lê com o separador em segundo plano.
export function useSystemMetrics(enabled: boolean) {
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!enabled) return;

    let alive = true;

    async function tick() {
      if (document.hidden) return;

      const data = await fetchSystemMetrics();

      if (!alive) return;

      if (data) {
        setMetrics(data);
        setFailed(false);
      } else {
        setFailed(true);
      }
    }

    tick();

    const id = setInterval(tick, INTERVAL_MS);

    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [enabled]);

  return { metrics, failed };
}