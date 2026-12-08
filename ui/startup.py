# -*- coding: utf-8 -*-
"""The local, full-screen AIO title card; Enigma2 TV playback is left alone."""
from __future__ import absolute_import, unicode_literals

import os
import xml.etree.ElementTree as ET

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ProgressBar import ProgressBar
from Tools.LoadPixmap import LoadPixmap

from Plugins.SystemPlugins.PanelAIO import runtime as legacy
from Plugins.SystemPlugins.PanelAIO.ui.appearance import fit_skin, preferences, themed_skin

_ART = os.path.join(legacy.PLUGIN_PATH, 'assets', 'modern', 'intro', 'aio_panel.png')
_TICKS = 30
_TICK_MS = 80
_CINEMA = """<screen name="AIOPanelCinema" position="0,0" size="1280,720"
flags="wfNoBorder" backgroundColor="#030b22">
 <widget name="brand" position="0,0" size="1280,720" scale="1" zPosition="1" />
 <widget name="fallback" position="132,267" size="1016,143" font="Regular;48"
 halign="center" valign="center" foregroundColor="#F4F9FF" transparent="1" />
 <widget name="progress" position="310,649" size="660,5" foregroundColor="#00D7FF"
 backgroundColor="#0C2845" zPosition="2" />
 <widget name="hint" position="200,666" size="880,30" font="Regular;18" halign="center"
 foregroundColor="#A6D4EB" transparent="1" zPosition="2" />
 <widget name="message" position="190,309" size="900,90" font="Regular;27"
 halign="center" valign="center" foregroundColor="#D8E9FC" transparent="1" />
</screen>"""
_PLAIN = """<screen name="AIOModernLoadingSimple" position="center,center" size="640,210"
 title="AIO Panel" backgroundColor="#07111D">
 <widget name="message" position="22,32" size="596,146" font="Regular;22" halign="center"
 valign="center" foregroundColor="#D8E3ED" transparent="1" />
</screen>"""


def startup_intro_setting():
    section = legacy.config.plugins.panelaio
    if not hasattr(section, 'startup_intro'):
        section.startup_intro = legacy.ConfigYesNo(default=True)
    return section.startup_intro


def _intro_enabled():
    try:
        return bool(startup_intro_setting().value)
    except Exception:
        return True


def _cinema_skin(size):
    root = ET.fromstring(_CINEMA)
    width, height = size
    root.set('size', '%d,%d' % (width, height))
    # Fill the screen with a native 16:9 art surface, letterboxed on 4:3.
    factor = min(width / 1280.0, height / 720.0)
    offset = ((width - int(1280 * factor)) // 2, (height - int(720 * factor)) // 2)
    for node in root:
        x, y = (int(value) for value in node.get('position').split(','))
        w, h = (int(value) for value in node.get('size').split(','))
        node.set('position', '%d,%d' % (int(x * factor) + offset[0], int(y * factor) + offset[1]))
        node.set('size', '%d,%d' % (max(1, int(w * factor)), max(1, int(h * factor))))
        if node.get('font'):
            name, number = node.get('font').rsplit(';', 1)
            node.set('font', '%s;%d' % (name, max(11, int(int(number) * factor))))
    return ET.tostring(root, encoding='utf-8').decode('utf-8')


class ModernLoadingScreen(legacy.AIOLoadingScreen):
    def __init__(self, session):
        legacy.AIOLoadingScreen.__init__(self, session)
        self._intro_active = _intro_enabled()
        self._ready_data = None
        self._timer = None
        self._timer_connection = None
        self._ticks = 0
        self._pl = legacy._operation_language(session) == 'PL'
        size = legacy._desktop_size()
        if self._intro_active:
            self.skin = _cinema_skin(size)
            self.skinName = ['AIOPanelCinema']
            self['brand'] = Pixmap()
            self['fallback'] = Label(legacy.ensure_str('AIO PANEL\nAIO Hub Enigma 2'))
            self['progress'] = ProgressBar()
            self['progress'].setRange((0, 100))
            self['hint'] = Label(legacy.ensure_str('OK: pomiń    EXIT: zamknij' if self._pl else 'OK: skip    EXIT: close'))
            self.onLayoutFinish.append(self._start_intro)
        else:
            self.skin = fit_skin(themed_skin(_PLAIN, preferences()[0]), size)
            self.skinName = ['AIOModernLoadingSimple']
        self['intro_actions'] = ActionMap(['OkCancelActions'], {'ok': self._skip_intro, 'cancel': self._cancel_open}, -1)
        self['message'].setText(legacy.ensure_str('Ładowanie AIO Panel…' if self._pl else 'Loading AIO Panel…'))
        self.onClose.append(self._cleanup)

    def _start_intro(self):
        if not self._intro_active or self._panel_opened:
            return
        self['message'].hide()
        try:
            pixmap = LoadPixmap(path=legacy.ensure_str(_ART))
            if pixmap is not None and self['brand'].instance is not None:
                self['brand'].instance.setPixmap(pixmap)
                self['fallback'].hide()
        except Exception:
            pass
        try:
            self._timer = legacy.eTimer()
            try:
                self._timer.callback.append(self._tick)
            except AttributeError:
                self._timer_connection = self._timer.timeout.connect(self._tick)
            self._timer.start(_TICK_MS, False)
        except Exception:
            self._skip_intro()

    def _tick(self):
        if not self._intro_active or self._panel_opened:
            return
        self._ticks += 1
        self['progress'].setValue(min(100, self._ticks * 100 // _TICKS))
        if self._ticks >= _TICKS:
            self._skip_intro()

    def _stop_timer(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
            self._timer = None
            self._timer_connection = None

    def _skip_intro(self):
        if not self._intro_active or self._panel_opened:
            return
        self._intro_active = False
        self._stop_timer()
        if self._ready_data is not None:
            self._open_panel_safe(self._ready_data)
        else:
            for name in ('brand', 'fallback', 'progress', 'hint'):
                self[name].hide()
            self['message'].show()

    def _cancel_open(self):
        if not self._panel_opened:
            self._cleanup()
            self.close(None)

    def _cleanup(self):
        self._panel_opened = True
        self._intro_active = False
        self._stop_timer()
        timer = self._loading_timeout_call
        if timer is not None and timer.active():
            timer.cancel()
        self._loading_timeout_call = None

    def _dependency_answer(self, answer):
        if not self._panel_opened:
            return legacy.AIOLoadingScreen._dependency_answer(self, answer)

    def start_async_data_load(self):
        # The catalogue worker belongs to the main panel. The introductory
        # screen only reads the previous local snapshot and hands it off.
        if not self._panel_opened:
            self._open_panel_safe(legacy.channel_startup_seed())

    def _open_panel_safe(self, fetched_data=None):
        if self._panel_opened:
            return
        data = fetched_data if isinstance(fetched_data, dict) else self.fetched_data_cache
        if not isinstance(data, dict):
            data = {'repo_lists': [], 's4a_lists_full': [], 'best_oscam_version': 'Auto', 'local_oscam_version': 'Online'}
        if self._intro_active:
            self._ready_data = data
            return
        self._cleanup()
        self.close(data)
