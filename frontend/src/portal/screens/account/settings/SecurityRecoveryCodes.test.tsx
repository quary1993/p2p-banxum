// IP of Webby-Soft SRL.
// QA 2026-12-04: Settings > Security > New codes shows "Copy codes" next to "Download". The
// codes go to the clipboard as plain text, one code on each line (preview data, no server).
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";

import { SecurityChangeDialog } from "./SecurityDialogs";

afterEach(() => vi.unstubAllGlobals());

test("new recovery codes can be copied, and are still shown one time", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SecurityChangeDialog onChanged={() => undefined} onClose={() => undefined} purpose="codes" />
    </QueryClientProvider>
  );
  const dialog = screen.getByRole("dialog", { name: "New recovery codes" });
  // The identity is confirmed first (the password, then the second factor).
  fireEvent.click(within(dialog).getByRole("button", { name: "Continue" }));
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));

  const codes = within(within(dialog).getByRole("list", { name: "Recovery codes" })).getAllByRole("listitem").map((item) => item.textContent ?? "");
  expect(codes).toHaveLength(10);
  const copy = within(dialog).getByRole("button", { name: "Copy codes" });
  expect(copy).toHaveClass("btn", "btn-outline-light");
  expect(within(dialog).getByRole("button", { name: "Download" })).toHaveClass("btn", "btn-outline-light");
  await act(async () => {
    fireEvent.click(copy);
  });
  expect(writeText).toHaveBeenCalledExactlyOnceWith(codes.join("\n"));
  expect(within(dialog).getByRole("button", { name: "Copied" })).toBeInTheDocument();
  // As before: the dialog closes only after the investor confirms that the codes are saved.
  expect(within(dialog).getByRole("button", { name: "Done" })).toBeDisabled();
  fireEvent.click(within(dialog).getByRole("checkbox", { name: "I saved these codes in a safe place." }));
  expect(within(dialog).getByRole("button", { name: "Done" })).toBeEnabled();
});
