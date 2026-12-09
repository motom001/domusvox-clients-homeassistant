"""Constants of the DomusVox integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "domusvox"
MANUFACTURER: Final = "DomusVox"

CONF_HOME: Final = "home"
CONF_KEY: Final = "key"
CONF_CODE: Final = "code"

# DomusVox recognises its own entities by this prefix (#535), so it never
# imports them back as devices.
UNIQUE_ID_PREFIX: Final = "domusvox-"

# The stream sends a keep-alive every 25 s; nothing for this long means it is gone.
STALE_SECONDS: Final = 90
RETRY_FIRST_SECONDS: Final = 1
RETRY_MAX_SECONDS: Final = 60
REQUEST_TIMEOUT: Final = 15
