"use client";

import { useState } from "react";
import Link from "next/link";

interface Article {
  title: string;
  url: string;
  source?: string;
  published?: string;
}

export default function Home() {
  const [selectedDate, setSelectedDate] = useState<string>("2025-04-14");
  const [symbol, setSymbol] = useState<string>("AAPL");
  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string>("");

  const handleSearchArticles = async () => {
    if (!selectedDate || !symbol) return;
    
    setLoading(true);
    setError("");
    
    try {
      // Convert date to Unix timestamp (noon UTC on selected date)
      const dateObj = new Date(selectedDate + "T12:00:00Z");
      const timestamp = Math.floor(dateObj.getTime() / 1000);
      
      const response = await fetch("http://localhost:8000/stream/explain", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          symbol: symbol.toUpperCase(),
          ts: timestamp,
        }),
      });
      
      if (!response.ok) {
        throw new Error("Failed to fetch articles");
      }
      
      const data = await response.json();
      setArticles(data.retrieved || []);
    } catch {
      setError("Failed to fetch articles. Make sure the backend is running.");
      setArticles([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 space-y-6">
      <div className="space-y-4">
        <h1 className="text-3xl font-bold">Finance News Search</h1>
        <p className="text-gray-600">Search for financial articles around specific dates</p>
      </div>

      <div className="card rounded p-6 space-y-4">
        <h2 className="text-xl font-semibold">Search Articles by Date</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium mb-2">Stock Symbol</label>
            <input
              type="text"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value.toUpperCase())}
              placeholder="Enter symbol (e.g., AAPL)"
              className="w-full px-3 py-2 rounded field"
            />
          </div>
          
          <div>
            <label className="block text-sm font-medium mb-2">Date</label>
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="w-full px-3 py-2 rounded field"
            />
          </div>
          
          <div className="flex items-end">
            <button
              onClick={handleSearchArticles}
              disabled={loading || !selectedDate || !symbol}
              className="w-full px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition"
            >
              {loading ? "Searching..." : "Search Articles"}
            </button>
          </div>
        </div>

        {error && (
          <div className="p-3 bg-red-100 border border-red-300 rounded text-red-700">
            {error}
          </div>
        )}
      </div>

      {articles.length > 0 && (
        <div className="card rounded p-6">
          <h3 className="text-lg font-semibold mb-4">
            Articles for {symbol} around {selectedDate}
          </h3>
          
          {/* Add informational banner if we're showing recent articles for old dates */}
          {articles.some(a => a.title.includes("Historical News Not Available") || a.title.includes("Showing recent news")) && (
            <div className="mb-4 p-3 bg-yellow-50 border border-yellow-200 rounded">
              <div className="flex items-start">
                <div className="flex-shrink-0">
                  <svg className="h-5 w-5 text-yellow-400" viewBox="0 0 20 20" fill="currentColor">
                    <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                  </svg>
                </div>
                <div className="ml-3">
                  <h4 className="text-sm font-medium text-yellow-800">
                    Historical News Limitation
                  </h4>
                                     <p className="mt-1 text-sm text-yellow-700">
                     Google News only provides recent articles. For historical news around specific dates like April 14th, 
                     you&apos;ll need to configure the <strong>MARKETAUX_API_KEY</strong> environment variable in your backend.
                   </p>
                </div>
              </div>
            </div>
          )}
          
          <div className="space-y-3">
            {articles.map((article, index) => (
              <div key={index} className={`border-l-4 pl-4 py-2 ${
                article.title.includes("⚠️") || article.title.includes("💡") || article.title.includes("📅") || article.title.includes("❌") 
                  ? "border-yellow-500 bg-yellow-50" 
                  : "border-blue-500"
              }`}>
                <h4 className="font-medium">
                  <a 
                    href={article.url} 
                    target="_blank" 
                    rel="noopener noreferrer" 
                    className={`hover:underline ${
                      article.title.includes("⚠️") || article.title.includes("💡") || article.title.includes("📅") || article.title.includes("❌")
                        ? "text-yellow-700"
                        : "text-blue-600 hover:text-blue-800"
                    }`}
                  >
                    {article.title}
                  </a>
                </h4>
                <div className="text-sm text-gray-600 mt-1">
                  {article.source && <span>Source: {article.source}</span>}
                  {article.source && article.published && <span> • </span>}
                  {article.published && <span>Published: {article.published}</span>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card rounded p-6">
        <h2 className="text-xl font-semibold mb-4">Navigation</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Link href="/funds" className="block p-4 border rounded hover:bg-gray-50 transition">
            <h3 className="font-medium">Live Funds</h3>
            <p className="text-sm text-gray-600">Real-time stock prices and tracking</p>
          </Link>
          
          <Link href="/history" className="block p-4 border rounded hover:bg-gray-50 transition">
            <h3 className="font-medium">Price History</h3>
            <p className="text-sm text-gray-600">Historical charts with clickable date analysis</p>
          </Link>
        </div>
      </div>
    </div>
  );
}
