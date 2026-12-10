"""Turns one part of a print manifest into a PartRecipe.

The steps mirror step-parts.py: each primitive is its own body, its holes and
slots are cut from that body only, then all bodies are joined and the result
is turned into print orientation with its lowest corner on the origin.
Names come from part_names.py.
"""
import math
import re
from pathlib import Path

from . import geometry
from .parameter_book import ParameterBook
from .part_names import BodyNames, Feature, file_stem, names_for
from .recipe import (Circle, CreateBody, CutBody, JoinBodies, Length, PartRecipe, PlaceBody, Polygon,
                     Prism, Rectangle)

ROUND_SEGMENTS = 96  # step-parts.py: fewer sides than this is a real polygon (nut pocket)
CUT_OVERSHOOT_MM = 2  # bores and default slots stick out 1 mm on each side


def identifier(text):
    name = re.sub(r'\W+', '_', text).strip('_')
    return name if name[:1].isalpha() else f'p_{name}'


def is_polygon(spec):
    segments = spec.get('segments')
    return bool(segments) and segments < ROUND_SEGMENTS


def cylinder_prism(radius, length, center, spec):
    """spec carries axis ('z' or 'x'), angle (radians, for 'x') and segments."""
    axis_name = spec.get('axis', 'z')
    if axis_name == 'z':
        axis, x_dir = geometry.Z_AXIS, geometry.X_AXIS
    elif axis_name == 'x':
        angle = spec.get('angle', 0)
        # CadQuery turns the z cylinder 90 deg about Y: its x axis then points down.
        axis, x_dir = (math.cos(angle), math.sin(angle), 0.0), (0.0, 0.0, -1.0)
    else:
        raise ValueError(f'Unsupported cylinder axis: {axis_name}')
    profile = Polygon(radius, spec['segments']) if is_polygon(spec) else Circle(radius)
    x_dir = spun(x_dir, axis, spec.get('spin', 0))
    return Prism(profile, geometry.tidy_vector(center), geometry.tidy_vector(x_dir),
                 geometry.tidy_vector(axis), length)


def spun(x_dir, axis, degrees):
    """Turn the sketch x axis about the prism axis, as print-parts.py turns a polygon."""
    turn = math.radians(degrees)
    side = geometry.cross(axis, x_dir)
    return geometry.add(geometry.scale(x_dir, math.cos(turn)), geometry.scale(side, math.sin(turn)))


def box_prism(width, depth, height, center, angle_radians=0.0):
    x_dir = (math.cos(angle_radians), math.sin(angle_radians), 0.0)
    return Prism(Rectangle(width, depth), geometry.tidy_vector(center),
                 geometry.tidy_vector(x_dir), geometry.Z_AXIS, height)


def generic_names(primitive_id, spec):
    body = identifier(primitive_id)
    holes = tuple(Feature(f'{body}_gat{n}', 'gat') for n in range(1, len(spec.get('holes', [])) + 1))
    slots = tuple(Feature(f'{body}_sleuf{n}', 'sleuf') for n in range(1, len(spec.get('slots', [])) + 1))
    return BodyNames(body, primitive_id, Feature(f'{body}_boring', 'boring'), holes, slots)


