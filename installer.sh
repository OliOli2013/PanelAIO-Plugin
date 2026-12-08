#!/bin/sh
# AIO Panel 17.0.0 package updater. Compatible with the 16.0.0 validator.
set -u

REPO='OliOli2013/PanelAIO-Plugin'
BRANCH="${1:-main}"
ROLLBACK_FROM='18.2.2-r10'
ROLLBACK_TO='18.2.1'
ROLLBACK_REF='16f348418de708cfca03b19b6f5f575ebe2f06f5'

case "$BRANCH" in
    main|test|rollback) ;;
    *)
        echo 'Unsupported branch' >&2
        exit 2
        ;;
esac

REF="$BRANCH"
[ "$BRANCH" != rollback ] || REF="$ROLLBACK_REF"
BASE="https://raw.githubusercontent.com/$REPO/$REF"
DST='/usr/lib/enigma2/python/Plugins/SystemPlugins/PanelAIO'
PKG='enigma2-plugin-extensions-panelaio'
WORK=''
for ROOT in /tmp /media/hdd /media/usb; do
    [ -d "$ROOT" ] && [ -w "$ROOT" ] || continue
    if [ "$ROOT" != /tmp ]; then
        awk -v p="$ROOT" '$2==p {yes=1} END{exit yes?0:1}' /proc/mounts || continue
    fi
    FREE=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
    case "$FREE" in ''|*[!0-9]*) continue ;; esac
    [ "$FREE" -ge 12288 ] || continue
    WORK=$(mktemp -d "$ROOT/aio-self-update.XXXXXX") && break
done
[ -n "$WORK" ] || { echo 'No writable staging space (12 MiB required)'; exit 1; }
LOG='/tmp/aio_github_update.log'
AIO_LOCK_DIR=''

cleanup() {
    rm -rf "$WORK"
    if command -v aio_release_lock >/dev/null 2>&1; then
        aio_release_lock
    fi
}

trap cleanup EXIT
trap 'exit 130' HUP INT TERM

fail() {
    printf '[AIO] ERROR: %s\n' "$1" | tee -a "$LOG" >&2
    exit 1
}

# Always obtain current helpers, including when called by an older installed copy.
bootstrap_download() (
    B_URL="$1"
    B_OUT="$2"

    if command -v wget >/dev/null 2>&1; then
        wget -4 -q -T 30 -O "$B_OUT.part" "$B_URL" \
            && [ -s "$B_OUT.part" ] \
            && mv "$B_OUT.part" "$B_OUT" \
            && exit 0
        wget -q -T 30 -O "$B_OUT.part" "$B_URL" \
            && [ -s "$B_OUT.part" ] \
            && mv "$B_OUT.part" "$B_OUT" \
            && exit 0
    fi

    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --connect-timeout 15 --max-time 60 \
            -o "$B_OUT.part" "$B_URL" \
            && [ -s "$B_OUT.part" ] \
            && mv "$B_OUT.part" "$B_OUT" \
            && exit 0
    fi

    B_PY="${AIO_PYTHON:-}"
    [ -n "$B_PY" ] || B_PY=$(command -v python3 || command -v python || true)
    if [ -n "$B_PY" ]; then
        "$B_PY" - "$B_URL" "$B_OUT.part" <<'PYTHON'
from __future__ import print_function
import sys
try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen
try:
    response = urlopen(Request(sys.argv[1], headers={'User-Agent': 'AIO-Panel'}), timeout=30)
    data = response.read(262145)
    response.close()
    if not data or len(data) > 262144: raise ValueError('invalid helper size')
    with open(sys.argv[2], 'wb') as handle: handle.write(data)
except Exception as exc:
    print(exc, file=sys.stderr); sys.exit(1)
PYTHON
        [ "$?" -eq 0 ] && [ -s "$B_OUT.part" ] && mv "$B_OUT.part" "$B_OUT" && exit 0
    fi
    exit 1
)

bootstrap_download "$BASE/aio_safe_common.sh" "$WORK/aio_safe_common.sh" \
    || fail 'Cannot download update helper over HTTPS. Check date, CA certificates and network.'

/bin/sh -n "$WORK/aio_safe_common.sh" || fail 'Invalid helper'

AIO_PLUGIN_DIR="$WORK"
. "$WORK/aio_safe_common.sh" || fail 'Cannot load helper'

