import { createRoot, hydrateRoot } from "react-dom/client";
import { Page } from "./Page";
import { starts } from "./ui/room";
import "./App.css";
import "./call/his-voice.css";
import "./coins/coins.css";

/** Takes over the first screen, which the build has written into the page already. */
export function start() {
  const root = document.getElementById("root")!;
  starts();
  if (root.firstElementChild) hydrateRoot(root, <Page />);
  else createRoot(root).render(<Page />); // npm run dev
}
