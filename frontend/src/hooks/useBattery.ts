import { useEffect, useState } from "react";

type BatteryManager = EventTarget & {
  level: number;
  charging: boolean;
};

export type BatteryInfo = {
  level: number;
  charging: boolean;
};

// Devolve null quando o browser não suporta a Battery API
export function useBattery(): BatteryInfo | null {
  const [battery, setBattery] = useState<BatteryInfo | null>(null);

  useEffect(() => {
    const nav = navigator as unknown as {
      getBattery?: () => Promise<BatteryManager>;
    };

    if (!nav.getBattery) return;

    let active = true;
    let manager: BatteryManager | null = null;

    const update = () => {
      if (manager && active) {
        setBattery({
          level: manager.level,
          charging: manager.charging,
        });
      }
    };

    nav
      .getBattery()
      .then((result) => {
        if (!active) return;

        manager = result;
        update();

        result.addEventListener("levelchange", update);
        result.addEventListener("chargingchange", update);
      })
      .catch(() => {});

    return () => {
      active = false;

      manager?.removeEventListener("levelchange", update);
      manager?.removeEventListener("chargingchange", update);
    };
  }, []);

  return battery;
}