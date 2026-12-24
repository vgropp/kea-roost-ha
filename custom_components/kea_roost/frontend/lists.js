// The two lists of the card: which columns they have, and how they sort and filter.

import { age, el, fullTime, icon, ipKey, until } from './util.js';

const text = name => d => (d[name] || '\uffff').toLowerCase();
const newest = name => d => -(Date.parse(d[name]) || 0);

function signalBars(signal) {
  const level = signalLevel(signal);
  return el('span', { class: 'signal', title: LEVELS[level].label }, icon(LEVELS[level].icon), `${signal} dBm`);
}

/** How well an access point hears a client. */
export const LEVELS = {
  strong: { label: 'Strong', icon: 'wifi-strength-4' },
  medium: { label: 'Medium', icon: 'wifi-strength-3' },
  weak: { label: 'Weak', icon: 'wifi-strength-1' },
};
export const signalLevel = signal => (signal >= -60 ? 'strong' : signal >= -75 ? 'medium' : 'weak');

const COLUMNS = {
  name: { label: 'Name', sort: text('name'), class: 'name',
    cell: d => [d.name || d.mac || '–', d.conflict ? icon('alert-outline', { class: 'conflict', title: d.conflict }) : null] },
  ip: { label: 'IP', sort: d => ipKey(d.ip) },
  mac: { label: 'MAC', sort: d => d.mac },
  vendor: { label: 'Vendor', sort: text('vendor'), class: 'vendor' },
  subnet: { label: 'Subnet', sort: d => ipKey(d.subnet) },
  ap: { label: 'Access point', sort: text('ap') },
  network: { label: 'Network', sort: text('network') },
  signal: { label: 'Signal', sort: d => -(d.signal ?? -999), cell: d => (d.signal === null ? '–' : signalBars(d.signal)) },
  lease: { label: 'Lease', sort: text('lease'), title: d => (d.expires ? `Until ${fullTime(d.expires)}` : ''),
    cell: d => [d.lease, d.reserved && 'reserved'].filter(Boolean).join(', ') || '–' },
  renewed: { label: 'Renewed', sort: newest('renewed'), title: d => fullTime(d.renewed), cell: (d, now) => age(d.renewed, now) },
  expires: { label: 'Expires', sort: d => Date.parse(d.expires) || Infinity, title: d => fullTime(d.expires), cell: (d, now) => until(d.expires, now) },
  first_seen: { label: 'First seen', sort: newest('first_seen'), title: d => fullTime(d.first_seen), cell: (d, now) => age(d.first_seen, now) },
  last_seen: { label: 'Last seen', sort: newest('last_seen'), title: d => fullTime(d.last_seen), cell: (d, now) => age(d.last_seen, now) },
};
const pick = names => Object.fromEntries(names.map(name => [name, COLUMNS[name]]));

export const LISTS = {
  devices: {
    title: 'Devices', current: 'online', others: 'Offline', none: 'No devices',
    columns: pick(['name', 'ip', 'mac', 'vendor', 'ap', 'network', 'signal', 'lease', 'first_seen', 'last_seen']),
    preset: ['name', 'ip', 'ap', 'signal', 'lease', 'last_seen'],
  },
  leases: {
    title: 'Leases', current: 'active', others: 'Expired', none: 'No leases',
    columns: pick(['name', 'ip', 'mac', 'vendor', 'subnet', 'ap', 'lease', 'renewed', 'expires']),
    preset: ['name', 'ip', 'mac', 'lease', 'renewed', 'expires'],
  },
};

const SEARCHED = ['name', 'ip', 'mac', 'vendor', 'ap', 'network', 'subnet'];

/** The rows to show: filtered by the search and sorted by a column. */
export function visible(list, rows, { query, all, column, descending }) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const key = list.columns[column].sort;
  const compare = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return rows
    .filter(d => (all || d[list.current]) && words.every(word => SEARCHED.some(name => (d[name] || '').toLowerCase().includes(word))))
    .sort((a, b) => (descending ? -1 : 1) * compare(key(a), key(b)) || compare(ipKey(a.ip), ipKey(b.ip)));
}
