#!/usr/bin/env python3
"""
Bruce Local Web Remote — USB-Serial Bridge Server
Zero external dependencies beyond pyserial.
Connects directly to an ESP32-S3-GEEK running Bruce firmware over USB Serial,
demuxes live binary tft_logger display packets + CLI text output, and serves
a local web interface at http://127.0.0.1:8765.
"""

import argparse
import base64
import json
import os
import queue
import re
import socketserver
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import serial
import serial.tools.list_ports

BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML_PATH = BASE_DIR / "index.html"

# Exact packet length validation table matching Bruce include/tftLogger.h
EXACT_PKT_SIZES = {
    0: 5,   # FILLSCREEN (fg)
    1: 13,  # DRAWRECT (x,y,w,h,fg)
    2: 13,  # FILLRECT
    3: 15,  # DRAWROUNDRECT (x,y,w,h,r,fg)
    4: 15,  # FILLROUNDRECT
    5: 11,  # DRAWCIRCLE (x,y,r,fg)
    6: 11,  # FILLCIRCLE
    7: 17,  # DRAWTRIANGLE (x,y,x2,y2,x3,y3,fg)
    8: 17,  # FILLTRIANGLE
    9: 13,  # DRAWELLIPSE (x,y,rx,ry,fg)
    10: 13, # FILLELLIPSE
    11: 13, # DRAWLINE (x,y,x1,y1,fg)
    12: 19, # DRAWARC (x,y,r,ir,sa,ea,fg,bg)
    13: 17, # DRAWWIDELINE (x,y,bx,by,wd,fg,bg)
    19: 9,  # DRAWPIXEL (x,y,fg)
    20: 11, # DRAWFASTVLINE (x,y,h,fg)
    21: 11, # DRAWFASTHLINE (x,y,w,fg)
    99: 8,  # SCREEN_INFO (w,h,rotation)
}
VAR_PKT_MIN_SIZES = {
    14: 13, # DRAWCENTRESTRING
    15: 13, # DRAWRIGHTSTRING
    16: 13, # DRAWSTRING
    17: 13, # PRINT
    18: 12, # DRAWIMAGE
}


def is_valid_tft_header(sz: int, fn: int) -> bool:
    if fn in EXACT_PKT_SIZES:
        return sz == EXACT_PKT_SIZES[fn]
    if fn in VAR_PKT_MIN_SIZES:
        return VAR_PKT_MIN_SIZES[fn] <= sz <= 128
    return False


# Known ESP32 native & USB-UART bridge VIDs (Espressif, CP210x, CH340/CH9102, FTDI)
ESP_USB_VIDS = {0x303A, 0x10C4, 0x1A86, 0x0403}


def list_serial_ports():
    ports = []
    for p in serial.tools.list_ports.comports():
        is_native_esp = (p.vid == 0x303A)
        is_esp = (p.vid in ESP_USB_VIDS)
        ports.append({
            "device": p.device,
            "description": p.description or "",
            "hwid": p.hwid or "",
            "vid": f"0x{p.vid:04X}" if p.vid is not None else None,
            "pid": f"0x{p.pid:04X}" if p.pid is not None else None,
            "serial_number": p.serial_number or "",
            "is_espressif": is_esp,
            "is_native_espressif": is_native_esp,
        })
    # Prioritize native Espressif first, then known USB-UART bridges
    ports.sort(key=lambda x: (not x["is_native_espressif"], not x["is_espressif"], x["device"]))
    return ports


def find_default_esp_port():
    for p in list_serial_ports():
        if p["is_espressif"]:
            return p["device"]
    return None


