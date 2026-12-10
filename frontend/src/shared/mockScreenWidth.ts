/**
 * For tests: makes `matchMedia`, and so MUI's `useMediaQuery` and breakpoints, answer as
 * on a screen this many pixels wide. jsdom has no `matchMedia`, so without this every
 * component renders its desktop layout. setupTests.ts removes it after each test.
 */
export function mockScreenWidth(width: number) {
  window.matchMedia = (query: string) => {
    const max = /max-width:\s*([\d.]+)px/.exec(query);
    const min = /min-width:\s*([\d.]+)px/.exec(query);
    const matches = (!max || width <= Number(max[1])) && (!min || width >= Number(min[1]));
    return {
      matches,
      media: query,
      onchange: null,
      addListener: () => undefined,
      removeListener: () => undefined,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    };
  };
}
