"""Counts of Kea Roost and how full the address pools are."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import COUNTS
from .coordinator import KeaRoostConfigEntry, KeaRoostCoordinator
from .entity import KeaRoostEntity, add_as_found


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KeaRoostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of an entry."""
    async_add_entities(KeaRoostCount(entry.runtime_data, key) for key in COUNTS)
    add_as_found(entry, async_add_entities, lambda data: data.pools, KeaRoostPoolUsage)


class KeaRoostNumber(KeaRoostEntity, SensorEntity):
    """A number that is missing while its source does not answer."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self) -> bool:
        """Tell whether there is a number."""
        return super().available and self.native_value is not None


class KeaRoostCount(KeaRoostNumber):
    """One count."""

    def __init__(self, coordinator: KeaRoostCoordinator, key: str) -> None:
        """Show the count of this name."""
        super().__init__(coordinator, key)
        self._key = key
        self._attr_translation_key = key

    @property
    def native_value(self) -> int | None:
        """Return the count."""
        return getattr(self.coordinator.data, self._key)


class KeaRoostPoolUsage(KeaRoostNumber):
    """How much of the pools of a subnet is in use."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0
    _attr_translation_key = "pool_usage"

    def __init__(self, coordinator: KeaRoostCoordinator, key: str) -> None:
        """Show the subnet of this key."""
        super().__init__(coordinator, key)
        self._key = key
        subnet = coordinator.data.pools[key]["subnet"]
        self._attr_translation_placeholders = {"subnet": subnet}

    @property
    def native_value(self) -> float | None:
        """Return the share of the addresses in use."""
        return self.coordinator.data.pools.get(self._key, {}).get("percent")
