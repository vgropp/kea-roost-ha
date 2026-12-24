// The page in the sidebar: an overview of Kea and the network, and the two lists.

import { CHART_STYLE, HistoryChart, points } from './chart.js';
import { LEVELS } from './lists.js';
import { NEW_DAYS, accessPoints, newDevices, poolTone } from './overview.js';
import { NOTE_STYLE, OLD_LIST, age, el, errorText, fullTime, icon, notes, uptime } from './util.js';

const REFRESH_MS = 30_000;
const HISTORY_MS = 24 * 3600_000;
// More than the card shows by itself, but without scrolling sideways on a laptop.
const PAGE_COLUMNS = {
  devices: ['name', 'ip', 'mac', 'vendor', 'ap', 'signal', 'lease', 'last_seen'],
  leases: ['name', 'ip', 'mac', 'subnet', 'ap', 'lease', 'renewed', 'expires'],
};
const TABS = { overview: 'Overview', devices: 'Devices', leases: 'Leases' };

const STYLE = `
  :host { --surface: var(--ha-card-background, var(--card-background-color, #fff)); --series-1: #2a78d6; --series-2: #eb6834;
    display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color); }
  a { color: inherit; text-decoration: none; }
  header { position: sticky; top: 0; z-index: 2; background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); border-bottom: var(--app-header-border-bottom, none); }
  .bar { display: flex; align-items: center; gap: 4px; height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box; }
  .bar h1 { flex: 1; margin: 0 8px; font-size: 20px; font-weight: 400; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar button, .bar a { all: unset; display: flex; padding: 10px; cursor: pointer; border-radius: 50%; }
  .bar [hidden] { display: none; }
  nav { display: flex; padding: 0 12px; }
  nav a { padding: 0 16px; line-height: 44px; font-weight: 500; opacity: 0.75; border-bottom: 2px solid transparent; }
  nav a[aria-current] { opacity: 1; border-bottom-color: var(--app-header-selection-bar-color, var(--app-header-text-color, #fff)); }
  :is(.bar, nav) :focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }
  main { max-width: 1400px; margin: 0 auto; padding: 16px; box-sizing: border-box; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin-bottom: 8px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap: 8px; }
  .card { min-width: 0; padding: 16px; box-sizing: border-box; background: var(--surface); border-radius: var(--ha-card-border-radius, 12px);
    border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color)); box-shadow: var(--ha-card-box-shadow, none); }
  .wide { grid-column: 1 / -1; }
  .head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 4px 16px; margin-bottom: 12px; }
  h2 { margin: 0; font-size: 16px; font-weight: 500; }
  .muted { color: var(--secondary-text-color); }
  .tile { display: flex; align-items: center; gap: 12px; padding: 12px; }
  a.tile:hover { background: color-mix(in srgb, var(--primary-text-color) 4%, var(--surface)); }
  a:focus-visible { outline: 2px solid var(--primary-color); }
  .badge { --tone: var(--primary-color); flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 50%;
    color: var(--tone); background: color-mix(in srgb, var(--tone) 18%, transparent); }
  .tile b { display: block; font-size: 22px; font-weight: 500; line-height: 1.2; }
  .rows { display: grid; gap: 14px; }
  .row { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .row > div { min-width: 0; overflow-wrap: anywhere; }
  .row > .end { flex: none; margin-left: auto; text-align: right; overflow-wrap: normal; }
  .state { display: inline-flex; align-items: center; gap: 4px; }
  .state ha-icon { --mdc-icon-size: 18px; color: var(--tone); }
  .between { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 6px; font-variant-numeric: tabular-nums; }
  .between span:first-child { min-width: 0; overflow-wrap: anywhere; }
  .meter { --tone: var(--primary-color); height: 8px; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, var(--tone) 18%, transparent); }
  /* after the badge and the meter, whose own tone they replace */
  .ok { --tone: var(--success-color, #43a047); }
  .warn { --tone: var(--warning-color, #ffa600); }
  .crit { --tone: var(--error-color, #db4437); }
  .meter div { height: 100%; border-radius: 4px; background: var(--tone); }
  .parts { display: flex; gap: 2px; height: 8px; border-radius: 4px; overflow: hidden; }
  .strong { background: var(--primary-color); }
  .medium { background: color-mix(in srgb, var(--primary-color) 66%, var(--surface)); }
  .weak { background: color-mix(in srgb, var(--primary-color) 36%, var(--surface)); }
  .legend i.box { width: 10px; height: 10px; margin-right: 6px; border-radius: 3px; }
  .more { color: var(--primary-color); }
`;

