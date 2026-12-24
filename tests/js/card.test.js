// Unit tests of the frontend: node --test tests/js/*.test.js
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { path, points, ticks, valueAt } from '../../custom_components/kea_roost/frontend/chart.js';
import { LISTS, visible } from '../../custom_components/kea_roost/frontend/lists.js';
import { accessPoints, newDevices, poolTone } from '../../custom_components/kea_roost/frontend/overview.js';
import { age, ipKey, until, uptime } from '../../custom_components/kea_roost/frontend/util.js';

const devices = [
  { name: 'phone', ip: '192.0.2.100', mac: '00:00:5e:00:53:01', ap: 'attic', signal: -58, online: true },
  { name: 'printer', ip: '192.0.2.9', mac: '00:00:5e:00:53:02', ap: null, signal: null, online: true },
  { name: '', ip: '192.0.2.20', mac: '00:00:5e:00:53:03', ap: null, signal: null, online: false },
];
const view = { query: '', all: true, column: 'ip', descending: false };
const ips = more => visible(LISTS.devices, devices, { ...view, ...more }).map(d => d.ip.split('.')[3]);
const now = Date.parse('2030-01-10T00:00:00Z');

test('sorts addresses by number and unnamed devices last', () => {
  assert.deepEqual(ips({}), ['9', '20', '100']);
  assert.deepEqual(ips({ descending: true }), ['100', '20', '9']);
  assert.deepEqual(ips({ column: 'name' }), ['100', '9', '20']);
  assert.deepEqual(ips({ column: 'signal' }), ['100', '9', '20']);
  const mixed = ['', '2001:db8::10', '2001:db8::9', 'fd00::/56', '192.0.2.1', '2001:db8:0:0:0:0:0:1'];
  assert.deepEqual(mixed.toSorted((a, b) => (ipKey(a) < ipKey(b) ? -1 : 1)),
    ['192.0.2.1', '2001:db8:0:0:0:0:0:1', '2001:db8::9', '2001:db8::10', 'fd00::/56', '']);
});

test('filters by state and by every word', () => {
  assert.deepEqual(ips({ all: false }), ['9', '100']);
  assert.deepEqual(ips({ query: 'ATTIC phone' }), ['100']);
  assert.deepEqual(ips({ query: 'attic printer' }), []);
  const leases = [{ ip: '192.0.2.1', active: true }, { ip: '192.0.2.2', active: false }];
  assert.equal(visible(LISTS.leases, leases, { ...view, all: false }).length, 1);
});

test('presets name columns that exist', () => {
  for (const list of Object.values(LISTS)) for (const name of list.preset) assert.ok(list.columns[name], name);
});

test('tells times', () => {
  assert.equal(age(null, now), '–');
  assert.equal(age('2030-01-09T23:59:50Z', now), 'now');
  assert.equal(age('2030-01-09T23:30:00Z', now), '30 min ago');
  assert.equal(age('2030-01-09T21:00:00Z', now), '3 h ago');
  assert.equal(age('2030-01-01T00:00:00Z', now), '9 d ago');
  assert.equal(until('2030-01-10T01:30:00Z', now), 'in 1 h');
  assert.equal(until('2030-01-09T00:00:00Z', now), 'over');
  assert.equal(uptime(90000), '25 h');
});

test('groups clients by access point, the busiest first', () => {
  const list = [['garage', -80], ['attic', -50], ['attic', -70], [null, null]].map(([ap, signal]) => ({ ap, signal }));
  assert.deepEqual(accessPoints(list), [
    { name: 'attic', total: 2, strong: 1, medium: 1, weak: 0 },
    { name: 'garage', total: 1, strong: 0, medium: 0, weak: 1 },
  ]);
});

test('lists new devices, the newest first', () => {
  const list = ['2030-01-08T00:00:00Z', '2029-06-01T00:00:00Z', null, '2030-01-09T00:00:00Z'].map(first_seen => ({ first_seen }));
  assert.deepEqual(newDevices(list, now).map(d => d.first_seen), ['2030-01-09T00:00:00Z', '2030-01-08T00:00:00Z']);
  assert.deepEqual([null, 12, 80, 97].map(poolTone), ['', '', 'warn', 'crit']);
});

test('draws counts as steps and leaves gaps', () => {
  const list = points([{ s: '3', lu: 1 }, { s: 'unavailable', lu: 2 }, { s: '5', lu: 3 }]);
  assert.deepEqual(list, [[1000, 3], [2000, null], [3000, 5]]);
  assert.deepEqual([500, 1500, 2500, 9000].map(t => valueAt(list, t)), [null, 3, null, 5]);
  assert.equal(path(list, t => t / 1000, v => v, 4000), 'M1 3H2M3 5H4');
  assert.deepEqual(ticks(43), [0, 20, 40, 60]);
  assert.deepEqual(ticks(1), [0, 1]);
});

// host names are chosen by the devices on the network
test('never builds HTML from strings', () => {
  const dir = new URL('../../custom_components/kea_roost/frontend/', import.meta.url);
  const files = readdirSync(dir);
  assert.ok(files.length >= 7);
  for (const file of files) {
    assert.doesNotMatch(readFileSync(new URL(file, dir), 'utf8'), /innerHTML|outerHTML|insertAdjacentHTML|document\.write|setHTMLUnsafe|DOMParser|\beval\b/, file);
  }
});
