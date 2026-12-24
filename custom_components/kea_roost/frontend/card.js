// Lovelace card of the Kea Roost integration: a table of the devices or the leases.

import { LISTS, visible } from './lists.js';
import { NOTE_STYLE, NO_LIST, OLD_LIST, el, errorText, icon, notes } from './util.js';

const REFRESH_MS = 15_000;
const CONFIRM_MS = 5_000;

const STYLE = `
  ha-card { display: block; overflow: hidden; background: var(--ha-card-background, var(--card-background-color, #fff)); }
  .content { padding: 0 16px 16px; }
  .content.untitled { padding-top: 16px; }
  .tools { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; margin-bottom: 8px; }
  .search { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 160px; padding: 0 12px; border-radius: 20px;
    color: var(--secondary-text-color); background: var(--secondary-background-color); }
  .search:focus-within { outline: 2px solid var(--primary-color); }
  .search ha-icon { --mdc-icon-size: 20px; }
  .search input { flex: 1; min-width: 0; height: 40px; font: inherit; color: var(--primary-text-color); background: none; border: 0; outline: 0; }
  .tools label { display: flex; gap: 6px; align-items: center; cursor: pointer; }
  .tools input[type=checkbox] { accent-color: var(--primary-color); width: 16px; height: 16px; }
  .muted, .count { color: var(--secondary-text-color); }
  .scroll { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
  th, td { text-align: left; padding: 6px 16px 6px 0; height: 32px; white-space: nowrap; border-bottom: 1px solid var(--divider-color); }
  tbody tr:last-child td { border-bottom: 0; }
  th button { all: unset; display: inline-flex; align-items: center; cursor: pointer; font-weight: 500; color: var(--secondary-text-color); }
  th button:focus-visible { outline: 2px solid var(--primary-color); }
  th ha-icon { --mdc-icon-size: 16px; }
  td.name { white-space: normal; overflow-wrap: anywhere; min-width: 110px; font-weight: 500; }
  td.vendor { max-width: 180px; overflow: hidden; text-overflow: ellipsis; }
  tr.past td { color: var(--secondary-text-color); font-weight: 400; }
  .signal { display: inline-flex; gap: 6px; align-items: center; }
  .signal ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
  .conflict { --mdc-icon-size: 18px; margin-left: 4px; color: var(--warning-color); }
  /* stays in view when the table is wider than the card */
  .action { position: sticky; right: 0; padding: 0 0 0 8px; text-align: right;
    background: var(--ha-card-background, var(--card-background-color, #fff)); }
  .action button { font: inherit; font-weight: 500; cursor: pointer; padding: 6px 12px; border: 0; border-radius: 16px;
    background: color-mix(in srgb, var(--primary-color) 12%, transparent); color: var(--primary-color); }
  .action button:focus-visible { outline: 2px solid var(--primary-color); }
  .action button.sure { background: var(--error-color); color: var(--text-primary-color, #fff); }
  .action button:disabled { opacity: 0.5; cursor: default; }
`;

export class KeaRoostCard extends HTMLElement {
  #hass;
  #config;
  #list;
  #data = null;
  #error = '';
  #actionError = '';
  #view;
  #confirm = '';
  #busy = '';
  #timer;
  #confirmTimer;
  #loading = false;
  #parts;

  static getStubConfig() { return { title: 'Network' }; }

  static getConfigForm() {
    const labels = new Map(Object.values(LISTS).flatMap(list => Object.entries(list.columns).map(([value, { label }]) => [value, label])));
    return {
      schema: [
        { name: 'title', selector: { text: {} } },
        { name: 'show', selector: { select: { mode: 'dropdown', options: Object.entries(LISTS).map(([value, { title }]) => ({ value, label: title })) } } },
        { name: 'show_all', selector: { boolean: {} } },
        { name: 'columns', selector: { select: { multiple: true, options: [...labels].map(([value, label]) => ({ value, label })) } } },
        { name: 'config_entry_id', selector: { config_entry: { integration: 'kea_roost' } } },
      ],
      computeLabel: field => ({
        title: 'Title', show: 'List', show_all: 'Also show offline devices or expired leases', columns: 'Columns', config_entry_id: 'Kea Roost, if there are several',
      })[field.name],
    };
  }

  setConfig(config) {
    const list = LISTS[config.show ?? 'devices'];
    if (!list) throw new Error(`show must be one of: ${Object.keys(LISTS).join(', ')}`);
    // the editor offers the columns of both lists
    const known = (config.columns ?? []).filter(name => Object.values(LISTS).some(({ columns }) => Object.hasOwn(columns, name)));
    if (known.length !== (config.columns ?? []).length) throw new Error(`Unknown columns: ${config.columns.filter(name => !known.includes(name)).join(', ')}`);
    const chosen = known.filter(name => Object.hasOwn(list.columns, name));
    const columns = chosen.length ? chosen : list.preset;
    this.#list = list;
    this.#config = { ...config, columns };
    this.#view = { query: this.#view?.query ?? '', all: !!config.show_all, column: columns[0], descending: false };
    this.#data = null;
    this.#parts = undefined;
    if (this.isConnected) this.#load();
  }

  set hass(hass) {
    const first = !this.#hass;
    this.#hass = hass;
    if (first && this.isConnected) this.#load();
  }

