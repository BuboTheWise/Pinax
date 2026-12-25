// Zero-cloud provisioning contract (SPEC.md §5).
// No vendor app, account, or internet. Two local paths:
//   1. USB-C serial: one line "PINAX_SET_CONFIG {json}\n" from tools/pinax-provision.py.
//      Reply: "PINAX_OK\n" or "PINAX_ERR <reason>\n".
//   2. Local AP "Pinax-Setup" serving a setup page at http://192.168.4.1.
// Configuration is stored in NVS namespace "pinax_cfg". Secrets are never echoed.
#pragma once

#include <cstddef>

namespace pinax::provision {

constexpr const char* SERIAL_SET_CONFIG = "PINAX_SET_CONFIG ";
constexpr const char* SERIAL_GET_STATUS = "PINAX_GET_STATUS";
constexpr const char* SERIAL_OK = "PINAX_OK";
constexpr const char* SERIAL_ERR = "PINAX_ERR";
constexpr const char* SETUP_AP_SSID = "Pinax-Setup";
constexpr const char* SETUP_AP_URL = "http://192.168.4.1";
constexpr const char* NVS_NAMESPACE = "pinax_cfg";

// JSON fields: ssid (required), password, hermes_url (required, http:// or https://),
// api_url, device_name, timezone.
struct Config {
    char ssid[33];
    char password[65];
    char hermes_url[128];
    char api_url[128];
    char device_name[33];
    char timezone[48];
};

// Parses and validates a JSON object. Returns false and writes a short reason.
bool parse_config_json(const char* json, size_t len, Config* out, char* reason, size_t reason_len);
bool load_config(Config* out);
bool save_config(const Config& cfg);
// Handles one serial line; writes the reply line.
void handle_serial_line(const char* line, char* reply, size_t reply_len);
void start_setup_ap();
void stop_setup_ap();

}  // namespace pinax::provision
