/** A trait's name as the API gives it, for a heading: "openness" -> "Openness". */
export const capitalize = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);

export const formatScore = (score: number | null) => (score === null ? "—" : score.toFixed(2));
