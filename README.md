# Kea Roost for Home Assistant

Shows your DHCP servers and the devices on your network in Home Assistant: whether Kea
runs, how full its address pools are, who has a lease, and which access point a device is
connected to. It can also disconnect a WiFi client.

The data comes from [Kea Roost](https://github.com/vgropp/kea-roost), a web interface for
the Kea DHCP server. Kea Roost and what it reads from keep running where they are; Home
Assistant only asks its API.

![Overview with Kea servers, address pools, access points and new devices](docs/page.png)

## Requirements

- Home Assistant 2026.12 or later.
- A Kea Roost with [API tokens](https://github.com/vgropp/kea-roost/blob/main/docs/api.md)
  that Home Assistant can reach without another login page in front of it.
- For access points and signal, Kea Roost needs its
  [openwrt-ap-dashboard connection](https://github.com/vgropp/kea-roost/blob/main/docs/devices.md).
  Without it, you still see servers, pools and leases.

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open Kea Roost in the Marketplace of your Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=vgropp&repository=kea-roost-ha&category=integration)
<!-- ha-marketplace:exclude-end -->

1. Open Kea Roost in the Marketplace with the button above and install it. Or copy
   `custom_components/kea_roost` to `custom_components` in your configuration folder.
2. Restart Home Assistant.
3. In Kea Roost, create an API token on the Settings page. The scope `read` is enough to
   show devices; choose `disconnect` if Home Assistant may disconnect WiFi clients.
4. In Home Assistant, open Settings > Devices & services > Add integration > Kea Roost.
   Enter the URL, with the subpath if there is one, and the token.

To change the URL or the token later, use Reconfigure in the menu of the integration. If
the token is deleted, Home Assistant asks for a new one.

## Page in the sidebar

Open the integration, choose Configure and switch on Show in the sidebar. The page has
three tabs:

- **Overview:** warnings, the state of every Kea server, how full the address pools are,
  the devices of the last 24 hours, the clients of each access point by signal, and
  devices that are new on the network.
- **Devices:** everything on the network, with a button to disconnect WiFi clients.
- **Leases:** all IPv4 and IPv6 leases.

![Leases of both families in one list](docs/leases.png)

The colors follow your theme, light or dark. The last 24 hours come from the history that
Home Assistant records. Parts without data, such as access points without
openwrt-ap-dashboard, stay empty.

**Only administrators see the page and the lists.** They show who is at home, so other
users get a message instead. The entities below are visible to every user, with the names of
your servers and subnets.

## Card

The card shows one of the lists on a dashboard of your own. It registers itself: add it
from the card picker, or as YAML:

```yaml
type: custom:kea-roost-card
title: Network
```

![Card with the clients of one access point](docs/card.png)

| Option | Default | Meaning |
|---|---|---|
| `title` | none | Heading of the card |
| `show` | `devices` | The list: `devices` or `leases` |
| `show_all` | `false` | Also list offline devices or expired leases at first |
| `columns` | see below | Columns in their order |
| `config_entry_id` | the first one | Which Kea Roost to show, if you have several |

| List | Columns, those shown by default in bold |
|---|---|
| `devices` | **`name`**, **`ip`**, `mac`, `vendor`, **`ap`**, `network`, **`signal`**, **`lease`**, `first_seen`, **`last_seen`** |
| `leases` | **`name`**, **`ip`**, **`mac`**, `vendor`, `subnet`, `ap`, **`lease`**, **`renewed`**, **`expires`** |

The first column sorts the list; click a heading to sort by another. A device counts as
online if it is connected to an access point or was seen within the last 15 minutes.

## Entities

| Entity | Meaning |
|---|---|
| Server ..., one per Kea server | On while the server answers |
| Problem | On while Kea Roost warns, for example of a nearly full pool or of servers that differ |
| Pool usage ..., one per subnet | Used share of the address pools |
| Active leases | IPv4 leases that have not expired |
| WiFi clients | Devices connected to an access point |
| Devices online | Devices online as described above |

They are updated every 30 seconds and hold only numbers and states; names of devices do
not get into the history. If Kea Roost cannot read something, its entities are unavailable
instead of showing a wrong number.

For example, a message when a Kea server fails:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.kea_roost_server_primary
    to: "off"
    for: "00:02:00"
actions:
  - action: notify.notify
    data:
      message: The Kea server "primary" does not answer.
```

## Disconnecting WiFi clients

The Disconnect button in the list of devices asks once more before it acts. For automations there is
an action, which only administrators may call by hand:

```yaml
action: kea_roost.disconnect
data:
  mac: 00:00:5e:00:53:01
```

This takes the device off its access point once. It is not blocked, and most devices
reconnect within seconds. It needs all of these:

- an API token with the scope `disconnect`,
- a Kea Roost that may disconnect clients, see
  [its documentation](https://github.com/vgropp/kea-roost/blob/main/docs/devices.md#disconnecting-wifi-clients).

Otherwise the button is missing.

## Limits

- The list of devices and the counts are about IPv4; IPv6 is in the leases and pools.
- WiFi clients without a known IP address, or with one outside the subnets of Kea, are
  not listed.

## Security

The token is stored in the configuration of Home Assistant, as with other integrations,
so it is also in its backups. Use an HTTPS URL, and delete the token in Kea Roost if it
may have leaked.

## Development

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python -m pytest
node --test tests/js/*.test.js
```

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org), and
the release notes come from them. For a release, raise `version` in
`custom_components/kea_roost/manifest.json`. Once the checks on `main` have passed, a draft
release for that version is ready; publishing it creates the tag.

## License

See [LICENSE](LICENSE).
