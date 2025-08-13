from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
import json
import os
from .chain import explain_move, _direct_chat_completion, format_context_bullets
from .providers import aggregate_context
from datetime import datetime, timezone


def _add_cors_headers(resp):
    origin = os.getenv("CORS_ALLOW_ORIGIN", "http://localhost:3000")
    resp["Access-Control-Allow-Origin"] = origin
    resp["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    resp["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    resp["Access-Control-Max-Age"] = "86400"
    return resp


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"]) 
def explain(request):
    # Handle CORS preflight
    if request.method == "OPTIONS":
        resp = HttpResponse(status=204)
        return _add_cors_headers(resp)

    # Expect JSON body: { symbol: string, ts: number }
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else {}
    except json.JSONDecodeError:
        resp = HttpResponseBadRequest("Invalid JSON")
        return _add_cors_headers(resp)

    symbol = str(payload.get("symbol", "")).strip().upper()
    ts = payload.get("ts")
    if not symbol or not isinstance(ts, (int, float)):
        resp = HttpResponseBadRequest("Fields 'symbol' (str) and 'ts' (unix number) are required")
        return _add_cors_headers(resp)

    # Debug: Print what we receive
    clicked_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"EXPLAIN REQUEST: {symbol} timestamp={ts} date={clicked_date}")

    try:
        # 1. Get articles first (fast)
        articles = aggregate_context(symbol=symbol, ts_unix=int(ts))
        sources = [{"title": a["title"], "url": a["url"], "source": a.get("source"), "published": a.get("published")} for a in articles]
        
        # 2. Return articles immediately without waiting for LLM
        result = {
            "symbol": symbol,
            "ts": int(ts),
            "summary": "Articles loaded. Click 'Get AI Analysis' for detailed insights.",
            "sources": sources,
            "retrieved": articles,
        }
        
        resp = JsonResponse(result)
        return _add_cors_headers(resp)
    except Exception:
        resp = JsonResponse({"error": "explain_failed"}, status=500)
        return _add_cors_headers(resp)


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"]) 
def explain_llm(request):
    # Handle CORS preflight
    if request.method == "OPTIONS":
        resp = HttpResponse(status=204)
        return _add_cors_headers(resp)

    # Expect JSON body: { symbol: string, ts: number, articles: [...] }
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else {}
    except json.JSONDecodeError:
        resp = HttpResponseBadRequest("Invalid JSON")
        return _add_cors_headers(resp)

    symbol = str(payload.get("symbol", "")).strip().upper()
    ts = payload.get("ts")
    articles = payload.get("articles", [])
    print(f"LLM Analysis Request: symbol={symbol}, ts={ts}, date={datetime.fromtimestamp(ts, tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if isinstance(ts, (int, float)) else 'invalid'}")
    
    if not symbol or not isinstance(ts, (int, float)):
        resp = HttpResponseBadRequest("Fields 'symbol' (str) and 'ts' (unix number) are required")
        return _add_cors_headers(resp)

    try:
        # Use the comprehensive analysis from chain.py instead of the simple LLM call
        result = explain_move(symbol=symbol, ts_unix=int(ts))
        
        resp = JsonResponse(result)
        return _add_cors_headers(resp)
        
    except Exception as e:
        print(f"ERROR in explain_llm: {str(e)}")
        # Fallback: Return error message instead of generic analysis
        clicked_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        
        resp = JsonResponse({
            "symbol": symbol,
            "ts": int(ts),
            "summary": f"Analysis failed for {symbol} on {clicked_date}. Error: {str(e)}. Please try again or contact support if the issue persists.",
            "sources": [],
            "retrieved": [],
        })
        return _add_cors_headers(resp) 