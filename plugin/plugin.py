from __future__ import absolute_import

import threading
from os import path
from sys import modules

from enigma import getDesktop, eTimer

from Components.ActionMap import ActionMap
from Components.Button import Button
from Components.config import config, configfile, getConfigListEntry, ConfigSelection, NoSave, KEY_OK
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Pixmap import Pixmap
from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import _
from . import openwebif
from . import server as m3u_server


class M3UServerSetup(ConfigListScreen, Screen):
    instance = None
    skin = open(path.join(path.dirname(modules[__name__].__file__), "skins", "main.xml"), "r").read()

    def __init__(self, session, menu_path=""):
        Screen.__init__(self, session)
        Screen.setTitle(self, _("M3U Server"))

        self.list = []
        ConfigListScreen.__init__(self, self.list, session=session, on_change=self._onChange)

        self["key_red"] = Button(_("Cancel"))
        self["button_red"] = Pixmap()
        self["key_green"] = Button(_("Save"))
        self["button_green"] = Pixmap()
        self["status"] = Label()

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions", "OkCancelActions"],
            {
                "red": self.keyCancel,
                "cancel": self.keyCancel,
                "green": self.keySave,
                "ok": self.keyOK,
                "save": self.keySave,
            },
            -2,
        )

        self._original_port = config.m3userver.server_port.value
        self._original_enabled = config.m3userver.enabled.value

        # Show "Loading..." immediately; populate bouquets async
        self._bouquet_choices = [("", _("Loading..."))]
        self._bouquet_sel = NoSave(ConfigSelection(choices=self._bouquet_choices, default=""))
        self._bouquet_fetch_result = None
        self._bouquet_fetch_done = False

        self._fetch_timer = eTimer()
        self._fetch_timer.callback.append(self._checkBouquetFetch)

        assert M3UServerSetup.instance is None, "M3UServerSetup is a singleton"
        M3UServerSetup.instance = self

        self.onLayoutFinish.append(self._buildList)
        self.onLayoutFinish.append(self._startBouquetFetch)
        self.onClose.append(self.__onClose)

    def _startBouquetFetch(self):
        def _fetch():
            try:
                result = openwebif.get_bouquets()
            except Exception:
                result = []
            self._bouquet_fetch_result = result
            self._bouquet_fetch_done = True

        t = threading.Thread(target=_fetch)
        t.daemon = True
        t.start()
        self._fetch_timer.start(200, False)  # poll every 200 ms

    def _checkBouquetFetch(self):
        if not self._bouquet_fetch_done:
            return
        self._fetch_timer.stop()

        current_filter = config.m3userver.bouquet_filter.value
        choices = [("", _("All bouquets"))]
        for name, sref in (self._bouquet_fetch_result or []):
            choices.append((sref, name))
        self._bouquet_choices = choices
        self._bouquet_sel = NoSave(ConfigSelection(
            choices=choices,
            default=current_filter if current_filter else "",
        ))
        self._buildList()

    def _onChange(self):
        self._updateStatus()

    def _updateStatus(self):
        if m3u_server._httpserver:
            self["status"].setText(
                _("Server running on port {}").format(config.m3userver.server_port.value)
            )
        else:
            self["status"].setText(_("Server stopped"))

    def _buildList(self):
        self.list = [
            getConfigListEntry(_("Enabled"), config.m3userver.enabled),
            getConfigListEntry(_("Server port"), config.m3userver.server_port),
            getConfigListEntry(_("OpenWebIF port"), config.m3userver.openwebif_port),
            getConfigListEntry(_("EPG cache TTL (seconds)"), config.m3userver.epg_cache_ttl),
            getConfigListEntry(_("Zap STB on stream request"), config.m3userver.zap_on_stream),
            getConfigListEntry(_("Bouquet"), self._bouquet_sel),
        ]
        self["config"].list = self.list
        self["config"].l.setList(self.list)
        self._updateStatus()

    def keyOK(self):
        self["config"].handleKey(KEY_OK)

    def keySave(self):
        config.m3userver.bouquet_filter.value = self._bouquet_sel.value
        config.m3userver.bouquet_filter.save()
        for x in self["config"].list:
            x[1].save()
        configfile.save()

        now_enabled = config.m3userver.enabled.value
        new_port = config.m3userver.server_port.value

        if now_enabled and (not self._original_enabled or new_port != self._original_port):
            m3u_server.restart()
        elif not now_enabled and self._original_enabled:
            m3u_server.stop()

        self.close()

    def _cancelConfirm(self, result):
        if result:
            for x in self["config"].list:
                x[1].cancel()
            self.close()

    def keyCancel(self):
        if self["config"].isChanged():
            self.session.openWithCallback(
                self._cancelConfirm,
                MessageBox,
                _("Discard unsaved changes?"),
                default=False,
            )
        else:
            self.close()

    def __onClose(self):
        self._fetch_timer.stop()
        M3UServerSetup.instance = None


def autostart(reason, session=None, **kwargs):
    if reason == 0 and config.m3userver.enabled.value:
        m3u_server.start()
    elif reason == 1:
        m3u_server.stop()


def setup_main(session, **kwargs):
    if M3UServerSetup.instance is None:
        session.open(M3UServerSetup)


def start_setup(menuid):
    if menuid != "system":
        return []
    return [(_("M3U Server"), setup_main, "m3u_server_setup", None)]


def Plugins(**kwargs):
    screenwidth = getDesktop(0).size().width()
    icon = "plugin-hd.png" if screenwidth == 1920 else "plugin.png"
    return [
        PluginDescriptor(
            name="M3UServer",
            description=_("M3U/EPG server for Jellyfin"),
            where=PluginDescriptor.WHERE_SESSIONSTART,
            fnc=autostart,
            needsRestart=True,
        ),
        PluginDescriptor(
            name="M3UServer",
            description=_("M3U/EPG server for Jellyfin"),
            icon=icon,
            where=PluginDescriptor.WHERE_PLUGINMENU,
            fnc=setup_main,
        ),
        PluginDescriptor(
            name="M3UServer",
            description=_("M3U/EPG server for Jellyfin"),
            where=PluginDescriptor.WHERE_MENU,
            needsRestart=False,
            fnc=start_setup,
        ),
    ]
