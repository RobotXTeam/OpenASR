/**
 * Speech2Text GNOME Shell Extension
 *
 * GNOME Shell 42 compatible extension for system-level voice input.
 * - OSD and text injection for the OpenASR hotkey service
 * - GNOME-native OSD animations
 * - D-Bus communication with Python ASR service
 * - Text injection via Clutter VirtualInputDevice
 */

const {Atk, Clutter, Gio, GLib, GObject, Meta, Shell, St} = imports.gi;
const ExtensionUtils = imports.misc.extensionUtils;
const Main = imports.ui.main;
const Me = ExtensionUtils.getCurrentExtension();

// D-Bus interface XML
const DBUS_INTERFACE = `
<node>
  <interface name="org.speech2text.Service">
    <method name="ToggleRecording">
      <arg name="success" type="b" direction="out"/>
      <arg name="message" type="s" direction="out"/>
    </method>
    <method name="GetState">
      <arg name="state" type="s" direction="out"/>
    </method>
    <method name="Ping">
      <arg name="alive" type="b" direction="out"/>
    </method>
    <method name="GetAudioLevel">
      <arg name="level" type="d" direction="out"/>
    </method>
    <signal name="StateChanged">
      <arg name="old_state" type="s"/>
      <arg name="new_state" type="s"/>
    </signal>
    <signal name="TranscriptionResult">
      <arg name="text" type="s"/>
      <arg name="language" type="s"/>
      <arg name="duration_seconds" type="d"/>
      <arg name="processing_time_seconds" type="d"/>
    </signal>
    <signal name="Error">
      <arg name="error_code" type="s"/>
      <arg name="error_message" type="s"/>
    </signal>
    <property name="State" type="s" access="read"/>
  </interface>
</node>`;

// D-Bus constants
const BUS_NAME = 'org.speech2text.Service';
const OBJECT_PATH = '/org/speech2text/Service';
const INTERFACE_NAME = 'org.speech2text.Service';

// OSD animation timing
const OSD_FADE_IN_TIME = 200;    // ms
const OSD_FADE_OUT_TIME = 300;   // ms
const OSD_SHOW_DURATION = 2000;  // ms for result/error display
// ================================================================
//  TextInjector - Injects text into the focused application
// ================================================================

class TextInjector {
    constructor() {
        this._virtualDevice = null;
    }

    /**
     * Inject text into the currently focused application.
     * Uses Clutter's VirtualInputDevice to simulate key events.
     */
    injectText(text) {
        if (!text || text.length === 0) return false;

        try {
            // Clipboard paste is more reliable for Chinese and IME text on Wayland.
            return this._injectViaClipboard(text);
        } catch (e) {
            log(`[Speech2Text] Clipboard paste failed: ${e}`);
            try {
                return this._injectViaClutter(text);
            } catch (e2) {
                log(`[Speech2Text] Clutter injection failed: ${e2}`);
                return false;
            }
        }
    }

    _getVirtualDevice() {
        if (!this._virtualDevice) {
            const seat = Clutter.get_default_backend().get_default_seat();
            this._virtualDevice = seat.create_virtual_device(
                Clutter.VirtualDeviceType.KEYBOARD
            );
        }
        return this._virtualDevice;
    }

    _injectViaClutter(text) {
        const device = this._getVirtualDevice();

        // For each character, simulate key press/release
        for (const char of text) {
            const codePoint = char.codePointAt(0);
            const keyval = this._unicodeToKeyval(char, codePoint);

            if (keyval !== null) {
                // Direct keyval injection
                device.notify_keyval(
                    Clutter.get_current_event_time() || 0,
                    keyval,
                    Clutter.KeyState.PRESSED
                );
                device.notify_keyval(
                    Clutter.get_current_event_time() || 0,
                    keyval,
                    Clutter.KeyState.RELEASED
                );
            } else {
                // For characters without direct keyval, use Unicode keysym
                const unicodeKeysym = 0x01000000 | codePoint;
                device.notify_keyval(
                    Clutter.get_current_event_time() || 0,
                    unicodeKeysym,
                    Clutter.KeyState.PRESSED
                );
                device.notify_keyval(
                    Clutter.get_current_event_time() || 0,
                    unicodeKeysym,
                    Clutter.KeyState.RELEASED
                );
            }
        }
        return true;
    }

