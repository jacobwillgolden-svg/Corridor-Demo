import { lazy, Suspense, useEffect, useState, useSyncExternalStore } from "react";
import { ErrorBoundary } from "../ErrorBoundary";
import type { RegionId } from "../regulation/data/regulators";
import { sharpen } from "../regulation/lib/sharpen";
import { destinationFromName } from "../moneyglobe/destinations";
import { CHECKED, firstIn, GROUPS, PLACES, type Place } from "../regulators";
import { GLOBE } from "../stills";
import { useNear, usePhone, useReveal } from "../ui/motion";
import { fetched, line } from "../ui/room";
import { Still, useScene } from "../ui/Scene";

const RegulatoryGlobe = lazy(() =>
  fetched(() => import("../regulation/components/RegulatoryGlobe")).then((module) => ({ default: module.RegulatoryGlobe })),
);

const ISRAEL = PLACES.find((place) => place.iso === "ISR") ?? PLACES[0];

function Details({ place }: { place: Place }) {
  const phone = usePhone();
  const [open, setOpen] = useState(false);
  return (
    <article className="regulator" key={place.iso}>
      <h3>{place.place}</h3>
      <ul className="bodies">
        {place.bodies.map((body) => <li key={body}>{body}</li>)}
      </ul>
      {phone ? (
        <button type="button" className="more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide the details" : "What each one does"}
        </button>
      ) : null}
      <ul className="facts" hidden={phone && !open}>
        {place.facts.map((fact) => (
          <li key={fact.text}>
            {fact.text}{" "}
            <a href={fact.source} target="_blank" rel="noreferrer">
              Source<span className="sr-only"> for this, in a new tab</span>
            </a>
          </li>
        ))}
      </ul>
      <p className="regulator-note">
        {place.iso === "USA"
          ? "Every transfer in this demo starts here."
          : destinationFromName(place.place)
            ? "The demo sends here."
            : "The demo doesn't send here."}{" "}
        Checked {CHECKED}.
      </p>
    </article>
  );
}

/** Whether the globe has come up. It can't turn to a country before that. */
function useGlobeUp(on: boolean) {
  const [up, setUp] = useState(false);
  useEffect(() => {
    const wait = window.setTimeout(() => setUp(on), on ? 2200 : 0);
    return () => window.clearTimeout(wait);
  }, [on]);
  return up;
}

/** In place of a globe that this browser can't draw. Its picture is there, and the list works without it. */
function Flat({ tell }: { tell: () => void }) {
  useEffect(tell, []);
  return null;
}

/** Who regulates payments, on the regulators' globe. It turns to the part of the world a country is in. */
export function Regulators() {
  const [place, setPlace] = useState<Place | null>(ISRAEL);
  const [over, setOver] = useState<RegionId | null>(null);
  const { ref, near } = useNear<HTMLDivElement>("300px");
  const head = useReveal<HTMLDivElement>();
  const on = useSyncExternalStore(sharpen.subscribe, sharpen.get); // The globe has loaded.
  const up = useGlobeUp(on);
  const { draw, still } = useScene(near, on);
  const [flat, setFlat] = useState(() => line() === "poor"); // Then the globe stays a picture.

  return (
    <section className="band regulators" id="regulators" aria-labelledby="regulators-heading">
      <div className="regulators-text">
        <div className={`section-head reveal${head.seen ? " in" : ""}`} ref={head.ref}>
          <p className="section-tag">Who makes the rules</p>
          <h2 id="regulators-heading">Every country has its own regulator</h2>
          <p className="lede">Pick a country{flat ? "" : ", or a part of the globe,"} to see who regulates payments there.</p>
        </div>
        <label className="country-select">
          Country
          <select
            value={place?.iso ?? ""}
            onChange={(event) => setPlace(PLACES.find((one) => one.iso === event.target.value) ?? null)}
          >
            {place ? null : <option value="">Pick a country</option>}
            {GROUPS.map(({ name, places }) => (
              <optgroup key={name} label={name}>
                {places.map((one) => <option key={one.iso} value={one.iso}>{one.place}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        <div className="country-groups">
          {GROUPS.map(({ name, places }) => (
            <div key={name} className="country-group" role="group" aria-label={name}>
              {name === "Israel" ? null : <p>{name}</p>}
              <div>
                {places.map((one) => (
                  <button
                    key={one.iso}
                    type="button"
                    aria-pressed={place?.iso === one.iso}
                    className={over === one.region ? "near" : undefined}
                    onClick={() => setPlace(one)}
                  >
                    {one.place}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="regulator-slot" aria-live="polite">
          {place ? <Details place={place} /> : <p className="muted">{flat ? "Pick a country." : "Drag the globe to turn it, or pick a country."}</p>}
        </div>
      </div>
      <div className="regulators-globe scene" ref={ref}>
        {still ? <Still files={GLOBE} className="globe-still" away={on} /> : null}
        {draw ? (
          <ErrorBoundary instead={<Flat tell={() => setFlat(true)} />}>
            <Suspense fallback={null}>
              <RegulatoryGlobe
                selected={up ? place?.region ?? null : null}
                onSelect={(region) => setPlace((now) => (!region ? null : now?.region === region ? now : firstIn(region)))}
                onHover={setOver}
              />
            </Suspense>
          </ErrorBoundary>
        ) : null}
      </div>
    </section>
  );
}
