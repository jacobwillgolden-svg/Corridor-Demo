import { destinationFromName, type DestinationId } from "./destinations.ts";

/** quoted: a price was given. ready: he waits for a yes. sent: the money went. held: a person has to look. */
export type Trip = {
  to: DestinationId | null;
  state: "quoted" | "ready" | "sent" | "held";
  needsPerson: boolean;
  count: number; // Goes up with each quote, so a second trip to one country is drawn again.
};

export const NO_TRIP: Trip = { to: null, state: "quoted", needsPerson: false, count: 0 };

/** The caller took it back, so it isn't going anywhere for now. */
export function takenBack(trip: Trip): Trip {
  return { ...NO_TRIP, needsPerson: trip.needsPerson, count: trip.count };
}

/** Moves the globe from what our code decided. Reads only what the server sends to visitors. */
export function afterTool(trip: Trip, event: Record<string, unknown>): Trip {
  const name = String(event.name ?? "");
  const result = (event.result ?? {}) as Record<string, unknown>;
  const allowed = Boolean(result.allowed);

  if (name === "get_quote" && allowed) {
    const to = destinationFromName(result.destination_name);
    if (result.kind) return takenBack(trip); // Coins: it has no place yet, or none at all.
    return to ? { ...trip, to, state: trip.needsPerson ? "held" : "quoted", count: trip.count + 1 } : trip;
  }
  if (name === "prepare_transfer" && allowed) {
    const now: Trip = trip.needsPerson ? { ...trip, state: "quoted", needsPerson: false } : trip; // It may be read back, so nobody has to look at it.
    const to = result.kind ? destinationFromName(result.place) : null; // Where the saved contact lives.
    return to && to !== now.to ? { ...now, to, state: "quoted", count: now.count + 1 } : now;
  }
  if (name === "confirm_transfer" && allowed) return result.idempotent ? trip : { ...trip, state: "sent", needsPerson: false };
  if (result.needs_person) return { ...trip, state: "held", needsPerson: true };
  if (name === "verify_caller" && allowed) {
    return { ...trip, state: trip.state === "held" ? "quoted" : trip.state, needsPerson: false };
  }
  return trip;
}
