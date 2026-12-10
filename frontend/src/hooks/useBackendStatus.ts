import { useEffect, useState } from "react";

import { checkBackend } from "../services/api";
import type { BackendStatus, LlmStatus } from "../types";

const CHECK_INTERVAL_MS = 10000;

type BackendState = {
  status: BackendStatus;
  latency: number | null;
  llm: LlmStatus;
};

export function useBackendStatus(): BackendState {
  const [state, setState] = useState<BackendState>({
    status: "checking",
    latency: null,
    llm: { state: "checking", model: null },
  });

  useEffect(() => {
    let active = true;

    async function check() {
      const result = await checkBackend();

      if (active) {
        setState({
          status: result.latency === null ? "offline" : "online",
          latency: result.latency,
          llm: result.llm,
        });
      }
    }

    check();

    const id = setInterval(check, CHECK_INTERVAL_MS);

    return () => {
      active = false;
      clearInterval(id);
    };
  }, []);

  return state;
}