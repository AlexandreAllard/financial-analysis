import { NextResponse } from "next/server";
import * as cheerio from "cheerio";

export async function GET() {
  try {
    const res = await fetch("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", {
      cache: "no-store",
      headers: { "User-Agent": "Mozilla/5.0 (compatible; FinanceApp/1.0)" },
    });
    if (!res.ok) {
      return NextResponse.json({ error: "fetch_failed" }, { status: 502 });
    }
    const html = await res.text();
    const $ = cheerio.load(html);
    // First wikitable contains constituents; column with header 'Symbol'
    const table = $("table.wikitable").first();
    const rows = table.find("tbody > tr");
    const tickers: string[] = [];
    rows.each((_, row) => {
      const cells = $(row).find("td");
      if (cells.length > 0) {
        const symbol = $(cells[0]).text().trim().replace(/\n/g, "");
        if (symbol && /[A-Z.\-]+/.test(symbol)) {
          tickers.push(symbol);
        }
      }
    });
    const unique = Array.from(new Set(tickers));
    return NextResponse.json({ tickers: unique });
  } catch (e) {
    return NextResponse.json({ error: "unexpected" }, { status: 500 });
  }
} 