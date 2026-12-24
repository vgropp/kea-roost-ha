"""Constants of the Kea Roost integration."""

from datetime import timedelta

DOMAIN = "kea_roost"

UPDATE_INTERVAL = timedelta(seconds=30)
# The same window Kea Roost calls "current" on its devices page.
ONLINE_WINDOW = timedelta(minutes=15)

# The version goes in between, so that browsers never mix files of two versions.
FRONTEND_URL = f"/{DOMAIN}/{{version}}"
FRONTEND_FILE = "kea-roost.js"

# Names of the counts in KeaRoostData and of their sensors.
COUNTS = ("active_leases", "wifi_clients", "devices_online")

CONF_SIDEBAR = "sidebar"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_MAC = "mac"
SERVICE_DISCONNECT = "disconnect"