class BruceSerialBridge:
    def __init__(self):
        self.lock = threading.RLock()
        self.write_lock = threading.Lock()
        self.ser = None
        self.port_name = None
        self.baudrate = 115200
        self.connected = False
        self.streaming_display = False
        self.last_error = ""

        # Device state
        self.screen_info = {"w": 240, "h": 135, "rotation": 1}
        self.device_info = {}
        self.menu_state = None
        self.pkt_count = 0

        # Replay buffers for new/reconnecting browsers
        self.draw_log = []          # list[bytes] since last FILLSCREEN
        self.screen_info_pkt = None # last SCREEN_INFO packet bytes
        self.terminal_lines = []    # last 300 text lines

        # SSE subscribers
        self.clients_lock = threading.Lock()
        self.clients = set()

        # Background reader thread
        self._stop_evt = threading.Event()
        self._reader_thread = None

    def subscribe(self):
        q = queue.Queue(maxsize=400)
        with self.clients_lock:
            self.clients.add(q)
        return q

    def unsubscribe(self, q):
        with self.clients_lock:
            self.clients.discard(q)

    def broadcast(self, event_type: str, payload: dict):
        msg = f"event: {event_type}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n".encode("utf-8")
        dead = []
        with self.clients_lock:
            for q in list(self.clients):
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(msg)
                    except Exception:
                        dead.append(q)
            for q in dead:
                self.clients.discard(q)

    def get_snapshot(self):
        with self.lock:
            pkts = []
            if self.screen_info_pkt:
                pkts.append(self.screen_info_pkt)
            pkts.extend(self.draw_log)
            joined = b"".join(pkts)
            return {
                "connected": self.connected,
                "port": self.port_name,
                "baudrate": self.baudrate,
                "streaming_display": self.streaming_display,
                "last_error": self.last_error,
                "screen_info": dict(self.screen_info),
                "device_info": dict(self.device_info),
                "menu": self.menu_state,
                "pkt_count": self.pkt_count,
                "tft_replay_b64": base64.b64encode(joined).decode("ascii") if joined else "",
                "terminal_lines": list(self.terminal_lines[-120:]),
            }

    def connect(self, port: str = None, baudrate: int = 115200, start_display: bool = True):
        with self.lock:
            if not port or port == "auto":
                port = find_default_esp_port()
                if not port:
                    self.last_error = "No Espressif ESP32-S3 device detected on USB."
                    return False, self.last_error

            self.disconnect(send_stop=True)

            try:
                ser = serial.Serial()
                ser.port = port
                ser.baudrate = baudrate
                ser.timeout = 0.05
                ser.write_timeout = 1.0
                ser.dtr = False
                ser.rts = False
                ser.open()
                time.sleep(0.12)
                ser.reset_input_buffer()
            except Exception as e:
                self.last_error = f"Failed to open {port}: {e}"
                self.connected = False
                self.broadcast("status", self.get_status_only())
                return False, self.last_error

            self.ser = ser
            self.port_name = port
            self.baudrate = baudrate
            self.connected = True
            self.last_error = ""
            self.draw_log.clear()
            self._stop_evt.clear()

            self._reader_thread = threading.Thread(
                target=self._reader_loop, name="BruceSerialReader", daemon=True
            )
            self._reader_thread.start()

            self.broadcast("status", self.get_status_only())

        # Prime device info, display stream, and initial menu JSON outside lock
        threading.Thread(
            target=self._post_connect_init, args=(start_display,), daemon=True
        ).start()
        return True, f"Connected to {port}"

    def _post_connect_init(self, start_display: bool):
        time.sleep(0.15)
        self.send_raw("info")
        time.sleep(0.25)
        if start_display:
            self.streaming_display = True
            # Note: `display start` triggers backToMenu() in Bruce which forces a full initial redraw!
            self.send_raw("display start")
            time.sleep(0.40)
        self.send_raw("optionsJSON")
        self.broadcast("status", self.get_status_only())

    def disconnect(self, send_stop: bool = True):
        with self.lock:
            was_connected = self.connected
            if send_stop and self.ser and self.ser.is_open and self.streaming_display:
                try:
                    self.ser.write(b"display stop\n")
                    self.ser.flush()
                    time.sleep(0.08)
                except Exception:
                    pass
            self._stop_evt.set()
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
            self.connected = False
            self.streaming_display = False
            if was_connected:
                self.broadcast("status", self.get_status_only())

    def hard_reset(self):
        """Perform a clean USB-Serial/JTAG hardware RTS reset and re-enable display mirror."""
        with self.lock:
            if not self.ser or not self.ser.is_open:
                return False, "Not connected"
            try:
                self.draw_log.clear()
                self.ser.dtr = False
                self.ser.rts = True
                time.sleep(0.1)
                self.ser.rts = False
            except Exception as e:
                return False, f"Reset failed: {e}"
        self._append_terminal("[HOST] Hardware RTS reset triggered — waiting for Bruce boot...")
        # Wait for Bruce to complete boot & re-start display mirror
        def _rearm():
            time.sleep(3.5)
            if self.connected:
                self.streaming_display = True
                self.send_raw("display start")
                time.sleep(0.45)
                self.send_raw("optionsJSON")
        threading.Thread(target=_rearm, daemon=True).start()
        return True, "Hardware reset sent"

    def get_status_only(self):
        return {
            "connected": self.connected,
            "port": self.port_name,
            "baudrate": self.baudrate,
            "streaming_display": self.streaming_display,
            "last_error": self.last_error,
            "screen_info": dict(self.screen_info),
            "device_info": dict(self.device_info),
            "pkt_count": self.pkt_count,
        }

    def send_raw(self, command: str):
        cmd = command.strip()
        if not cmd:
            return False, "Empty command"
        with self.write_lock:
            if not self.ser or not self.ser.is_open:
                return False, "Serial port not connected"
            try:
                self.ser.write((cmd + "\n").encode("utf-8"))
                self.ser.flush()
                return True, f"Sent: {cmd}"
            except Exception as e:
                self.last_error = f"Write error: {e}"
                return False, self.last_error

    def send_nav(self, action: str, duration: int = 1):
        allowed = {"next", "prev", "up", "down", "select", "sel", "esc", "nextpage", "prevpage"}
        act = action.strip().lower()
        if act not in allowed:
            return False, f"Invalid nav action: {action}"
        dur = max(1, min(int(duration), 3000))
        cmd = f"nav {act}" if dur <= 1 else f"nav {act} {dur}"
        ok, msg = self.send_raw(cmd)
        if ok:
            # Refresh structured menu options safely without triggering backToMenu()
            def _poll_menu():
                time.sleep(0.18)
                if self.connected:
                    self.send_raw("optionsJSON")
            threading.Thread(target=_poll_menu, daemon=True).start()
        return ok, msg

    def send_option(self, index: int):
        ok, msg = self.send_raw(f"option {int(index)}")
        if ok:
            def _poll_menu():
                time.sleep(0.22)
                if self.connected:
                    self.send_raw("optionsJSON")
            threading.Thread(target=_poll_menu, daemon=True).start()
        return ok, msg

    def _append_terminal(self, line: str):
        clean = line.rstrip("\r\n")
        if not clean or clean == "#":
            return
        with self.lock:
            self.terminal_lines.append(clean)
            if len(self.terminal_lines) > 300:
                self.terminal_lines = self.terminal_lines[-300:]

        # Parse interesting structured responses
        self._parse_text_line(clean)
        self.broadcast("log", {"line": clean, "ts": time.time()})

    def _parse_text_line(self, line: str):
        # 1. optionsJSON response
        if line.startswith("{") and '"options"' in line and '"menu"' in line:
            try:
                parsed = json.loads(line)
                with self.lock:
                    self.menu_state = parsed
                    if "width" in parsed and "height" in parsed:
                        self.screen_info["w"] = parsed["width"]
                        self.screen_info["h"] = parsed["height"]
                self.broadcast("menu", parsed)
                return
            except Exception:
                pass

        # 2. info command lines
        if line.startswith("Bruce "):
            with self.lock:
                self.device_info["version"] = line.strip()
            self.broadcast("status", self.get_status_only())
        elif line.startswith("SDK:"):
            with self.lock:
                self.device_info["sdk"] = line.split(":", 1)[1].strip()
            self.broadcast("status", self.get_status_only())
        elif line.startswith("Device:"):
            with self.lock:
                self.device_info["device"] = line.split(":", 1)[1].strip()
            self.broadcast("status", self.get_status_only())
        elif line.startswith("Wifi:"):
            with self.lock:
                self.device_info["wifi"] = line.split(":", 1)[1].strip()
            self.broadcast("status", self.get_status_only())
        elif "Display: Started async serial" in line:
            with self.lock:
                self.streaming_display = True
            self.broadcast("status", self.get_status_only())
        elif "Display: Stopped async serial" in line:
            with self.lock:
                self.streaming_display = False
            self.broadcast("status", self.get_status_only())

    def _reader_loop(self):
        raw_buf = bytearray()
        text_buf = bytearray()
        pending_tft = bytearray()
        last_tft_flush = time.monotonic()

        while not self._stop_evt.is_set():
            ser = self.ser
            if not ser or not ser.is_open:
                break
            try:
                n = ser.in_waiting
                chunk = ser.read(n if n > 0 else 1)
            except Exception as e:
                with self.lock:
                    self.last_error = f"Serial disconnected: {e}"
                    self.connected = False
                    self.streaming_display = False
                self._append_terminal(f"[HOST] {self.last_error}")
                self.broadcast("status", self.get_status_only())
                break

            if chunk:
                raw_buf.extend(chunk)

            # Demux raw_buf into binary 0xAA TFT packets and ASCII terminal lines
            i = 0
            buf_len = len(raw_buf)
            while i < buf_len:
                b = raw_buf[i]
                if b == 0xAA:
                    # Wait for header bytes (at least 3 bytes)
                    if i + 3 > buf_len:
                        break
                    sz = raw_buf[i + 1]
                    fn = raw_buf[i + 2]
                    if is_valid_tft_header(sz, fn):
                        # Wait for full packet
                        if i + sz > buf_len:
                            break
                        pkt = bytes(raw_buf[i : i + sz])
                        i += sz
                        self._handle_tft_packet(pkt, fn)
                        pending_tft.extend(pkt)
                        continue
                # Otherwise treat byte as terminal text
                if b == 0x0A: # '\n'
                    if text_buf:
                        line = text_buf.decode("utf-8", errors="replace")
                        text_buf.clear()
                        self._append_terminal(line)
                elif b != 0x0D: # ignore '\r'
                    if 0x20 <= b <= 0x7E or b == 0x09 or b >= 0xC0:
                        text_buf.append(b)
                i += 1

            if i > 0:
                del raw_buf[:i]

            # Flush batched TFT packets roughly every 25ms (~40fps max) or immediately when >=256B
            now = time.monotonic()
            if pending_tft and (len(pending_tft) >= 256 or (now - last_tft_flush) >= 0.025 or not chunk):
                b64 = base64.b64encode(bytes(pending_tft)).decode("ascii")
                pending_tft.clear()
                last_tft_flush = now
                self.broadcast("tft", {"b64": b64, "pkt_count": self.pkt_count})

            # Flush partial text if it's a prompt or idle
            if not chunk and text_buf and text_buf.endswith(b"# "):
                text_buf.clear()

    def _handle_tft_packet(self, pkt: bytes, fn: int):
        with self.lock:
            self.pkt_count += 1
            if fn == 99 and len(pkt) == 8: # SCREEN_INFO
                w = (pkt[3] << 8) | pkt[4]
                h = (pkt[5] << 8) | pkt[6]
                rot = pkt[7]
                if 64 <= w <= 800 and 64 <= h <= 800:
                    self.screen_info = {"w": w, "h": h, "rotation": rot}
                self.screen_info_pkt = pkt
            elif fn == 0: # FILLSCREEN clears the replay buffer!
                self.draw_log = [pkt]
            else:
                self.draw_log.append(pkt)
                if len(self.draw_log) > 450:
                    self.draw_log = self.draw_log[-450:]


