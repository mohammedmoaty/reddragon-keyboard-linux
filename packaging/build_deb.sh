#!/bin/sh
# Copyright © 2026 Mo3ty. All rights reserved.
# Builds the installable package: packaging/build_deb.sh OUTPUT.deb
set -eu
cd "$(dirname "$0")/.."
root=$(mktemp -d); trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
app=$root/usr/share/reddragon-keyboard
install -d "$root/DEBIAN" "$app/assets" "$root/usr/bin"
for f in k708ctl k708board k708keys k708map k708audio k708screen k708_i18n k708_gui; do install -m644 "$f.py" "$app/"; done
install -m644 assets/icon.png assets/redragon-logo.png "$app/assets/"
install -Dm644 70-k708.rules "$root/usr/lib/udev/rules.d/70-k708.rules"
install -Dm644 packaging/io.github.k708ctl.desktop "$root/usr/share/applications/io.github.k708ctl.desktop"
install -Dm644 packaging/icon-512.png "$root/usr/share/icons/hicolor/512x512/apps/io.github.k708ctl.png"
install -d "$root/usr/share/doc/reddragon-keyboard"
cat LICENSE THIRD-PARTY.md > "$root/usr/share/doc/reddragon-keyboard/copyright"
chmod 644 "$root/usr/share/doc/reddragon-keyboard/copyright"
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/share/reddragon-keyboard/k708_gui.py "$@"\n' > "$root/usr/bin/reddragon-keyboard"
chmod 755 "$root/usr/bin/reddragon-keyboard"
cat > "$root/DEBIAN/control" <<C
Package: reddragon-keyboard
Version: 1.2
Architecture: all
Maintainer: Mo3ty <58654998+mohammedmoaty@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-gi, python3-pil, gir1.2-gtk-4.0 (>= 4.10), gir1.2-adw-1 (>= 1.4), pipewire-bin
Section: utils
Priority: optional
Description: RedDragon Keyboard for the Redragon K708
 Screen pictures, lighting, key colors, key functions and macros.
C
cat > "$root/DEBIAN/postinst" <<'C'
#!/bin/sh
set -e
if [ "$1" = configure ] && command -v udevadm >/dev/null; then
    udevadm control --reload || true
    udevadm trigger --subsystem-match=hidraw || true
fi
C
chmod 755 "$root/DEBIAN/postinst"
dpkg-deb --root-owner-group --build "$root" "$1"
