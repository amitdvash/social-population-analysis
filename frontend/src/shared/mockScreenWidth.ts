let screenWidth = 0;
const listeners = new Set<() => void>();

function matchesWidth(query: string) {
  const max = /max-width:\s*([\d.]+)px/.exec(query);
  const min = /min-width:\s*([\d.]+)px/.exec(query);
  return (!max || screenWidth <= Number(max[1])) && (!min || screenWidth >= Number(min[1]));
}

/**
 * For tests: makes `matchMedia`, and so MUI's `useMediaQuery` and breakpoints, answer as
 * on a screen this many pixels wide. Calling it again resizes the screen and notifies the
 * listening components (wrap that call in `act`). jsdom has no `matchMedia`, so without
 * this every component renders its desktop layout. setupTests.ts removes it after each test.
 */
export function mockScreenWidth(width: number) {
  if (!("matchMedia" in window)) listeners.clear();
  screenWidth = width;
  window.matchMedia = (query: string) => ({
    get matches() {
      return matchesWidth(query);
    },
    media: query,
    onchange: null,
    addListener: (listener) => listeners.add(listener as () => void),
    removeListener: (listener) => listeners.delete(listener as () => void),
    addEventListener: (_type: string, listener: EventListenerOrEventListenerObject) =>
      listeners.add(listener as () => void),
    removeEventListener: (_type: string, listener: EventListenerOrEventListenerObject) =>
      listeners.delete(listener as () => void),
    dispatchEvent: () => false,
  });
  listeners.forEach((listener) => listener());
}
