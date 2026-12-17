# -*- coding: utf-8 -*-
"""Publisher source URLs; runtime routes IPKs through validation. FuryBiss uses a local package installer."""
# Published binaries are pinned by both package name and digest.
AIOHD_BUILDS = (
    ('5.0.0-r0', '8094278328e04afc672ad988dbed7203ca667911213143a5cc9dbecd8636fe5b'),
    ('5.1.0-r0', '87d97134124efc8695b6ce341843401f0c52a49d85ae30e2c7d2d3737a8dfeda'),
)
SUBTITLE_BUILDS = {'ipk': ('https://raw.githubusercontent.com/OliOli2013/AIO-Napisy-PL/0ae3501a2c43cad3cd3c0d8b76313ff384db5cbd/packages/enigma2-plugin-extensions-aionapisypl_2.0.0_all.ipk', 'daaf4b49f4aee64e924270dc7096f79c8faaa0d107f3d40b0e34fd7509038a4e'), 'deb': ('https://raw.githubusercontent.com/OliOli2013/AIO-Napisy-PL/0ae3501a2c43cad3cd3c0d8b76313ff384db5cbd/packages/enigma2-plugin-extensions-aionapisypl_2.0.0_all.deb', 'ab08100a84580f7c206296b442ab5cba80bc60293b4c8b30b18aa4ef4a8237b7')}

COMMANDS = {
    'INSTALL_FURY_SKIN': 'wget -q "--no-check-certificate" https://raw.githubusercontent.com/islam-2412/FuryBiss/refs/heads/main/fury/installer.sh -O - | /bin/sh',
    'INSTALL_JIHAD_SKIN': 'wget https://raw.githubusercontent.com/ahmeds200917/A.Shawky/refs/heads/main/jihad.ipk -O /tmp/jihad.ipk && opkg install /tmp/jihad.ipk',
    'INSTALL_ADULT_XXX': 'wget -q --no-check-certificate https://raw.githubusercontent.com/Belfagor2005/xxxplugin/main/installer.sh -O - | /bin/sh',
}
