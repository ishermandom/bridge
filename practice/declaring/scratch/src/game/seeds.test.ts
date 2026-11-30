// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { describe, expect, it } from "vitest";
import { dealFor } from "./boards";
import { derivedDealId, isDealId, newDealId, seededRandom } from "./seeds";

function firstValues(seed: string, count: number): number[] {
  const random = seededRandom(seed);
  return Array.from({ length: count }, () => random());
}

describe("seededRandom", () => {
  it("repeats its sequence for the same seed", () => {
    expect(firstValues("7fq2m9kc/deal", 5)).toEqual(
      firstValues("7fq2m9kc/deal", 5),
    );
  });

  it("gives different sequences for different seeds", () => {
    expect(firstValues("7fq2m9kc/deal", 5)).not.toEqual(
      firstValues("7fq2m9kd/deal", 5),
    );
  });

  it("stays within [0, 1) and spreads across it", () => {
    const values = firstValues("spread", 10000);

    expect(values.every((value) => value >= 0 && value < 1)).toBe(true);
    // Each tenth of the range gets close to a tenth of the draws.
    const tenths = Array.from(
      { length: 10 },
      (_, tenth) =>
        values.filter((value) => Math.floor(value * 10) === tenth).length,
    );
    expect(Math.min(...tenths)).toBeGreaterThan(900);
    expect(Math.max(...tenths)).toBeLessThan(1100);
  });
});

describe("deal ids", () => {
  it("makes fresh ids of eight URL-safe characters", () => {
    const id = newDealId();

    expect(id).toMatch(/^[0-9a-z]{8}$/);
    expect(isDealId(id)).toBe(true);
  });

  it("rejects ids that would not survive a URL", () => {
    expect(isDealId("two words")).toBe(false);
    expect(isDealId("")).toBe(false);
  });

  it("derives the same follow-on id every time, unlike the original", () => {
    expect(derivedDealId("7fq2m9kc", 1)).toBe(derivedDealId("7fq2m9kc", 1));
    expect(derivedDealId("7fq2m9kc", 1)).not.toBe("7fq2m9kc");
    expect(derivedDealId("7fq2m9kc", 1)).not.toBe(derivedDealId("7fq2m9kc", 2));
  });

  it("names the same hands, dealer, and vulnerability every time", () => {
    expect(dealFor("7fq2m9kc")).toEqual(dealFor("7fq2m9kc"));
    expect(dealFor("7fq2m9kc").deal).not.toEqual(dealFor("7fq2m9kd").deal);
  });
});
