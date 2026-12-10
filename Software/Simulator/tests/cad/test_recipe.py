"""Unit tests for the parametric CAD recipes. Run from Software/Simulator/tests:
python -m unittest discover -s cad -t .
"""
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from cad import geometry
from cad.fusion_writer import fusion_script
from cad.manifest_reader import cylinder_prism, read_part
from cad.recipe import CreateBody, CutBody, JoinBodies, Length, PlaceBody, Polygon
from cad.solidcraft_writer import solidcraft_script

PEN2_MANIFEST = Path(__file__).resolve().parents[2] / 'exports' / 'print-pen2-manifest.json'


def ring(**extra):
    spec = dict(id='collar', shape='ring', x=10, y=20, z=5, r=8, h=4, inner=3)
    spec.update(extra)
    return spec


def part(*specs, angle=0, rotate=(0, 0, 0)):
    return dict(id='T', filename='MOTIO-T.stl', name='test', origin=dict(x=10, y=20),
                angle=angle, rotate=list(rotate), parts=list(specs))


class PrismTest(unittest.TestCase):
    def test_polygon_has_a_corner_on_the_x_axis(self):
        corner = Polygon(Length('r', 4), 6).corners()[0]
        self.assertAlmostEqual(corner[0], 4)
        self.assertAlmostEqual(corner[1], 0)

    def test_x_cylinder_turns_by_its_angle_with_its_x_axis_down(self):
        prism = cylinder_prism(Length('r', 1), Length('h', 2), (0, 0, 0), dict(axis='x', angle=1.5707963267948966))
        self.assertEqual(prism.axis, (0, 1, 0))
        self.assertEqual(prism.x_dir, (0, 0, -1))

    def test_spin_puts_a_flat_side_of_a_nut_pocket_on_top(self):
        spec = dict(axis='x', angle=0, segments=6, spin=90)
        prism = cylinder_prism(Length('r', 3.3), Length('h', 2.8), (0, 0, 0), spec)
        self.assertEqual(geometry.tidy_vector(prism.x_dir), (0, 1, 0))
        low, high = prism.bounds(geometry.identity())
        self.assertAlmostEqual(high[2], 3.3 * 0.8660254, places=5)

    def test_bounds_of_upright_cylinder(self):
        prism = cylinder_prism(Length('r', 5), Length('h', 4), (1, 2, 3), {})
        low, high = prism.bounds(geometry.identity())
        self.assertEqual([round(v, 9) for v in low], [-4, -3, 1])
        self.assertEqual([round(v, 9) for v in high], [6, 7, 5])


