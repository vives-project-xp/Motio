"""User parameters of one part, named as a maker would measure them."""
import math

from . import geometry
from .recipe import Length, Parameter


class ParameterBook:
    """Round holes are given as a diameter, nut pockets as the width across flats.

    A name asked for twice with the same value is one parameter, so the four
    bolt holes of a hub or the two sections of a clamp change together."""

    def __init__(self):
        self.parameters = []

    def length(self, name, mm, comment):
        name = self._register(name, mm, comment)
        return Length(name, geometry.tidy(mm))

    def diameter(self, name, radius_mm, comment):
        name = self._register(f'{name}_d', 2 * radius_mm, comment)
        return Length(f'{name}/2', geometry.tidy(radius_mm))

    def across_flats(self, name, radius_mm, sides, comment):
        flats = 2 * radius_mm * math.cos(math.pi / sides)
        name = self._register(f'{name}_sw', flats, f'{comment} (sleutelwijdte)')
        return Length(f'{name}/(2*cos(180 deg/{sides}))', geometry.tidy(radius_mm))

    def _register(self, name, mm, comment):
        mm = geometry.tidy(mm)
        candidate, count = name, 2
        while True:
            existing = self._find(candidate)
            if existing is None:
                self.parameters.append(Parameter(candidate, mm, comment))
                return candidate
            if existing.mm == mm:
                return candidate
            candidate, count = f'{name}_{count}', count + 1

    def _find(self, name):
        return next((p for p in self.parameters if p.name == name), None)
