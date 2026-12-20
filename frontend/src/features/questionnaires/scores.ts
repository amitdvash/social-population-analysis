/** A trait's name as the API gives it, for a heading: "openness" -> "Openness". */
export const capitalize = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);

export const formatScore = (score: number | null) => (score === null ? "—" : score.toFixed(2));

/** "1–5", the lowest and the highest score an item can get. */
export function scaleRange({ scale }: { scale: Record<string, string> }): string {
  const scores = Object.keys(scale).map(Number);
  return `${Math.min(...scores)}–${Math.max(...scores)}`;
}