const card = (title, extra, ...content) => el('section', { class: 'card' }, el('div', { class: 'head' }, el('h2', {}, title), extra), ...content);
const badge = (name, tone = '') => el('span', { class: `badge ${tone}` }, icon(name));
const nothing = text => el('div', { class: 'muted' }, text);

export class KeaRoostPanel extends HTMLElement {
  #hass;
  #narrow = false;
  #panel;
  #base = '';
  #tab;
  #data = null;
  #error = '';
  #timer;
  #loading = false;
  #parts;
  #chart;
  #card;

  // Home Assistant sets these, and hass again on every change of a state.
  set hass(hass) {
    const first = !this.#hass;
    this.#hass = hass;
    if (this.#card) this.#card.hass = hass;
    this.#updateMenu();
    if (first) this.#start();
  }

  set narrow(narrow) {
    this.#narrow = narrow;
    this.#updateMenu();
  }

  set panel(panel) {
    if (this.#panel) return;
    this.#panel = panel;
    this.#start();
  }

  set route({ prefix, path }) {
    this.#base = prefix;
    const name = path.split('/')[1];
    this.#show(Object.hasOwn(TABS, name) ? name : 'overview');
  }

  connectedCallback() {
    this.#timer = setInterval(() => { if (!document.hidden) this.#load(); }, REFRESH_MS);
    this.#start();
  }

  disconnectedCallback() { clearInterval(this.#timer); }

  #start() {
    if (!this.#hass || !this.#panel || !this.isConnected) return;
    if (!this.#parts) this.#build();
    this.#show(this.#tab ?? 'overview');
  }

  #build() {
    const menu = el('button', { type: 'button', 'aria-label': 'Menu',
      onclick: () => this.dispatchEvent(new CustomEvent('hass-toggle-menu', { bubbles: true, composed: true })) }, icon('menu'));
    const open = el('a', { target: '_blank', rel: 'noreferrer', title: 'Open Kea Roost', 'aria-label': 'Open Kea Roost', hidden: true }, icon('open-in-new'));
    this.#parts = { menu, open, nav: el('nav'), main: el('main') };
    this.attachShadow({ mode: 'open' }).append(el('style', {}, NOTE_STYLE + CHART_STYLE + STYLE),
      el('header', {}, el('div', { class: 'bar' }, menu, el('h1', {}, this.#panel.title || 'Kea Roost'), open), this.#parts.nav), this.#parts.main);
    this.#updateMenu();
  }

  // Like the menu button of Home Assistant: only where the sidebar is not visible.
  #updateMenu() {
    if (this.#parts) this.#parts.menu.hidden = !this.#narrow && this.#hass?.dockedSidebar !== 'always_hidden';
  }

  // A link inside the page, which the back button of the browser knows as well.
  #link(tab, props, ...children) {
    const href = `${this.#base}/${tab}`;
    return el('a', { href, ...props, onclick: event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      history.pushState(null, '', href);
      window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
    } }, ...children);
  }

  #show(tab) {
    const same = tab === this.#tab && this.#parts?.main.hasChildNodes();
    this.#tab = tab;
    if (!this.#parts || same) return;
    const { nav, main } = this.#parts;
    nav.replaceChildren(...Object.entries(TABS).map(([name, label]) => this.#link(name, { 'aria-current': name === tab ? 'page' : null }, label)));
    this.#chart = undefined;
    this.#card = undefined;
    if (tab === 'overview') {
      main.replaceChildren(nothing('Loading…'));
      this.#render();
    } else {
      this.#card = document.createElement('kea-roost-card');
      this.#card.setConfig({ show: tab, show_all: tab === 'devices', hide_warnings: true, columns: PAGE_COLUMNS[tab], config_entry_id: this.#panel.config.config_entry_id });
      this.#card.hass = this.#hass;
      main.replaceChildren(this.#card);
    }
    this.#load();
  }

  async #load() {
    if (!this.#hass || !this.#panel || !this.isConnected || this.#loading) return;
    if (this.#tab !== 'overview' && this.#data) return;
    this.#loading = true;
    try {
      this.#data = await this.#hass.callWS({ type: 'kea_roost/overview', config_entry_id: this.#panel.config.config_entry_id });
      this.#error = '';
    } catch (err) {
      this.#error = errorText(err);
    } finally {
      this.#loading = false;
    }
    if (this.#data) Object.assign(this.#parts.open, { href: this.#data.url, hidden: false });
    this.#render();
    this.#loadHistory();
  }

  async #loadHistory() {
    const chart = this.#chart;
    if (!chart) return;
    const ids = [this.#data.entities.devices_online, this.#data.entities.wifi_clients];
    const end = Date.now();
    const start = end - HISTORY_MS;
    let lists = [];
    if (ids.every(Boolean)) {
      try {
        const answer = await this.#hass.callWS({ type: 'history/history_during_period', start_time: new Date(start).toISOString(), end_time: new Date(end).toISOString(),
          entity_ids: ids, minimal_response: true, no_attributes: true, significant_changes_only: false });
        lists = ids.map(id => points(answer[id]).map(([time, value]) => [Math.max(time, start), value]));
      } catch {
        // without the recorder there is no history to show
      }
    }
    chart.section.hidden = !lists.some(list => list.some(([, value]) => value !== null));
    if (!chart.section.hidden) chart.update(lists, start, end);
  }

  #render() {
    if (this.#tab !== 'overview' || !this.#parts || (!this.#data && !this.#error)) return;
    const data = this.#data;
    const problems = notes([
      ...(this.#error ? [{ severity: 'crit', message: this.#error }] : []),
      ...(data && !data.available ? [OLD_LIST] : []),
      ...(data?.outdated ? [{ severity: 'info', message: 'This Kea Roost is too old to show its servers and address pools here. Update it to see them.' }] : []),
      ...(data?.warnings ?? []),
    ]);
    if (!data) {
      this.#parts.main.replaceChildren(...problems);
      return;
    }
    if (!this.#chart) {
      this.#chart = new HistoryChart([{ label: 'Devices online' }, { label: 'WiFi clients' }]);
      this.#chart.section = card('Last 24 hours', this.#chart.legend(), this.#chart.element);
      this.#chart.section.classList.add('wide');
      this.#chart.section.hidden = true;
    }
    const now = Date.now();
    // the chart stays in the page, so that a refresh does not take the pointer off it
    const grid = this.#parts.grid ??= el('div', { class: 'grid' });
    grid.replaceChildren(this.#chart.section, ...[
      !data.outdated && this.#servers(data.servers), data.pools.length > 0 && this.#pools(data.pools),
      data.devices && this.#accessPoints(accessPoints(data.devices)), data.devices && this.#new(newDevices(data.devices, now), now),
    ].filter(Boolean));
    this.#parts.main.replaceChildren(...problems, this.#tiles(data), grid);
  }

  #tiles({ counts, servers }) {
    const up = servers.filter(s => s.online).length;
    const tone = servers.some(s => !s.online || s.severity === 'crit') ? 'crit' : servers.some(s => s.severity !== 'ok') ? 'warn' : 'ok';
    const tile = (name, mark, value, label) => {
      const content = [badge(mark, name ? '' : tone), el('span', {}, el('b', {}, value), el('span', { class: 'muted' }, label))];
      return name ? this.#link(name, { class: 'card tile' }, content) : el('div', { class: 'card tile' }, content);
    };
    return el('div', { class: 'tiles' },
      servers.length > 0 && tile('', tone === 'crit' ? 'server-network-off' : 'server-network', `${up} of ${servers.length}`, 'Kea servers up'),
      tile('leases', 'ip-network', String(counts.active_leases ?? '–'), 'Active leases'),
      tile('devices', 'devices', String(counts.devices_online ?? '–'), 'Devices online'),
      tile('devices', 'wifi', String(counts.wifi_clients ?? '–'), 'WiFi clients'));
  }

  #servers(servers) {
    return card('Kea servers', null, el('div', { class: 'rows' }, servers.map(s => {
      const tone = s.online ? s.severity : 'crit';
      const state = s.online ? s.state || 'running' : 'unreachable';
      const details = s.online ? [s.version && `Kea ${s.version}`, s.uptime && `up ${uptime(s.uptime)}`, s.active_leases !== null && `${s.active_leases} leases`].filter(Boolean).join(' · ') : '';
      return el('div', { class: 'row' }, badge(s.online ? 'server-network' : 'server-network-off', tone),
        el('div', {}, el('div', {}, s.name, s.ipv6 && el('span', { class: 'muted' }, ' IPv6')), el('div', { class: 'muted' }, details)),
        el('div', { class: 'end' },
          el('div', { class: `state ${tone}` }, icon(tone === 'ok' ? 'check-circle' : tone === 'crit' ? 'close-circle' : 'alert'), state),
          s.differences > 0 && el('div', { class: 'muted' }, `${s.differences} entries differ`)));
    })));
  }

  #pools(pools) {
    return card('Address pools', null, el('div', { class: 'rows' }, pools.map(({ subnet, assigned, total, percent }) => {
      const share = percent === null ? '–' : `${percent < 1 && percent > 0 ? '< 1' : Math.round(percent)} %`;
      const of = assigned === null || total === null ? '' : total.length > 9 ? `${assigned} in use · ` : `${assigned} of ${total} · `;
      const tone = poolTone(percent);
      return el('div', {}, el('div', { class: 'between' }, el('span', {}, subnet),
        el('span', { class: `state ${tone}` }, tone && icon('alert'), of + share)),
      el('div', { class: `meter ${tone}`, role: 'meter', 'aria-label': `Usage of ${subnet}`, 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(percent ?? 0) },
        el('div', { style: { width: `${Math.min(100, percent ?? 0)}%` } })));
    })));
  }

  #accessPoints(list) {
    const most = Math.max(...list.map(ap => ap.total));
    const levels = Object.entries(LEVELS);
    const legend = el('div', { class: 'legend' }, levels.map(([name, { label }]) => el('span', {}, el('i', { class: `box ${name}` }), label)));
    return card('Clients per access point', list.length > 0 && legend, list.length ? el('div', { class: 'rows' }, list.map(ap => {
      const parts = levels.filter(([name]) => ap[name]);
      const text = parts.map(([name, { label }]) => `${ap[name]} ${label.toLowerCase()}`).join(', ');
      return el('div', { title: text }, el('div', { class: 'between' }, el('span', {}, ap.name), el('span', {}, String(ap.total))),
        el('div', { class: 'parts', role: 'img', 'aria-label': `${ap.name}: ${text}`, style: { width: `${100 * ap.total / most}%` } },
          parts.map(([name]) => el('div', { class: name, style: { flex: String(ap[name]) } }))));
    })) : nothing('No WiFi clients'));
  }

  #new(devices, now) {
    return card('New devices', this.#link('devices', { class: 'more' }, 'All devices'), devices.length ? el('div', { class: 'rows' }, devices.map(d => el('div', { class: 'row' },
      badge(d.ap ? 'wifi' : 'lan-connect'), el('div', {}, el('div', {}, d.name || d.mac), el('div', { class: 'muted' }, [d.ip, d.vendor].filter(Boolean).join(' · '))),
      el('div', { class: 'end muted', title: fullTime(d.first_seen) }, age(d.first_seen, now))))) : nothing(`None in the last ${NEW_DAYS} days`));
  }
}
