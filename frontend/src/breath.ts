/** Lets the page draw and answer in the middle of long work. Each step may be short, but together they aren't on a slow phone. */
export const breath = () => new Promise<void>((done) => setTimeout(done));
