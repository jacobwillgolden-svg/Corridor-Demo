// Broad travelling pockets rather than independent random jitter.
export function gust(x: number, z: number, t: number): number {
  return 0.5 + 0.24 * Math.sin(x * 0.55 + z * 0.31 - t * 0.88)
    + 0.17 * Math.sin(x * 0.22 - z * 0.67 - t * 1.57)
    + 0.09 * Math.sin(x * 1.15 + z * 0.8 - t * 2.1);
}

export function swell(x: number, t: number): number {
  const phase = ((t - x / 6) % 7 + 7) % 7;
  return Math.exp(-((phase - 2) ** 2) / 0.34);
}
