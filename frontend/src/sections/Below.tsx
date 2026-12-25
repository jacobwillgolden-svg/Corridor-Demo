import { useEffect, useRef, useState, type ComponentType } from "react";
import { fetched, line, onceFree } from "../ui/room";
import type { RestProps } from "./Rest";

/** Keeps the place of the page below the call, and puts it there once it is near or the connection has nothing better to do.
 *  A link to a part of it fetches it too. */
export function Below(props: RestProps) {
  const [Rest, setRest] = useState<ComponentType<RestProps> | null>(null);
  const [lost, setLost] = useState(false);
  const place = useRef<HTMLDivElement>(null);
  const wanted = useRef(""); // The part that somebody is on their way to.
  const pressed = useRef(false); // By a link here, and not by the page's address.
  const fetching = useRef(false);

  /** Safari never asks again for a file that has failed, and after a new version of the page its old name leads nowhere. */
  function again() {
    if (props.onCall) fetchRest();
    else window.location.reload();
  }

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
      if (!link || document.getElementById(link.hash.slice(1))) return;
      event.preventDefault();
      wanted.current = link.hash;
      pressed.current = true;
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
    if (props.onCall) wanted.current = ""; // Nobody is pulled away from a call.
  }, [props.onCall]);

  useEffect(() => {
    const there = Rest && document.getElementById(wanted.current.slice(1));
    if (!there || (!pressed.current && window.scrollY > 0)) return; // Who has scrolled on by now isn't waiting for it.
    // The browser's own jump takes the keyboard along. It needs an address that changes.
    if (window.location.hash === wanted.current) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      window.location.replace(wanted.current); // Or Back would lead to this page once more.
    } else window.location.hash = wanted.current;
    there.scrollIntoView({ behavior: "instant" }); // It would glide, and lose its way while the page grows.
  }, [Rest]);

  if (Rest) return <Rest {...props} />;
  return (
    <div className="below" ref={place}>
      {lost ? (
        <p>
          The rest of the page didn't come through.{" "}
          <button type="button" onClick={again}>
            Try again
          </button>
        </p>
      ) : (
        <p>The rest of the page is on its way.</p>
      )}
    </div>
  );
}
