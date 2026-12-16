# House-wide and local: copy to config/secrets.py on each board. OTA never changes it.
WIFI_SSID = ""
WIFI_PASSWORD = ""
MQTT_HOST = ""
MQTT_USER = ""
MQTT_PASSWORD = ""

# Where OTA updates come from: the repo's `ota` branch on GitHub...
OTA_URL = "https://raw.githubusercontent.com/<owner>/fxos/ota"
# ...or a folder on your PC while developing:  python -m http.server 8000  in the dist folder's parent
# OTA_URL = "http://192.168.1.20:8000/dist"

# Optional: boards refuse manifests not signed with this key (set the same value as the
# FXOS_OTA_KEY secret in GitHub). Worth it: the board can't check GitHub's certificate.
# OTA_KEY = ""

# Optional, private repo only: a fine-grained GitHub token with read access to its contents.
# OTA_TOKEN = ""
