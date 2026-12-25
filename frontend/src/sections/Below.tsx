import { useEffect, useRef, useState, type ComponentType } from "react";
import { fetched, line, onceFree } from "../ui/room";
import type { RestProps } from "./Rest";

/** Keeps the place of the page below the call, and puts it there once it is near or the connection has nothing better to do.
 *  A link to a part of it fetches it too. */
export function Below(props: RestProps) {
  const [Rest, setRest] = useState<ComponentType<RestProps> | null>(null);
  const [lost, setLost] = useState(false);
  const place = useRef<HTMLDivElement>(null);
  const wanted = useRef("");
  const fetching = useRef(false);

  function fetchRest() {
    if (fetching.current) return;
    fetching.current = true;
    setLost(false);
    fetched(() => import("./Rest")).then(
      (found) => setRest(() => found.Rest),
      () => {
        fetching.current = false;
        setLost(true);
      },
    );
  }

  useEffect(() => {
    if (window.location.hash && window.location.hash !== "#call") {
      wanted.current = window.location.hash;
      fetchRest();
    }
    const follow = (event: MouseEvent) => {
      const link = (event.target as Element).closest<HTMLAnchorElement>('a[href^="#"]');
      if (!link || document.querySelector(link.hash)) return;
      event.preventDefault();
      wanted.current = link.hash;
      place.current?.scrollIntoView();
      fetchRest();
    };
    document.addEventListener("click", follow);
    const near = new IntersectionObserver((entries) => entries.some((entry) => entry.isIntersecting) && fetchRest(), { rootMargin: line() === "good" ? "100% 0px" : "0px" });
    if (place.current) near.observe(place.current);
    const forget = line() === "poor" ? undefined : onceFree(fetchRest);
    return () => {
      document.removeEventListener("click", follow);
      near.disconnect();
      forget?.();
    };
  }, []);

  useEffect(() => {
    if (Rest && wanted.current) document.querySelector(wanted.current)?.scrollIntoView();
  }, [Rest]);

  if (Rest) return <Rest {...props} />;
  return (
    <div className="below" ref={place}>
      {lost ? (
        <p>
          The rest of the page didn't come through.{" "}
          <button type="button" onClick={fetchRest}>
            Try again
          </button>
        </p>
      ) : (
        <p>The rest of the page is on its way.</p>
      )}
    </div>
  );
}
