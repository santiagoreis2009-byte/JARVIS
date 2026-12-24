export function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.max(1, Math.round(ms))} ms`;

  return `${(ms / 1000).toLocaleString("pt-PT", { maximumFractionDigits: 1 })} s`;
}
