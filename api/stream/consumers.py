import json
import os
import time
import base64
import threading
from typing import List

from channels.generic.websocket import WebsocketConsumer
from asgiref.sync import async_to_sync

from .pricing_pb2 import PricingData
from websocket import create_connection, WebSocketConnectionClosedException, WebSocketTimeoutException

YF_URL = "wss://streamer.finance.yahoo.com/"


def _parse_symbols(query_string: str) -> List[str]:
    if not query_string:
        return []
    try:
        for part in query_string.split("&"):
            if part.startswith("symbols="):
                value = part.split("=", 1)[1]
                symbols = [s.strip().upper() for s in value.split(",") if s.strip()]
                return symbols[:100]
    except Exception:
        return []
    return []


class TicksConsumer(WebsocketConsumer):
    def connect(self):
        self.stop_event = threading.Event()
        self.ws_lock = threading.Lock()
        self.ws = None

        raw_query = self.scope.get("query_string", b"")
        qs = raw_query.decode("utf-8") if isinstance(raw_query, (bytes, bytearray)) else str(raw_query)
        symbols = _parse_symbols(qs)
        # Default: no subscription until client sends one
        self.symbols = symbols if symbols else []
        self._symbols_set = set(self.symbols)

        print(f"[ws] client connected; subscribing {self.symbols}")
        self.accept()
        try:
            self.send(text_data=json.dumps({"event": "subscribed", "symbols": self.symbols}))
        except Exception:
            pass

        self.reader_thread = threading.Thread(target=self._reader_loop, name=f"yf-reader-{id(self)}", daemon=True)
        self.reader_thread.start()

    def disconnect(self, close_code):
        print(f"[ws] client disconnected code={close_code}")
        if hasattr(self, "stop_event"):
            self.stop_event.set()
        if hasattr(self, "reader_thread") and self.reader_thread.is_alive():
            try:
                self.reader_thread.join(timeout=1.0)
            except Exception:
                pass

    def receive(self, text_data=None, bytes_data=None):
        try:
            if text_data:
                obj = json.loads(text_data)
                if obj.get("type") == "subscribe":
                    new_list = [str(s).strip().upper() for s in (obj.get("symbols") or []) if str(s).strip()]
                    new_set = set(new_list)
                    old_set = getattr(self, "_symbols_set", set())
                    to_unsub = list(old_set - new_set)
                    self.symbols = new_list
                    self._symbols_set = new_set
                    print(f"[ws] client subscribe -> {self.symbols}")
                    try:
                        self.send(text_data=json.dumps({"event": "subscribed", "symbols": self.symbols}))
                    except Exception:
                        pass
                    with self.ws_lock:
                        if self.ws is not None:
                            try:
                                if to_unsub:
                                    self.ws.send(json.dumps({"unsubscribe": to_unsub}))
                                if self.symbols:
                                    self.ws.send(json.dumps({"subscribe": self.symbols}))
                            except Exception:
                                pass
        except Exception:
            pass

    def tick_message(self, event):
        data = event.get("data")
        if data is not None:
            try:
                self.send(text_data=json.dumps(data, separators=(",", ":")))
            except Exception:
                pass

    def _reader_loop(self):
        first_sent = False
        try:
            print("[ws] connecting to Yahoo WS…")
            headers = [
                "Origin: https://finance.yahoo.com",
                "User-Agent: Mozilla/5.0 (compatible; FinanceApp/1.0)",
            ]
            ws = create_connection(YF_URL, timeout=10, header=headers)
            try:
                ws.settimeout(5)
            except Exception:
                pass
            with self.ws_lock:
                self.ws = ws
            if self.symbols:
                ws.send(json.dumps({"subscribe": self.symbols}))
                print("[ws] subscribed to Yahoo symbols")

            try:
                async_to_sync(self.channel_layer.send)(
                    self.channel_name,
                    {"type": "tick.message", "data": {"event": "ping", "ts": int(time.time())}},
                )
            except Exception:
                pass

            last_activity = time.time()
            while not self.stop_event.is_set():
                try:
                    frame = ws.recv()
                except WebSocketTimeoutException:
                    if time.time() - last_activity > 30:
                        try:
                            if self.symbols:
                                ws.send(json.dumps({"subscribe": self.symbols}))
                        except Exception:
                            pass
                    continue
                except WebSocketConnectionClosedException:
                    print("[ws] Yahoo WS closed")
                    break
                except Exception:
                    time.sleep(0.1)
                    continue

                if not frame:
                    continue

                last_activity = time.time()

                if isinstance(frame, str) and frame.startswith("{"):
                    try:
                        info = json.loads(frame)
                        if not first_sent:
                            print(f"[ws] info frame: {info}")
                    except Exception:
                        pass
                    continue

                try:
                    if isinstance(frame, (bytes, bytearray)):
                        raw = bytes(frame)
                    else:
                        s = frame
                        raw = base64.b64decode(s + "=" * ((4 - len(s) % 4) % 4))
                except Exception:
                    try:
                        preview = frame[:60] if isinstance(frame, str) else str(frame)[:60]
                        print(f"[ws] decode skip frame preview: {preview}")
                    except Exception:
                        pass
                    continue

                try:
                    msg = PricingData()
                    msg.ParseFromString(raw)
                    sym = msg.id
                    price = float(msg.price)
                    ts_ms = int(msg.time) if msg.time else int(time.time() * 1000)
                    if sym not in self._symbols_set:
                        continue
                    data = {"symbol": sym, "price": price, "ts": ts_ms}
                    if not first_sent:
                        print(f"[ws] first tick {data}")
                        first_sent = True
                    async_to_sync(self.channel_layer.send)(
                        self.channel_name,
                        {"type": "tick.message", "data": data},
                    )
                except Exception:
                    continue
        except Exception as e:
            print(f"[ws] error connecting to Yahoo: {e}")
            try:
                async_to_sync(self.channel_layer.send)(
                    self.channel_name,
                    {"type": "tick.message", "data": {"error": "backend_yahoo_connection_failed"}},
                )
            except Exception:
                pass
        finally:
            try:
                with self.ws_lock:
                    if self.ws is ws:
                        self.ws = None
                ws.close()
            except Exception:
                pass 