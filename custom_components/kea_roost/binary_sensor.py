"""Whether the Kea servers answer and whether anything needs attention."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KeaRoostConfigEntry, KeaRoostCoordinator
from .entity import KeaRoostEntity, add_as_found, label


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KeaRoostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors of an entry."""
    async_add_entities([KeaRoostProblem(entry.runtime_data, "problem")])
    add_as_found(entry, async_add_entities, lambda data: data.servers, KeaRoostServer)


class KeaRoostProblem(KeaRoostEntity, BinarySensorEntity):
    """On while Kea Roost warns. What it warns of is only for administrators."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def available(self) -> bool:
        """Tell whether Kea Roost lets the token see how its servers are."""
        return super().available and not self.coordinator.data.outdated

    @property
    def is_on(self) -> bool:
        """Tell whether there is a warning."""
        return self.coordinator.data.problem


class KeaRoostServer(KeaRoostEntity, BinarySensorEntity):
    """On while a Kea server answers."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "server"

    def __init__(self, coordinator: KeaRoostCoordinator, key: str) -> None:
        """Show the server of this key."""
        super().__init__(coordinator, key)
        self._key = key
        row = coordinator.data.servers[key]
        self._attr_translation_placeholders = {"name": label(row["name"], row)}

    @property
    def available(self) -> bool:
        """Tell whether Kea Roost still knows this server."""
        return super().available and self._key in self.coordinator.data.servers

    @property
    def is_on(self) -> bool:
        """Tell whether the server answers."""
        return self.coordinator.data.servers.get(self._key, {}).get("online", False)