    _unicodeToKeyval(char, codePoint) {
        // ASCII printable range
        if (codePoint >= 0x20 && codePoint <= 0x7e) {
            // Map common characters to XKB keysyms
            const KEYMAP = {
                ' ': 0x0020, '!': 0x0021, '"': 0x0022, '#': 0x0023,
                '$': 0x0024, '%': 0x0025, '&': 0x0026, "'": 0x0027,
                '(': 0x0028, ')': 0x0029, '*': 0x002a, '+': 0x002b,
                ',': 0x002c, '-': 0x002d, '.': 0x002e, '/': 0x002f,
                '0': 0x0030, '1': 0x0031, '2': 0x0032, '3': 0x0033,
                '4': 0x0034, '5': 0x0035, '6': 0x0036, '7': 0x0037,
                '8': 0x0038, '9': 0x0039, ':': 0x003a, ';': 0x003b,
                '<': 0x003c, '=': 0x003d, '>': 0x003e, '?': 0x003f,
                '@': 0x0040,
                'A': 0x0041, 'B': 0x0042, 'C': 0x0043, 'D': 0x0044,
                'E': 0x0045, 'F': 0x0046, 'G': 0x0047, 'H': 0x0048,
                'I': 0x0049, 'J': 0x004a, 'K': 0x004b, 'L': 0x004c,
                'M': 0x004d, 'N': 0x004e, 'O': 0x004f, 'P': 0x0050,
                'Q': 0x0051, 'R': 0x0052, 'S': 0x0053, 'T': 0x0054,
                'U': 0x0055, 'V': 0x0056, 'W': 0x0057, 'X': 0x0058,
                'Y': 0x0059, 'Z': 0x005a,
                '[': 0x005b, '\\': 0x005c, ']': 0x005d, '^': 0x005e,
                '_': 0x005f, '`': 0x0060,
                'a': 0x0061, 'b': 0x0062, 'c': 0x0063, 'd': 0x0064,
                'e': 0x0065, 'f': 0x0066, 'g': 0x0067, 'h': 0x0068,
                'i': 0x0069, 'j': 0x006a, 'k': 0x006b, 'l': 0x006c,
                'm': 0x006d, 'n': 0x006e, 'o': 0x006f, 'p': 0x0070,
                'q': 0x0071, 'r': 0x0072, 's': 0x0073, 't': 0x0074,
                'u': 0x0075, 'v': 0x0076, 'w': 0x0077, 'x': 0x0078,
                'y': 0x0079, 'z': 0x007a,
                '{': 0x007b, '|': 0x007c, '}': 0x007d, '~': 0x007e,
            };
            return KEYMAP[char] || null;
        }

        // Newline / Tab
        if (char === '\n') return Clutter.KEY_Return;
        if (char === '\t') return Clutter.KEY_Tab;

        // For non-ASCII (Chinese, etc.), use Unicode keysym
        return null;
    }

    /**
     * Fallback: inject text via clipboard paste.
     * Saves and restores the original clipboard content.
     */
    _injectViaClipboard(text) {
        let savedClipboard = null;
        try {
            St.Clipboard.get_default().get_text(
                St.ClipboardType.CLIPBOARD,
                (clipboard, value) => {
                    savedClipboard = value || '';
                }
            );
        } catch (e) {
            savedClipboard = null;
        }

        St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, text);

        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => {
            this._sendPasteShortcut();
            return GLib.SOURCE_REMOVE;
        });

        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1800, () => {
            if (savedClipboard !== null) {
                try {
                    St.Clipboard.get_default().set_text(
                        St.ClipboardType.CLIPBOARD,
                        savedClipboard
                    );
                } catch (e) { /* ignore */ }
            }
            return GLib.SOURCE_REMOVE;
        });

        log('[Speech2Text] Injected text via clipboard paste');
        return true;
    }

    _sendPasteShortcut() {
        const device = this._getVirtualDevice();

        device.notify_keyval(0, Clutter.KEY_Control_L, Clutter.KeyState.PRESSED);
        device.notify_keyval(0, Clutter.KEY_v, Clutter.KeyState.PRESSED);
        device.notify_keyval(0, Clutter.KEY_v, Clutter.KeyState.RELEASED);
        device.notify_keyval(0, Clutter.KEY_Control_L, Clutter.KeyState.RELEASED);
    }

    _injectViaWlClipboard(text) {
        // Save current clipboard
        let savedClipboard = '';
        try {
            const [ok, out] = GLib.spawn_command_line_sync('wl-paste');
            if (ok) savedClipboard = out.toString();
        } catch (e) { /* ignore */ }

        // Copy new text to clipboard
        const proc = Gio.Subprocess.new(
            ['wl-copy'],
            Gio.SubprocessFlags.STDIN_PIPE
        );
        proc.get_stdin_write().write_all(text, null);
        proc.get_stdin_write().close(null);

        // Small delay to ensure clipboard is set
        GLib.usleep(50000); // 50ms

        // Simulate Ctrl+V
        this._sendPasteShortcut();

        // Restore clipboard after a delay
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
            try {
                const proc2 = Gio.Subprocess.new(
                    ['wl-copy'],
                    Gio.SubprocessFlags.STDIN_PIPE
                );
                proc2.get_stdin_write().write_all(savedClipboard, null);
                proc2.get_stdin_write().close(null);
            } catch (e) { /* ignore */ }
            return GLib.SOURCE_REMOVE;
        });

        return true;
    }

    destroy() {
        this._virtualDevice = null;
    }
}


