"""Polls Kea Roost and brings its answers into the form Home Assistant shows."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    KeaRoostAuthError,
    KeaRoostClient,
    KeaRoostError,
    KeaRoostForbiddenError,
)
from .const import DOMAIN, ONLINE_WINDOW, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type KeaRoostConfigEntry = ConfigEntry[KeaRoostCoordinator]
type Row = dict[str, Any]


@dataclass
class KeaRoostData:
    """What one poll found. Counts and lists are None if their source did not answer."""

    version: str
    can_disconnect: bool
    # Kea Roost is too old to tell API tokens how its servers are
    outdated: bool = False
    active_leases: int | None = None
    wifi_clients: int | None = None
    devices_online: int | None = None
    # by a key that stays the same for the same server or subnet
    servers: dict[str, Row] = field(default_factory=dict)
    pools: dict[str, Row] = field(default_factory=dict)
    devices: list[Row] | None = None
    leases: list[Row] | None = None
    warnings: list[Row] = field(default_factory=list)

    @property
    def problem(self) -> bool:
        """Tell whether Kea Roost warns of anything."""
        return any(w.get("severity") in ("warn", "crit") for w in self.warnings)


def _row(source: Row, lease: Row | None) -> Row:
    """Return the fields a device and a lease share, in the form the card shows."""
    wifi = source.get("wifi") or {}
    if not wifi.get("connected"):
        # the access points still list clients that left
        wifi = {}
    reservation = source.get("reservation") or {}
    return {
        "name": reservation.get("hostname") or source.get("hostname") or "",
        "ip": source.get("ipAddress") or "",
        "mac": source.get("hwAddress") or "",
        "vendor": source.get("vendor") or "",
        "ap": wifi.get("accessPoint"),
        "network": wifi.get("interface"),
        "signal": wifi.get("signal"),
        "lease": lease.get("state") if lease else None,
        "expires": lease.get("expires") if lease else None,
        "reserved": bool(reservation),
        "conflict": reservation.get("conflict") or None,
    }


def _is_recent(text: str | None, now: datetime) -> bool:
    seen = dt_util.parse_datetime(text) if text else None
    return seen is not None and now - seen <= ONLINE_WINDOW


def join_devices(devices: list[Row], leases: list[Row], now: datetime) -> list[Row]:
    """List every device once, and active leases of devices nobody has seen."""
    rows = []
    by_mac = {}
    known_ips = set()
    for device in devices:
        row = _row(device, device.get("lease"))
        row["first_seen"] = device.get("firstSeen")
        row["last_seen"] = device.get("lastSeen")
        row["online"] = row["ap"] is not None or _is_recent(row["last_seen"], now)
        rows.append(row)
        known_ips.add(row["ip"])
        if row["mac"]:
            by_mac[row["mac"].lower()] = row
    for lease in leases:
        if not lease.get("active") or lease.get("ipAddress") in known_ips:
            continue
        if known := by_mac.get((lease.get("hwAddress") or "").lower()):
            # the device was last seen under another address
            if known["lease"] is None:
                known["lease"], known["expires"] = lease["state"], lease.get("expires")
            continue
        row = _row(lease, lease)
        row["first_seen"] = row["last_seen"] = None
        row["online"] = row["ap"] is not None
        rows.append(row)
    return rows


def _lease_row(lease: Row, *, ipv6: bool) -> Row:
    row = _row(lease, lease)
    row.update(
        ipv6=ipv6,
        active=bool(lease.get("active")),
        subnet=lease.get("subnet") or "",
        renewed=lease.get("started"),
    )
    if ipv6:
        # "reserved" is the name of the IPv6 reservation, "device" the IPv4 one
        device = lease.get("device") or {}
        row["name"] = lease.get("reserved") or device.get("hostname") or row["name"]
        row["reserved"] = lease.get("reserved") is not None
        row["ip"] = lease.get("address") or ""
        if lease.get("prefix"):
            row["ip"] += f"/{lease.get('prefixLen')}"
    return row


def server_rows(overview: Row, name: str) -> dict[str, Row]:
    """Return the Kea servers by key. Kea Roost lists them only if there are several.

    The name is the configured one. The overview has the name of the server that stands
    in while the configured one is down.
    """
    main = overview.get("server") or {}
    sources = list(overview.get("servers") or [])
    if not sources:
        single = {**main, "activeLeases": overview.get("activeLeases")}
        if ha := overview.get("ha"):
            local = (ha[0].get("ha-servers") or {}).get("local") or {}
            single.update(haState=local.get("state"), severity=ha[0].get("severity"))
        sources.append(single)
    if servers6 := overview.get("servers6"):
        sources.extend(servers6)
    elif single6 := overview.get("dhcp6"):
        sources.append({**single6, "name": name, "ipv6": True})
    rows = {}
    for source in sources:
        ipv6 = bool(source.get("ipv6"))
        online = bool(source.get("reachable"))
        name = source.get("name") or "Kea"
        rows[f"server_{'v6' if ipv6 else 'v4'}_{name}"] = {
            "name": name,
            "ipv6": ipv6,
            "role": source.get("role") or None,
            "online": online,
            "state": source.get("haState") or None,
            "severity": source.get("severity") or ("ok" if online else "crit"),
            "version": source.get("version") or None,
            "uptime": source.get("uptime") or None,
            "active_leases": source.get("activeLeases"),
            "differences": source.get("differences"),
        }
    return rows


def pool_rows(overview: Row) -> dict[str, Row]:
    """Return how full the address pools of the subnets are, by key."""
    return {
        f"pool_{subnet['subnet']}": {
            "subnet": subnet["subnet"],
            "assigned": subnet.get("assigned"),
            # the pools of IPv6 are too large for a number in JavaScript
            "total": None if subnet.get("total") is None else str(subnet["total"]),
            "percent": subnet.get("percent"),
        }
        for name in ("subnets", "subnets6")
        for subnet in overview.get(name) or []
    }


class KeaRoostCoordinator(DataUpdateCoordinator[KeaRoostData]):
    """Keeps the data of one Kea Roost up to date."""

    config_entry: KeaRoostConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: KeaRoostConfigEntry, client: KeaRoostClient
    ) -> None:
        """Prepare the polling."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> KeaRoostData:
        try:
            return await self._poll()
        except KeaRoostAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KeaRoostError as err:
            raise UpdateFailed(str(err)) from err

    async def _poll(self) -> KeaRoostData:
        """Ask for everything at once.

        The overview answers while Kea is down. Then the lists may fail: that is what
        there is to show, and no reason to lose all entities.
        """
        client = self.client
        lists: dict[str, Row | None] = {}
        errors: dict[str, KeaRoostError] = {}

        async def ask(what: str, answer: Any) -> None:
            try:
                lists[what] = await answer
            except KeaRoostAuthError:
                raise
            except KeaRoostError as err:
                lists[what] = None
                errors[what] = err

        async def overview_or_none() -> Row | None:
            try:
                return await client.overview()
            except KeaRoostForbiddenError:
                return None

        meta, overview, *_ = await asyncio.gather(
            client.meta(),
            overview_or_none(),
            ask("Devices", client.devices()),
            ask("Leases", client.leases()),
            ask("IPv6 leases", client.leases6()),
        )
        outdated = overview is None
        if outdated:
            # nothing else tells why a list is missing
            for what in ("Devices", "Leases"):
                if what in errors:
                    raise errors[what]
            # it does not open the IPv6 leases either
            errors.clear()
            overview = {}

        warnings: list[Row] = [
            {"severity": "warn", "message": f"{what}: {err}"}
            for what, err in errors.items()
        ]
        for source in (overview, *lists.values()):
            for warning in (source or {}).get("warnings") or []:
                if warning not in warnings:
                    warnings.append(warning)
        # what is down comes first, and then what is missing because of it
        warnings.sort(key=lambda warning: warning.get("severity") != "crit")
        data = KeaRoostData(
            version=str(meta.get("version", "")),
            can_disconnect=bool(meta.get("disconnect")),
            outdated=outdated,
            servers={}
            if outdated
            else server_rows(overview, meta.get("serverName") or ""),
            pools=pool_rows(overview),
            warnings=warnings,
        )
        leases: list[Row] = []
        if lists["Leases"] is not None:
            leases = lists["Leases"].get("leases") or []
            leases6 = (lists["IPv6 leases"] or {}).get("leases") or []
            data.active_leases = sum(bool(lease.get("active")) for lease in leases)
            data.leases = [
                *(_lease_row(lease, ipv6=False) for lease in leases),
                *(_lease_row(lease, ipv6=True) for lease in leases6),
            ]
        if lists["Devices"] is not None:
            data.devices = join_devices(
                lists["Devices"].get("devices") or [], leases, dt_util.utcnow()
            )
            data.wifi_clients = sum(row["ap"] is not None for row in data.devices)
            data.devices_online = sum(row["online"] for row in data.devices)
        return data
