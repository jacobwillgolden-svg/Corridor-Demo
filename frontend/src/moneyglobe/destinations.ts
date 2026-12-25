import destinations from "./destinations.json" with { type: "json" };

export type DestinationId = keyof typeof destinations;
const DESTINATIONS = Object.keys(destinations) as DestinationId[];

export function destinationFromName(value: unknown): DestinationId | null {
  const name = String(value ?? "").trim().toLowerCase();
  return DESTINATIONS.find((one) => one.toLowerCase() === name) ?? null;
}
