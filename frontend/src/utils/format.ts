// Dias de calendário entre "time" e "now" (0 = hoje, 1 = ontem)
export function daysAgo(time: number, now: number = Date.now()): number {
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);

  const that = new Date(time);
  that.setHours(0, 0, 0, 0);

  return Math.round((today.getTime() - that.getTime()) / 86_400_000);
}

// "Hoje, 14:32" / "Ontem, 14:32" / "8 dez, 14:32"
export function formatWhen(time: number, now: number = Date.now()): string {
  const date = new Date(time);

  const clock = date.toLocaleTimeString("pt-PT", {
    hour: "2-digit",
    minute: "2-digit",
  });

  const days = daysAgo(time, now);

  if (days === 0) return `Hoje, ${clock}`;
  if (days === 1) return `Ontem, ${clock}`;

  const day = date
    .toLocaleDateString("pt-PT", { day: "numeric", month: "short" })
    .replace(/\./g, "");

  return `${day}, ${clock}`;
}