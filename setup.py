from setuptools import setup

pkg = "SystemPlugins.M3UServer"
setup(
    name="enigma2-plugin-systemplugins-m3userver",
    version="1.0",
    description="M3U/EPG HTTP server for Enigma2",
    long_description="Serves an M3U playlist and XMLTV EPG guide over HTTP, compatible with Jellyfin and other media servers.",
    author="Yousef Alam",
    url="https://github.com/flamingspaz/enigma2-m3u-server",
    package_dir={pkg: "plugin"},
    packages=[pkg],
    package_data={pkg: ["plugin.png", "plugin-hd.png", "skins/*.xml"]},
)
