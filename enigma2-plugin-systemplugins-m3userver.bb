SUMMARY = "M3U/EPG HTTP server for Enigma2"
DESCRIPTION = "Serves an M3U playlist and XMLTV EPG guide over HTTP, compatible with Jellyfin and other media servers."
MAINTAINER = "Yousef Alam"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=73d99707d944e1a949c5a875e9ddb9db"

inherit gitpkgv distutils-openplugins

SRCREV = "${AUTOREV}"
PV = "git${SRCPV}"
PKGV = "${GITPKGVTAG}"
PR = "r0"

SRC_URI = "git://github.com/flamingspaz/enigma2-m3u-server.git;protocol=https;branch=main"

S = "${WORKDIR}/git"

do_install_prepend() {
    echo ${GITPKGVTAG} | awk -F"-" '{print $1}' > build/lib/SystemPlugins/M3UServer/PLUGIN_VERSION
}

python populate_packages_prepend() {
    e2_pdir = bb.data.expand('${libdir}/enigma2/python/Plugins', d)
    do_split_packages(d, e2_pdir, '^(\w+/\w+)/.*\.py$', 'enigma2-plugin-%s-src', '%s (source files)', recursive=True, match_path=True, prepend=True)
    do_split_packages(d, e2_pdir, '^(\w+/\w+)/.*\/.*\.po$', 'enigma2-plugin-%s-po', '%s (translations)', recursive=True, match_path=True, prepend=True)
}
