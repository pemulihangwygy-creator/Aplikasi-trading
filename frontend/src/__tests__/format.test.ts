import { describe, expect, it } from "vitest";
import { formatCompact, formatPct, formatPrice, formatUsd } from "../lib/format";

describe("format utilities", () => {
  it("formats USD amounts with optional signs", () => {
    expect(formatUsd(1234.5)).toBe("$1,234.50");
    expect(formatUsd(42.1, true)).toBe("+$42.10");
    expect(formatUsd(-19.5, true)).toBe("-$19.50");
  });

  it("formats percentages and compact volumes", () => {
    expect(formatPct(3.456)).toBe("+3.46%");
    expect(formatPct(-1.2)).toBe("-1.20%");
    expect(formatCompact(2_840_000_000)).toBe("$2.84B");
    expect(formatCompact(690_000_000)).toBe("$690.00M");
  });

  it("formats prices dynamically based on magnitude", () => {
    expect(formatPrice(96420.5, 2)).toBe("96,420.50");
    expect(formatPrice(0.38412, 2)).toBe("0.3841");
  });
});
