"""What all entities of Kea Roost share."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.const import CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KeaRoostConfigEntry, KeaRoostCoordinator, KeaRoostData, Row


class KeaRoostEntity(CoordinatorEntity[KeaRoostCoordinator]):
    """An entity of one Kea Roost."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KeaRoostCoordinator, key: str) -> None:
        """Tie the entity to its Kea Roost."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Kea Roost",
            entry_type=DeviceEntryType.SERVICE,
            sw_version=coordinator.data.version,
            configuration_url=entry.data[CONF_URL],
        )


def label(name: str, row: Row) -> str:
    """Return a name that tells a DHCPv6 server from the DHCPv4 server next to it."""
    return f"{name} (IPv6)" if row["ipv6"] else name


@callback
def add_as_found(
    entry: KeaRoostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    keys: Callable[[KeaRoostData], Iterable[str]],
    create: Callable[[KeaRoostCoordinator, str], Entity],
) -> None:
    """Add an entity for each key, also for those a later poll finds."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = [key for key in keys(coordinator.data) if key not in known]
        known.update(new)
        async_add_entities(create(coordinator, key) for key in new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))
