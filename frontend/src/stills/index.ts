import type { StillFiles } from "../ui/Scene";
import callPhone from "./call-phone.avif";
import callPhoneWebp from "./call-phone.webp";
import callWide from "./call-wide.avif";
import callWideWebp from "./call-wide.webp";
import cubePhone from "./cube-phone.avif";
import cubePhoneWebp from "./cube-phone.webp";
import cubeWide from "./cube-wide.avif";
import cubeWideWebp from "./cube-wide.webp";
import globePhone from "./globe-phone.avif";
import globePhoneWebp from "./globe-phone.webp";
import globeWide from "./globe-wide.avif";
import globeWideWebp from "./globe-wide.webp";
import heroPhone from "./hero-phone.avif";
import heroPhoneWebp from "./hero-phone.webp";
import heroWide from "./hero-wide.avif";
import heroWideWebp from "./hero-wide.webp";

/** The scenes as photographs. tools/stills.mjs takes them again when a scene has changed. */
export const HERO: StillFiles = { phone: [heroPhone, heroPhoneWebp], wide: [heroWide, heroWideWebp] };
export const CALL: StillFiles = { phone: [callPhone, callPhoneWebp], wide: [callWide, callWideWebp] };
export const CUBE: StillFiles = { phone: [cubePhone, cubePhoneWebp], wide: [cubeWide, cubeWideWebp] };
export const GLOBE: StillFiles = { phone: [globePhone, globePhoneWebp], wide: [globeWide, globeWideWebp] };
