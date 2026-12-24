#!/usr/bin/env python3
# Copyright © 2026 Mo3ty. All rights reserved.
"""GTK window for the Redragon K708 (wired): screen pictures, lighting, keys and info."""
import json, os, sys, threading, time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlparse
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango
sys.path.insert(0, str(Path(__file__).resolve().parent))
import k708ctl as k
import k708board as board
import k708keys as keys
import k708map as kmap
import k708audio as audio
import k708screen as scr
import k708_i18n as i18n
from k708_i18n import t

KEYS = list(k.MODES)
FITS = ["cover", "contain", "stretch"]
SCREEN = scr.Screen(240, 135, scr.APP_MAX_FRAMES)
ASSETS = Path(__file__).resolve().parent / "assets"
CACHE = Path(GLib.get_user_cache_dir()) / "k708ctl"
COPYRIGHT = "© 2026 All rights reserved By Mo3ty"
CSS = """
@define-color accent_bg_color #d3121f;
@define-color accent_color #ff6b75;
@define-color accent_fg_color #ffffff;
window.k708 { color: #f5f5f7; background-color: #0c0c10; background-size: cover; background-position: center; }
.k708 headerbar, .k708 toolbarview, .k708 .top-bar, .k708 .bottom-bar { background: none; box-shadow: none; }
.k708 .sidebar-glass {
  background-color: alpha(black, .38);
  background-image: radial-gradient(circle at 50% 12%, alpha(#ff1020, .16), transparent 45%);
}
.k708 .sidebar-glass:dir(ltr) { border-right: 1px solid alpha(white, .10); }
.k708 .sidebar-glass:dir(rtl) { border-left: 1px solid alpha(white, .10); }
.k708 .nav { background: none; }
.k708 .nav > row { border-radius: 12px; padding: 7px 12px; margin: 2px 0; }
.k708 .nav > row:hover { background-color: alpha(white, .06); }
.k708 .nav > row:selected { color: white; background-color: alpha(#e3202d, .38); box-shadow: inset 0 0 0 1px alpha(#ff5560, .5); }
.k708 list.boxed-list, .k708 .glass {
  background-color: alpha(#101015, .62);
  background-image: linear-gradient(to bottom, alpha(white, .07), transparent 45%);
  border: 1px solid alpha(white, .13);
  border-radius: 16px;
  box-shadow: 0 8px 24px alpha(black, .35);
}
.k708 list.boxed-list > row { background: none; border-color: alpha(white, .08); }
.k708 list.boxed-list > row.activatable:hover { background-color: alpha(white, .05); }
.k708 .glass { padding: 8px; }
.k708 .glass picture { border-radius: 10px; }
.k708 button.pill { background-color: alpha(#24242c, .85); border: 1px solid alpha(white, .16); }
.k708 button.pill:hover { background-color: alpha(#33333d, .9); }
.k708 button.pill.suggested-action {
  color: white; background-image: linear-gradient(to bottom, #e3202d, #b30d18);
  border-color: alpha(white, .22); box-shadow: 0 4px 18px alpha(#ff1020, .3);
}
.k708 button.pill.suggested-action:hover { background-image: linear-gradient(to bottom, #f02c39, #c4111d); }
.k708 .soft { color: alpha(white, .78); }
.k708 .footer-glass { background-color: alpha(black, .38); border-top: 1px solid alpha(white, .10); padding: 9px 12px; }
.k708 .copyright { font-size: 12px; color: alpha(white, .7); }
"""


def frosted_wallpaper():
    """GTK can't blur what is behind a window, so frost the desktop picture instead."""
    from PIL import Image, ImageFilter
    s = Gio.Settings.new("org.gnome.desktop.background")
    dark = Gio.Settings.new("org.gnome.desktop.interface").get_string("color-scheme") == "prefer-dark"
    path = Path(unquote(urlparse(s.get_string("picture-uri-dark" if dark else "picture-uri")).path))
    out = CACHE / f"glass2-{abs(hash_path(path)):x}.png"
    if not out.exists():
        with Image.open(path) as im:
            im.draft("RGB", (640, 400))
            im = im.convert("RGB")
            im.thumbnail((480, 480))
        im = im.filter(ImageFilter.GaussianBlur(24))
        im = Image.blend(im, Image.new("RGB", im.size, "#08080b"), .5)
        CACHE.mkdir(parents=True, exist_ok=True)
        im.save(out)
    return out


def hash_path(p):
    import zlib
    return zlib.crc32(f"{p}{p.stat().st_mtime_ns}".encode())


def macro_names_file():
    return i18n.FILE.with_name("macros.json")


KB_LOCK = threading.Lock()          # one conversation with the keyboard at a time


def with_keyboard(fn):
    with KB_LOCK:
        fd = os.open(k.find_device(), os.O_RDWR)
        try:
            return fn(k.Keyboard(fd))
        finally:
            os.close(fd)


def identity():
    return board.usb_info(k.find_device())