  connectedCallback() {
    this.#timer = setInterval(() => { if (!document.hidden) this.#load(); }, REFRESH_MS);
    this.#load();
  }

  disconnectedCallback() {
    clearInterval(this.#timer);
    clearTimeout(this.#confirmTimer);
    this.#confirm = '';
  }

  getCardSize() { return 8; }

  getGridOptions() { return { columns: 'full', min_columns: 6 }; }

  async #load() {
    if (!this.#hass || !this.#config || this.#loading) return;
    this.#loading = true;
    const config = this.#config;
    try {
      const data = await this.#hass.callWS({ type: `kea_roost/${config.show ?? 'devices'}`, ...(config.config_entry_id && { config_entry_id: config.config_entry_id }) });
      if (config === this.#config) [this.#data, this.#error] = [data, ''];
    } catch (err) {
      this.#error = errorText(err);
    } finally {
      this.#loading = false;
    }
    if (config !== this.#config) this.#load();
    else this.#render();
  }

  // The first click asks, the second one within a few seconds disconnects.
  async #disconnect(device) {
    clearTimeout(this.#confirmTimer);
    if (this.#confirm !== device.mac) {
      this.#confirm = device.mac;
      this.#confirmTimer = setTimeout(() => { this.#confirm = ''; this.#render(); }, CONFIRM_MS);
      this.#render();
      return;
    }
    this.#confirm = '';
    this.#busy = device.mac;
    this.#actionError = '';
    this.#render();
    try {
      await this.#hass.callService('kea_roost', 'disconnect', { mac: device.mac, config_entry_id: this.#data.config_entry_id }, undefined, false);
    } catch (err) {
      this.#actionError = err?.message || `Could not disconnect ${device.name || device.mac}`;
    }
    this.#busy = '';
    this.#render();
    this.#load();
  }

  #build() {
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    const search = el('input', { type: 'search', placeholder: 'Search', 'aria-label': `Search ${this.#list.title.toLowerCase()}`, value: this.#view.query,
      oninput: () => { this.#view.query = search.value; this.#render(); } });
    const all = el('input', { type: 'checkbox', checked: this.#view.all,
      onchange: () => { this.#view.all = all.checked; this.#render(); } });
    this.#parts = { count: el('span', { class: 'count' }), notes: el('div'), head: el('tr'), body: el('tbody') };
    const { count, notes: noteList, head, body } = this.#parts;
    const card = el('ha-card', {},
      el('div', { class: this.#config.title ? 'content' : 'content untitled' }, noteList,
        el('div', { class: 'tools' }, el('div', { class: 'search' }, icon('magnify'), search), el('label', {}, all, this.#list.others), count),
        el('div', { class: 'scroll' }, el('table', {}, el('thead', {}, head), body))));
    card.header = this.#config.title;
    this.shadowRoot.replaceChildren(el('style', {}, NOTE_STYLE + STYLE), card);
  }

  #render() {
    if (!this.#parts) this.#build();
    const { count, notes: noteList, head, body } = this.#parts;
    const { columns, hide_warnings: hideWarnings } = this.#config;
    noteList.replaceChildren(...notes([
      ...[this.#error, this.#actionError].filter(Boolean).map(message => ({ severity: 'crit', message })),
      ...(this.#data && !this.#data.available ? [OLD_LIST] : []),
      ...(this.#data && !this.#data.rows ? [NO_LIST] : []),
      ...(hideWarnings ? [] : this.#data?.warnings ?? []),
    ]));

    const rows = this.#data?.rows ?? [];
    const shown = visible(this.#list, rows, this.#view);
    const actions = this.#data?.can_disconnect && this.#list === LISTS.devices;
    count.textContent = this.#data?.rows ? `${shown.length} of ${rows.length}` : '';
    head.replaceChildren(...columns.map(name => {
      const active = this.#view.column === name;
      return el('th', { 'aria-sort': active ? (this.#view.descending ? 'descending' : 'ascending') : 'none' },
        el('button', { type: 'button', onclick: () => this.#sort(name) }, this.#list.columns[name].label, active && icon(this.#view.descending ? 'arrow-down' : 'arrow-up')));
    }), ...(actions ? [el('th', { class: 'action' })] : []));

    const now = Date.now();
    body.replaceChildren(...shown.map(d => el('tr', { class: d[this.#list.current] ? null : 'past' },
      columns.map(name => {
        const column = this.#list.columns[name];
        return el('td', { class: column.class, title: name === 'name' ? [d.mac, d.vendor, d.conflict].filter(Boolean).join('\n') : column.title?.(d) },
          column.cell ? [column.cell(d, now)].flat() : d[name] || '–');
      }),
      actions && el('td', { class: 'action' }, this.#button(d)))));
    if (this.#data?.rows && !shown.length) body.replaceChildren(el('tr', {}, el('td', { class: 'muted', colSpan: columns.length + 1 }, this.#list.none)));
  }

  #sort(name) {
    this.#view.descending = this.#view.column === name && !this.#view.descending;
    this.#view.column = name;
    this.#render();
  }

  #button(d) {
    if (!d.ap) return null;
    const sure = this.#confirm === d.mac;
    return el('button', { type: 'button', class: sure ? 'sure' : null, disabled: this.#busy === d.mac,
      title: 'The device is not blocked and may reconnect at once', onclick: () => this.#disconnect(d) }, sure ? 'Really?' : 'Disconnect');
  }
}
