import { renderToString } from "react-dom/server";
import { Page } from "./Page";

/** The start page as HTML, for index.html. Only the build uses this. */
export const startPage = () => renderToString(<Page />);
