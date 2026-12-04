// IP of Webby-Soft SRL.
// "Copy codes" on the two screens that show new recovery codes one time: the first setup and
// Settings > Security (QA 2026-12-04). The button puts the codes on the clipboard of this
// device as plain text, one code on each line. The codes go nowhere else: nothing is logged,
// stored or sent.
import { useEffect, useState } from "react";

import { useT } from "../../../../i18n";

/** The clipboard text: the codes only, one on each line. */
function recoveryCodesText(codes: readonly string[]) {
  return codes.join("\n");
}

function copyWithTextarea(text: string) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "true");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  try {
    return document.execCommand("copy");
  } finally {
    document.body.removeChild(textarea);
  }
}

/** True when the text is on the clipboard (the clipboard API, else the older copy command). */
async function copyPlainText(text: string) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // No permission for the clipboard API: the older command is next.
  }
  try {
    return copyWithTextarea(text);
  } catch {
    return false;
  }
}

/** `className` is the button style of the screen (the auth card or a settings dialog). */
export function CopyCodesButton({ codes, className }: { codes: readonly string[]; className: string }) {
  const t = useT();
  const [result, setResult] = useState<"copied" | "failed" | null>(null);
  useEffect(() => {
    if (!result) return undefined;
    const timer = window.setTimeout(() => setResult(null), 2500);
    return () => window.clearTimeout(timer);
  }, [result]);
  return (
    <button
      className={className}
      onClick={() => void copyPlainText(recoveryCodesText(codes)).then((copied) => setResult(copied ? "copied" : "failed"))}
      type="button"
    >
      <span aria-live="polite">{result === "copied" ? t("Copied") : result === "failed" ? t("Could not copy") : t("Copy codes")}</span>
    </button>
  );
}
