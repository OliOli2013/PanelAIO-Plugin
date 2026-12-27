"""Simulate the OpenPLi feed with and without the separate XMLTV package."""
import os
import subprocess
import tempfile
from pathlib import Path
from test_dashboard import setup
setup()
from Plugins.SystemPlugins.PanelAIO.data import catalog, navigation

ROOT = Path(__file__).resolve().parents[1]
NAME = "enigma2-plugin-extensions-epgimport"
for lang in ("PL", "EN"):
    assert [a for _, a in catalog.menu_items(lang, 3) if a == "feed:epgimport"] == ["feed:epgimport"]
assert navigation.classify("feed:epgimport") == "epg"
assert catalog.command_for("epgimport", str(ROOT)).endswith("install_feed_package.sh " + NAME)
assert "EPGImport-99" not in (ROOT / "runtime.py").read_text()
assert "EPGImport-99" not in (ROOT / "core/source_registry.py").read_text()

with tempfile.TemporaryDirectory() as work:
    stub = Path(work) / "opkg"
    stub.write_text("""#!/bin/sh
echo "$*" >> "$TRACE"
case "$1" in
 update) exit "$REFRESH" ;;
 list) printf '%s\\n' "$LIST" ;;
 install) exit "$INSTALL" ;;
 status) if [ "$2" = "$FIXTURE_MAIN" ]; then echo "Status: $STATE"; else echo "Status: $SOURCES"; fi ;;
 *) exit 99 ;;
esac
""")
    stub.chmod(0o755)
    trace = Path(work) / "trace"
    def check(ok=True, separate=True, **updates):
        trace.write_text("")
        packages = NAME + " - 1.0+git\n" + (NAME + "-sources - git" if separate else "")
        env = dict(os.environ, PATH=work+":"+os.environ["PATH"], FIXTURE_MAIN=NAME,
                   AIO_RUNTIME_ROOT=work, TRACE=str(trace), LIST=packages,
                   REFRESH="0", INSTALL="0", STATE="install user installed", SOURCES="install ok installed")
        env.update(updates)
        r = subprocess.run(["sh", str(ROOT / "install_feed_package.sh"), NAME], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert (r.returncode == 0) == ok, r.stdout
        if ok:
            command = "install " + NAME + (" " + NAME + "-sources" if separate else "")
            assert command in trace.read_text().splitlines(), trace.read_text()
        return trace.read_text()
    check()
    check(separate=False, STATE="install ok installed")
    check(False, STATE="install user unpacked")
    check(False, SOURCES="install ok half-configured")
    check(False, INSTALL="1")
    assert "install " not in check(False, LIST=NAME+"-sources - git")
    assert "install " not in check(False, REFRESH="1")
print("OK: EPGImport feed, native sources, exact OPKG states and error paths")
