"""Constants for the Instant Pot Local integration."""

from datetime import timedelta

DOMAIN = "instantpot_local"

CONF_BOOTSTRAP_KEY = "bootstrap_key"
CONF_DEVICE_ID = "pot_device_id"
CONF_PROTOCOL = "protocol"
CONF_SSID = "ssid"
CONF_ALLOW_START = "allow_start"

SCAN_INTERVAL = timedelta(seconds=15)
