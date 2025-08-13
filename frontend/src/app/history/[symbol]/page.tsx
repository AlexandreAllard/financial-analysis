"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";

interface Tick { symbol: string; price: number; ts: number }
interface Point { time: number; value: number }

interface RetrievedArticle { title: string; url: string; source?: string; published?: string }

export default function SymbolHistory() {
  const params = useParams<{ symbol: string }>();
  const symbol = String(params?.symbol || "").toUpperCase();

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const [range, setRange] = useState<string>("6mo");
  const [points, setPoints] = useState<Point[]>([]);

  // layout cache for interactions
  const layoutRef = useRef<{
    padL: number; padT: number; plotW: number; plotH: number;
    minT: number; maxT: number; minV: number; maxV: number;
    t2x: (t: number) => number; v2y: (v: number) => number;
  } | null>(null);

  // hover state
  const hoverRef = useRef<{ x: number; y: number } | null>(null);

  // explain state
  const [explain, setExplain] = useState<{
    loading: boolean;
    symbol?: string;
    ts?: number;
    summary?: string;
    sources?: { title: string; url: string; source?: string; published?: string }[];
    retrieved?: RetrievedArticle[];
    error?: string;
  }>({ loading: false });

  // Resize canvas to container
  useEffect(() => {
    const resize = () => {
      const canvas = canvasRef.current;
      const container = containerRef.current;
      if (!canvas || !container) return;
      const dpr = window.devicePixelRatio || 1;
      const width = container.clientWidth || 800;
      const height = 480;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      draw();
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);

  // Fetch history when range changes (no live overlay)
  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    const fetchHistory = async () => {
      const interval = range === "1d" ? "5m" : range === "5d" ? "15m" : "1d";
      const res = await fetch(`http://localhost:8000/stream/history?symbol=${encodeURIComponent(symbol)}&range=${encodeURIComponent(range)}&interval=${encodeURIComponent(interval)}`);
      const data = await res.json();
      if (cancelled) return;
      setPoints((data.points || []) as Point[]);
      requestAnimationFrame(draw);
    };
    fetchHistory().catch(() => {});
    return () => { cancelled = true; };
  }, [symbol, range]);

  const monthNames = useMemo(() => ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"], []);
  const dayNames = useMemo(() => ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], []);

  const formatTime = (t: number) => {
    const d = new Date(t * 1000);
    if (range === "1d") {
      const hh = d.getHours().toString().padStart(2, "0");
      const mm = d.getMinutes().toString().padStart(2, "0");
      return `${hh}:${mm}`;
    }
    if (range === "5d") return `${dayNames[d.getDay()]} ${d.getDate()}`;
    return `${monthNames[d.getMonth()]} ${d.getDate().toString().padStart(2,"0")}, ${d.getFullYear()}`;
  };

  // Draw
  const draw = () => {
    const canvas = canvasRef.current; const container = containerRef.current;
    if (!canvas || !container) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = container.clientWidth || 800;
    const height = 480;
    ctx.clearRect(0, 0, width, height);

    if (points.length === 0) return;
    let minT = points[0].time, maxT = points[0].time, minV = points[0].value, maxV = points[0].value;
    for (const p of points) { if (p.time < minT) minT = p.time; if (p.time > maxT) maxT = p.time; if (p.value < minV) minV = p.value; if (p.value > maxV) maxV = p.value; }
    if (minV === maxV) { minV -= 1; maxV += 1; }

    const padL = 60, padR = 10, padT = 10, padB = 40;
    const plotW = Math.max(10, width - padL - padR);
    const plotH = Math.max(10, height - padT - padB);
    const t2x = (t: number) => padL + (plotW * (t - minT)) / (maxT - minT || 1);
    const v2y = (v: number) => padT + (plotH * (1 - (v - minV) / (maxV - minV || 1)));

    // axes
    ctx.strokeStyle = "#e5e7eb"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(padL, padT); ctx.lineTo(padL, padT + plotH); ctx.moveTo(padL, padT + plotH); ctx.lineTo(padL + plotW, padT + plotH); ctx.stroke();

    // y labels
    ctx.fillStyle = "#6b7280"; ctx.font = "12px system-ui, -apple-system, sans-serif";
    const yVals = [maxV, (maxV + minV) / 2, minV];
    yVals.forEach((v) => { const y = v2y(v); ctx.fillText(v.toFixed(2), 6, y + 4); ctx.strokeStyle = "#f3f4f6"; ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke(); });

    // x ticks
    const xTicks = range === "5d" ? 5 : 6;
    ctx.fillStyle = "#6b7280"; ctx.textAlign = "center"; ctx.textBaseline = "top";
    for (let i = 0; i <= xTicks; i++) { const t = minT + ((maxT - minT) * i) / xTicks; const x = t2x(t); const label = formatTime(Math.round(t)); ctx.strokeStyle = "#f3f4f6"; ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + plotH); ctx.stroke(); ctx.fillText(label, x, padT + plotH + 6); }
    ctx.textAlign = "start"; ctx.textBaseline = "alphabetic";

    // series
    ctx.strokeStyle = "#1f77b4"; ctx.lineWidth = 1.5; ctx.beginPath();
    for (let i = 0; i < points.length; i++) { const x = t2x(points[i].time); const y = v2y(points[i].value); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }
    ctx.stroke();

    // cache layout
    layoutRef.current = { padL, padT, plotW, plotH, minT, maxT, minV, maxV, t2x, v2y };

    // hover overlay
    if (hoverRef.current) {
      const hx = hoverRef.current.x; const hy = hoverRef.current.y;
      const { padL, padT, plotW, plotH } = layoutRef.current!;
      if (hx >= padL && hx <= padL + plotW && hy >= padT && hy <= padT + plotH) {
        const rel = (hx - padL) / plotW; const targetT = minT + rel * (maxT - minT);
        // nearest by time only within this symbol
        let lo = 0, hi = points.length - 1;
        while (lo < hi) { const mid = Math.floor((lo + hi) / 2); if (points[mid].time < targetT) lo = mid + 1; else hi = mid; }
        const candidates = [lo - 1, lo, lo + 1].filter(i => i >= 0 && i < points.length);
        let bestIdx = candidates[0];
        let bestDx = Math.abs(points[bestIdx].time - targetT);
        for (const idx of candidates) { const dx = Math.abs(points[idx].time - targetT); if (dx < bestDx) { bestDx = dx; bestIdx = idx; } }
        const p = points[bestIdx];
        const cx = t2x(p.time); const cy = v2y(p.value);
        // crosshair + marker
        const ctx2 = ctx; ctx2.strokeStyle = "#9ca3af"; ctx2.setLineDash([4,4]); ctx2.beginPath(); ctx2.moveTo(cx, padT); ctx2.lineTo(cx, padT + plotH); ctx2.stroke(); ctx2.beginPath(); ctx2.moveTo(padL, cy); ctx2.lineTo(padL + plotW, cy); ctx2.stroke(); ctx2.setLineDash([]);
        ctx2.fillStyle = "#1f77b4"; ctx2.beginPath(); ctx2.arc(cx, cy, 3, 0, Math.PI * 2); ctx2.fill();
        // tooltip
        const label = `${symbol}  ${p.value.toFixed(2)}  •  ${formatTime(p.time)}`;
        ctx2.font = "12px system-ui, -apple-system, sans-serif";
        const tw = ctx2.measureText(label).width + 10; const th = 20;
        const tx = Math.min(Math.max(cx + 8, padL + 2), padL + plotW - tw - 2);
        const ty = Math.max(padT + 2, Math.min(cy - th - 8, padT + plotH - th - 2));
        ctx2.fillStyle = "rgba(0,0,0,0.75)"; ctx2.fillRect(tx, ty, tw, th); ctx2.strokeStyle = "#111827"; ctx2.strokeRect(tx, ty, tw, th); ctx2.fillStyle = "#fff"; ctx2.fillText(label, tx + 5, ty + 14);
      }
    }
  };

  // mouse handlers
  useEffect(() => {
    const canvas = canvasRef.current; if (!canvas) return;
    const onMove = (e: MouseEvent) => { const r = canvas.getBoundingClientRect(); hoverRef.current = { x: e.clientX - r.left, y: e.clientY - r.top }; requestAnimationFrame(draw); };
    const onLeave = () => { hoverRef.current = null; requestAnimationFrame(draw); };
    const onClick = async (e: MouseEvent) => {
      const r = canvas.getBoundingClientRect(); const x = e.clientX - r.left; const y = e.clientY - r.top;
      const l = layoutRef.current; if (!l) return;
      const { padL, padT, plotW, plotH, minT, maxT } = l;
      if (!(x >= padL && x <= padL + plotW && y >= padT && y <= padT + plotH)) return;
      // exact nearest by time within this symbol
      const rel = (x - padL) / plotW; const targetT = minT + rel * (maxT - minT);
      if (points.length === 0) return;
      let lo = 0, hi = points.length - 1;
      while (lo < hi) { const mid = Math.floor((lo + hi) / 2); if (points[mid].time < targetT) lo = mid + 1; else hi = mid; }
      const candidates = [lo - 1, lo, lo + 1].filter(i => i >= 0 && i < points.length);
      let bestIdx = candidates[0]; let bestDx = Math.abs(points[bestIdx].time - targetT);
      for (const idx of candidates) { const dx = Math.abs(points[idx].time - targetT); if (dx < bestDx) { bestDx = dx; bestIdx = idx; } }
      const p = points[bestIdx];
      console.log('Clicked point:', { 
        x, y, 
        targetT, 
        bestIdx, 
        pointTime: p.time, 
        pointDate: new Date(p.time * 1000).toISOString(),
        pointValue: p.value 
      });
      
      // Show user what date they clicked
      const clickedDate = new Date(p.time * 1000).toLocaleDateString();
      alert(`Clicked on: ${clickedDate}\nTimestamp: ${p.time}\nValue: $${p.value.toFixed(2)}`);
      
      setExplain({ loading: true, symbol, ts: p.time });
      try {
        const res = await fetch("http://localhost:8000/stream/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ symbol, ts: p.time }) });
        const data = await res.json();
        setExplain({ loading: false, symbol, ts: p.time, summary: data.summary, sources: data.sources, retrieved: data.retrieved });
      } catch {
        setExplain({ loading: false, symbol, ts: p.time, error: "failed", sources: [], retrieved: [] });
      }
    };
    canvas.addEventListener("mousemove", onMove);
    canvas.addEventListener("mouseleave", onLeave);
    canvas.addEventListener("click", onClick);
    return () => { canvas.removeEventListener("mousemove", onMove); canvas.removeEventListener("mouseleave", onLeave); canvas.removeEventListener("click", onClick); };
  }, [points, symbol]);

  const handleLLMAnalysis = async () => {
    if (!explain.retrieved || explain.retrieved.length === 0) return;
    setExplain(prev => ({ ...prev, loading: true }));
    try {
      const res = await fetch("http://localhost:8000/stream/explain/llm", { 
        method: "POST", 
        headers: { "Content-Type": "application/json" }, 
        body: JSON.stringify({ symbol: explain.symbol, ts: explain.ts, articles: explain.retrieved }) 
      });
      const data = await res.json();
      setExplain(prev => ({ ...prev, loading: false, summary: data.summary }));
    } catch {
      setExplain(prev => ({ ...prev, loading: false, summary: "LLM analysis failed. Articles are still available above." }));
    }
  };

  useEffect(() => { requestAnimationFrame(draw); }, [points, range]);

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link href="/history" className="muted hover:underline">← Back</Link>
          <h1 className="text-2xl font-semibold">{symbol} — History</h1>
        </div>
        <select value={range} onChange={(e) => setRange(e.target.value)} className="px-3 py-2 rounded field">
          <option value="1d">1D</option>
          <option value="5d">5D</option>
          <option value="1mo">1M</option>
          <option value="3mo">3M</option>
          <option value="6mo">6M</option>
          <option value="1y">1Y</option>
          <option value="2y">2Y</option>
          <option value="5y">5Y</option>
          <option value="10y">10Y</option>
          <option value="ytd">YTD</option>
          <option value="max">MAX</option>
        </select>
      </div>

      <div ref={containerRef} className="w-full">
        <canvas ref={canvasRef} />
      </div>

      <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="md:col-span-2 space-y-3">
          <div className="card rounded p-3">
            <div className="text-sm font-semibold mb-2">Articles around this date</div>
            {explain.retrieved && explain.retrieved.length > 0 ? (
              <ul className="list-disc pl-5 space-y-1">
                {explain.retrieved.map((a, i) => (
                  <li key={i} className="text-sm">
                    <a className="underline" href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
                    {a.source ? <span className="muted"> — {a.source}</span> : null}
                    {a.published ? <span className="muted"> — {a.published}</span> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="text-xs muted">No articles found. Configure MARKETAUX_API_KEY or FINANCIAL_NEWS_API_KEY on the backend.</div>
            )}
          </div>
        </div>
        <div className="card rounded p-3">
          <div className="text-sm font-semibold mb-2">Explanation</div>
          {explain.loading ? (
            <div className="text-sm muted">Analyzing…</div>
          ) : explain.summary ? (
            <div className="space-y-2">
              <div className="text-sm whitespace-pre-wrap">{explain.summary}</div>
              {explain.summary.includes("Click 'Get AI Analysis'") && explain.retrieved && explain.retrieved.length > 0 ? (
                <button 
                  onClick={handleLLMAnalysis}
                  className="px-3 py-1 bg-blue-600 text-white text-xs rounded hover:bg-blue-700 transition"
                >
                  Get AI Analysis
                </button>
              ) : null}
              {explain.sources && explain.sources.length > 0 ? (
                <div className="space-y-1">
                  <div className="text-sm font-medium">Sources (LLM refs)</div>
                  <ul className="list-disc pl-5 space-y-1">
                    {explain.sources.map((s, i) => (
                      <li key={i} className="text-sm">
                        <a className="underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a>
                        {s.source ? <span className="muted"> — {s.source}</span> : null}
                        {s.published ? <span className="muted"> — {s.published}</span> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="text-sm muted">Click a point to get an explanation and see related news.</div>
          )}
        </div>
      </div>
    </div>
  );
} 