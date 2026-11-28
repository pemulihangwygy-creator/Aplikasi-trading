export function formatPrice(price: number | null | undefined, decimals = 2): string {
  if (price === null || price === undefined || Number.isNaN(price)) return "—";
  let d = decimals;
  if (price < 1) d = Math.max(d, 4);
  if (price < 0.05) d = Math.max(d, 5);
  return price.toLocaleString("en-US", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
}

export function formatUsd(val: number | null | undefined, showSign = false): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "$0.00";
  const sign = showSign && val > 0 ? "+" : val < 0 ? "-" : "";
  const abs = Math.abs(val);
  return `${sign}$${abs.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatPct(val: number | null | undefined, showSign = true): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "0.00%";
  const sign = showSign && val > 0 ? "+" : "";
  return `${sign}${val.toFixed(2)}%`;
}

export function formatCompact(val: number): string {
  if (val >= 1_000_000_000) return `$${(val / 1_000_000_000).toFixed(2)}B`;
  if (val >= 1_000_000) return `$${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return `$${(val / 1_000).toFixed(1)}K`;
  return `$${val.toFixed(0)}`;
}

export function formatTimeShort(isoOrTs: string | number | null | undefined): string {
  if (!isoOrTs) return "—";
  const d = typeof isoOrTs === "number" ? new Date(isoOrTs * 1000) : new Date(isoOrTs);
  if (Number.isNaN(d.getTime())) return String(isoOrTs);
  return d.toLocaleTimeString("en-US", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    hour12: false,
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}
