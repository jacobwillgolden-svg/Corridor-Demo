/// <reference types="vite/client" />

interface Window {
  /** The first answer of /api/hours, asked for by src/first.ts. */
  hours?: Promise<Response>;
}
