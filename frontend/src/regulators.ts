import type { RegionId } from "./regulation/data/regulators";
import data from "./regulators.json" with { type: "json" };
import destinations from "./moneyglobe/destinations.json" with { type: "json" };

export type Place = {
  iso: string;
  place: string;
  group: string;
  region: RegionId; // The part of the globe that lights up for it.
  bodies: string[];
  facts: { text: string; source: string }[];
};

export const CHECKED = "19 December 2026";
export const PLACES = data as Place[];
export const GROUPS = [...new Set(PLACES.map((place) => place.group))].map((name) => ({
  name,
  places: PLACES.filter((place) => place.group === name),
}));

export type DestinationId = keyof typeof destinations;
const DESTINATIONS = Object.keys(destinations) as DestinationId[];

export function destinationFromName(value: unknown): DestinationId | null {
  const name = String(value ?? "").trim().toLowerCase();
  return DESTINATIONS.find((one) => one.toLowerCase() === name) ?? null;
}

/** The place to show when a part of the globe is picked. */
const FIRST: Record<RegionId, string> = {
  Israel: "ISR", NorthAmerica: "USA", SouthAmerica: "BRA", Europe: "GBR", Africa: "NGA", Asia: "SGP", Oceania: "AUS",
};
export const firstIn = (region: RegionId) => PLACES.find((place) => place.iso === FIRST[region]) ?? PLACES[0];
