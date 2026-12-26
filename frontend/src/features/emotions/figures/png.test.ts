import { expect, test } from "vitest";

import { crc32, fitsInCanvas, pngSize, withPngDpi } from "./png";

const ascii = (text: string) => Array.from(text, (character) => character.charCodeAt(0));

function chunk(type: string, data: number[]): number[] {
  const body = new Uint8Array([...ascii(type), ...data]);
  const bytes = new Uint8Array(4 + body.length + 4);
  const view = new DataView(bytes.buffer);
  view.setUint32(0, data.length);
  bytes.set(body, 4);
  view.setUint32(4 + body.length, crc32(body));
  return Array.from(bytes);
}

const SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const IHDR = chunk("IHDR", [0, 0, 4, 26, 0, 0, 2, 88, 8, 6, 0, 0, 0]);
const IDAT = chunk("IDAT", [1, 2, 3]);
const IEND = chunk("IEND", []);
const png = (...chunks: number[][]) => new Uint8Array([...SIGNATURE, ...chunks.flat()]);

/** Each chunk's type, in order. */
function chunkTypes(bytes: Uint8Array): string[] {
  const view = new DataView(bytes.buffer, bytes.byteOffset);
  const types: string[] = [];
  for (let offset = 8; offset < bytes.length; offset += 12 + view.getUint32(offset)) {
    types.push(String.fromCharCode(...bytes.subarray(offset + 4, offset + 8)));
  }
  return types;
}

test("crc32 is the CRC that PNG chunks end with", () => {
  // IEND's CRC, as every PNG ends with it.
  expect(crc32(new Uint8Array(ascii("IEND")))).toBe(0xae426082);
});

test("withPngDpi puts a 300 DPI pHYs right after IHDR, with a correct CRC", () => {
  const result = withPngDpi(png(IHDR, IDAT, IEND), 300);

  expect(chunkTypes(result)).toEqual(["IHDR", "pHYs", "IDAT", "IEND"]);
  const view = new DataView(result.buffer);
  const phys = 8 + IHDR.length;
  expect(view.getUint32(phys)).toBe(9);
  expect(view.getUint32(phys + 8)).toBe(11811);
  expect(view.getUint32(phys + 12)).toBe(11811);
  expect(result[phys + 16]).toBe(1);
  expect(view.getUint32(phys + 17)).toBe(crc32(result.subarray(phys + 4, phys + 17)));
  // Everything else is as it was.
  expect(Array.from(result.subarray(0, phys))).toEqual([...SIGNATURE, ...IHDR]);
  expect(Array.from(result.subarray(phys + 21))).toEqual([...IDAT, ...IEND]);
});

test("a pHYs the PNG had is replaced, not repeated", () => {
  const result = withPngDpi(
    png(IHDR, chunk("pHYs", [0, 0, 11, 19, 0, 0, 11, 19, 1]), IDAT, IEND),
    300,
  );

  expect(chunkTypes(result)).toEqual(["IHDR", "pHYs", "IDAT", "IEND"]);
  expect(new DataView(result.buffer).getUint32(8 + IHDR.length + 8)).toBe(11811);
});

test("a PNG is the figure's inches times 300 pixels", () => {
  expect(pngSize(3.5, 144)).toEqual({ width: 1050, height: 600 });
  expect(pngSize(7, 72)).toEqual({ width: 2100, height: 300 });
});

test("a canvas over 32,767 pixels on a side, or 268 million in all, can't be drawn", () => {
  expect(fitsInCanvas({ width: 2100, height: 32_767 })).toBe(true);
  expect(fitsInCanvas({ width: 1050, height: 32_768 })).toBe(false);
  expect(fitsInCanvas({ width: 20_000, height: 20_000 })).toBe(false);
});
