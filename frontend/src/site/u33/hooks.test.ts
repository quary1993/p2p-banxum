// IP of Webby-Soft SRL.
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { scrollToHashWhenReady } from "./hooks";

/** A ResizeObserver that the test triggers by hand (jsdom has no layout). */
class FakeResizeObserver {
  static last: FakeResizeObserver | null = null;
  disconnected = false;
  constructor(private readonly callback: () => void) {
    FakeResizeObserver.last = this;
  }
  observe() {}
  disconnect() {
    this.disconnected = true;
  }
  trigger() {
    if (!this.disconnected) this.callback();
  }
}

describe("scrollToHashWhenReady", () => {
  let scrolls: string[];

  beforeEach(() => {
    vi.useFakeTimers();
    scrolls = [];
    vi.stubGlobal("ResizeObserver", FakeResizeObserver);
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => window.setTimeout(() => callback(0), 16));
    vi.stubGlobal("cancelAnimationFrame", (id: number) => window.clearTimeout(id));
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolls.push(this.id);
    };
    document.body.innerHTML = '<section id="how-it-works"></section>';
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
  });

  test("scrolls after a frame, not at once (the page classes change in a parent layout effect)", () => {
    expect(scrollToHashWhenReady("how-it-works")).toBe(true);
    expect(scrolls).toEqual([]);
    vi.advanceTimersByTime(16);
    expect(scrolls).toEqual(["how-it-works"]);
  });

  test("keeps the section in place while the layout changes, then stops after 2 s", () => {
    scrollToHashWhenReady("how-it-works");
    vi.advanceTimersByTime(16);
    FakeResizeObserver.last?.trigger();
    vi.advanceTimersByTime(16);
    expect(scrolls).toHaveLength(2);
    vi.advanceTimersByTime(2000);
    FakeResizeObserver.last?.trigger();
    vi.advanceTimersByTime(16);
    expect(scrolls).toHaveLength(2);
  });

  test("stops at the visitor's first scroll, touch, click or key", () => {
    scrollToHashWhenReady("how-it-works");
    vi.advanceTimersByTime(16);
    window.dispatchEvent(new Event("wheel"));
    FakeResizeObserver.last?.trigger();
    vi.advanceTimersByTime(16);
    expect(scrolls).toEqual(["how-it-works"]);
  });

  test("refuses an id that is not a plain section name", () => {
    expect(scrollToHashWhenReady("a b<script>")).toBe(false);
    vi.advanceTimersByTime(50);
    expect(scrolls).toEqual([]);
  });
});