class PartReader:
    def __init__(self, item):
        self.item = item
        self.book = ParameterBook()
        self.steps = []
        self.body_prisms = []
        self.feature_names = set()

    def read(self):
        bodies = [self._read_primitive(spec) for spec in self.item['parts']]
        main = bodies[0]
        if len(bodies) > 1:
            self.steps.append(JoinBodies('Samenvoegen', main, tuple(bodies[1:])))
        self.steps.append(PlaceBody('Printligging', main, self._placement()))
        stem = file_stem(self.item['id'], Path(self.item['filename']).stem)
        return PartRecipe(self.item['id'], stem, self.item.get('name', ''),
                          self.book.parameters, self.steps)

    def _local(self, x, y, z):
        origin = self.item['origin']
        return (x - origin['x'], y - origin['y'], z)

    def _names(self, spec):
        primitive_id = spec.get('id', spec['shape'])
        names = names_for(primitive_id, self.item['id']) or generic_names(primitive_id, spec)
        if len(names.holes) < len(spec.get('holes', [])) or len(names.slots) < len(spec.get('slots', [])):
            names = generic_names(primitive_id, spec)  # table out of date: better generic than wrong
        return names

    def _unique_feature(self, name, separator=' '):
        candidate, count = name, 2
        while candidate in self.feature_names:
            candidate, count = f'{name}{separator}{count}', count + 1
        self.feature_names.add(candidate)
        return candidate

    def _read_primitive(self, spec):
        names = self._names(spec)
        body = self._unique_feature(names.body, separator='_')  # also a parameter prefix
        readers = {'beam': self._read_beam, 'box': self._read_box,
                   'ring': self._read_round, 'cylinder': self._read_round}
        if spec['shape'] not in readers:
            raise ValueError(f"Unsupported shape: {spec['shape']}")
        prism, own_cuts = readers[spec['shape']](body, names, spec)
        self.body_prisms.append(prism)
        self.steps.append(CreateBody(body, body, prism))
        self.steps.extend(own_cuts)
        self._read_holes(body, names, spec)
        self._read_slots(body, names, spec)
        return body

    def _cut(self, body, feature, prism):
        name = self._unique_feature(f"{body} {feature.label.replace('_', ' ')}")
        return CutBody(name, body, name, prism)

    def _read_beam(self, body, names, spec):
        a, b = spec['a'], spec['b']
        angle = math.atan2(b['y'] - a['y'], b['x'] - a['x'])
        center = self._local((a['x'] + b['x']) / 2, (a['y'] + b['y']) / 2, spec['z'])
        length = self.book.length(f'{body}_lengte', math.hypot(b['x'] - a['x'], b['y'] - a['y']),
                                  f'lengte van {names.description}')
        width = self.book.length(f'{body}_breedte', spec['w'], f'breedte van {names.description}')
        height = self.book.length(f'{body}_hoogte', spec['h'], f'hoogte van {names.description}')
        outer = (length, width, height)
        cuts = [self._beam_cavity(body, names, spec['wall'], outer, (center, angle))] if spec.get('wall') else []
        return box_prism(*outer, center, angle), cuts

    def _beam_cavity(self, body, names, wall_mm, outer, placement):
        center, angle = placement
        wall = self.book.length(f'{body}_wand', wall_mm, f'wanddikte van {names.description}')
        inner = [Length(f'{size.expression} - 2*{wall.expression}', size.mm - 2 * wall.mm) for size in outer]
        return self._cut(body, Feature('holte', 'holte'), box_prism(*inner, center, angle))

    def _read_box(self, body, names, spec):
        width = self.book.length(f'{body}_breedte', spec['w'], f'maat langs x van {names.description}')
        depth = self.book.length(f'{body}_diepte', spec['l'], f'maat langs y van {names.description}')
        height = self.book.length(f'{body}_hoogte', spec['h'], f'hoogte van {names.description}')
        return box_prism(width, depth, height, self._local(spec['x'], spec['y'], spec['z'])), []

    def _read_round(self, body, names, spec):
        center = self._local(spec['x'], spec['y'], spec['z'])
        radius = self._section(body, spec, f'buitendiameter van {names.description}')
        height = self.book.length(f'{body}_hoogte', spec['h'], f'hoogte van {names.description}')
        cuts = [self._bore(body, names.bore, spec, height, center)] if spec.get('inner') else []
        return cylinder_prism(radius, height, center, spec), cuts

    def _section(self, name, spec, comment, radius_key='r'):
        if is_polygon(spec):
            return self.book.across_flats(name, spec[radius_key], spec['segments'], comment)
        return self.book.diameter(name, spec[radius_key], comment)

    def _bore(self, body, feature, spec, height, center):
        bore = self.book.diameter(feature.label, spec['inner'], feature.description)
        through = Length(f'{height.expression} + {CUT_OVERSHOOT_MM} mm', height.mm + CUT_OVERSHOOT_MM)
        round_bore = {'axis': spec.get('axis', 'z'), 'angle': spec.get('angle', 0)}  # always round, as in step-parts.py
        return self._cut(body, feature, cylinder_prism(bore, through, center, round_bore))

    def _read_holes(self, body, names, spec):
        for feature, hole in zip(names.holes, spec.get('holes', [])):
            radius = self._section(feature.label, hole, feature.description)
            depth = self.book.length(f'{feature.label}_diepte', hole['h'], f'diepte: {feature.description}')
            at = self._local(*(spec[k] + hole.get(k, 0) for k in ('x', 'y', 'z')))
            self.steps.append(self._cut(body, feature, cylinder_prism(radius, depth, at, hole)))

    def _read_slots(self, body, names, spec):
        for feature, slot in zip(names.slots, spec.get('slots', [])):
            label, about = feature.label, feature.description
            length = self.book.length(f'{label}_lengte', slot['w'], f'lengte langs x: {about}')
            width = self.book.length(f'{label}_breedte', slot['l'], f'breedte (spleet): {about}')
            height = self._slot_height(body, slot, label, about, spec)
            at = self._local(spec['x'] + slot['x'], spec['y'] + slot['y'], spec['z'] + slot.get('z', 0))
            prism = box_prism(length, width, height, at, slot.get('angle', 0))
            self.steps.append(self._cut(body, feature, prism))

    def _slot_height(self, body, slot, label, about, spec):
        if 'h' in slot:
            return self.book.length(f'{label}_hoogte', slot['h'], f'hoogte: {about}')
        return Length(f'{body}_hoogte + {CUT_OVERSHOOT_MM} mm', spec['h'] + CUT_OVERSHOOT_MM)

    def _rotation(self):
        """step-parts.py turns about Z by the part angle, then X, Y and Z by 'rotate'."""
        matrix = geometry.rotation(geometry.Z_AXIS, math.degrees(self.item['angle']))
        for axis, degrees in zip((geometry.X_AXIS, geometry.Y_AXIS, geometry.Z_AXIS), self.item['rotate']):
            matrix = geometry.multiply(geometry.rotation(axis, degrees), matrix)
        return matrix

    def _placement(self):
        rotation = self._rotation()
        lows = [prism.bounds(rotation)[0] for prism in self.body_prisms]
        shift = [-min(low[i] for low in lows) for i in range(3)]
        return tuple(tuple(geometry.tidy(v, 9) for v in (*row, shift[i])) for i, row in enumerate(rotation))


def read_part(item):
    return PartReader(item).read()
