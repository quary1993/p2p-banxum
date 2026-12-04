// IP of Webby-Soft SRL.
// QA 2026-12-04: "Copy codes" puts the recovery codes on the clipboard, one on each line.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { CopyCodesButton } from "./CopyCodesButton";

const CODES = ["K7Q2M-9XH4T", "P3V8N-2LW6R", "B5J9C-7ZD3F"];

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("the button copies the codes and says Copied for a short time", async () => {
  vi.useFakeTimers();
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  const logSpy = vi.spyOn(console, "log");
  render(<CopyCodesButton className="btn btn-outline-light" codes={CODES} />);

  const button = screen.getByRole("button", { name: "Copy codes" });
  expect(button).toHaveClass("btn", "btn-outline-light");
  await act(async () => {
    fireEvent.click(button);
  });
  expect(writeText).toHaveBeenCalledExactlyOnceWith("K7Q2M-9XH4T\nP3V8N-2LW6R\nB5J9C-7ZD3F");
  expect(screen.getByRole("button", { name: "Copied" })).toBeInTheDocument();
  // The codes go to the clipboard only: no request and no log line.
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(logSpy).not.toHaveBeenCalled();
  await act(async () => {
    vi.advanceTimersByTime(2600);
  });
  expect(screen.getByRole("button", { name: "Copy codes" })).toBeInTheDocument();
});

test("a browser that refuses the clipboard says so, and nothing looks copied", async () => {
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
  document.execCommand = vi.fn().mockReturnValue(false);
  render(<CopyCodesButton className="ca-secondary" codes={CODES} />);
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Copy codes" }));
  });
  expect(screen.getByRole("button", { name: "Could not copy" })).toBeInTheDocument();
  expect(document.execCommand).not.toHaveBeenCalled();
});

test.each([true, false])("the legacy clipboard clears its temporary field (selection works: %s)", async (works) => {
  vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
  const temporary: HTMLTextAreaElement[] = [];
  const select = vi.spyOn(HTMLTextAreaElement.prototype, "select").mockImplementation(function (this: HTMLTextAreaElement) {
    temporary.push(this);
    expect(this.closest("[role='dialog']")).not.toBeNull();
    expect(this.value).toBe(CODES.join("\n"));
    if (!works) throw new Error("Cannot select");
  });
  try {
    document.execCommand = vi.fn().mockReturnValue(true);
    render(<div role="dialog"><CopyCodesButton className="ca-secondary" codes={CODES} /></div>);
    const button = screen.getByRole("button", { name: "Copy codes" });
    button.focus();
    await act(async () => { fireEvent.click(button); });
    expect(temporary).toHaveLength(1);
    expect(temporary[0]).toHaveValue("");
    expect(document.querySelector("textarea")).toBeNull();
    expect(document.activeElement).toBe(button);
    expect(button).toHaveTextContent(works ? "Copied" : "Could not copy");
  } finally {
    select.mockRestore();
  }
});