def message(e):
    if isinstance(e, PermissionError):
        return t("e_perm")
    return t("e_missing") if "not found" in str(e) else t("e_other", e)


def column(*children, spacing=18):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, margin_top=10, margin_bottom=14,
                margin_start=18, margin_end=18)
    for c in children:
        b.append(c)
    return b


def side_by_side(*children, spacing=18):
    b = Gtk.Box(spacing=spacing, homogeneous=True)
    for c in children:
        b.append(c)
    return b


def group(title, *rows):
    g = Adw.PreferencesGroup(title=title)
    for r in rows:
        g.add(r)
    return g


def pill(label, action, main=False, **kw):
    b = Gtk.Button(label=label, css_classes=["pill"] + ["suggested-action"] * main, **kw)
    b.connect("clicked", lambda *_: action())
    return b


def slider(title, top):
    s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, top, 1)
    s.set_size_request(180, -1)
    s.set_draw_value(True)
    s.set_round_digits(0)
    row = Adw.ActionRow(title=title)
    row.add_suffix(s)
    return s, row


def rgba(r, g, b, a=1.0):
    c = Gdk.RGBA()
    c.red, c.green, c.blue, c.alpha = r, g, b, a
    return c


class KeyboardView(Gtk.Widget):
    """A drawing of the keyboard. Always left to right, like the real one."""
    def __init__(self):
        super().__init__(height_request=275, hexpand=True, cursor=Gdk.Cursor.new_from_name("pointer"))

    def look(self, led, label):
        """-> (r, g, b) as 0..255, text, whether it is selected."""
        raise NotImplementedError

    def geometry(self):
        """Pixels per key width and the top left corner."""
        w, h = self.get_width(), self.get_height()
        u = min(w / keys.WIDTH, h / keys.HEIGHT)
        return u, (w - u * keys.WIDTH) / 2, (h - u * keys.HEIGHT) / 2

    def key_at(self, px, py):
        u, ox, oy = self.geometry()
        x, y = (px - ox) / u, (py - oy) / u
        return next((led for led, _, kx, ky, w in keys.KEYS if kx <= x < kx + w and ky <= y < ky + 1), None)

    def do_snapshot(self, snap):
        u, ox, oy = self.geometry()
        context = self.create_pango_context()
        context.set_base_dir(Pango.Direction.LTR)       # keeps [ and ] from being mirrored
        text = Pango.Layout(context)
        text.set_auto_dir(False)
        text.set_ellipsize(Pango.EllipsizeMode.END)
        font = Pango.FontDescription("Sans")
        font.set_absolute_size(u * .27 * Pango.SCALE)
        text.set_font_description(font)
        for led, label, x, y, width in keys.KEYS:
            color, label, selected = self.look(led, label)
            r, g, b = (c / 255 for c in color)
            left, top, kw, kh = ox + x * u + 2, oy + y * u + 2, width * u - 4, u - 4
            area = Graphene.Rect().init(left, top, kw, kh)
            shape = Gsk.RoundedRect()
            shape.init_from_rect(area, u * .16)
            snap.push_rounded_clip(shape)
            snap.append_color(rgba(r, g, b) if r + g + b else rgba(.11, .11, .14), area)
            snap.pop()
            snap.append_border(shape, [2 if selected else 1] * 4, [rgba(1, 1, 1, 1 if selected else .22)] * 4)
            text.set_width(int(kw * Pango.SCALE))
            text.set_alignment(Pango.Alignment.CENTER)
            text.set_text(label, -1)
            th = text.get_pixel_size()[1]
            snap.save()
            snap.translate(Graphene.Point().init(left, top + (kh - th) / 2))
            snap.append_layout(text, rgba(0, 0, 0) if .3 * r + .59 * g + .11 * b > .45 else rgba(1, 1, 1))
            snap.restore()


class KeyPicker(KeyboardView):
    """Choose one key; changed ones are red."""
    def __init__(self, picked):
        super().__init__()
        self.selected, self.changed = None, set()
        click = Gtk.GestureClick()

        def pressed(_, n, x, y):
            led = self.key_at(x, y)
            if led in kmap.EDITABLE:
                self.selected = led
                self.queue_draw()
                picked(led)
        click.connect("pressed", pressed)
        self.add_controller(click)

    def look(self, led, label):
        return (0xB3, 0x0D, 0x18) if led in self.changed else (0, 0, 0), label, led == self.selected


