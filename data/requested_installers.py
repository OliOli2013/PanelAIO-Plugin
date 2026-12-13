# -*- coding: utf-8 -*-
"""Publisher source URLs; runtime routes IPKs through validation. FuryBiss uses a local package installer."""
# Verified Live Grid package. Keep URL and digest paired when changing edition.
AIOHD_NEXT_URL = 'https://github.com/OliOli2013/AIOHD-NEXT-Skin/releases/download/4.0.0/enigma2-plugin-skins-aiohd-next_4.0.0-r0_all.ipk'
AIOHD_NEXT_SHA256 = 'fd083a2b7a9d607f5f78683a7d55d06674619aa1f4e8440573f76ba9c6849cb8'

COMMANDS = {
    'INSTALL_FURY_SKIN': 'wget -q "--no-check-certificate" https://raw.githubusercontent.com/islam-2412/FuryBiss/refs/heads/main/fury/installer.sh -O - | /bin/sh',
    'INSTALL_JIHAD_SKIN': 'wget https://raw.githubusercontent.com/ahmeds200917/A.Shawky/refs/heads/main/jihad.ipk -O /tmp/jihad.ipk && opkg install /tmp/jihad.ipk',
    'INSTALL_ADULT_XXX': 'wget -q --no-check-certificate https://raw.githubusercontent.com/Belfagor2005/xxxplugin/main/installer.sh -O - | /bin/sh',
}