aio_acquire_lock plugin_update || fail 'Another AIO update is running'

: > "$LOG"

FORMAT=ipk
if command -v opkg >/dev/null 2>&1; then
    FORMAT=ipk
elif command -v dpkg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
    FORMAT=deb
else
    fail 'No supported package manager (opkg/apt)'
fi

mkdir -p "$WORK/core" || fail 'Cannot create staging directory'

for HELPER in core/ipk_validator.py; do
    aio_secure_download "$BASE/$HELPER" "$WORK/$HELPER" 30 2 >> "$LOG" 2>&1 \
        || fail 'Cannot download package validator'
done

PY=$(aio_python) || fail 'Python is missing'

aio_secure_download "$BASE/version.txt" "$WORK/version.txt" 30 2 >> "$LOG" 2>&1 \
    || fail 'Cannot download version'

VERSION=$(tr -d '\r\n ' < "$WORK/version.txt")

case "$BRANCH" in
    main) printf '%s\n' "$VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || fail 'Invalid stable version response' ;;
    test) printf '%s\n' "$VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+-r[0-9]+$' || fail 'Invalid test version response' ;;
    rollback) [ "$VERSION" = "$ROLLBACK_TO" ] || fail 'Unexpected rollback target version' ;;
esac

NAME="${PKG}_${VERSION}_all.$FORMAT"

# Keep the repository mirror in the replacement ZIP so releases are optional.
RELEASE="https://github.com/$REPO/releases/download/$VERSION/$NAME"
MIRROR="$BASE/release/$NAME"

if ! aio_secure_download "$MIRROR" "$WORK/update.ipk" 180 2 >> "$LOG" 2>&1; then
    [ "$BRANCH" != rollback ] || fail 'Pinned stable package unavailable; downgrade was not performed'
    aio_secure_download "$RELEASE" "$WORK/update.ipk" 180 2 >> "$LOG" 2>&1 \
        || fail 'Package missing in both repository mirror and GitHub Release'
fi

aio_secure_download "$BASE/SHA256SUMS.txt" "$WORK/SHA256SUMS.txt" 30 2 >> "$LOG" 2>&1 \
    || fail 'Cannot download checksums'

EXPECTED=$(awk -v p="release/$NAME" '$2==p {print $1}' "$WORK/SHA256SUMS.txt")

[ "${#EXPECTED}" -eq 64 ] \
    || fail 'Package checksum missing or ambiguous'

ACTUAL=$(aio_sha256 "$WORK/update.ipk") \
    || fail 'Cannot hash package'

[ "$EXPECTED" = "$ACTUAL" ] \
    || fail 'Checksum mismatch; repository publication may be incomplete. Retry later.'

META=$("$PY" "$WORK/core/ipk_validator.py" \
    "$WORK/update.ipk" '^enigma2-plugin-extensions-panelaio$' 2>> "$LOG") \
    || fail 'Invalid IPK'

[ "$META" = "OK|$PKG|$VERSION|all" ] \
    || fail 'Package metadata does not match advertised version'


FREE=$(aio_free_kb "$(dirname "$DST")")
case "$FREE" in ''|*[!0-9]*) fail 'Cannot determine free flash space' ;; esac
[ "$FREE" -ge 14336 ] || fail 'Insufficient flash space (14 MiB required)'

# Use the same operation lock as other AIO package installations.
UPDATE_LOCK="$AIO_LOCK_DIR"
AIO_LOCK_DIR=''

if ! aio_acquire_lock opkg; then
    AIO_LOCK_DIR="$UPDATE_LOCK"
    fail 'Another package operation is running'
fi

PACKAGE_LOCK="$AIO_LOCK_DIR"

cleanup() {
    rm -rf "$WORK"

    AIO_LOCK_DIR="$PACKAGE_LOCK"
    aio_release_lock

    AIO_LOCK_DIR="$UPDATE_LOCK"
    aio_release_lock
}

if [ "$FORMAT" = ipk ]; then
    CURRENT=$(opkg list-installed "$PKG" 2>/dev/null | awk -v p="$PKG" '$1==p {print $3; exit}')
    if [ "$BRANCH" != rollback ] && [ -n "$CURRENT" ] && opkg compare-versions "$CURRENT" '>>' "$VERSION"; then
        fail 'Installed package is newer. Downgrade was not performed.'
    fi
