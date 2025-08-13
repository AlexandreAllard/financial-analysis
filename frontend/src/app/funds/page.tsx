"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

interface Tick {
  symbol: string;
  price: number;
  ts: number;
}

export default function Funds() {
  const [allTickers, setAllTickers] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string[]>([]);

  const [ticks, setTicks] = useState<Record<string, Tick>>({});
  const [status, setStatus] = useState<"connecting" | "open" | "closed" | "error">("connecting");
  const [error, setError] = useState<string>("");
  const wsRef = useRef<WebSocket | null>(null);

  // Dropdown state
  const [open, setOpen] = useState<boolean>(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);

  // Now timer (for age display)
  const [nowMs, setNowMs] = useState<number>(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  // Load live S&P 500 list from server API
  useEffect(() => {
    let aborted = false;
    (async () => {
      try {
        const res = await fetch("/api/sp500", { cache: "no-store" });
        const data = await res.json();
        if (!aborted && Array.isArray(data.tickers)) {
          setAllTickers(data.tickers);
        }
      } catch (e) {
        setError("Failed to load S&P 500 list");
      }
    })();
    return () => {
      aborted = true;
    };
  }, []);

  // Close dropdown on outside click / escape
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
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

  // Open persistent websocket once
  useEffect(() => {
    setStatus("connecting");
    setError("");

    const ws = new WebSocket(`ws://localhost:8000/ws/ticks/`);
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus("open");
      if (selected.length > 0) {
        ws.send(JSON.stringify({ type: "subscribe", symbols: selected }));
      }
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data && data.symbol) {
          setTicks((prev) => ({ ...prev, [data.symbol]: data }));
        }
        if (data && data.error) {
          setError(String(data.error));
        }
      } catch {}
    };

    ws.onerror = () => {
      setStatus("error");
    };

    ws.onclose = () => {
      setStatus("closed");
      wsRef.current = null;
    };

    return () => {
      ws.close();
    };
  }, []);

  // Send subscribe message when selection changes (without reconnecting)
  useEffect(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN && selected.length > 0) {
      ws.send(JSON.stringify({ type: "subscribe", symbols: selected }));
      setTicks({});
    }
  }, [selected.join(",")]);

  const filtered = useMemo(() => {
    const f = filter.trim().toUpperCase();
    if (!f) return allTickers;
    return allTickers.filter((t) => t.includes(f));
  }, [filter, allTickers]);

  const toggle = useCallback((t: string) => {
    setSelected((prev) => (prev.includes(t) ? prev.filter((s) => s !== t) : [...prev, t]));
  }, []);

  const rows = Object.values(ticks).sort((a, b) => a.symbol.localeCompare(b.symbol));

  return (
    <div className="p-6 space-y-6">
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-semibold">S&P 500 — Live Selector</h1>
          <div className="text-sm">
            Status: <span className={
              status === "open" ? "text-green-600" : status === "connecting" ? "text-yellow-600" : status === "error" ? "text-red-600" : "text-gray-600"
            }>{status}</span>
            {error ? <span className="ml-2 text-red-600">{error}</span> : null}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative" ref={dropdownRef}>
            <button onClick={() => setOpen((o) => !o)} className="px-3 py-2 rounded button-ghost">
              Select symbols ({selected.length})
            </button>
            {open && (
              <div className="absolute left-0 mt-2 w-96 z-50 rounded border card shadow-lg">
                <div className="p-2 border-b border-color">
                  <input
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                    placeholder="Search tickers..."
                    className="w-full px-2 py-1 rounded field"
                  />
                </div>
                <div className="max-h-72 overflow-auto p-2 grid grid-cols-3 gap-2 text-sm">
                  {filtered.map((t) => {
                    const active = selected.includes(t);
                    return (
                      <label key={t} className={`flex items-center gap-2 px-2 py-1 rounded cursor-pointer border ${active ? "button" : "field"}`}>
                        <input
                          type="checkbox"
                          checked={active}
                          onChange={() => toggle(t)}
                          className="accent-blue-600"
                        />
                        <span>{t}</span>
                      </label>
                    );
                  })}
                </div>
                <div className="p-2 border-t border-color flex items-center justify-between text-sm">
                  <button onClick={() => setSelected(filtered)} className="px-2 py-1 rounded button-ghost">Select all</button>
                  <button onClick={() => setSelected([])} className="px-2 py-1 rounded button-ghost">Clear</button>
                </div>
              </div>
            )}
          </div>
          <div className="text-xs text-gray-500">Selected ({selected.length}): {selected.slice(0, 12).join(", ")}{selected.length > 12 ? "…" : ""}</div>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
        {rows.map((t) => {
          const ageSec = Math.max(0, Math.floor((nowMs - t.ts) / 1000));
          return (
            <div key={t.symbol} className="rounded border p-3 bg-white/5">
              <div className="text-sm text-gray-500">{t.symbol}</div>
              <div className="text-lg font-medium">
                {t.price.toFixed(2)} <span className="text-sm text-gray-500">({ageSec}s)</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
