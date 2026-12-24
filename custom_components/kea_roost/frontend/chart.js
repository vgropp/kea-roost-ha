// A line chart of counts over time, with the history the recorder of Home Assistant keeps.

import { el, svg } from './util.js';

const HEIGHT = 200;
const PAD = { left: 32, right: 12, top: 12, bottom: 24 };

/** The answer of history/history_during_period for one entity as [time, number or null]. */
export function points(states) {
  return (states ?? []).map(({ s, lu, lc }) => [(lc ?? lu) * 1000, s !== '' && Number.isFinite(Number(s)) ? Number(s) : null]);
}

/** The value at a time: a count stays until the next one. */
export function valueAt(list, time) {
  let value = null;
  for (const [t, v] of list) {
    if (t > time) break;
    value = v;
  }
  return value;
}

/** Round numbers for the axis, from 0 to at least max. */
export function ticks(max) {
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000].find(s => max / s <= 4) ?? Math.ceil(max / 4);
  const count = Math.max(1, Math.ceil(max / step));
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

/** A stepped line that breaks where there is no value. */
export function path(list, x, y, end) {
  let d = '';
  let last = null;
  for (const [t, v] of list) {
    if (last !== null) d += `H${x(t)}`;
    if (v !== null) d += last === null ? `M${x(t)} ${y(v)}` : `V${y(v)}`;
    last = v;
  }
  return last === null ? d : `${d}H${x(end)}`;
}

export class HistoryChart {
  #series;
  #start = 0;
  #end = 0;
  #width = 0;
  #plot = el('div', { class: 'plot' });
  #tip = el('div', { class: 'tip', hidden: true });
  #cross;
  #y;
  #cursor = null;
  element;

  /** @param {{label: string}[]} series */
  constructor(series) {
    this.#series = series.map((s, i) => ({ ...s, color: `var(--series-${i + 1})`, list: [] }));
    this.element = el('div', { class: 'chart', tabIndex: 0, role: 'img',
      onpointermove: event => this.#point(event.clientX - this.element.getBoundingClientRect().left),
      onpointerleave: () => this.#hide(), onblur: () => this.#hide(),
      onkeydown: event => {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!step) return;
        event.preventDefault();
        this.#point((this.#cursor ?? this.#width - PAD.right) + step * 12);
      } }, this.#plot, this.#tip);
    new ResizeObserver(([entry]) => {
      const width = Math.floor(entry.contentRect.width);
      if (width && width !== this.#width) {
        this.#width = width;
        this.#draw();
      }
    }).observe(this.element);
  }

  legend() {
    return el('div', { class: 'legend' }, this.#series.map(s => el('span', {}, el('i', { class: 'line', style: { background: s.color } }), s.label)));
  }

  update(lists, start, end) {
    this.#series.forEach((s, i) => { s.list = lists[i]; });
    [this.#start, this.#end] = [start, end];
    this.#draw();
  }

  #x = time => Math.round((PAD.left + (time - this.#start) / (this.#end - this.#start) * (this.#width - PAD.left - PAD.right)) * 10) / 10;

  #draw() {
    if (!this.#width || !this.#end) return;
    this.#hide();
    const max = Math.max(1, ...this.#series.flatMap(s => s.list.map(([, v]) => v ?? 0)));
    const axis = ticks(max);
    const y = v => Math.round((HEIGHT - PAD.bottom - v / axis.at(-1) * (HEIGHT - PAD.top - PAD.bottom)) * 10) / 10;
    const hours = [];
    const every = this.#width < 480 ? 6 : 3;
    const time = new Date(this.#start);
    time.setMinutes(0, 0, 0);
    while (time.getTime() <= this.#end) {
      if (time.getTime() >= this.#start && time.getHours() % every === 0) hours.push(time.getTime());
      time.setHours(time.getHours() + 1);
    }
    const label = t => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    this.#cross = svg('g', { class: 'cross', visibility: 'hidden' });
    this.#plot.replaceChildren(svg('svg', { width: this.#width, height: HEIGHT, 'aria-hidden': 'true' },
      axis.map(v => [svg('line', { class: 'grid', x1: PAD.left, x2: this.#width - PAD.right, y1: y(v), y2: y(v) }),
        svg('text', { x: PAD.left - 8, y: y(v) + 4, 'text-anchor': 'end' }, String(v))]).flat(),
      hours.filter(t => this.#x(t) > PAD.left + 12 && this.#x(t) < this.#width - PAD.right - 12)
        .map(t => svg('text', { x: this.#x(t), y: HEIGHT - 6, 'text-anchor': 'middle' }, label(t))),
      this.#series.map(s => svg('path', { class: 'line', d: path(s.list, this.#x, y, this.#end), style: { stroke: s.color } })),
      this.#cross));
    this.#y = y;
    const now = this.#series.map(s => `${s.label}: ${valueAt(s.list, this.#end) ?? 'unknown'}`);
    this.element.setAttribute('aria-label', `Last 24 hours. Now ${now.join(', ')}`);
  }

  #point(position) {
    if (!this.#cross) return;
    const x = Math.min(this.#width - PAD.right, Math.max(PAD.left, position));
    this.#cursor = x;
    const time = this.#start + (x - PAD.left) / (this.#width - PAD.left - PAD.right) * (this.#end - this.#start);
    const values = this.#series.map(s => ({ ...s, value: valueAt(s.list, time) }));
    this.#cross.setAttribute('visibility', 'visible');
    this.#cross.replaceChildren(svg('line', { x1: x, x2: x, y1: PAD.top, y2: HEIGHT - PAD.bottom }),
      ...values.filter(s => s.value !== null).map(s => svg('circle', { cx: x, cy: this.#y(s.value), r: 4, style: { fill: s.color } })));
    this.#tip.replaceChildren(el('div', { class: 'muted' }, new Date(time).toLocaleTimeString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' })),
      ...values.map(s => el('div', {}, el('i', { class: 'line', style: { background: s.color } }), el('b', {}, String(s.value ?? '–')), ` ${s.label}`)));
    this.#tip.hidden = false;
    const left = x + 12 + this.#tip.offsetWidth > this.#width ? x - 12 - this.#tip.offsetWidth : x + 12;
    this.#tip.style.left = `${Math.max(0, left)}px`;
  }

  #hide() {
    this.#cursor = null;
    this.#tip.hidden = true;
    this.#cross?.setAttribute('visibility', 'hidden');
  }
}

export const CHART_STYLE = `
  .chart { position: relative; outline: 0; touch-action: pan-y; }
  .chart:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 4px; border-radius: 4px; }
  .plot { height: ${HEIGHT}px; overflow: hidden; }
  .chart text { font-size: 12px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .chart .grid { stroke: var(--divider-color); stroke-width: 1; }
  .chart path.line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
  .cross line { stroke: var(--secondary-text-color); stroke-width: 1; }
  .cross circle { stroke: var(--surface); stroke-width: 2; }
  .tip { position: absolute; top: 8px; padding: 8px 12px; border-radius: 8px; white-space: nowrap; pointer-events: none;
    background: var(--surface); border: 1px solid var(--divider-color); box-shadow: 0 2px 8px rgb(0 0 0 / 15%); }
  .tip[hidden] { display: none; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; color: var(--secondary-text-color); }
  .legend span { display: inline-flex; align-items: center; }
  i.line { display: inline-block; width: 14px; height: 2px; margin-right: 8px; vertical-align: middle; border-radius: 1px; }
`;
