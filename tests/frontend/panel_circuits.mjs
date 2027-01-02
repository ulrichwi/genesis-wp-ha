import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const hass = JSON.parse(readFileSync(0, 'utf8'));
globalThis.window = globalThis;
globalThis.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = {innerHTML:'', addEventListener(){}, querySelector(){return null;}, querySelectorAll(){return [];}};
    return this.shadowRoot;
  }
};
globalThis.customElements = {
  items: new Map([['hui-view', class {}]]),
  get(key) { return this.items.get(key); },
  define(key, value) { this.items.set(key, value); },
};
await import(pathToFileURL(process.argv[2]));
const Panel = customElements.get('genesis-wp-panel');
const panel = new Panel();
panel.hass = hass;
const html = () => panel.shadowRoot.innerHTML;

for (const [section, present] of Object.entries(hass.expectedCircuits)) {
  assert.equal(html().includes(`data-tab="${section}"`), present, section);
  if (!present) continue;
  panel.route = {path:`/genesis-wp/${section}`};
  const body = html();
  const expectedRegister = section === 'additional_heating_circuits' ? 'input_40' : 'input_99';
  const expectedEntity = Object.entries(hass.states).find(([, state]) => state.attributes.register === expectedRegister);
  assert.ok(expectedEntity, expectedRegister);
  assert.ok(body.includes(`data-entity="${expectedEntity[0]}"`), expectedRegister);
  for (const [id, state] of Object.entries(hass.states)) {
    const group = state.attributes.register_group;
    if (!['heating_circuit_2', 'heating_circuit_3'].includes(group)) continue;
    const expected = group === (section === 'additional_heating_circuits' ? 'heating_circuit_2' : 'heating_circuit_3');
    if (!expected) assert.ok(!body.includes(`data-entity="${id}"`), id);
  }
  panel.route = {path:'/genesis-wp'};
}

if (hass.expectedCircuits.heating_circuit_3) {
  const find = register => Object.entries(hass.states).find(([, state]) => state.attributes.register === register);
  const [modeId, mode] = find('holding_305');
  const [sensorId, sensor] = find('input_99');
  panel.hass = {...hass, language:'de'};
  panel.route = {path:'/genesis-wp/heating_circuit_3'};
  assert.ok(html().includes(`data-entity="${modeId}"`));
  assert.match(html(), />K\u00fchlen</);
  sensor.state = 'unavailable';
  panel.hass = {...hass};
  assert.ok(html().includes(`data-entity="${sensorId}"`));
  assert.match(html(), />unavailable</);
  mode.state = '7';
  panel.hass = {...hass};
  assert.match(html(), />7</);
}

console.log('HARNESS-COMPLETE');