// ================================================================
//  SpeechOSD - GNOME-native On-Screen Display
// ================================================================

class SpeechOSD {
    constructor() {
        this._widget = null;
        this._icon = null;
        this._titleLabel = null;
        this._subtitleLabel = null;
        this._levelBar = null;
        this._levelFill = null;
        this._timeoutId = null;
    }

    _createWidget() {
        if (this._widget) return;

        // Main container - matches GNOME OSD style
        this._widget = new St.BoxLayout({
            style_class: 'osd-window s2t-osd-window',
            vertical: true,
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.END,
            reactive: false,
        });

        // Top row: icon + labels
        const topRow = new St.BoxLayout({
            vertical: false,
            x_align: Clutter.ActorAlign.CENTER,
        });

        // Microphone icon
        this._icon = new St.Icon({
            style_class: 's2t-osd-icon',
            icon_name: 'audio-input-microphone-symbolic',
            icon_size: 24,
        });
        topRow.add_child(this._icon);

        // Labels container
        const labelsBox = new St.BoxLayout({
            vertical: true,
            y_align: Clutter.ActorAlign.CENTER,
        });

        this._titleLabel = new St.Label({
            style_class: 's2t-osd-title',
            text: '',
        });
        labelsBox.add_child(this._titleLabel);

        this._subtitleLabel = new St.Label({
            style_class: 's2t-osd-subtitle',
            text: '',
        });
        labelsBox.add_child(this._subtitleLabel);

        topRow.add_child(labelsBox);
        this._widget.add_child(topRow);

        // Level bar (audio level visualization)
        this._levelBar = new St.BoxLayout({
            style_class: 's2t-level-bar',
            reactive: false,
        });
        this._levelFill = new St.Widget({
            style_class: 's2t-level-fill',
            reactive: false,
        });
        this._levelBar.add_child(this._levelFill);
        this._widget.add_child(this._levelBar);

        // Position at center-bottom of screen
        Main.uiGroup.add_child(this._widget);
        this._positionOSD();
    }

    _positionOSD() {
        if (!this._widget) return;
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor) return;

        const width = this._widget.width || 150;
        const height = this._widget.height || 54;

