from __future__ import absolute_import

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from Components.config import config
from . import getIP


def _owif_base():
    return "http://localhost:{}".format(config.m3userver.openwebif_port.value)


def _fetch_xml(path, timeout=15):
    url = "{}{}".format(_owif_base(), path)
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return ET.fromstring(resp.read())


def get_bouquets(timeout=5):
    """Return list of (name, sRef) for all TV bouquets."""
    root = _fetch_xml("/web/getservices", timeout=timeout)
    bouquets = []
    for svc in root.findall("e2service"):
        ref = svc.findtext("e2servicereference", "")
        name = svc.findtext("e2servicename", "")
        if ref and name:
            bouquets.append((name, ref))
    return bouquets


def get_channels(bouquet_sref):
    """Return list of channel dicts for a bouquet."""
    encoded = urllib.parse.quote(bouquet_sref, safe="")
    root = _fetch_xml("/web/getservices?sRef={}".format(encoded))
    channels = []
    for svc in root.findall("e2service"):
        ref = svc.findtext("e2servicereference", "")
        name = svc.findtext("e2servicename", "")
        if not ref or not name:
            continue
        if ref.startswith("1:64:") or ref.startswith("1:320:"):
            continue
        channels.append({"sref": ref, "name": name})
    return channels


def fetch_m3u(bouquet_sref, bouquet_name):
    """Fetch OpenWebIF's native M3U for a bouquet, optionally rewriting stream URLs."""
    encoded_ref = urllib.parse.quote(bouquet_sref, safe="")
    encoded_name = urllib.parse.quote(bouquet_name, safe="")
    url = "{}/web/services.m3u?bRef={}&bName={}".format(
        _owif_base(), encoded_ref, encoded_name
    )
    # Set Host to the STB's real IP so OpenWebIF embeds the correct IP in generated URLs
    stb_ip = getIP()
    owif_port = config.m3userver.openwebif_port.value
    host_header = "{}:{}".format(stb_ip, owif_port) if owif_port != 80 else stb_ip
    req = urllib.request.Request(url, headers={"Host": host_header})
    with urllib.request.urlopen(req, timeout=30) as resp:
        content = resp.read().decode("utf-8", errors="replace")

    if config.m3userver.zap_on_stream.value:
        port = config.m3userver.server_port.value
        rewritten = []
        for line in content.splitlines():
            if line.startswith("http://") and ":8001/" in line:
                sref = line.split(":8001/", 1)[1]
                line = "http://{}:{}/stream/{}".format(
                    stb_ip, port, urllib.parse.quote(sref, safe="")
                )
            rewritten.append(line)
        content = "\n".join(rewritten)

    return content




