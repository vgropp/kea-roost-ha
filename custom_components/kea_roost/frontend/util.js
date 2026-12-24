// Helpers of the card and the page.
//
// Host names come from the devices themselves, so everything goes into the page as text
// through el() and svg(). Never build HTML from strings here.

function build(node, props, children) {
  for (const [name, value] of Object.entries(props)) {
    if (value === null || value === undefined) continue;
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (name === 'class') node.setAttribute('class', value);
    else if (name === 'style') for (const [key, text] of Object.entries(value)) node.style.setProperty(key, text);
    else if (name in node && !(node instanceof SVGElement)) node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat().filter(child => child !== null && child !== undefined && child !== false));
  return node;
}

export const el = (tag, props = {}, ...children) => build(document.createElement(tag), props, children);
export const svg = (tag, props = {}, ...children) => build(document.createElementNS('http://www.w3.org/2000/svg', tag), props, children);
export const icon = (name, props = {}) => el('ha-icon', { icon: `mdi:${name}`, 'aria-hidden': 'true', ...props });

/** A key that sorts IPv4 addresses by number and before IPv6 ones. */
export function ipKey(text) {
  const [ip] = (text || '').split('/');
  const v4 = ip.split('.');
  if (v4.length === 4) return `4${v4.map(part => part.padStart(3, '0')).join('')}`;
  if (!ip.includes(':')) return '\uffff';
  const [head, tail] = ip.split('::').map(half => half.split(':').filter(Boolean));
  const zeros = tail ? Array(Math.max(0, 8 - head.length - tail.length)).fill('0') : [];
  return `6${[...head, ...zeros, ...(tail ?? [])].map(part => part.padStart(4, '0')).join('')}`;
}

function span(seconds) {
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 48 * 60) return `${Math.floor(minutes / 60)} h`;
  return `${Math.floor(minutes / 1440)} d`;
}

export function age(iso, now) {
  const time = Date.parse(iso);
  if (!time) return '–';
  const seconds = Math.max(0, (now - time) / 1000);
  return seconds < 60 ? 'now' : `${span(seconds)} ago`;
}

export function until(iso, now) {
  const time = Date.parse(iso);
  if (!time) return '–';
  return time <= now ? 'over' : `in ${span((time - now) / 1000)}`;
}

export const uptime = seconds => (seconds ? span(seconds) : '–');
export const fullTime = iso => (Date.parse(iso) ? new Date(iso).toLocaleString() : '');

/** The message for a failed command of the integration. */
export const errorText = err => (err?.code === 'unauthorized' ? 'Only administrators may see this.' : err?.message || 'Kea Roost does not answer');

/** Warnings and errors in the style of the alerts of Home Assistant. */
export function notes(list) {
  return list.map(({ severity, message }) => {
    const [kind, name] = severity === 'crit' ? ['crit', 'alert-circle-outline'] : severity === 'warn' ? ['warn', 'alert-outline'] : ['info', 'information-outline'];
    return el('div', { class: `note ${kind}`, role: kind === 'crit' ? 'alert' : 'status' }, icon(name), el('span', {}, message));
  });
}

export const NO_LIST = { severity: 'crit', message: 'Kea Roost could not read this list.' };
export const OLD_LIST = { severity: 'crit', message: 'Kea Roost does not answer, this is what it last said.' };

export const NOTE_STYLE = `
  .note { --tone: var(--info-color, #039be5); display: flex; gap: 12px; align-items: flex-start; margin: 0 0 8px; padding: 10px 12px;
    border-radius: 8px; overflow-wrap: anywhere; background: color-mix(in srgb, var(--tone) 12%, transparent); }
  .note.warn { --tone: var(--warning-color, #ffa600); }
  .note.crit { --tone: var(--error-color, #db4437); }
  .note ha-icon { color: var(--tone); flex: none; }
  .note span { padding-top: 2px; min-width: 0; }
`;