        this._widget.set_position(
            monitor.x + Math.floor((monitor.width - width) / 2),
            monitor.y + Math.floor(monitor.height * 0.75 - height / 2)
        );
    }

    showRecording() {
        this._createWidget();
        this._cancelTimeout();

        this._icon.set_icon_name('audio-input-microphone-symbolic');
        this._titleLabel.set_text('正在录音');
        this._subtitleLabel.set_text('再次按 F8 结束录音');
        this.updateLevel(0.0);

        this._widget.opacity = 0;
        this._widget.show();
        this._positionOSD();

        // Fade in
        this._widget.ease({
            opacity: 255,
            duration: OSD_FADE_IN_TIME,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        });

    }

    showTranscribing() {
        if (!this._widget) return;

        this._icon.set_icon_name('system-search-symbolic');
        this._titleLabel.set_text('正在识别');
        this._subtitleLabel.set_text('请稍候...');

        this.updateLevel(1.0);
    }

    showResult(text, duration, processingTime) {
        if (!this._widget) {
            this._createWidget();
        }

        this._icon.set_icon_name('object-select-symbolic');
        this.updateLevel(1.0);

        // Truncate long text for display
        const displayText = text.length > 50 ? text.substring(0, 50) + '...' : text;
        this._titleLabel.set_text('识别完成');
        this._subtitleLabel.set_text(displayText);

        this._widget.opacity = 255;
        this._widget.show();
        this._positionOSD();

        // Auto-hide after duration
        this._cancelTimeout();
        this._timeoutId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, OSD_SHOW_DURATION, () => {
            this.hide();
            return GLib.SOURCE_REMOVE;
        });
    }

    showError(errorCode, errorMessage) {
        if (!this._widget) {
            this._createWidget();
        }

        this._icon.set_icon_name('dialog-error-symbolic');
        this.updateLevel(0.0);
        this._titleLabel.set_text('识别错误');
        this._subtitleLabel.set_text(errorMessage || '未知错误');

        this._widget.opacity = 255;
        this._widget.show();
        this._positionOSD();

        // Auto-hide
        this._cancelTimeout();
        this._timeoutId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, OSD_SHOW_DURATION + 1000, () => {
            this.hide();
            return GLib.SOURCE_REMOVE;
        });
    }

    hide() {
        if (!this._widget) return;

        this._cancelTimeout();

        this._widget.ease({
            opacity: 0,
            duration: OSD_FADE_OUT_TIME,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => {
                if (this._widget) {
                    this._widget.hide();
                }
            },
        });
    }

    _cancelTimeout() {
        if (this._timeoutId) {
            GLib.source_remove(this._timeoutId);
            this._timeoutId = null;
        }
    }

    updateLevel(level) {
        if (!this._levelFill) return;
        const clamped = Math.max(0.0, Math.min(1.0, level || 0.0));
        this._levelFill.set_width(Math.max(4, Math.floor(130 * clamped)));
    }

    destroy() {
        this._cancelTimeout();
        if (this._widget) {
            this._widget.destroy();
            this._widget = null;
        }
    }
}


// ================================================================
//  D-Bus Proxy - Communication with Python service
// ================================================================

class SpeechDBusProxy {
    constructor() {
        this._proxy = null;
        this._stateChangedId = null;
        this._resultId = null;
        this._errorId = null;
        this._callbacks = {
            onStateChanged: null,
            onResult: null,
            onError: null,
        };
    }

    connect(callbacks) {
        this._callbacks = {...this._callbacks, ...callbacks};
        this._connectProxy();
    }

    _connectProxy() {
        try {
            const interfaceInfo = Gio.DBusInterfaceInfo.new_for_xml(DBUS_INTERFACE);

            this._proxy = new Gio.DBusProxy({
                g_connection: Gio.DBus.session,
                g_interface_name: INTERFACE_NAME,
                g_interface_info: interfaceInfo,
                g_name: BUS_NAME,
                g_object_path: OBJECT_PATH,
                g_flags: Gio.DBusProxyFlags.NONE,
            });

            this._proxy.init(null);

            // Connect signals
            this._stateChangedId = this._proxy.connectSignal(
                'StateChanged',
                (proxy, sender, [oldState, newState]) => {
                    if (this._callbacks.onStateChanged) {
                        this._callbacks.onStateChanged(oldState, newState);
                    }
                }
            );

            this._resultId = this._proxy.connectSignal(
                'TranscriptionResult',
                (proxy, sender, [text, language, duration, procTime]) => {
                    if (this._callbacks.onResult) {
                        this._callbacks.onResult(text, language, duration, procTime);
                    }
                }
            );

            this._errorId = this._proxy.connectSignal(
                'Error',
                (proxy, sender, [code, message]) => {
                    if (this._callbacks.onError) {
                        this._callbacks.onError(code, message);
                    }
                }
            );

            log('[Speech2Text] D-Bus proxy connected');
            return true;
        } catch (e) {
            log(`[Speech2Text] D-Bus proxy connection failed: ${e}`);
            return false;
        }
    }

    toggleRecording() {
        if (!this._proxy) {
            log('[Speech2Text] No D-Bus proxy, attempting reconnect');
            if (!this._connectProxy()) return [false, 'Service not available'];
        }

        try {
            const [success, message] = this._proxy.ToggleRecordingSync();
            return [success, message];
        } catch (e) {
            log(`[Speech2Text] ToggleRecording D-Bus call failed: ${e}`);
            // Try to reconnect
            this._connectProxy();
            return [false, 'D-Bus call failed'];
        }
    }

    getState() {
        if (!this._proxy) return 'unknown';
        try {
            const [state] = this._proxy.GetStateSync();
            return state;
        } catch (e) {
            return 'unknown';
        }
    }

