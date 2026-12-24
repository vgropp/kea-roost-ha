// Entry point: registers the card and the page with Home Assistant.

import { KeaRoostCard } from './card.js';
import { KeaRoostPanel } from './panel.js';

if (!customElements.get('kea-roost-card')) {
  customElements.define('kea-roost-card', KeaRoostCard);
  customElements.define('kea-roost-panel', KeaRoostPanel);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: 'kea-roost-card', name: 'Kea Roost', description: 'Devices or DHCP leases, with their access point', documentationURL: 'https://github.com/vgropp/kea-roost-ha' });
}
