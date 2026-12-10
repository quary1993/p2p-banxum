// IP of Webby-Soft SRL.
// Listing price rules of the Sell investment dialog (U33-DEC-06/07, register 05.5): the price of the
// principal is above 0% and at most 102% of the outstanding principal (a premium of at most 2%), in
// steps of 0.1 points; the seller fee is min(2% x price, 2% x outstanding principal), with no minimum
// and no fee on accrued interest.

/** Par: 100% of the outstanding principal (backend PAR_PRICE_BPS). */
export const PAR_PRICE_BPS = 10_000;
/** The highest listing price: a 2% premium (backend MAX_PRICE_BPS). */
export const MAX_PRICE_BPS = 10_200;
/** Register 05.5: prices move in steps of 0.1 points (backend PRICE_STEP_BPS). */
export const PRICE_STEP_BPS = 10;
/** Register 05.5: a price of 0% is refused, so the lowest price is one step (backend MIN_PRICE_BPS). */
export const MIN_PRICE_BPS = PRICE_STEP_BPS;
/** The slider and a typed amount both land on a 0.1-point step. */
export const SLIDER_STEP_BPS = PRICE_STEP_BPS;
/** Preview mode only (no server quote): the default seller fee rate of 2%. */
export const PREVIEW_FEE_BPS = 200;

/** The price of the principal in minor units, rounded like the backend (half up). */
export function priceMinorForBps(principalMinor: number, priceBps: number) {
  return Math.round((principalMinor * priceBps) / 10_000);
}

/** The nearest allowed price for a number of basis points: a 0.1-point step between the limits. */
export function snapPriceBps(bps: number) {
  const stepped = Math.round(bps / PRICE_STEP_BPS) * PRICE_STEP_BPS;
  return Math.min(MAX_PRICE_BPS, Math.max(MIN_PRICE_BPS, stepped));
}

/** The nearest allowed price for a typed amount (the backend prices listings in basis points). */
export function priceBpsForAmount(amountMinor: number, principalMinor: number) {
  if (principalMinor <= 0) return MIN_PRICE_BPS;
  return snapPriceBps((amountMinor * 10_000) / principalMinor);
}

/** Preview mode only: the capped seller fee, min(rate x price, rate x outstanding principal). */
export function previewSellerFee(transferMinor: number, principalMinor: number, feeBps = PREVIEW_FEE_BPS) {
  return Math.min(Math.round((transferMinor * feeBps) / 10_000), Math.round((principalMinor * feeBps) / 10_000));
}

export function discountTone(priceBps: number): "none" | "caution" | "high" {
  const discountBps = PAR_PRICE_BPS - priceBps;
  if (discountBps >= 2_000) return "high";
  if (discountBps > 1_000) return "caution";
  return "none";
}
