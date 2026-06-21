from __future__ import absolute_import

import fcntl
import gettext
import socket
import struct
from os import environ as os_environ, path

from Components.config import (
    config, ConfigSubsection, ConfigInteger, ConfigText,
    ConfigEnableDisable, NoSave, ConfigNumber,
)
from Components.Language import language
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

try:
    from enigma import eMediaDatabase
    isDreamOS = True
except Exception:
    isDreamOS = False

PluginLanguageDomain = "M3UServer"
PluginLanguagePath = "SystemPlugins/M3UServer/locale"


def localeInit():
    if isDreamOS:
        lang = language.getLanguage()[:2]
        os_environ["LANGUAGE"] = lang
    gettext.bindtextdomain(PluginLanguageDomain, resolveFilename(SCOPE_PLUGINS, PluginLanguagePath))


if isDreamOS:
    _ = lambda txt: gettext.dgettext(PluginLanguageDomain, txt) if txt else ""
    localeInit()
    language.addCallback(localeInit)
else:
    def _(txt):
        t = gettext.dgettext(PluginLanguageDomain, txt)
        return t if t else gettext.gettext(txt)
    language.addCallback(localeInit())


def _ifaddr(ifname):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        iface = struct.pack("256s", ifname[:15].encode())
        info = fcntl.ioctl(s.fileno(), 0x8915, iface)  # SIOCGIFADDR
        return socket.inet_ntoa(info[20:24])
    except Exception:
        return None
    finally:
        s.close()


def getIP():
    for iface in ("eth0", "eth1", "wlan0", "wlan1", "ra0"):
        ip = _ifaddr(iface)
        if ip and not ip.startswith("0."):
            return ip
    return "0.0.0.0"


config.m3userver = ConfigSubsection()
config.m3userver.enabled = ConfigEnableDisable(default=True)
config.m3userver.server_port = ConfigInteger(default=8888, limits=(1, 65535))
config.m3userver.openwebif_port = ConfigInteger(default=80, limits=(1, 65535))
config.m3userver.epg_cache_ttl = ConfigInteger(default=3600, limits=(60, 86400))
config.m3userver.bouquet_filter = ConfigText(default="", fixed_size=False)
config.m3userver.zap_on_stream = ConfigEnableDisable(default=False)
