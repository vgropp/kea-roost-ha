"""Client of the Kea Roost API."""

from __future__ import annotations

import json
import re
from typing import Any

import aiohttp

# Kea Roost waits up to 30 s for its ARP monitor.
TIMEOUT = aiohttp.ClientTimeout(total=45)

MAC = re.compile(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}")


class KeaRoostError(Exception):
    """Kea Roost cannot be reached or refused a request."""


class KeaRoostAuthError(KeaRoostError):
    """The API token is wrong or was deleted."""


class KeaRoostForbiddenError(KeaRoostError):
    """The API token does not open this, or Kea Roost is too old to let it."""


class KeaRoostNotFoundError(KeaRoostError):
    """What was asked for does not exist."""


def normalize_mac(text: str) -> str:
    """Return a MAC in the notation of Kea Roost, or raise ValueError."""
    mac = text.strip().lower().replace("-", ":")
    if not MAC.fullmatch(mac):
        raise ValueError(f"invalid MAC {text!r}")
    return mac


class KeaRoostClient:
    """Talks to one Kea Roost."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        """Prepare a client. The URL may hold the subpath of a reverse proxy."""
        self._session = session
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _request(self, method: str, path: str) -> Any:
        try:
            # a redirect is not followed, so that the token stays with this address
            async with self._session.request(
                method,
                f"{self._url}/api/{path}",
                headers=self._headers,
                timeout=TIMEOUT,
                allow_redirects=False,
            ) as response:
                body = await response.text()
                status = response.status
        except (TimeoutError, aiohttp.ClientError, UnicodeDecodeError) as err:
            raise KeaRoostError(
                f"Kea Roost is not reachable: {err or type(err).__name__}"
            ) from err
        if status == 204:
            return None
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if status == 200 and data is not None:
            return data
        reason = data.get("error") if isinstance(data, dict) else None
        message = str(reason or f"unexpected answer, HTTP {status}")
        if status == 401:
            raise KeaRoostAuthError(message)
        if status == 403:
            raise KeaRoostForbiddenError(message)
        if status == 404 and reason:
            raise KeaRoostNotFoundError(message)
        raise KeaRoostError(message)

    async def _get(self, path: str) -> dict[str, Any]:
        data = await self._request("GET", path)
        if not isinstance(data, dict):
            raise KeaRoostError(f"unexpected answer to {path}")
        return data

    async def meta(self) -> dict[str, Any]:
        """Return the version and what is configured."""
        data = await self._get("meta")
        if "serverName" not in data:
            raise KeaRoostError("this is not a Kea Roost")
        return data

    async def overview(self) -> dict[str, Any]:
        """Return the state of the servers, which works while Kea is down as well."""
        return await self._get("dashboard")

    async def leases(self) -> dict[str, Any]:
        """Return the IPv4 leases."""
        return await self._get("leases")

    async def leases6(self) -> dict[str, Any]:
        """Return the IPv6 leases, none without a DHCPv6 server."""
        try:
            return await self._get("dhcp6/leases")
        except KeaRoostNotFoundError:
            return {"leases": [], "warnings": []}

    async def devices(self) -> dict[str, Any]:
        """Return the devices on the network, none without a source for them."""
        try:
            return await self._get("devices")
        except KeaRoostNotFoundError:
            return {"devices": [], "warnings": []}

    async def disconnect(self, mac: str) -> None:
        """Take a WiFi client off its access point."""
        await self._request("POST", f"wifi/{normalize_mac(mac)}/disconnect")
