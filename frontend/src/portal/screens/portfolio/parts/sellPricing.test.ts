// IP of Webby-Soft SRL.
// Listing price rules of the Sell investment dialog (U33-DEC-06/07, register 05.5: above 0% to 102%,
// steps of 0.1 points, capped fee).
import { describe, expect, test } from "vitest";

import { discountTone, MAX_PRICE_BPS, MIN_PRICE_BPS, PAR_PRICE_BPS, previewSellerFee, priceBpsForAmount, snapPriceBps } from "./sellPricing";

describe("priceBpsForAmount", () => {
  test("a typed amount becomes the nearest 0.1-point step of the outstanding principal", () => {
    expect(priceBpsForAmount(5_940_00, 6_000_00)).toBe(9_900);
    expect(priceBpsForAmount(6_000_00, 6_000_00)).toBe(PAR_PRICE_BPS);
    expect(priceBpsForAmount(6_120_00, 6_000_00)).toBe(MAX_PRICE_BPS);
    // 3.333,33 of 10.000,00 is 33,33%: the nearest step is 33,3%.
    expect(priceBpsForAmount(3_333_33, 10_000_00)).toBe(3_330);
    // 9.996,00 of 10.000,00 is 99,96%: the nearest step is 100,0%.
    expect(priceBpsForAmount(9_996_00, 10_000_00)).toBe(10_000);
  });

  test("stays above 0% and at most 102% (register 05.5)", () => {
    expect(MIN_PRICE_BPS).toBe(10);
    expect(priceBpsForAmount(0, 10_000_00)).toBe(MIN_PRICE_BPS);
    expect(priceBpsForAmount(1_000_00, 0)).toBe(MIN_PRICE_BPS);
    expect(priceBpsForAmount(20_000_00, 10_000_00)).toBe(MAX_PRICE_BPS);
    expect(snapPriceBps(4)).toBe(MIN_PRICE_BPS);
    expect(snapPriceBps(9_955)).toBe(9_960);
    expect(snapPriceBps(9_954)).toBe(9_950);
  });
});

describe("previewSellerFee", () => {
  test("2% of the price, capped at 2% of the outstanding principal, zero at a zero price", () => {
    expect(previewSellerFee(9_500_00, 10_000_00)).toBe(190_00);
    expect(previewSellerFee(10_200_00, 10_000_00)).toBe(200_00);
    expect(previewSellerFee(0, 10_000_00)).toBe(0);
  });
});

describe("discountTone", () => {
  test("warns above a 10% discount and strongly from 20%, without blocking", () => {
    expect(discountTone(MAX_PRICE_BPS)).toBe("none");
    expect(discountTone(10_000)).toBe("none");
    expect(discountTone(9_000)).toBe("none");
    expect(discountTone(8_999)).toBe("caution");
    expect(discountTone(8_001)).toBe("caution");
    expect(discountTone(8_000)).toBe("high");
    expect(discountTone(MIN_PRICE_BPS)).toBe("high");
  });
});
