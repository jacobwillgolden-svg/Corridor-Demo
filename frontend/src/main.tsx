import { createRoot, hydrateRoot } from "react-dom/client";
import { Page } from "./Page";
import "./App.css";

/** Takes over the first screen, which the build has written into the page already. */
export function start() {
  const root = document.getElementById("root")!;
  if (root.firstElementChild) hydrateRoot(root, <Page />);
  else createRoot(root).render(<Page />); // npm run dev
}
