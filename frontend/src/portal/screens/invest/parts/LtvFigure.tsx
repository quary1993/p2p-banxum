// IP of Webby-Soft SRL.
// Loan-to-value comparison (design: .r68-ltv): the loan amount and the collateral value as two bars on
// one scale, with the ratio, for the first security (U33-DEC-21: the other securities are listed after it;
// prior-ranking debt is stated in the credit file with the combined share, not drawn here). The
// Smart Invest preference version draws the chosen maximum against the collateral value.
import { useLayoutEffect, useRef, useState } from "react";

import { useT } from "../../../../i18n";
import { formatMoneyMinor, formatPercent, useNumberFormat } from "../../../../investorPortal/format";

/** Width of the figure's box, measured again when it changes (the SVG is drawn at that width). */
function useBoxWidth() {
  const boxRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(480);
  useLayoutEffect(() => {
    const box = boxRef.current;
    if (!box) return undefined;
    const measure = () => {
      const next = Math.round(box.getBoundingClientRect().width);
      if (next > 0) setWidth(next);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => observer.disconnect();
  }, []);
  return { boxRef, width };
}

/**
 * Smart Invest maximum loan-to-value (design: refinedLtv preference figure). No amounts: the loan bar is
 * the chosen percentage of the collateral value, which is the 100% reference on the same scale.
 */
export function LtvPreferenceFigure({ ratio }: { ratio: number | null }) {
  const t = useT();
  useNumberFormat();
  const { boxRef, width } = useBoxWidth();
  const loan = Math.min(100, Math.max(0, ratio ?? 0));
  const loanWidth = (width * loan) / 100;
  const ratioText = ratio === null ? "—" : `≤ ${formatPercent(ratio, Number.isInteger(ratio) ? 0 : 2)}`;
  // As in the design: the figure goes to the right of the loan bar when there is room, else above it.
  const right = width - loanWidth >= 100;
  const x = right ? loanWidth + 12 : Math.max(loanWidth, 100);
  const anchor = right ? "start" : "end";
  const gradientId = `u33-ltv-pref-${Math.round(width)}`;
  return (
    <div
      aria-label={
        ratio === null
          ? t("No maximum loan-to-value selected.")
          : t("Maximum loan-to-value {ratio}. Collateral value is the 100% reference. Both bars use the same scale.", { ratio: formatPercent(ratio, Number.isInteger(ratio) ? 0 : 2) })
      }
      className="r68-ltv r68-ltv-preference"
      ref={boxRef}
      role="group"
    >
      <svg aria-hidden="true" focusable="false" height="210" viewBox={`0 0 ${width} 210`}>
        <defs>
          <linearGradient id={gradientId} x1="0" x2="1" y1="0" y2=".6">
            <stop stopColor="#3e4a54" />
            <stop offset="1" stopColor="#202b35" />
          </linearGradient>
        </defs>
        <text className="r68-label" x="0" y="17">{t("Loan amount")}</text>
        <rect className="r68-bar r68-loan" height="14" rx="5" width={loanWidth} x="0" y="71" />
        {ratio === null ? null : <path className="r68-guide" d={`M${loanWidth} 85V132`} stroke="#b3bdc5" strokeDasharray="2 4" strokeWidth="1" />}
        <text className="r68-ratio" textAnchor={anchor} x={x} y={right ? 81 : 51}>{ratioText}</text>
        <text className="r68-ratio-label" textAnchor={anchor} x={x} y={right ? 99 : 31}>{t("Maximum LTV")}</text>
        <rect className="r68-bar r68-value" fill={`url(#${gradientId})`} height="14" rx="5" width={width} x="0" y="132" />
        <text className="r68-label" x="0" y="183">{t("Collateral value")}</text>
        <text className="r68-full" textAnchor="end" x={width - 12} y="143">100%</text>
      </svg>
    </div>
  );
}

export function LtvFigure({
  loanMinor,
  valueMinor,
  currency,
  ltvBps,
  valueLabel
}: {
  loanMinor: number;
  valueMinor: number;
  currency: string;
  ltvBps: number;
  valueLabel: string;
}) {
  const t = useT();
  useNumberFormat();
  const { boxRef, width } = useBoxWidth();
  const ratio = Math.min(1, loanMinor / Math.max(1, valueMinor));
  const loanWidth = Math.max(8, width * ratio);
  const gradientId = `u33-ltv-${Math.round(ltvBps)}-${Math.round(width)}`;
  const loanText = formatMoneyMinor(loanMinor, currency, 0);
  const valueText = formatMoneyMinor(valueMinor, currency, 0);
  const ratioText = formatPercent(ltvBps / 100, 0);
  return (
    <div
      aria-label={t("Loan amount {loan}. {valueLabel} {value}. Loan-to-value {ratio}. Both bars use the same scale.", {
        loan: `${currency} ${loanText}`,
        valueLabel,
        value: `${currency} ${valueText}`,
        ratio: ratioText
      })}
      className="r68-ltv"
      ref={boxRef}
      role="group"
    >
      <svg aria-hidden="true" focusable="false" height="210" viewBox={`0 0 ${width} 210`}>
        <defs>
          <linearGradient id={gradientId} x1="0" x2="1" y1="0" y2=".6">
            <stop stopColor="#3e4a54" />
            <stop offset="1" stopColor="#202b35" />
          </linearGradient>
        </defs>
        <text className="r68-label" x="0" y="17">{t("Loan amount")}</text>
        <text className="r68-amount" x="0" y="51"><tspan className="r68-currency">{currency} </tspan><tspan>{loanText}</tspan></text>
        <rect className="r68-bar r68-loan" height="14" rx="5" width={loanWidth} x="0" y="71" />
        <path className="r68-guide" d={`M${loanWidth} 85V132`} stroke="#b3bdc5" strokeDasharray="2 4" strokeWidth="1" />
        <text className="r68-ratio" textAnchor="start" x={Math.min(loanWidth + 12, width - 90)} y="81">{ratioText}</text>
        <text className="r68-ratio-label" textAnchor="start" x={Math.min(loanWidth + 12, width - 90)} y="99">{t("Loan-to-value")}</text>
        <rect className="r68-bar r68-value" fill={`url(#${gradientId})`} height="14" rx="5" width={width} x="0" y="132" />
        <text className="r68-label" x="0" y="183">{valueLabel}</text>
        <text className="r68-amount" textAnchor="end" x={width} y="187"><tspan className="r68-currency">{currency} </tspan><tspan>{valueText}</tspan></text>
        <text className="r68-full" textAnchor="end" x={width - 12} y="143">100%</text>
      </svg>
    </div>
  );
}
