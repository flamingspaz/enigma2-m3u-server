from __future__ import absolute_import

import datetime
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

from Components.config import config
from . import openwebif

_httpserver = None
_epg_prefetcher = None


def _get_bouquets_filtered():
    bouquet_filter = config.m3userver.bouquet_filter.value or None
    return [
        (name, sref) for name, sref in openwebif.get_bouquets()
        if not bouquet_filter or sref == bouquet_filter
    ]


def _build_playlist():
    bouquets = _get_bouquets_filtered()
    parts = []
    for i, (name, sref) in enumerate(bouquets):
        chunk = openwebif.fetch_m3u(sref, name)
        if i == 0:
            parts.append(chunk.rstrip())
        else:
            lines = chunk.splitlines()
            body_start = next(
                (j for j, l in enumerate(lines) if l.startswith("#EXTINF")), len(lines)
            )
            parts.append("\n".join(lines[body_start:]).rstrip())
    return "\n".join(parts) + "\n"


def _unique_channels():
    """Deduplicated channel list across all filtered bouquets."""
    seen = set()
    channels = []
    for _name, sref in _get_bouquets_filtered():
        for ch in openwebif.get_channels(sref):
            if ch["sref"] not in seen:
                seen.add(ch["sref"])
                channels.append(ch)
    return channels


def _ts_to_xmltv(ts):
    dt = datetime.datetime.utcfromtimestamp(ts)
    return dt.strftime("%Y%m%d%H%M%S +0000")


def _build_xmltv(channels, epg_data):
    tv = ET.Element("tv")
    for ch in channels:
        el = ET.SubElement(tv, "channel", id=ch["sref"])
        ET.SubElement(el, "display-name").text = ch["name"]
    for ch in channels:
        sref = ch["sref"]
        for prog in epg_data.get(sref, []):
            p = ET.SubElement(
                tv, "programme",
                start=_ts_to_xmltv(prog["start"]),
                stop=_ts_to_xmltv(prog["stop"]),
                channel=sref,
            )
            ET.SubElement(p, "title").text = prog["title"]
            if prog["desc"]:
                ET.SubElement(p, "desc").text = prog["desc"]
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tv, encoding="unicode").encode()


class _EpgPrefetcher:
    """Fetches and caches EPG in the background, refreshing on the TTL."""

    def __init__(self):
        self._xml = b""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def get(self):
        with self._lock:
            return self._xml

    def _loop(self):
        # Brief wait at startup so OpenWebIF is ready before we query it
        self._stop.wait(20)
        while not self._stop.is_set():
            try:
                xml = self._fetch()
                with self._lock:
                    self._xml = xml
                print("[M3UServer] EPG cache refreshed ({} bytes)".format(len(xml)))
                self._stop.wait(config.m3userver.epg_cache_ttl.value)
            except Exception as e:
                print("[M3UServer] EPG prefetch error: {}".format(e))
                self._stop.wait(60)  # retry every minute until first success

    def _fetch(self):
        # EPG lookup via Enigma2's in-process eEPGCache.
        # Approach adapted from HRTunerProxy by AndyBlac & Huevos
        # https://github.com/OpenViX/HRTunerProxy
        from enigma import eEPGCache
        epgcache = eEPGCache.getInstance()
        channels = _unique_channels()
        epg_data = {}
        for ch in channels:
            sref = ch["sref"]
            try:
                events = epgcache.lookupEvent(["IBDTSERN", (sref, 0, -1, -1)])
            except Exception:
                continue
            progs = []
            for event in (events or []):
                if not event or len(event) < 4:
                    continue
                begin = event[1]
                duration = event[2]
                title = event[3] or ""
                desc = event[4] if len(event) > 4 else ""
                if not title or not duration:
                    continue
                progs.append({
                    "start": begin,
                    "stop": begin + duration,
                    "title": title,
                    "desc": desc,
                })
            if progs:
                epg_data[sref] = progs
        return _build_xmltv(channels, epg_data)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[M3UServer] {} - {}".format(self.address_string(), fmt % args))

    def _send(self, code, content_type, body):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/playlist.m3u":
            try:
                body = _build_playlist()
            except Exception as e:
                self._send(500, "text/plain", str(e))
                return
            self._send(200, "application/x-mpegurl; charset=utf-8", body)

        elif path.startswith("/stream/"):
            sref = urllib.parse.unquote(path[len("/stream/"):])
            try:
                # Dispatch zap onto Enigma2's main thread via the Twisted reactor,
                # then wait briefly for the tuner to lock before redirecting.
                from twisted.internet import reactor
                from enigma import eServiceReference
                from NavigationInstance import instance as nav
                reactor.callFromThread(nav.playService, eServiceReference(sref))
                time.sleep(2)
            except Exception as e:
                print("[M3UServer] Zap failed for {}: {}".format(sref, e))
            self.send_response(302)
            self.send_header("Location", "http://{}:8001/{}".format(openwebif.getIP(), sref))
            self.end_headers()

        elif path == "/epg.xml":
            body = _epg_prefetcher.get() if _epg_prefetcher else b""
            if not body:
                self._send(503, "text/plain", "EPG not ready yet, try again shortly")
                return
            self._send(200, "application/xml; charset=utf-8", body)

        else:
            self._send(404, "text/plain", "Not found")


class _ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


def start():
    global _httpserver, _epg_prefetcher
    if _httpserver is not None:
        return
    port = config.m3userver.server_port.value
    _httpserver = _ThreadedHTTPServer(("0.0.0.0", port), _Handler)
    t = threading.Thread(target=_httpserver.serve_forever)
    t.daemon = True
    t.start()
    _epg_prefetcher = _EpgPrefetcher()
    _epg_prefetcher.start()
    print("[M3UServer] Listening on port {}".format(port))


def stop():
    global _httpserver, _epg_prefetcher
    if _epg_prefetcher:
        _epg_prefetcher.stop()
        _epg_prefetcher = None
    if _httpserver:
        _httpserver.shutdown()
        _httpserver = None
        print("[M3UServer] Stopped")


def restart():
    stop()
    start()