class ManifestReaderTest(unittest.TestCase):
    def test_ring_becomes_body_bore_and_placement(self):
        recipe = read_part(part(ring()))
        self.assertEqual([type(s) for s in recipe.steps], [CreateBody, CutBody, PlaceBody])
        self.assertEqual([p.name for p in recipe.parameters], ['collar_d', 'collar_hoogte', 'collar_boring_d'])
        self.assertEqual(recipe.parameters[0].mm, 16)
        self.assertEqual(recipe.steps[0].prism.profile.radius.expression, 'collar_d/2')
        self.assertEqual(recipe.steps[1].prism.length.expression, 'collar_hoogte + 2 mm')

    def test_placement_puts_the_lowest_corner_on_the_origin(self):
        matrix = read_part(part(ring())).steps[-1].matrix
        self.assertEqual([row[3] for row in matrix], [8, 8, -3])

    def test_part_flipped_about_x_lands_on_its_other_face(self):
        matrix = read_part(part(ring(), rotate=(180, 0, 0))).steps[-1].matrix
        self.assertAlmostEqual(matrix[2][2], -1)
        self.assertEqual([row[3] for row in matrix], [8, 8, 7])

    def test_several_primitives_are_joined_into_the_first(self):
        recipe = read_part(part(ring(), ring(id='collar', z=9)))
        join = [s for s in recipe.steps if isinstance(s, JoinBodies)][0]
        self.assertEqual((join.target, join.tools), ('collar', ('collar_2',)))

    def test_known_primitive_gets_its_readable_name(self):
        hub = ring(id='crankHubA', holes=[dict(x=6, y=0, r=1.7, h=12), dict(x=-6, y=0, r=1.7, h=12)])
        recipe = read_part(part(hub))
        self.assertEqual(recipe.steps[0].body, 'kruk_naaf')
        self.assertIn('naafbout_gat_d', [p.name for p in recipe.parameters])

    def test_equal_holes_share_one_parameter(self):
        hub = ring(id='crankHubA', holes=[dict(x=6, y=0, r=1.7, h=12), dict(x=-6, y=0, r=1.7, h=12)])
        names = [p.name for p in read_part(part(hub)).parameters]
        self.assertEqual(names.count('naafbout_gat_d'), 1)
        self.assertNotIn('naafbout_gat_d_2', names)

    def test_nut_pocket_is_sized_across_flats(self):
        knob = dict(id='clampKnob', shape='box', x=10, y=20, z=5, w=6, l=16, h=16,
                    holes=[dict(axis='x', r=2.2, h=10), dict(axis='x', r=4.15, h=3.1, segments=6)])
        flats = {p.name: p.mm for p in read_part(part(knob)).parameters}['penklem_moer_sw']
        self.assertAlmostEqual(flats, 7.188, places=3)

    def test_slot_without_height_follows_the_body_height(self):
        slot = dict(x=0, y=0, w=4, l=1)
        cut = read_part(part(ring(slots=[slot]))).steps[2]
        self.assertEqual(cut.prism.length.expression, 'collar_hoogte + 2 mm')

    def test_hex_hole_keeps_its_six_sides(self):
        hole = dict(r=4, h=3, axis='x', segments=6)
        cut = read_part(part(ring(holes=[hole]))).steps[2]
        self.assertIsInstance(cut.prism.profile, Polygon)


class SolidCraftWriterTest(unittest.TestCase):
    def test_polygon_corner_is_pinned_to_the_sketch_axis(self):
        hole = dict(r=4, h=3, segments=6)
        commands = [c['command'] for c in solidcraft_script(read_part(part(ring(holes=[hole]))))['commands']]
        polygon = commands.index('sketch.polygon.circumscribed')
        self.assertEqual(commands[polygon + 1], 'sketch.constraint.coincident')


def fake_adsk():
    adsk = types.ModuleType('adsk')
    adsk.core, adsk.fusion = mock.MagicMock(), mock.MagicMock()
    return adsk


class FusionScriptTest(unittest.TestCase):
    """Runs the generated script against a stand-in for Fusion's adsk module.

    This proves the script itself runs through every step; it cannot prove
    that Fusion accepts each call, which only a run inside Fusion shows."""

    def test_pen2_script_runs_every_step(self):
        recipe = read_part(json.loads(PEN2_MANIFEST.read_text(encoding='utf-8'))['parts'][0])
        adsk = fake_adsk()
        with mock.patch.dict(sys.modules, {'adsk': adsk, 'adsk.core': adsk.core, 'adsk.fusion': adsk.fusion}):
            namespace = {}
            exec(compile(fusion_script(recipe), 'fusion-script', 'exec'), namespace)
            namespace['run'](None)
        message = adsk.core.Application.get().userInterface.messageBox.call_args[0][0]
        self.assertIn('is opgebouwd', message)
        design = adsk.fusion.Design.cast.return_value
        prisms = sum(isinstance(s, (CreateBody, CutBody)) for s in recipe.steps)
        self.assertEqual(design.rootComponent.features.extrudeFeatures.add.call_count, prisms)
        self.assertEqual(design.userParameters.add.call_count, len(recipe.parameters))


if __name__ == '__main__':
    unittest.main()
