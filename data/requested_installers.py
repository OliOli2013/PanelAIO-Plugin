# -*- coding: utf-8 -*-
"""Publisher source URLs; runtime routes IPKs through validation. FuryBiss uses a local package installer."""
# Published binaries are pinned by both package name and digest.
AIOHD_BUILDS = (
    ('5.0.0-r0', '8094278328e04afc672ad988dbed7203ca667911213143a5cc9dbecd8636fe5b'),
    ('5.1.0-r0', '87d97134124efc8695b6ce341843401f0c52a49d85ae30e2c7d2d3737a8dfeda'),
)
SUBTITLE_BUILDS = {'ipk': ('https://raw.githubusercontent.com/OliOli2013/AIO-Napisy-PL/main/packages/enigma2-plugin-extensions-aionapisypl_1.0.0_all.ipk', 'e54bb38432c1565bd0230b1cd1c4b3ce18ca14880c641c45c7d634c79aa9a060'), 'deb': ('https://raw.githubusercontent.com/OliOli2013/AIO-Napisy-PL/main/packages/enigma2-plugin-extensions-aionapisypl_1.0.0_all.deb', 'ae5c57d6d6608f6fac8ce79bb49063ca33d3f69c55d39923f51d2631c0fab0df')}

COMMANDS = {
    'INSTALL_FURY_SKIN': 'wget -q "--no-check-certificate" https://raw.githubusercontent.com/islam-2412/FuryBiss/refs/heads/main/fury/installer.sh -O - | /bin/sh',
    'INSTALL_JIHAD_SKIN': 'wget https://raw.githubusercontent.com/ahmeds200917/A.Shawky/refs/heads/main/jihad.ipk -O /tmp/jihad.ipk && opkg install /tmp/jihad.ipk',
    'INSTALL_ADULT_XXX': 'wget -q --no-check-certificate https://raw.githubusercontent.com/Belfagor2005/xxxplugin/main/installer.sh -O - | /bin/sh',
}