    getAudioLevel() {
        if (!this._proxy) return 0.0;
        try {
            const [level] = this._proxy.GetAudioLevelSync();
            return level;
        } catch (e) {
            return 0.0;
        }
    }

    ping() {
        if (!this._proxy) return false;
        try {
            const [alive] = this._proxy.PingSync();
            return alive;
        } catch (e) {
            return false;
        }
    }

    destroy() {
        if (this._proxy) {
            if (this._stateChangedId) this._proxy.disconnectSignal(this._stateChangedId);
            if (this._resultId) this._proxy.disconnectSignal(this._resultId);
            if (this._errorId) this._proxy.disconnectSignal(this._errorId);
            this._proxy = null;
        }
    }
}


// ================================================================
//  Extension Entry Points
// ================================================================

let _osd = null;
let _dbus = null;
let _textInjector = null;
let _settings = null;
let _levelPollId = null;

function init() {
    ExtensionUtils.initTranslations('speech2text');
}

function enable() {
    log('[Speech2Text] Enabling extension');

    // Create components
    _osd = new SpeechOSD();
    _textInjector = null;
    _dbus = new SpeechDBusProxy();

    // Connect D-Bus signals
    _dbus.connect({
        onStateChanged: _onStateChanged,
        onResult: _onResult,
        onError: _onError,
    });

    // Load settings. F8 is captured by openasr-hotkey.service from
    // /dev/input so it works independently of GNOME shortcut handling.
    _settings = ExtensionUtils.getSettings();

    log('[Speech2Text] Extension enabled, listening for service signals');
}

function disable() {
    log('[Speech2Text] Disabling extension');

    _stopLevelPolling();

    // Destroy components
    if (_osd) {
        _osd.destroy();
        _osd = null;
    }
    if (_dbus) {
        _dbus.destroy();
        _dbus = null;
    }
    if (_textInjector) {
        _textInjector.destroy();
        _textInjector = null;
    }
    if (_settings) {
        _settings = null;
    }

    log('[Speech2Text] Extension disabled');
}


// ================================================================
//  Event Handlers
// ================================================================

function _onToggleRecording() {
    if (!_dbus) return;

    log('[Speech2Text] F8 pressed, toggling recording');
    const [success, message] = _dbus.toggleRecording();

    if (!success) {
        log(`[Speech2Text] Toggle failed: ${message}`);
        if (_osd) {
            _osd.showError('TOGGLE_FAIL', message);
        }
    }
}

function _onStateChanged(oldState, newState) {
    log(`[Speech2Text] State: ${oldState} -> ${newState}`);

    if (!_osd) return;

    switch (newState) {
        case 'recording':
            _osd.showRecording();
            _startLevelPolling();
            break;
        case 'transcribing':
            _stopLevelPolling();
            _osd.showTranscribing();
            break;
        case 'idle':
            _stopLevelPolling();
            // Result or error already handled, just ensure OSD hides
            if (oldState === 'recording') {
                // Was recording, now idle without transcribing (cancelled?)
                _osd.hide();
            }
            break;
        case 'error':
            _stopLevelPolling();
            // Error signal will provide details
            break;
    }
}

function _startLevelPolling() {
    _stopLevelPolling();
    _levelPollId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => {
        if (_dbus && _osd) {
            _osd.updateLevel(_dbus.getAudioLevel());
        }
        return GLib.SOURCE_CONTINUE;
    });
}

function _stopLevelPolling() {
    if (_levelPollId) {
        GLib.source_remove(_levelPollId);
        _levelPollId = null;
    }
}

function _onResult(text, language, duration, processingTime) {
    log(`[Speech2Text] Result: "${text}" (${language}, ${duration.toFixed(1)}s audio, ${processingTime.toFixed(1)}s processing)`);

    if (_osd) {
        _osd.showResult(text, duration, processingTime);
    }

    // Text injection is handled by the Python service via clipboard + uinput.
}

function _onError(errorCode, errorMessage) {
    log(`[Speech2Text] Error: [${errorCode}] ${errorMessage}`);

    if (_osd) {
        _osd.showError(errorCode, errorMessage);
    }

    // Also show a GNOME notification for persistent errors
    _showNotification('语音识别错误', errorMessage);
}

function _showNotification(title, body) {
    try {
        // Use GLib to send a desktop notification
        GLib.spawn_command_line_async(
            `notify-send -i audio-input-microphone-symbolic -u normal "${title}" "${body}"`
        );
    } catch (e) {
        log(`[Speech2Text] Failed to show notification: ${e}`);
    }
}