class KeyPainter(KeyboardView):
    """The keyboard, painted by clicking or dragging."""
    def __init__(self):
        super().__init__()
        self.colors, self.brush, self.dirty = bytearray(keys.SIZE), b"\xff\0\0", False
        drag = Gtk.GestureDrag(button=0)
        drag.connect("drag-begin", lambda g, x, y: self.stroke(g, x, y))
        drag.connect("drag-update", self.dragged)
        self.add_controller(drag)

    def dragged(self, gesture, dx, dy):
        ok, x, y = gesture.get_start_point()
        if ok:
            self.stroke(gesture, x + dx, y + dy)

    def stroke(self, gesture, x, y):
        led = self.key_at(x, y)
        if led is not None:
            self.paint([led], b"\0\0\0" if gesture.get_current_button() == Gdk.BUTTON_SECONDARY else self.brush)

    def paint(self, leds, rgb):
        for led in leds:
            self.colors[led * 3:led * 3 + 3] = rgb
        self.dirty = True
        self.queue_draw()

    def load(self, colors, dirty=False):
        self.colors, self.dirty = bytearray(colors), dirty
        self.queue_draw()

    def look(self, led, label):
        return self.colors[led * 3:led * 3 + 3], label, False


class Window(Adw.ApplicationWindow):
    def __init__(self, app, old=None):
        super().__init__(application=app, title=t("app"), default_width=1000, default_height=720, css_classes=["k708"])
        self.first = old.first if old else None          # (profile, lighting) when the app opened
        self.path = old.path if old else None
        self.first_colors = old.first_colors if old else None
        self.audio, self.recorder, self.map = None, None, None
        self.uploading, self.frames, self.interval, self.tick = False, [], 100, 0
        head = Adw.HeaderBar()
        self.refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=t("refresh"))
        self.refresh.connect("clicked", lambda *_: self.load())
        head.pack_start(self.refresh)
        self.title = Adw.WindowTitle()
        head.set_title_widget(self.title)
        self.banner = Adw.Banner()

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.nav = Gtk.ListBox(css_classes=["nav"], margin_start=12, margin_end=12)
        for name, icon, page in (("screen", "image-x-generic-symbolic", self.screen_page()),
                                 ("light", "display-brightness-symbolic", self.light_page()),
                                 ("colors", "color-select-symbolic", self.colors_page()),
                                 ("remap", "input-keyboard-symbolic", self.remap_page()),
                                 ("macros", "media-record-symbolic", self.macros_page()),
                                 ("keys", "preferences-system-symbolic", self.keys_page()),
                                 ("about", "dialog-information-symbolic", self.about_page())):
            self.stack.add_named(Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                    child=Adw.Clamp(child=page, maximum_size=860)), name)
            item = Gtk.Box(spacing=12)
            item.append(Gtk.Image(icon_name=icon))
            item.append(Gtk.Label(label=t(name), xalign=0))
            row = Gtk.ListBoxRow(child=item, name=name)
            row.update_property([Gtk.AccessibleProperty.LABEL], [t(name)])
            self.nav.append(row)
        self.nav.connect("row-selected", self.on_nav)

        self.lang_box = Gtk.Box(css_classes=["linked"], halign=Gtk.Align.CENTER, tooltip_text=t("language"))
        first = None
        for code, label in (("en", "English"), ("ar", "العربية")):
            b = Gtk.ToggleButton(label=label, active=i18n.lang == code, group=first)
            first = first or b
            b.connect("toggled", lambda b, c=code: b.get_active() and self.switch(c))
            self.lang_box.append(b)
        self.profiles = Gtk.Box(css_classes=["linked"], halign=Gtk.Align.CENTER, tooltip_text=t("profile_pick"))
        self.profile_label = Gtk.Label(label=t("profile_pick"), css_classes=["soft", "caption"])
        group_of = None
        for n in range(board.PROFILES):
            b = Gtk.ToggleButton(label=str(n + 1), group=group_of, width_request=52, tooltip_text=t("profile_now", n + 1))
            group_of = group_of or b
            b.connect("clicked", lambda b, n=n: b.get_active() and self.choose_profile(n))
            self.profiles.append(b)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=["sidebar-glass"])
        side.set_size_request(230, -1)
        for w in (Gtk.Image(file=str(ASSETS / "redragon-logo.png"), pixel_size=120, margin_top=14), self.nav,
                  Gtk.Box(vexpand=True), self.profile_label, self.profiles, self.lang_box):
            side.append(w)
        self.lang_box.set_margin_bottom(16)

        self.toasts = Adw.ToastOverlay(child=self.stack)
        view = Adw.ToolbarView(content=self.toasts, hexpand=True)
        view.add_top_bar(head)
        view.add_top_bar(self.banner)
        body = Gtk.Box(vexpand=True)
        body.append(Gtk.WindowHandle(child=side))
        body.append(view)
        self.footer = Gtk.Label(label=COPYRIGHT, hexpand=True, css_classes=["copyright", "footer-glass"])
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        whole.append(body)
        whole.append(self.footer)
        self.set_content(whole)
        self.connect("close-request", self.on_close)
        typed = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        typed.connect("key-pressed", lambda _, v, code, s: self.record_key(code, True))
        typed.connect("key-released", lambda _, v, code, s: self.record_key(code, False))
        self.add_controller(typed)
        self.nav.select_row(self.nav.get_row_at_index(old.nav.get_selected_row().get_index() if old else 0))
        if old:
            self.fit.set_selected(old.fit.get_selected())
            self.brush.set_rgba(old.brush.get_rgba())
            self.painter.load(old.painter.colors, old.painter.dirty)
        self.prepare()
        self.load(keep_paint=True)

    # ---- window ----
    def on_nav(self, _, row):
        if row:
            self.stack.set_visible_child_name(row.get_name())
            self.title.set_title(t(row.get_name()))

    def switch(self, code):
        """Rebuild the window in the other language and reading direction."""
        if code == i18n.lang:
            return
        self.stop_audio()
        i18n.choose(code)
        direction()
        new = Window(self.get_application(), self)
        if self.is_maximized():
            new.maximize()
        new.present()
        self.destroy()

    def on_close(self, *_):
        if self.uploading:
            self.toast(t("wait"))
        else:
            self.stop_audio()
        return self.uploading

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=3))

    def busy(self, on):
        for w in (self.refresh, self.lang_box, self.profiles):
            w.set_sensitive(not on)
        for w in (self.form, self.colors_form, self.remap_form, self.macros_form, self.keys_form):
            w.set_sensitive(not on and self.first is not None)
        self.upload_btn.set_sensitive(not on and bool(self.frames))

    def run(self, work, done, always=lambda: None):
        """Talk to the keyboard off the UI thread."""
        self.busy(True)

        def finish(result, err):
            always()
            if err is None:
                done(result)
            else:
                self.banner.set_title(message(err))
            self.banner.set_revealed(err is not None)
            self.busy(False)
            return False

        def thread():
            try:
                result, err = with_keyboard(work), None
            except Exception as e:      # whatever it is, show it instead of freezing the window
                result, err = None, e
            GLib.idle_add(finish, result, err)
        threading.Thread(target=thread, daemon=True).start()

    def load(self, keep_paint=False):
        def work(kb):
            p = kb.profile()
            try:
                screen = scr.screen(kb)
                shown = scr.current(kb, screen)
            except k.KbError:
                screen = shown = None
            return shown, p, kb.light(p), board.read_keys(kb), screen, identity(), board.battery(kb), keys.read(kb), kmap.load(kb)

        def done(r):
            shown, p, light, settings, screen, ident, power, colors, loaded = r
            if self.first is None or self.first[0] != p:
                self.first, self.first_colors = (p, light), colors
            if not self.path:
                self.show_current(shown)
            if light[0] != audio.MODE:
                self.show_light(light)
            self.profiles.observe_children().get_item(p).set_active(True)
            self.show_map(loaded)
            if not (keep_paint and self.painter.dirty):
                self.painter.load(colors)
            self.show_keys(settings)
            self.show_info(p, settings, screen, ident, power)
        self.run(work, done)

    # ---- screen ----
    def screen_page(self):
        self.preview = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.preview.set_size_request(480, 270)
        frame = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["glass"])
        frame.append(self.preview)
        self.info = Gtk.Label(label=t("pick_hint"), wrap=True, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER, css_classes=["soft"])
        self.fit = Adw.ComboRow(title=t("fit"), model=Gtk.StringList.new([t(f) for f in FITS]))
        self.fit.connect("notify::selected", lambda *_: self.prepare())
        self.upload_btn = pill(t("upload"), self.upload, main=True, sensitive=False)
        self.bar = Gtk.ProgressBar(show_text=True, visible=False)
        self.page = column(frame, self.info, group("", self.fit),
                           side_by_side(pill(t("pick"), self.pick), self.upload_btn, spacing=12), self.bar,
                           Gtk.Label(label=t("upload_note"), wrap=True, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER,
                                      css_classes=["soft", "caption"]), spacing=14)
        return self.page

    def pick(self):
        f = Gtk.FileFilter(name=t("images"))
        for m in ("image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp"):
            f.add_mime_type(m)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)

        def chosen(dialog, res):
            try:
                self.path = dialog.open_finish(res).get_path()
            except GLib.Error:
                return                                  # cancelled
            self.prepare()
        Gtk.FileDialog(title=t("pick_title"), filters=filters).open(self, None, chosen)

    def prepare(self):
        """Convert the chosen file and show exactly what the keyboard will get."""
        if not self.path:
            return
        path, fit = self.path, FITS[self.fit.get_selected()]
        self.upload_btn.set_sensitive(False)
        self.info.set_label(t("preparing"))

        def done(frames, ms, err):
            if (path, fit) != (self.path, FITS[self.fit.get_selected()]):
                return False                            # a newer choice is on its way
            self.frames, self.interval = frames, ms
            self.upload_btn.set_sensitive(bool(frames) and self.refresh.get_sensitive())
            if err:
                self.tick += 1
                self.preview.set_paintable(None)
                self.info.set_label(t("bad_file", err))
                return False
            name = Path(path).name
            self.info.set_label(t("frames", name, len(frames), ms) if len(frames) > 1 else name)
            self.play(frames, ms)
            return False

        def work():
            try:
                frames, ms = scr.load_frames(path, SCREEN, fit)
                err = None
            except Exception as e:
                frames, ms, err = [], 100, e
            GLib.idle_add(done, frames, ms, err)
        threading.Thread(target=work, daemon=True).start()

    def show_current(self, shown):
        """The picture that is on the keyboard now."""
        if shown:
            self.play(*shown)
        self.info.set_label(t("on_keyboard" if shown else "not_known"))

    def play(self, frames, ms):
        textures = [Gdk.MemoryTexture.new(f.width, f.height, Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(f.tobytes()),
                                          f.width * 3) for f in frames]
        self.tick += 1
        mine, at = self.tick, [0]

        def step():
            if mine != self.tick:
                return False
            self.preview.set_paintable(textures[at[0]])
            at[0] = (at[0] + 1) % len(textures)
            return len(textures) > 1
        if step():
            GLib.timeout_add(ms, step)

    def upload(self):
        frames, ms, last = self.frames, self.interval, [-1]
        self.uploading = True
        self.page.set_sensitive(False)
        self.bar.set_visible(True)

        def show(pct):
            self.bar.set_fraction(pct / 100)
            self.bar.set_text(f"{pct}%")
            return False

        def progress(done, total):                      # called from the worker thread
            pct = done * 100 // total
            if pct != last[0]:
                last[0] = pct
                GLib.idle_add(show, pct)
        show(0)

        def finished():
            self.uploading = False
            self.page.set_sensitive(True)
            self.bar.set_visible(False)
        self.run(lambda kb: scr.upload(kb, frames, ms, progress),
                 lambda _: (self.info.set_label(t("on_keyboard")), self.toast(t("uploaded"))), finished)

    # ---- profiles ----
    def choose_profile(self, n):
        self.stop_audio()
        self.run(lambda kb: board.choose_profile(kb, n), lambda _: (self.toast(t("profile_now", n + 1)), GLib.idle_add(self.load)))

    # ---- lights with sound ----
    def toggle_audio(self, row, _):
        if row.get_active() and not self.audio:
            self.audio = audio.AudioLight(with_keyboard, lambda e: GLib.idle_add(self.audio_failed, e))
        elif not row.get_active():
            self.stop_audio()

    def stop_audio(self):
        running, self.audio = self.audio, None
        if running:
            running.stop()
            self.audio_row.set_active(False)

    def audio_failed(self, e):
        self.audio = None
        self.audio_row.set_active(False)
        self.banner.set_title(message(e))
        self.banner.set_revealed(True)

    # ---- lighting ----
    def light_page(self):
        self.mode = Adw.ComboRow(title=t("mode"), model=Gtk.StringList.new([i18n.mode(n) for n in KEYS]))
        self.color = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        color_row = Adw.ActionRow(title=t("color"), activatable_widget=self.color)
        color_row.add_suffix(self.color)
        self.random = Adw.SwitchRow(title=t("random"))
        self.random.connect("notify::active", lambda r, _: color_row.set_sensitive(not r.get_active()))
        self.reverse = Adw.SwitchRow(title=t("reverse"), subtitle=t("reverse_sub"))
        self.bright, b_row = slider(t("brightness"), k.MAX_BRIGHTNESS)
        self.speed, s_row = slider(t("speed"), 5)
        self.audio_row = Adw.SwitchRow(title=t("audio"), subtitle=t("audio_sub"))
        self.audio_row.connect("notify::active", self.toggle_audio)
        self.form = column(side_by_side(group(t("look"), self.mode, color_row, self.random, b_row),
                                        group(t("motion"), s_row, self.reverse)),
                           side_by_side(pill(t("apply"), self.apply, main=True),
                                        pill(t("undo"), self.undo, tooltip_text=t("undo_tip")), spacing=12),
                           group("", self.audio_row))
        return self.form

    def show_light(self, d):
        self.mode.set_selected(next((i for i, n in enumerate(KEYS) if k.MODES[n] == d[0]), 0))
        self.bright.set_value(d[1])
        self.speed.set_value(5 - min(d[2], 5))
        self.reverse.set_active(d[3] == 1)
        self.random.set_active(d[4] != 0)
        c = Gdk.RGBA()
        c.parse("#" + d[5:8].hex())
        self.color.set_rgba(c)

    def choices(self):
        c = self.color.get_rgba()
        random = self.random.get_active()
        return SimpleNamespace(
            mode=KEYS[self.mode.get_selected()], brightness=round(self.bright.get_value()),
            speed=round(self.speed.get_value()), direction=int(self.reverse.get_active()), random=random,
            color=None if random else bytes(round(v * 255) for v in (c.red, c.green, c.blue)))

    def apply(self):
        self.stop_audio()
        want, first = self.choices(), self.first

        def work(kb):
            p = kb.profile()
            old = kb.light(p)
            new = k.apply(old, want)
            if new != old:
                f = k.BACKUP_DIR / f"gui-{time.strftime('%Y%m%d')}-p{first[0] + 1}-{first[1].hex()}.json"
                if not f.exists():
                    k.save(f, *first)
                kb.write_light(p, new)
            return new
        self.run(work, lambda d: (self.show_light(d), self.toast(t("applied"))))

    def undo(self):
        self.stop_audio()
        p, d = self.first
        self.run(lambda kb: kb.write_light(p, d, trusted=True),
                 lambda _: (self.show_light(d), self.toast(t("undone"))))

    # ---- key colors ----
    def colors_page(self):
        self.painter = KeyPainter()
        self.brush = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)

        def picked(*_):
            c = self.brush.get_rgba()
            self.painter.brush = bytes(round(v * 255) for v in (c.red, c.green, c.blue))
        self.brush.connect("notify::rgba", picked)
        self.brush.set_rgba(rgba(1, 0, 0))
        row = Adw.ActionRow(title=t("paint_color"), activatable_widget=self.brush)
        row.add_suffix(self.brush)

        def quick(label, leds, off=False):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda *_: self.painter.paint(leds, b"\0\0\0" if off else self.painter.brush))
            return b
        every = [key[0] for key in keys.KEYS]
        frame = Gtk.Box(css_classes=["glass"])
        frame.append(self.painter)
        self.colors_form = column(
            frame, Gtk.Label(label=t("paint_hint"), wrap=True, halign=Gtk.Align.CENTER,
                             justify=Gtk.Justification.CENTER, css_classes=["soft"]),
            group("", row),
            side_by_side(quick(t("all"), every), quick("WASD", keys.WASD), quick(t("arrows"), keys.ARROWS),
                         quick(t("all_off"), every, off=True), spacing=10),
            side_by_side(pill(t("apply"), self.apply_colors, main=True),
                         pill(t("first_colors"), lambda: self.painter.load(self.first_colors, dirty=True),
                              tooltip_text=t("first_colors_tip")), spacing=12), spacing=14)
        return self.colors_form

    def apply_colors(self):
        self.stop_audio()
        want = bytes(self.painter.colors)

        def done(light):
            self.painter.dirty = False
            self.show_light(light)
            self.toast(t("applied"))
        self.run(lambda kb: keys.write(kb, want), done)

    # ---- key functions ----
    KINDS = ["original", "key", "media", "macro", "nothing"]

    def remap_page(self):
        self.picker = KeyPicker(lambda led: self.show_function())
        frame = Gtk.Box(css_classes=["glass"])
        frame.append(self.picker)
        self.kind = Adw.ComboRow(title=t("pick_key"), model=Gtk.StringList.new([t(n) for n in self.KINDS]), sensitive=False)
        self.key_row = Adw.ComboRow(title=t("key_row"), model=Gtk.StringList.new(kmap.KEY_NAMES), enable_search=True,
                                    expression=Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.mods_row = Adw.ActionRow(title=t("with"))
        box = Gtk.Box(css_classes=["linked"], valign=Gtk.Align.CENTER)
        self.mods = {bit: Gtk.ToggleButton(label=name) for name, bit in kmap.MODS.items()}
        for b in self.mods.values():
            box.append(b)
            b.connect("toggled", self.edit_function)
        self.mods_row.add_suffix(box)
        self.media_row = Adw.ComboRow(title=t("media_row"), model=Gtk.StringList.new([t(n) for n in kmap.MEDIA]))
        self.macro_row = Adw.ComboRow(title=t("macro"))
        self.times = Adw.SpinRow.new_with_range(1, 255, 1)
        self.times.set_title(t("times"))
        self.times.connect("notify::value", self.edit_function)
        for row in (self.kind, self.key_row, self.media_row, self.macro_row):
            row.connect("notify::selected", self.edit_function)
        self.filling = False
        self.remap_form = column(
            frame, Gtk.Label(label=t("map_hint"), wrap=True, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER,
                             css_classes=["soft"]),
            group("", self.kind, self.key_row, self.mods_row, self.media_row, self.macro_row, self.times),
            side_by_side(pill(t("apply"), self.apply_map, main=True),
                         pill(t("map_reset"), self.reset_map, tooltip_text=t("map_reset_tip")), spacing=12), spacing=14)
        self.show_rows()
        return self.remap_form

    def show_map(self, loaded):
        self.map, self.default_map = bytearray(loaded.map), loaded.default
        self.show_macros(loaded.macros)
        self.show_function()

    def code_of(self, led, table):
        return bytes(table[led * 3:led * 3 + 3])

    def show_rows(self):
        kind = self.KINDS[self.kind.get_selected()] if self.picker.selected is not None else "original"
        for n, rows in (("key", (self.key_row, self.mods_row)), ("media", (self.media_row,)), ("macro", (self.macro_row, self.times))):
            for row in rows:
                row.set_visible(kind == n)

    def show_function(self):
        """Fill the rows from the selected key."""
        led = self.picker.selected
        self.picker.changed = {i for i in kmap.EDITABLE if self.code_of(i, self.map) != self.code_of(i, self.default_map)}
        self.picker.queue_draw()
        if led is not None:
            self.filling = True
            label = next(key[1] for key in keys.KEYS if key[0] == led)
            self.kind.set_sensitive(True)
            self.kind.set_title(t("does", f"\u2068{label}\u2069"))
            kind, value = kmap.parse(self.code_of(led, self.map), self.code_of(led, self.default_map))
            self.kind.set_selected(self.KINDS.index(kind) if kind in self.KINDS else Gtk.INVALID_LIST_POSITION)
            name, mods = value if kind == "key" else ("—", 0)
            self.key_row.set_selected(kmap.KEY_NAMES.index(name))
            for bit, b in self.mods.items():
                b.set_active(bool(mods & bit))
            self.media_row.set_selected(list(kmap.MEDIA).index(value) if kind == "media" else 0)
            slot, times = value if kind == "macro" else (0, 1)
            if slot < len(self.macros):
                self.macro_row.set_selected(slot)
            self.times.set_value(times)
            self.filling = False
        self.kind_shown()

    def kind_shown(self):
        if self.kind.get_selected() != Gtk.INVALID_LIST_POSITION:
            self.show_rows()

    def edit_function(self, *_):
        """The user changed a row: update the key."""
        led = self.picker.selected
        if self.filling or led is None or self.kind.get_selected() == Gtk.INVALID_LIST_POSITION:
            return
        kind = self.KINDS[self.kind.get_selected()]
        code = None
        if kind == "original":
            code = self.code_of(led, self.default_map)
        elif kind == "nothing":
            code = kmap.NOTHING
        elif kind == "media":
            code = list(kmap.MEDIA.values())[self.media_row.get_selected()]
        elif kind == "macro" and any(self.macros):
            code = kmap.macro_code(self.macro_row.get_selected(), int(self.times.get_value()))
        elif kind == "key":
            mods = sum(bit for bit, b in self.mods.items() if b.get_active())
            code = kmap.key_code(kmap.KEY_NAMES[self.key_row.get_selected()], mods)
            code = None if code == kmap.NOTHING else code       # nothing chosen yet
        elif kind == "macro":
            self.toast(t("no_macros"))
        if code:
            self.map[led * 3:led * 3 + 3] = code
            self.picker.changed = {i for i in kmap.EDITABLE if self.code_of(i, self.map) != self.code_of(i, self.default_map)}
            self.picker.queue_draw()
        self.show_rows()

    def reset_map(self):
        for led in kmap.EDITABLE:
            self.map[led * 3:led * 3 + 3] = self.code_of(led, self.default_map)
        self.show_function()

    def apply_map(self):
        want = bytes(self.map)
        self.run(lambda kb: kmap.write_map(kb, want), lambda _: self.toast(t("applied")))

    # ---- macros ----
    def macros_page(self):
        self.macros, self.macro_rows = [], []
        self.macro_name = Adw.EntryRow(title=t("macro_name"))
        self.timing = Adw.SwitchRow(title=t("timing"), subtitle=t("timing_sub"), active=True)
        self.record_btn = pill(t("record"), self.toggle_record, main=True)
        self.macro_list = Adw.PreferencesGroup(title=t("saved_macros"))
        self.macros_form = column(
            Gtk.Label(label=t("macro_hint"), wrap=True, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER,
                      css_classes=["soft"]),
            group(t("new_macro"), self.macro_name, self.timing), self.record_btn, self.macro_list)
        return self.macros_form

    def names(self):
        try:
            return {int(n): str(v) for n, v in json.loads(macro_names_file().read_text()).items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def show_macros(self, macros):
        self.macros, names = macros, self.names()
        for row in self.macro_rows:
            self.macro_list.remove(row)
        self.macro_rows = []
        titles = [names.get(i) or t("macro_n", i + 1) if m else t("empty_slot", i + 1) for i, m in enumerate(macros)]
        for i, m in enumerate(macros):
            if m:
                row = Adw.ActionRow(title=GLib.markup_escape_text(titles[i]),
                                    subtitle=t("presses", sum(e[1] >> 7 for e in m)))
                b = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=t("delete"), valign=Gtk.Align.CENTER, css_classes=["flat"])
                b.connect("clicked", lambda _, i=i: self.delete_macro(i))
                row.add_suffix(b)
                self.macro_list.add(row)
                self.macro_rows.append(row)
        self.macro_list.set_visible(bool(self.macro_rows))
        self.filling, before = True, self.filling
        self.macro_row.set_model(Gtk.StringList.new(titles))
        self.filling = before

    def record_key(self, code, down):
        if not self.recorder:
            return False
        if self.recorder.key(code - 8, down):           # GTK counts key codes from 8
            self.record_btn.set_label(t("recording", sum(e[1] >> 7 for e in self.recorder.events)))
        return True

    def toggle_record(self):
        if not self.recorder:
            if len([m for m in self.macros if m]) >= kmap.SLOTS:
                return self.toast(t("macro_full"))
            self.recorder = kmap.Recorder(self.timing.get_active())
            self.record_btn.set_label(t("recording", 0))
            return
        events, self.recorder = self.recorder.finish(), None
        self.record_btn.set_label(t("record"))
        if not events:
            return self.toast(t("macro_none"))
        slot = next((i for i, m in enumerate(self.macros) if not m), len(self.macros))
        self.save_macro(slot, events, self.macro_name.get_text().strip())

    def delete_macro(self, slot):
        self.save_macro(slot, [], "")

    def save_macro(self, slot, events, name):
        macros = [list(m) for m in self.macros] + [[]] * (slot + 1 - len(self.macros))
        macros[slot] = events

        def done(_):
            names = self.names()
            names[slot] = name
            macro_names_file().parent.mkdir(parents=True, exist_ok=True)
            macro_names_file().write_text(json.dumps(names, ensure_ascii=False))
            self.show_macros(macros)
            self.show_function()
            if events:
                self.macro_name.set_text("")
                self.toast(t("macro_saved"))
        self.run(lambda kb: kmap.write_macros(kb, macros), done)

    # ---- keys and clock ----
    def keys_page(self):
        self.winlock = Adw.SwitchRow(title=t("winlock"), subtitle=t("winlock_sub"))
        self.swap = Adw.SwitchRow(title=t("swap"))
        self.nkro = Adw.SwitchRow(title=t("nkro"), subtitle=t("nkro_sub"))
        self.rate = Adw.ComboRow(title=t("rate"), subtitle=t("rate_sub"),
                                 model=Gtk.StringList.new([f"{r} Hz" for r in board.RATES]))
        sync = Gtk.Button(label=t("sync"), valign=Gtk.Align.CENTER)
        sync.connect("clicked", lambda *_: self.sync())
        clock = Adw.ActionRow(title=t("sync_row"), activatable_widget=sync)
        clock.add_suffix(sync)
        self.keys_form = column(group(t("key_settings"), self.winlock, self.swap, self.nkro, self.rate),
                                pill(t("apply"), self.apply_keys, main=True), group(t("clock"), clock))
        return self.keys_form

    def show_keys(self, s):
        self.winlock.set_active(s["winlock"])
        self.swap.set_active(s["swap"])
        self.nkro.set_active(s["nkro"])
        self.rate.set_selected(s["rate"])

    def apply_keys(self):
        want = {"winlock": self.winlock.get_active(), "swap": self.swap.get_active(),
                "nkro": self.nkro.get_active(), "rate": self.rate.get_selected()}

        def done(_):
            self.facts["rate"].set_subtitle(f"{board.RATES[want['rate']]} Hz")
            self.toast(t("applied"))
        self.run(lambda kb: board.write_keys(kb, want), done)

    def sync(self):
        self.run(board.sync_clock, lambda at: self.toast(t("synced", at.strftime("%H:%M"))))

    # ---- info ----
    def about_page(self):
        self.facts = {}

        def rows(*names):
            for n in names:
                self.facts[n] = Adw.ActionRow(title=t(n), subtitle="—", subtitle_selectable=True, css_classes=["property"])
            return [self.facts[n] for n in names]
        return column(side_by_side(group(t("identity"), *rows("model", "type", "maker", "usb_id", "firmware")),
                                   group(t("status"), *rows("connection", "battery", "receiver", "screen", "rate", "profile"))))

    def show_info(self, profile, settings, screen, u, power):
        for name, value in {
            "model": f"Redragon K708 ({u['product']})", "type": t("type_v"), "maker": u["maker"].title() or t("unknown"),
            "usb_id": u["id"], "firmware": u["firmware"],
            "connection": t("wired", u["port"]), "battery": (t("charging", power[0]) if power[1] else f"{power[0]}%") if power else t("unknown"),
            "receiver": t("receiver_v", u["receiver"]) if u["receiver"] else t("none"),
            "screen": t("screen_v", screen.width, screen.height, screen.max_frames) if screen else t("unknown"),
            "rate": f"{board.RATES[settings['rate']]} Hz", "profile": str(profile + 1),
        }.items():
            self.facts[name].set_subtitle(GLib.markup_escape_text(value))


def direction():
    Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL if i18n.lang == "ar" else Gtk.TextDirection.LTR)


def style():
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    css = CSS
    try:
        css += f'window.k708 {{ background-image: url("{frosted_wallpaper().as_uri()}"); }}'
    except Exception as e:              # odd or missing wallpaper: plain dark is fine
        print("wallpaper:", e, file=sys.stderr)
    p = Gtk.CssProvider()
    p.connect("parsing-error", lambda _, sec, e: print("css:", sec.to_string(), e.message, file=sys.stderr))
    p.load_from_string(css)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def main():
    i18n.load()
    direction()
    app = Adw.Application(application_id="io.github.k708ctl")
    app.connect("startup", lambda _: style())
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())
    return app.run(None)


if __name__ == "__main__":
    sys.exit(main())
