/**
 * Speech2Text Extension Preferences
 *
 * Simple preferences page for GNOME Shell 42.
 */

const {Gio, Gtk, GObject} = imports.gi;
const ExtensionUtils = imports.misc.extensionUtils;
const Me = ExtensionUtils.getCurrentExtension();

function init() {
}

function fillPreferencesWindow(window) {
    const settings = ExtensionUtils.getSettings();
    const builder = new Gtk.Builder();
    builder.set_translation_domain(Me.metadata['gettext-domain']);

    // Create a simple settings UI
    const grid = new Gtk.Grid({
        column_spacing: 12,
        row_spacing: 12,
        margin_start: 24,
        margin_end: 24,
        margin_top: 24,
        margin_bottom: 24,
        hexpand: true,
        vexpand: true,
    });

    // Hotkey label
    const hotkeyLabel = new Gtk.Label({
        label: '快捷键：',
        halign: Gtk.Align.END,
    });
    grid.attach(hotkeyLabel, 0, 0, 1, 1);

    const hotkeyValue = new Gtk.Label({
        label: 'F2 (toggle recording)',
        halign: Gtk.Align.START,
    });
    grid.attach(hotkeyValue, 1, 0, 1, 1);

    // Info
    const infoLabel = new Gtk.Label({
        label: 'Speech2Text 语音输入\n\n按 F2 开始录音，再次按 F2 结束录音并自动识别。\n识别结果将自动插入当前输入框。',
        wrap: true,
        halign: Gtk.Align.START,
    });
    grid.attach(infoLabel, 0, 1, 2, 1);

    // Service status
    const statusLabel = new Gtk.Label({
        label: '服务状态：',
        halign: Gtk.Align.END,
    });
    grid.attach(statusLabel, 0, 2, 1, 1);

    const statusValue = new Gtk.Label({
        label: '检查中...',
        halign: Gtk.Align.START,
    });
    grid.attach(statusValue, 1, 2, 1, 1);

    // Try to check service status
    try {
        const proc = Gio.Subprocess.new(
            ['gdbus', 'call', '--session',
             '--dest', 'org.speech2text.Service',
             '--object-path', '/org/speech2text/Service',
             '--method', 'org.speech2text.Service.Ping'],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        );
        proc.wait_async(null, (proc, result) => {
            try {
                const ok = proc.wait_finish(result);
                statusValue.set_text(ok ? '✅ 运行中' : '❌ 未运行');
            } catch (e) {
                statusValue.set_text('❌ 未运行');
            }
        });
    } catch (e) {
        statusValue.set_text('❌ 未运行');
    }

    const page = new Gtk.ScrolledWindow();
    page.set_child(grid);
    window.add(page);
}