else
    CURRENT=$(dpkg-query -W -f='${Version}' "$PKG" 2>/dev/null || true)
    if [ "$BRANCH" != rollback ] && [ -n "$CURRENT" ] && dpkg --compare-versions "$CURRENT" gt "$VERSION"; then
        fail 'Installed package is newer. Downgrade was not performed.'
    fi
fi
# Refuse the explicit downgrade unless BOTH the installed package and the
# payload on disk are exactly the supported beta. Check while holding locks.
if [ "$BRANCH" = rollback ]; then
    CURRENT_FILE=$(cat "$DST/version.txt" 2>/dev/null || true)
    [ "$CURRENT" = "$ROLLBACK_FROM" ] && [ "$CURRENT_FILE" = "$ROLLBACK_FROM" ] \
        || fail 'Rollback is only allowed from the supported installed beta'
fi

printf '[AIO] Installing %s\n' "$VERSION" | tee -a "$LOG"

# IMPORTANT:
# opkg can return a non-zero code because ANOTHER already-installed package
# has a broken postinst/prerm script. In that case AIO itself may still have
# been installed correctly. Therefore we capture the opkg result and verify
# the AIO package independently before deciding whether the update failed.
OPKG_RC=0
if [ "$FORMAT" = ipk ]; then
    if [ "$BRANCH" = rollback ]; then
        opkg --force-downgrade install "$WORK/update.ipk" >> "$LOG" 2>&1 || OPKG_RC=$?
    else
        opkg --force-reinstall install "$WORK/update.ipk" >> "$LOG" 2>&1 || OPKG_RC=$?
    fi
    INSTALLED=$(opkg list-installed "$PKG" 2>/dev/null | awk -v p="$PKG" '$1==p {print $3; exit}')
    PKG_STATUS=$(opkg status "$PKG" 2>/dev/null | awk -F': ' '$1=="Status" {print $2; exit}')
else
    if [ "$BRANCH" = rollback ]; then
        dpkg --force-downgrade -i "$WORK/update.ipk" >> "$LOG" 2>&1 || OPKG_RC=$?
    else
        dpkg -i "$WORK/update.ipk" >> "$LOG" 2>&1 || OPKG_RC=$?
    fi
    INSTALLED=$(dpkg-query -W -f='${Version}' "$PKG" 2>/dev/null || true)
    PKG_STATUS=$(dpkg-query -W -f='${Status}' "$PKG" 2>/dev/null || true)
fi

FILE_VERSION=$(cat "$DST/version.txt" 2>/dev/null || true)

AIO_VERIFIED=0

if [ "$INSTALLED" = "$VERSION" ] \
    && [ "$FILE_VERSION" = "$VERSION" ] \
    && aio_package_is_configured "$PKG_STATUS"; then

    if "$PY" "$DST/core/selftest.py" "$DST" >> "$LOG" 2>&1; then
        AIO_VERIFIED=1
    else
        fail 'Installed payload self-test failed'
    fi
fi

if [ "$AIO_VERIFIED" -eq 1 ]; then
    if [ "$OPKG_RC" -ne 0 ]; then
        printf '[AIO] WARNING: opkg returned status %s, but AIO Panel %s was installed and verified successfully.\n' \
            "$OPKG_RC" "$VERSION" | tee -a "$LOG"

        printf '[AIO] WARNING: Another installed package has a configuration problem. See /tmp/aio_github_update.log\n' \
            | tee -a "$LOG"
    fi

    printf '[AIO] Verified version %s. Restart Enigma2 GUI manually.\n' \
        "$VERSION" | tee -a "$LOG"

    exit 0
fi

# If AIO could not be verified, now treat the non-zero opkg result as a real
# update failure.
if [ "$OPKG_RC" -ne 0 ]; then
    fail 'opkg failed and AIO Panel could not be verified; see /tmp/aio_github_update.log'
fi

[ "$INSTALLED" = "$VERSION" ] \
    || fail 'Package database version did not change'

[ "$FILE_VERSION" = "$VERSION" ] \
    || fail 'Installed files have wrong version'

aio_package_is_configured "$PKG_STATUS" \
    || fail 'Installed package is not fully configured'

fail 'AIO Panel installation could not be verified'
