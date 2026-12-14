const realGetBoundingClientRect = Element.prototype.getBoundingClientRect;

/**
 * For tests: jsdom lays nothing out, so every element is 0 px wide and there is no
 * `ResizeObserver`. This makes `getBoundingClientRect` answer `widthOf(element)` pixels wide,
 * and installs a `ResizeObserver` that reports each element once, when it starts observing
 * it. setupTests.ts undoes both after each test.
 */
export function mockElementWidths(widthOf: (element: Element) => number) {
  Element.prototype.getBoundingClientRect = function (this: Element) {
    return { width: widthOf(this) } as DOMRect;
  };
  window.ResizeObserver = class {
    private readonly report: ResizeObserverCallback;
    constructor(report: ResizeObserverCallback) {
      this.report = report;
    }
    observe() {
      this.report([], this);
    }
    unobserve() {}
    disconnect() {}
  };
}

export function unmockElementWidths() {
  Element.prototype.getBoundingClientRect = realGetBoundingClientRect;
  Reflect.deleteProperty(window, "ResizeObserver");
}
