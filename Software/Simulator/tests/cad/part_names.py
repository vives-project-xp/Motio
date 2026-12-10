"""Readable names for the primitives, bores, holes and slots of the print manifests.

The manifests only carry simulator ids (holderEar1) and hole positions, so the
meaning of each hole comes from js/machineGeometry.js and is written down here.
A primitive or hole missing from this table gets a generic name instead.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    label: str
    description: str


@dataclass(frozen=True)
class BodyNames:
    body: str
    description: str
    bore: Feature = None
    holes: tuple = ()
    slots: tuple = ()


PEN_SHAFT_BORE = Feature('penas_boring', 'boring waarin de holle penas (P) steekt')
PEN_HOLE = Feature('pengat', 'gat waar de pen door gaat')
# Labels name the job, not the thread size: PEN uses M4 for the pen clamp, PEN3 uses M3.
PEN_CLAMP_SCREW = Feature('klemschroef_gat', 'gat voor de klemschroef van de pen')
PAD_CHAMBER = Feature('drukblok_kamer', 'kamer voor het drukblok (PAD)')
PEN_CLAMP_NUT = Feature('penklem_moer', 'zeskantig vak voor de moer van de penklemschroef')
CLAMP_SLOT = Feature('klemsleuf', 'sleuf die de klem laat veren')
SHAFT_CLAMP_BOLT = Feature('asklem_bout_gat', 'gat voor de bout die de asklem dichttrekt')
SHAFT_CLAMP_NUT = Feature('asklem_moer', 'zeskantig vak voor de moer van de asklem')
HUB_BOLT = Feature('naafbout_gat', 'gaten voor de bouten van de motornaaf')
HUB_CENTRE = Feature('naaf_centreergat', 'centreergat op de motoras')
ELBOW_BOLT = Feature('m8_bout_gat', 'gat voor de M8-elleboogbout')
PEN_SHAFT_HOLE = Feature('penas_gat', 'gat waar de penas door gaat')

HOLDER_HOLES = (PEN_SHAFT_BORE, PEN_CLAMP_SCREW, PAD_CHAMBER, PEN_CLAMP_NUT)

NAMES = {
    'crank': BodyNames('kruk_arm', 'arm van de kruk'),
    'crankHub': BodyNames('kruk_naaf', 'naaf van de kruk', HUB_CENTRE, (HUB_BOLT,) * 4),
    'crankBoss': BodyNames('kruk_naafverhoging', 'verhoging op de naaf', HUB_CENTRE, (HUB_BOLT,) * 4),
    'crankEnd': BodyNames('kruk_eind', 'oog aan het eind van de kruk', ELBOW_BOLT),
    'elbow': BodyNames('elleboogbus', 'afstandbus op de elleboog', ELBOW_BOLT),
    'elbowNeck': BodyNames('elleboogbus_hals', 'smalle hals van de elleboogbus', ELBOW_BOLT),
    'elbowSpacer': BodyNames('afstandbus', 'bus boven het ellebooglager', ELBOW_BOLT),
    'rod': BodyNames('penarm', 'holle arm naar de pen'),
    'endE': BodyNames('elleboog_lagerhuis', 'lagerhuis aan de elleboog',
                      Feature('lager_608_zitting', 'zitting van het 608-lager')),
    'armShoulderE': BodyNames('elleboog_lagerschouder', 'schouder onder het 608-lager',
                              Feature('elleboog_schouder_opening', 'opening in de schouder onder het 608-lager')),
    'endP': BodyNames('pen_lagerhuis', 'lagerhuis aan de pen',
                      Feature('lager_6804_zitting', 'zitting van het 6804-lager')),
    'armShoulderP': BodyNames('pen_lagerschouder', 'schouder onder het 6804-lager',
                              Feature('pen_schouder_opening', 'opening in de schouder onder het 6804-lager')),
    'penSleeve': BodyNames('penas', 'holle penas', PEN_HOLE),
    'penShoulder': BodyNames('penas_flens', 'flens onderaan de penas', PEN_HOLE),
    'penSpacer': BodyNames('lagerbus', 'bus tussen de penlagers', PEN_SHAFT_HOLE),
    'penTopSpacer': BodyNames('bovenbus', 'bus boven het penlager', PEN_SHAFT_HOLE),
    'holder': BodyNames('penhouder', 'penhouder rond de pen', PEN_HOLE, HOLDER_HOLES, (CLAMP_SLOT,)),
    'holderCollar': BodyNames('asklem_kraag', 'kraag van de asklem rond de penas', PEN_SHAFT_BORE,
                              HOLDER_HOLES, (CLAMP_SLOT,)),
    'holderEar-1': BodyNames('klemoor_kop', 'klemoor aan de kant van de boutkop', holes=(SHAFT_CLAMP_BOLT,)),
    'holderEar1': BodyNames('klemoor_moer', 'klemoor aan de kant van de moer',
                            holes=(SHAFT_CLAMP_BOLT, SHAFT_CLAMP_NUT)),
    'centeringBush': BodyNames('penbus', 'centreerbus rond de pen', PEN_HOLE, (PAD_CHAMBER,), (CLAMP_SLOT,)),
    'bushFlange': BodyNames('penbus_flens', 'flens bovenaan de penbus', PEN_HOLE),
    'clampPad': BodyNames('drukblok', 'drukblok tegen de pen'),
    'clampKnob': BodyNames('handknop', 'handknop van de klemschroef', holes=(PEN_CLAMP_SCREW, PEN_CLAMP_NUT)),
}

# PEN3: captive nut traps, corner down: hexagon, straight walls (a box) and a roof
# (a square on its corner), cut as separate shapes.
PEN_CLAMP_TRAP_WALLS = Feature('penklem_moervak', 'rechte wanden boven de penklemmoer (ruimte bij de printpauze)')
PEN_CLAMP_TRAP_ROOF = Feature('penklem_moervak_dak', 'dak van het penklemmoervak (vierkant op zijn punt, 45 graden)')
SHAFT_CLAMP_TRAP_WALLS = Feature('asklem_moervak', 'rechte wanden boven de asklemmoer (ruimte bij de printpauze)')
SHAFT_CLAMP_TRAP_ROOF = Feature('asklem_moervak_dak', 'dak van het asklemmoervak (vierkant op zijn punt, 45 graden)')
PEN3_HOLDER_HOLES = HOLDER_HOLES + (PEN_CLAMP_TRAP_ROOF,)
PEN3_HOLDER_SLOTS = (CLAMP_SLOT, PEN_CLAMP_TRAP_WALLS)
PART_NAMES = {'PEN3': {
    'holder': BodyNames('penhouder', 'penhouder rond de pen', PEN_HOLE, PEN3_HOLDER_HOLES, PEN3_HOLDER_SLOTS),
    'holderCollar': BodyNames('asklem_kraag', 'kraag van de asklem rond de penas', PEN_SHAFT_BORE,
                              PEN3_HOLDER_HOLES, PEN3_HOLDER_SLOTS),
    'holderEar1': BodyNames('klemoor_moer', 'klemoor aan de kant van de moer',
                            holes=(SHAFT_CLAMP_BOLT, SHAFT_CLAMP_NUT, SHAFT_CLAMP_TRAP_ROOF),
                            slots=(SHAFT_CLAMP_TRAP_WALLS,)),
}}


def names_for(primitive_id, part_id=None):
    """Look up a simulator id; a part may name its own primitives (PEN3), and ids of
    the A and B machine halves share one entry."""
    if primitive_id in PART_NAMES.get(part_id, {}):
        return PART_NAMES[part_id][primitive_id]
    if primitive_id in NAMES:
        return NAMES[primitive_id]
    if primitive_id[-1:] in ('A', 'B') and primitive_id[:-1] in NAMES:
        return NAMES[primitive_id[:-1]]
    return None


# File names: the BOM code (as on the STL), then what the part is.
FILE_NAMES = {
    'K-A': 'K-A_kruk', 'K-B': 'K-B_kruk',
    'E-A': 'E-A_elleboogbus', 'E-B': 'E-B_elleboogbus',
    'L-A': 'L-A_penarm', 'L-B': 'L-B_penarm',
    'E-SPACER': 'E-SPACER_afstandbus-elleboog',
    'P': 'P_penas',
    'SP-P': 'SP-P_bus-tussen-penlagers',
    'SP-P-TOP': 'SP-P-TOP_bus-boven-penlager',
    'PEN': 'PEN_penhouder',
    'PEN2': 'PEN2_penhouder-nieuwe-asklem',
    'PEN3': 'PEN3_penhouder-m3-ingekapseld',
    'KNOB2': 'KNOB2_handknop-m3',
    'BUSH': 'BUSH_penbus',
    'PAD': 'PAD_drukblok',
    'KNOB': 'KNOB_handknop',
}


def file_stem(part_id, fallback):
    return FILE_NAMES.get(part_id, fallback)
