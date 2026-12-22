/**
 * What each region answers to, for medical technology.
 *
 * The globe's meshes are named `Globe_<Region>` in the .blend, so the keys here
 * are the export names rather than anything prettier — one name, decided in
 * Blender, carried through the GLB and used as the lookup on this side.
 *
 * DEVICES, NOT MEDICINES. That distinction is the one most likely to be got
 * wrong on a page like this, and it is the whole subject of the programme, so
 * each entry names the body that actually clears a device and says where the
 * medicines regulator sits when the two differ. Europe is the sharp case: the
 * EMA does not CE-mark anything.
 *
 * ISRAEL IS A COUNTRY AMONG CONTINENTS, and that asymmetry is deliberate — it
 * is where the programme is. It is listed first for the same reason.
 */

export type RegionId =
  | "Israel"
  | "NorthAmerica"
  | "SouthAmerica"
  | "Europe"
  | "Africa"
  | "Asia"
  | "Oceania";

export type Regulator = {
  id: RegionId;
  /** What the reader sees as the headline — the short form they will meet. */
  agency: string;
  full: string;
  /** The place this governs. Not `continent`: one of these is a country, and a
   *  field that has to hold "Israel" should not be called a continent. */
  place: string;
  /** An IANA zone, so the clock is computed rather than stored as an offset
   *  that goes wrong twice a year. */
  timeZone: string;
  /** Where that zone is, since "Europe/Brussels" is not a place a reader
   *  thinks in. */
  seat: string;
  framework: string;
  blurb: string;
  /** The other bodies a reader would fairly expect to see named here. */
  also: string[];
};

export const REGULATORS: Record<RegionId, Regulator> = {
  Israel: {
    id: "Israel",
    agency: "AMAR",
    full: "Medical Devices Division, Ministry of Health",
    place: "Israel",
    timeZone: "Asia/Jerusalem",
    seat: "Jerusalem",
    framework: "Medical Equipment Law 5772-2012",
    blurb:
      "Israel leans on other regulators by design. A device already cleared by the FDA or CE-marked under the MDR can be registered on the strength of that approval rather than reviewed again from the beginning, which makes the order you file in a strategic decision rather than an administrative one. AMAR holds the register; the manufacturer's ISO 13485 certification is expected alongside.",
    also: ["Ministry of Health", "Standards Institution of Israel"],
  },
  NorthAmerica: {
    id: "NorthAmerica",
    agency: "FDA",
    full: "Food and Drug Administration",
    place: "North America",
    timeZone: "America/New_York",
    seat: "Silver Spring, Maryland",
    framework: "21 CFR 820 · QMSR",
    blurb:
      "Devices are cleared by CDRH on one of three routes: 510(k) on substantial equivalence to a predicate, De Novo for a low-risk device with no predicate, and PMA for Class III, which is the only one of the three that is an approval rather than a clearance.",
    also: ["Health Canada", "COFEPRIS"],
  },
  Europe: {
    id: "Europe",
    agency: "EU MDR",
    full: "Medical Device Regulation 2017/745",
    place: "Europe",
    timeZone: "Europe/Brussels",
    seat: "Brussels · Notified Bodies EU-wide",
    framework: "MDR 2017/745 · IVDR 2017/746",
    blurb:
      "No single agency clears a device here. A manufacturer CE-marks against the MDR through a Notified Body, with national competent authorities policing the market afterwards. The EMA is the medicines regulator and is only consulted on drug-device combinations.",
    also: ["MHRA (UK)", "Swissmedic", "MDCG"],
  },
  Asia: {
    id: "Asia",
    agency: "NMPA · PMDA",
    full: "National Medical Products Administration · Pharmaceuticals and Medical Devices Agency",
    place: "Asia",
    timeZone: "Asia/Shanghai",
    seat: "Beijing · Tokyo",
    framework: "Order 739 · PMD Act",
    blurb:
      "The largest and least uniform of the regions, and the one this map draws most coarsely: China's NMPA and Japan's PMDA run full independent review, while India's CDSCO and Korea's MFDS are the other two a device programme meets most often. Local clinical data requirements are the usual reason a dossier that cleared elsewhere stalls here.",
    also: ["CDSCO (India)", "MFDS (Korea)", "HSA (Singapore)", "SFDA (Saudi Arabia)"],
  },
  Oceania: {
    id: "Oceania",
    agency: "TGA",
    full: "Therapeutic Goods Administration",
    place: "Oceania",
    timeZone: "Australia/Sydney",
    seat: "Canberra",
    framework: "Therapeutic Goods Act 1989",
    blurb:
      "Classification and conformity assessment track the EU model closely, which makes an MDR dossier substantially reusable, and the TGA will accept several overseas approvals as comparable evidence rather than repeating the review.",
    also: ["Medsafe (New Zealand)"],
  },
  SouthAmerica: {
    id: "SouthAmerica",
    agency: "ANVISA",
    full: "Agência Nacional de Vigilância Sanitária",
    place: "South America",
    timeZone: "America/Sao_Paulo",
    seat: "Brasília",
    framework: "RDC 751/2022",
    blurb:
      "Brazil is the region's centre of gravity, and ANVISA holds both the device registration and the plant inspection, so a manufacturer meets it twice. Certification of the quality system often sets the timeline rather than the dossier itself.",
    also: ["ANMAT (Argentina)", "INVIMA (Colombia)"],
  },
  Africa: {
    id: "Africa",
    agency: "AMA",
    full: "African Medicines Agency",
    place: "Africa",
    timeZone: "Africa/Kigali",
    seat: "Kigali",
    framework: "AU Treaty · AMRH",
    blurb:
      "The newest of these, and still assembling. The AMA exists to pool review across the African Union rather than replace national authorities, so in practice a device programme still works through the strongest of those — South Africa's SAHPRA foremost.",
    also: ["SAHPRA (South Africa)", "NAFDAC (Nigeria)", "EFDA (Ethiopia)"],
  },
};

/** Button order, and the keyboard-accessible route to everything the globe
 *  offers. Israel first: it is where the programme is. */
export const REGION_IDS = Object.keys(REGULATORS) as RegionId[];

/** The globe's meshes carry this prefix. */
export const MESH_PREFIX = "Globe_";

/**
 * Meshes that are drawn separately but answer to another region's panel.
 *
 * The Middle East is its own mesh so that it reads as its own territory rather
 * than being swallowed by a continent-sized Asia — which is what made Israel's
 * two cells impossible to find. It gets no button of its own, and clicking it
 * selects Asia, so everything reachable on the globe is also reachable from the
 * button row. A region you can only get to by mousing a sphere is a region a
 * keyboard cannot reach.
 */
const MESH_ALIAS: Record<string, RegionId> = { MiddleEast: "Asia" };

export function regionFromMesh(name: string): RegionId | null {
  if (!name.startsWith(MESH_PREFIX)) return null;
  const key = name.slice(MESH_PREFIX.length);
  if (key in MESH_ALIAS) return MESH_ALIAS[key];
  return key in REGULATORS ? (key as RegionId) : null;
}
