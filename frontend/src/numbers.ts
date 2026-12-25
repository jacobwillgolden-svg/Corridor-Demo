/**
 * Whole numbers as plain text, for the files of the 3D scenes: thousands of them, and nearly all small. Such a file is
 * written in differences, and brotli packs it as well as it would bytes.
 *
 * 0 is "#", -1 is "$", 1 is "%", -2 is "&" and so on. From 31 on, and from -32 down, a number takes more than one character:
 * the first LAST of the characters end a number, and the MORE after them say that it goes on.
 */
const LAST = 62;
const MORE = 30;
const FIRST = "#".charCodeAt(0);

export function numbers(text: string) {
  const all: number[] = [];
  let value = 0;
  let place = 1;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i) - FIRST;
    value += code * place;
    place *= MORE;
    if (code >= LAST) continue;
    all.push(value % 2 ? -(value + 1) / 2 : value / 2);
    value = 0;
    place = 1;
  }
  return all;
}

/** The other way, for the tool that makes the files. */
export function asText(all: number[]) {
  let text = "";
  for (const one of all) {
    let value = one < 0 ? -2 * one - 1 : 2 * one;
    for (; value >= LAST; value = Math.floor((value - LAST) / MORE)) text += String.fromCharCode(FIRST + LAST + ((value - LAST) % MORE));
    text += String.fromCharCode(FIRST + value);
  }
  return text;
}
