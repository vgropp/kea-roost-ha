// What the overview works out from the devices and pools.

import { signalLevel } from './lists.js';

export const NEW_DAYS = 7;
const NEW_COUNT = 6;

/** Clients per access point by how well it hears them, the busiest first. */
export function accessPoints(devices) {
  const byName = new Map();
  for (const { ap, signal } of devices) {
    if (!ap) continue;
    if (!byName.has(ap)) byName.set(ap, { name: ap, total: 0, strong: 0, medium: 0, weak: 0 });
    const row = byName.get(ap);
    row.total += 1;
    row[signalLevel(signal)] += 1;
  }
  return [...byName.values()].sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
}

/** Devices the network saw for the first time in the last days, the newest first. */
export function newDevices(devices, now) {
  const since = now - NEW_DAYS * 24 * 3600_000;
  return devices.filter(d => Date.parse(d.first_seen) > since).sort((a, b) => Date.parse(b.first_seen) - Date.parse(a.first_seen)).slice(0, NEW_COUNT);
}

export const poolTone = percent => (percent >= 95 ? 'crit' : percent >= 80 ? 'warn' : '');
