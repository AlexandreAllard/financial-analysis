import os, json, time, base64
from django.http import StreamingHttpResponse, HttpResponseBadRequest, JsonResponse
from django.views.decorators.http import require_GET
from django.views.decorators.csrf import csrf_exempt
from websocket import create_connection, WebSocketConnectionClosedException, WebSocketTimeoutException

# le module généré à l'étape 2
from .pricing_pb2 import PricingData

YF_URL = "wss://streamer.finance.yahoo.com/?version=2"


def _safe_b64decode(s: str) -> bytes | None:
    try:
        # some frames may lack padding; fix length to multiple of 4
        padding = (-len(s)) % 4
        if padding:
            s = s + ("=" * padding)
        return base64.b64decode(s)
    except Exception:
        return None


def _iter_yahoo_sse(symbols):
    """
    Générateur SSE : ouvre un WS Yahoo, subscribe, décode Protobuf,
    resample à 1s et yielde du JSON.
    """
    # Send an immediate ping so the client sees first bytes quickly
    yield f"event: ping\ndata: {int(time.time())}\n\n"

    # 1) ouvrir WS Yahoo (lower timeout so we don't stall the stream)
    ws = create_connection(YF_URL, timeout=3)
    # 2) s'abonner aux tickers demandés
    ws.send(json.dumps({"subscribe": symbols}))

    # petit buffer "dernier tick par (symbole, seconde)"
    buf = {}
    last_flush_sec = int(time.time())

    try:
        while True:
            now = int(time.time())

            # flush toutes les secondes
            if now > last_flush_sec:
                if buf:
                    # on émet 1 event par ligne (SSE standard)
                    for item in list(buf.values()):
                        yield f"data: {json.dumps(item, separators=(',', ':'))}\n\n"
                    buf.clear()
                last_flush_sec = now

            try:
                # recv peut bloquer; mets un petit timeout via create_connection(timeout=..)
                b64 = ws.recv()
            except (WebSocketTimeoutException, TimeoutError):
                # pas de message; on boucle pour flush si besoin
                continue

            if not b64:
                continue

            # Yahoo envoie une string base64 -> décoder en octets protobuf
            raw = _safe_b64decode(b64)
            if raw is None:
                continue
            msg = PricingData()
            try:
                msg.ParseFromString(raw)
            except Exception:
                continue

            sym = msg.id
            price = float(msg.price)
            ts_ms = int(msg.time) if msg.time else int(time.time() * 1000)
            sec = ts_ms // 1000

            buf[(sym, sec)] = {"symbol": sym, "price": price, "ts": sec}

    except WebSocketConnectionClosedException:
        return
    except GeneratorExit:
        return
    finally:
        try:
            ws.close()
        except Exception:
            pass


@csrf_exempt
@require_GET
def sse_ticks(request):
    """
    Endpoint SSE:
    GET /stream/sse/ticks?symbols=MSFT,AAPL,NVDA
    """
    symbols_param = request.GET.get("symbols", "").strip()
    if not symbols_param:
        return HttpResponseBadRequest("query param 'symbols' required, ex: ?symbols=MSFT,AAPL")

    # nettoie la liste + garde max 10 pour un premier test
    symbols = [s.strip().upper() for s in symbols_param.split(",") if s.strip()]
    if not symbols:
        return HttpResponseBadRequest("no valid symbols")

    # (optionnel) limite pour dev
    symbols = symbols[:10]

    resp = StreamingHttpResponse(_iter_yahoo_sse(symbols), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Accel-Buffering"] = "no"
    resp["Access-Control-Allow-Origin"] = os.getenv("CORS_ALLOW_ORIGIN", "http://localhost:3000")
    return resp


@require_GET
def history(request):
    """
    GET /stream/history?symbol=SPY&range=1y&interval=1d
    Returns: { symbol, points: [{time, value}] }
    """
    import requests  # local import to avoid global dependency at import time

    symbol = request.GET.get("symbol", "").strip().upper()
    if not symbol:
        return HttpResponseBadRequest("query param 'symbol' is required")
    range_ = request.GET.get("range", "1y")
    interval = request.GET.get("interval", "1d")

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    params = {
        "range": range_,
        "interval": interval,
        "includePrePost": "false",
        "events": "capitalGain,div,split",
        "lang": "en-US",
        "region": "US",
        "corsDomain": "finance.yahoo.com",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; FinanceApp/1.0)",
        "Accept": "application/json, text/plain, */*",
    }

    try:
        r = requests.get(url, params=params, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        result = (data.get("chart", {}).get("result") or [None])[0]
        if not result:
            return JsonResponse({"symbol": symbol, "points": []})
        ts = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        closes = quote.get("close") or []
        points = []
        for t, c in zip(ts, closes):
            if c is None:
                continue
            points.append({"time": int(t), "value": float(c)})
        resp = JsonResponse({"symbol": symbol, "points": points})
        resp["Access-Control-Allow-Origin"] = os.getenv("CORS_ALLOW_ORIGIN", "http://localhost:3000")
        return resp
    except requests.RequestException as e:
        resp = JsonResponse({"symbol": symbol, "points": [], "error": "fetch_failed"}, status=502)
        resp["Access-Control-Allow-Origin"] = os.getenv("CORS_ALLOW_ORIGIN", "http://localhost:3000")
        return resp
