#!/usr/bin/env bash
set -euo pipefail

PKG="enigma2-plugin-systemplugins-m3userver"
VERSION="${1:-1.0}"
ARCH="all"
INSTALL_DIR="usr/lib/enigma2/python/Plugins/SystemPlugins/M3UServer"

BUILD=$(mktemp -d)
trap "rm -rf $BUILD" EXIT

# Lay out the data tree
mkdir -p "$BUILD/data/$INSTALL_DIR/skins"

cp plugin/__init__.py \
   plugin/plugin.py \
   plugin/server.py \
   plugin/openwebif.py \
   plugin/plugin.png \
   plugin/plugin-hd.png \
   "$BUILD/data/$INSTALL_DIR/"

cp plugin/skins/main.xml "$BUILD/data/$INSTALL_DIR/skins/"

# control file
mkdir -p "$BUILD/control"
cat > "$BUILD/control/control" <<EOF
Package: $PKG
Version: $VERSION
Architecture: $ARCH
Maintainer: Yousef Alam
Section: base
Priority: optional
Description: M3U/EPG HTTP server for Enigma2
 Serves an M3U playlist and XMLTV EPG guide over HTTP,
 compatible with Jellyfin and other media servers.
EOF

# postinst: restart Enigma2 so the plugin is picked up
cat > "$BUILD/control/postinst" <<'EOF'
#!/bin/sh
# Restart Enigma2 if it is running
if killall -0 enigma2 2>/dev/null; then
    killall -HUP enigma2 2>/dev/null || true
fi
exit 0
EOF
chmod +x "$BUILD/control/postinst"

echo "2.0" > "$BUILD/debian-binary"

(cd "$BUILD/data"    && tar czf ../data.tar.gz .)
(cd "$BUILD/control" && tar czf ../control.tar.gz .)

OUT="${PKG}_${VERSION}_${ARCH}.ipk"
ar r "$OUT" \
    "$BUILD/debian-binary" \
    "$BUILD/control.tar.gz" \
    "$BUILD/data.tar.gz"

echo "Built: $OUT"
echo ""
echo "Install on STB:"
echo "  scp $OUT root@<STB_IP>:/tmp/"
echo "  ssh root@<STB_IP> opkg install /tmp/$OUT"
