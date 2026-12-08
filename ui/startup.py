# -*- coding: utf-8 -*-
"""The local, full-screen AIO title card; Enigma2 TV playback is left alone."""
from __future__ import absolute_import, unicode_literals

import os
import time
import math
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
_MAX_WAIT = 8.0
_clock = getattr(time, 'monotonic', time.time)
_CINEMA = """<screen name="AIOPanelCinema" position="0,0" size="1280,720"
flags="wfNoBorder" backgroundColor="#030b22">
 <widget name="brand" position="0,0" size="1280,720" scale="1" zPosition="1" />
 <widget name="fallback" position="132,267" size="1016,143" font="Regular;48"
 halign="center" valign="center" foregroundColor="#F4F9FF" transparent="1" />
 <widget name="phase" position="200,610" size="880,30" font="Regular;19"
 halign="center" foregroundColor="#F4F9FF" transparent="1" zPosition="2" />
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
        self._wait_started = None
        self._job = None
        self._phase = None
        self._handoff_data = None
        self._handoff_call = None
        self.onExecBegin.append(self._schedule_panel_handoff)
        self._progress = 0
        self._pl = legacy._operation_language(session) == 'PL'
        size = legacy._desktop_size()
        if self._intro_active:
            self.skin = _cinema_skin(size)
            self.skinName = ['AIOPanelCinema']
            self['brand'] = Pixmap()
            self['fallback'] = Label(legacy.ensure_str('AIO PANEL\nAIO Hub Enigma 2'))
            self['progress'] = ProgressBar()
            self['progress'].setRange((0, 100))
            self['progress'].setValue(0)
            self['phase'] = Label('')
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
        self._update_intro()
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
        self._update_intro()

    def _update_intro(self):
        if not self._intro_active or self._panel_opened:
            return
        data = self._ready_data
        elapsed = max(0, _clock() - self._wait_started) if self._wait_started is not None else 0
        minimum_finished = self._ticks >= _TICKS
        if data is None:
            phase = 'Uruchamianie AIO Panel…' if self._pl else 'Starting AIO Panel…'
            progress = min(20, self._ticks * 20 // _TICKS)
        else:
            states = list(data.get('channel_status', {}).values())
            checked = sum(state != 'checking' for state in states)
            ready = 'available' in states
            finished = not data.get('channel_loading')
            timed_out = elapsed >= _MAX_WAIT
            if (minimum_finished and (ready or finished)) or timed_out:
                self['progress'].setValue(100)
                self._skip_intro()
                return
            seconds = int(math.ceil(max(0, _MAX_WAIT - elapsed)))
            if ready:
                phase = 'Listy gotowe' if self._pl else 'Channel lists ready'
            elif finished:
                phase = 'Brak zweryfikowanych list' if self._pl else 'No verified channel lists'
            elif states:
                template = ('Sprawdzanie list: {0}/{1}  •  do otwarcia maks. {2} s' if self._pl else
                            'Checking lists: {0}/{1}  •  opens within {2} s')
                phase = template.format(checked, len(states), seconds)
            else:
                template = ('Pobieranie katalogów  •  do otwarcia maks. {0} s' if self._pl else
                            'Fetching catalogues  •  opens within {0} s')
                phase = template.format(seconds)
            progress = (90 if ready or finished else
                        20 + min(20, self._ticks * 20 // _TICKS)
                        + (checked * 50 // len(states) if states else 0))
            # Keep moving even when a server is silent, aligned with the real
            # fallback deadline shown beside the measured archive progress.
            progress = max(progress, min(95, int(95 * elapsed / _MAX_WAIT)))
        if phase != self._phase:
            self._phase = phase
            self['phase'].setText(legacy.ensure_str(phase))
        if progress > self._progress:
            self._progress = progress
            self['progress'].setValue(progress)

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
            for name in ('brand', 'fallback', 'progress', 'hint', 'phase'):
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
        pending = self._handoff_call
        if pending is not None and pending.active():
            pending.cancel()
        self._handoff_call = None
        self._handoff_data = None
        if self._job is not None:
            self._job.listener = None
            self._job = None
        timer = self._loading_timeout_call
        if timer is not None and timer.active():
            timer.cancel()
        self._loading_timeout_call = None

    def _dependency_answer(self, answer):
        if not self._panel_opened:
            return legacy.AIOLoadingScreen._dependency_answer(self, answer)

    def start_async_data_load(self):
        if self._panel_opened or self._ready_data is not None:
            return
        data = legacy.channel_startup_seed()
        if not self._intro_active:
            self._open_panel_safe(data)
            return
        self._ready_data = data
        self._wait_started = _clock()
        self._job = legacy.ChannelCatalogueRefresh(data)
        self._job.listener = self._update_intro
        self._job.start()
        self._update_intro()

    def _open_panel_safe(self, fetched_data=None):
        if self._panel_opened:
            return
        data = fetched_data if isinstance(fetched_data, dict) else self.fetched_data_cache
        if not isinstance(data, dict):
            data = {'repo_lists': [], 's4a_lists_full': [], 'best_oscam_version': 'Auto', 'local_oscam_version': 'Online'}
        if self._intro_active:
            self._ready_data = data
            return
        if self._handoff_data is not None:
            return
        if self._job is not None:
            data['_startup_catalogue'] = self._job
        if not (callable(getattr(self.session, 'instantiateDialog', None))
                and callable(getattr(self.session, 'execDialog', None))):
            # Keep compatibility with hosts which lack prepared dialogs.
            self._cleanup()
            self.close(data)
            return
        if 'phase' in self:
            self['phase'].setText(legacy.ensure_str(
                'Otwieranie menu AIO…' if self._pl else 'Opening the AIO menu…'))
        self._handoff_data = data
        self._schedule_panel_handoff()

    def _schedule_panel_handoff(self):
        if not self._panel_opened and self._handoff_data is not None and self._handoff_call is None:
            # onShown may still be inside Session.execBegin; switch screens only
            # after that event has completed.
            self._handoff_call = legacy.reactor.callLater(0, self._show_prepared_panel)

    def _show_prepared_panel(self):
        self._handoff_call = None
        if self._panel_opened or self._handoff_data is None:
            return
        session = self.session
        if getattr(session, 'current_dialog', self) is not self or not getattr(session, 'in_exec', True):
            # A modal message is still open; onExecBegin will schedule a retry.
            return
        data = self._handoff_data
        job = self._job
        self._cleanup()
        panel = None
        try:
            from Plugins.SystemPlugins.PanelAIO.ui.modern import ModernPanelAIO
            # Build the whole menu and apply its skin while the intro is still
            # the visible modal screen. Session.open would hide it first.
            panel = session.instantiateDialog(ModernPanelAIO, data)
            if panel is None:
                raise RuntimeError('AIO Panel dialog could not be prepared')
            # After construction, hide and show in the same GUI callback.
            # The hidden parent is not redrawn when the user exits the menu.
            self.hide()
            session.execDialog(panel)
            # Restore the normal ownership/return callback of openWithCallback.
            panel.isTmp = True
            panel.callback = self._menu_closed
        except Exception as error:
            print('[AIO Panel] startup transition:', error)
            if getattr(session, 'current_dialog', self) is not self:
                raise
            if job is not None:
                job.listener = None
            if panel is not None and callable(getattr(session, 'deleteDialog', None)):
                session.deleteDialog(panel)
            self._panel_opened = False
            if 'phase' in self:
                self['phase'].setText(legacy.ensure_str(
                    'Nie można otworzyć AIO Panel. EXIT: zamknij.' if self._pl else
                    'Could not open AIO Panel. EXIT: close.'))
            else:
                self['message'].setText(legacy.ensure_str(
                    'Nie można otworzyć AIO Panel. EXIT: zamknij.' if self._pl else
                    'Could not open AIO Panel. EXIT: close.'))
            self.show()

    def _menu_closed(self, *unused):
        self.close(None)
