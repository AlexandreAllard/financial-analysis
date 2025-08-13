"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

export default function History() {
  const [allTickers, setAllTickers] = useState<string[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [open, setOpen] = useState<boolean>(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);

  // Load S&P500 tickers once
  useEffect(() => {
    let aborted = false;
    (async () => {
      try {
        const res = await fetch("/api/sp500", { cache: "no-store" });
        const data = await res.json();
        if (!aborted && Array.isArray(data.tickers)) setAllTickers(data.tickers);
      } catch {}
    })();
    return () => { aborted = true; };
  }, []);

  // Close dropdown on outside click / escape
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!open) return;
      const node = dropdownRef.current;
      if (node && !node.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("mousedown", onClick);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const filteredTickers = useMemo(() => {
    const q = filter.trim().toUpperCase();
    if (!q) return allTickers;
    return allTickers.filter((t) => t.includes(q));
  }, [filter, allTickers]);

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Companies</h1>
        <div className="relative" ref={dropdownRef}>
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Search tickers..."
            className="px-3 py-2 rounded field w-72"
          />
        </div>
      </div>

      <div className="text-sm muted">{filteredTickers.length} results</div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
        {filteredTickers.map((t) => (
          <Link key={t} href={`/history/${t}`} className="card rounded p-3 hover:shadow transition">
            <div className="text-lg font-medium">{t}</div>
            <div className="text-xs muted">Open history →</div>
          </Link>
        ))}
      </div>
    </div>
  );
} 