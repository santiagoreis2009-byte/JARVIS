import { useEffect, useState } from "react";

type Connection = EventTarget & {
  downlink?: number;
  effectiveType?: string;
};

export type NetworkInfo = {
  online: boolean;
  downlink: number | null;
  effectiveType: string | null;
};

// A Network Information API só existe em browsers Chromium
function getConnection(): Connection | undefined {
  return (navigator as unknown as { connection?: Connection }).connection;
}

function read(): NetworkInfo {
  const connection = getConnection();

  return {
    online: navigator.onLine,
    downlink: connection?.downlink ?? null,
    effectiveType: connection?.effectiveType ?? null,
  };
}

export function useNetwork(): NetworkInfo {
  const [info, setInfo] = useState<NetworkInfo>(read);

  useEffect(() => {
    const update = () => setInfo(read());
    const connection = getConnection();

    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    connection?.addEventListener("change", update);

    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
      connection?.removeEventListener("change", update);
    };
  }, []);

  return info;
}