bridge = BruceSerialBridge()


class ThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        import sys
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Keep console output clean
        pass

    def _send_json(self, obj, status=HTTPStatus.OK):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 65536))
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            try:
                content = INDEX_HTML_PATH.read_bytes()
            except Exception as e:
                self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(e))
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/ports":
            self._send_json({"ports": list_serial_ports(), "active": bridge.port_name, "connected": bridge.connected})
            return

        if path == "/api/status":
            self._send_json(bridge.get_snapshot())
            return

        if path == "/api/events":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            q = bridge.subscribe()
            try:
                # Immediately push full snapshot so UI renders current screen & terminal
                snap = bridge.get_snapshot()
                init_msg = f"event: init\ndata: {json.dumps(snap, separators=(',', ':'))}\n\n".encode("utf-8")
                self.wfile.write(init_msg)
                self.wfile.flush()

                while True:
                    try:
                        msg = q.get(timeout=15.0)
                        self.wfile.write(msg)
                        self.wfile.flush()
                    except queue.Empty:
                        # SSE heartbeat
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                bridge.unsubscribe(q)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        data = self._read_json_body()

        if path == "/api/connect":
            port = data.get("port", "auto")
            baud = int(data.get("baudrate", 115200))
            ok, msg = bridge.connect(port=port, baudrate=baud, start_display=True)
            self._send_json({"ok": ok, "message": msg, "status": bridge.get_status_only()},
                            HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/disconnect":
            bridge.disconnect(send_stop=True)
            self._send_json({"ok": True, "message": "Disconnected", "status": bridge.get_status_only()})
            return

        if path == "/api/nav":
            action = str(data.get("action", ""))
            duration = int(data.get("duration", 1))
            ok, msg = bridge.send_nav(action, duration)
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/option":
            try:
                idx = int(data.get("index", 0))
            except (TypeError, ValueError):
                self._send_json({"ok": False, "message": "Invalid option index"}, HTTPStatus.BAD_REQUEST)
                return
            ok, msg = bridge.send_option(idx)
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/loader":
            app = str(data.get("app", "")).strip()
            if not re.match(r"^[A-Za-z0-9 _-]+$", app):
                self._send_json({"ok": False, "message": "Invalid app name"}, HTTPStatus.BAD_REQUEST)
                return
            ok, msg = bridge.send_raw(f"loader open {app}")
            if ok:
                threading.Timer(0.35, lambda: bridge.connected and bridge.send_raw("optionsJSON")).start()
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/cmd":
            cmd = str(data.get("cmd", "")).strip()
            ok, msg = bridge.send_raw(cmd)
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/screen":
            action = str(data.get("action", "")).strip().lower()
            if action == "brightness":
                val = max(0, min(255, int(data.get("value", 200))))
                ok, msg = bridge.send_raw(f"screen brightness {val}")
            elif action == "color":
                hx = str(data.get("hex", "A800FF")).lstrip("#").upper()
                if not re.match(r"^[0-9A-F]{6}$", hx):
                    self._send_json({"ok": False, "message": "Invalid hex color"}, HTTPStatus.BAD_REQUEST)
                    return
                ok, msg = bridge.send_raw(f"screen color hex {hx}")
            elif action == "start":
                ok, msg = bridge.send_raw("display start")
            elif action == "stop":
                ok, msg = bridge.send_raw("display stop")
            elif action == "redraw":
                bridge.draw_log.clear()
                ok, msg = bridge.send_raw("display start")
                if ok:
                    threading.Timer(0.25, lambda: bridge.connected and bridge.send_raw("optionsJSON")).start()
            elif action == "menu":
                ok, msg = bridge.send_raw("optionsJSON")
            else:
                self._send_json({"ok": False, "message": f"Unknown screen action: {action}"}, HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/reset":
            ok, msg = bridge.hard_reset()
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")


def main():
    parser = argparse.ArgumentParser(description="Bruce ESP32-S3-GEEK Local Web Remote Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1; use 0.0.0.0 for LAN)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    parser.add_argument("--serial", default="auto", help="Serial port (e.g. COM3, /dev/ttyACM0, or auto)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    args = parser.parse_args()

    print(f"=======================================================")
    print(f"  Bruce ESP32-S3-GEEK Local Web Remote")
    print(f"  Open in browser: http://{args.host}:{args.port}")
    print(f"=======================================================")

    ok, msg = bridge.connect(port=args.serial, baudrate=args.baud, start_display=True)
    print(f"[Serial] {msg}")

    server = ThreadingHTTPServer((args.host, args.port), RequestHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        bridge.disconnect(send_stop=True)
        server.server_close()


if __name__ == "__main__":
    main()
