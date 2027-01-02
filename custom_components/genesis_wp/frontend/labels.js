// DHF-REQ: genesis-wp-ha/requirement-21
// Short labels by register, shared by the sidebar panel and the device card's diagram layout.
// The section or drawing gives the context, so a label names only the quantity.
// English is the fallback for every language.
const LABELS = {
  en: {
    input_1: 'Mode', input_5: 'Speed', input_7: 'Discharge', input_8: 'Condenser in',
    input_9: 'Condenser out', input_10: 'From ground', input_11: 'To ground', input_12: 'Circuit 1 supply',
    input_13: 'Outdoor', input_15: 'Top', input_16: 'Lower', input_17: 'Weighted', input_18: 'Circuit 1 target',
    input_39: 'Cond. pump', input_40: 'Circuit 2 supply', input_41: 'Tank', input_43: 'Mixer signal',
    input_44: 'Brine pump', input_45: 'Hot gas', input_47: 'Valve', input_48: 'Run hours',
    input_54: 'Compressor', input_61: 'Gear', input_67: 'Heater step', input_68: 'Charge target',
    input_92: 'Mix valve', input_94: 'Mix valve', input_103: 'Return', input_104: 'Tank',
    input_105: 'Tank return', input_106: 'Supply', input_117: 'Return', input_118: 'Supply',
    input_119: 'Supply', input_120: 'Return', input_122: 'Bubble point', input_124: 'Dew point',
    input_125: 'Superheat', input_126: 'Subcooling', input_127: 'Low pressure', input_128: 'High pressure',
    input_129: 'Liquid line', input_130: 'Suction gas', input_147: 'Circuit 2 target', input_157: 'Heat output',
    input_158: 'Power in', input_315: 'Expansion valve', input_319: 'Inverter', input_413: 'KSM fan test',
    input_4: 'Gears available', input_30: 'Heating demand', input_60: 'Blocked',
    dinput_86: 'Oil boost', dinput_199: 'Compressor on', dinput_210: 'Condenser pump on', dinput_218: 'Brine pump on',
    dinput_224: 'Stopping', dinput_225: 'OK to start', dinput_246: "Can't speed up",
    holding_3: 'Max supply', holding_4: 'Min supply', holding_5: 'Room target', coil_9: 'Heating on',
    holding_107: 'Min supply', holding_108: 'Max supply', coil_11: 'Circuit 2 on',
    coil_16: 'Circuit 3 enabled', input_99: 'Circuit 3 supply', input_148: 'Circuit 3 target',
    holding_305: 'Circuit 3 selected mode', holding_306: 'Circuit 3 cooling target',
    coil_33: 'Passive cooling', holding_302: 'Passive target',
    derived_hc2_return: 'HC2 return', derived_condenser_flow: 'Cond. flow', derived_brine_flow: 'Brine flow',
  },
  de: {
    input_1: 'Betriebsart', input_5: 'Drehzahl', input_7: 'Heissgas', input_8: 'Kondensator ein',
    input_9: 'Kondensator aus', input_10: 'Von Erdsonde', input_11: 'Zur Erdsonde', input_12: 'Vorlauf Kreis 1',
    input_13: 'Aussen', input_15: 'Oben', input_16: 'Unten', input_17: 'Gewichtet', input_18: 'Soll Kreis 1',
    input_39: 'Kond.-Pumpe', input_40: 'Vorlauf Kreis 2', input_41: 'Speicher', input_43: 'Mischer-Stellsignal',
    input_44: 'Solepumpe', input_45: 'Heissgas-Vorlauf', input_47: 'Umschaltventil', input_48: 'Betriebsstunden',
    input_54: 'Verdichter', input_61: 'Stufe', input_67: 'Heizstab-Stufe', input_68: 'Ladesoll',
    input_92: 'Mischventil', input_94: 'Mischventil', input_103: 'R\u00fccklauf', input_104: 'Speicher',
    input_105: 'Speicher-R\u00fccklauf', input_106: 'Vorlauf', input_117: 'R\u00fccklauf', input_118: 'Vorlauf',
    input_119: 'Vorlauf', input_120: 'R\u00fccklauf', input_122: 'Siedepunkt', input_124: 'Taupunkt',
    input_125: '\u00dcberhitzung', input_126: 'Unterk\u00fchlung', input_127: 'Niederdruck', input_128: 'Hochdruck',
    input_129: 'Fl\u00fcssigkeitsleitung', input_130: 'Sauggas', input_147: 'Soll Kreis 2', input_157: 'Heizleistung',
    input_158: 'Leistungsaufnahme', input_315: 'Expansionsventil', input_319: 'Inverter', input_413: 'KSM-L\u00fcftertest',
    input_4: 'Verf\u00fcgbare Stufen', input_30: 'W\u00e4rmebedarf', input_60: 'Gesperrt',
    dinput_86: '\u00d6lanhebung', dinput_199: 'Verdichter ein', dinput_210: 'Kondensatorpumpe ein', dinput_218: 'Solepumpe ein',
    dinput_224: 'Stoppt', dinput_225: 'Startbereit', dinput_246: 'Kann nicht hochfahren',
    holding_3: 'Max. Vorlauf', holding_4: 'Min. Vorlauf', holding_5: 'Raum-Soll', coil_9: 'Heizen ein',
    holding_107: 'Min. Vorlauf', holding_108: 'Max. Vorlauf', coil_11: 'Kreis 2 ein',
    coil_16: 'Heizkreis 3 aktiviert', input_99: 'Vorlauf Kreis 3', input_148: 'Soll Kreis 3',
    holding_305: 'Gew\u00e4hlte Betriebsart Kreis 3', holding_306: 'K\u00fchlsoll Kreis 3',
    coil_33: 'Passivk\u00fchlung', holding_302: 'Passiv-Soll',
    derived_condenser_flow: 'Kond.-Fluss', derived_brine_flow: 'Sole-Fluss',
  },
};

export function language(hass) {
  const lang = hass?.locale?.language || hass?.language || 'en';
  return LABELS[lang] ? lang : (LABELS[lang.split('-')[0]] ? lang.split('-')[0] : 'en');
}

// The short label of a register, or the entity name without its device prefix and without a
// trailing "Temperature" when the register has none.
export function shortLabel(hass, register, friendlyName, deviceName) {
  const short = LABELS[language(hass)][register] ?? LABELS.en[register];
  if (short) return short;
  let name = (friendlyName || '').trim();
  if (deviceName && name.startsWith(deviceName + ' ')) name = name.slice(deviceName.length + 1).trim();
  // Never strip a label to nothing: a name that is only "Temperature" after the prefix keeps it.
  return name.replace(/\s+Temperature$/, '').trim() || name;
}
