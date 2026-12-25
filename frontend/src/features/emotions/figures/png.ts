import { POINTS_PER_INCH } from "./figureSvg";

export const PNG_DPI = 300;
// Browsers refuse a canvas taller or wider than this, or larger in area (Chrome and Safari).
const MAX_CANVAS_SIDE = 32_767;
const MAX_CANVAS_AREA = 268_000_000;
const METRES_PER_INCH = 0.0254;
// The signature, then IHDR's length, type, 13 bytes of data and CRC.
const IHDR_END = 8 + 4 + 4 + 13 + 4;

const CRC_TABLE = Array.from({ length: 256 }, (_, index) => {
  let value = index;
  for (let bit = 0; bit < 8; bit += 1) {
    value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1;
  }
  return value >>> 0;
});

/** The CRC-32 a PNG chunk ends with, of its type and data. */
export function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = CRC_TABLE[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

/**
 * The PNG with a pHYs chunk right after IHDR that says `dpi` pixels per inch, so a journal or
 * a word processor sizes it in inches; a pHYs it had is dropped.
 */
export function withPngDpi(png: Uint8Array, dpi: number): Uint8Array<ArrayBuffer> {
  const view = new DataView(png.buffer, png.byteOffset, png.byteLength);
  const chunks: Uint8Array[] = [png.subarray(0, IHDR_END)];
  for (let offset = IHDR_END; offset < png.length;) {
    const end = offset + 12 + view.getUint32(offset);
    const type = String.fromCharCode(...png.subarray(offset + 4, offset + 8));
    if (type !== "pHYs") chunks.push(png.subarray(offset, end));
    offset = end;
  }
  const pixelsPerMetre = Math.round(dpi / METRES_PER_INCH);
  const phys = new Uint8Array(4 + 4 + 9 + 4);
  const physView = new DataView(phys.buffer);
  physView.setUint32(0, 9);
  phys.set([0x70, 0x48, 0x59, 0x73], 4);
  physView.setUint32(8, pixelsPerMetre);
  physView.setUint32(12, pixelsPerMetre);
  phys[16] = 1;
  physView.setUint32(17, crc32(phys.subarray(4, 17)));
  chunks.splice(1, 0, phys);

  const result = new Uint8Array(chunks.reduce((total, chunk) => total + chunk.length, 0));
  let position = 0;
  for (const chunk of chunks) {
    result.set(chunk, position);
    position += chunk.length;
  }
  return result;
}

/** A PNG's size in pixels at 300 DPI, of a figure `widthInches` wide and `heightPoints` tall. */
export function pngSize(widthInches: number, heightPoints: number) {
  const width = Math.round(widthInches * PNG_DPI);
  return { width, height: Math.round((heightPoints / POINTS_PER_INCH) * PNG_DPI) };
}

/** Whether a canvas this size can be drawn at all. */
export function fitsInCanvas({ width, height }: { width: number; height: number }): boolean {
  return width <= MAX_CANVAS_SIDE && height <= MAX_CANVAS_SIDE && width * height <= MAX_CANVAS_AREA;
}

/** Lets the browser paint, e.g. "Preparing…", between the long steps. */
export const nextFrame = () => new Promise((resolve) => setTimeout(resolve, 0));

/** The SVG drawn at this size, as a PNG of 300 DPI. Each step awaits, so the page never freezes. */
export async function svgToPng(svg: string, size: { width: number; height: number }) {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const image = new Image(size.width, size.height);
    image.src = url;
    await image.decode();
    await nextFrame();
    const canvas = document.createElement("canvas");
    canvas.width = size.width;
    canvas.height = size.height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("This browser can't draw the figure.");
    context.drawImage(image, 0, 0, size.width, size.height);
    await nextFrame();
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("This browser can't draw the figure.");
    const png = withPngDpi(new Uint8Array(await blob.arrayBuffer()), PNG_DPI);
    return new Blob([png], { type: "image/png" });
  } finally {
    URL.revokeObjectURL(url);
  }
}
