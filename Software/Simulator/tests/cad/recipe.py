"""Neutral, program-independent description of a parametric part.

A recipe is a list of named parameters and a short timeline of steps.
Every solid is a prism: a 2D profile extruded symmetrically about its centre.
Writers for Fusion and SolidCraft turn the same recipe into their own format.
"""
from dataclasses import dataclass, field
import math

from . import geometry


@dataclass(frozen=True)
class Length:
    """A length as an expression on parameters, plus its current value in mm."""
    expression: str
    mm: float


@dataclass(frozen=True)
class Parameter:
    name: str
    mm: float
    comment: str


@dataclass(frozen=True)
class Circle:
    radius: Length

    def half_extent(self, along_x, along_y):
        return self.radius.mm * math.hypot(along_x, along_y)

    def accept(self, writer):
        return writer.circle(self)


@dataclass(frozen=True)
class Rectangle:
    """width runs along the sketch x axis, height along the sketch y axis."""
    width: Length
    height: Length

    def half_extent(self, along_x, along_y):
        return abs(along_x) * self.width.mm / 2 + abs(along_y) * self.height.mm / 2

    def accept(self, writer):
        return writer.rectangle(self)


@dataclass(frozen=True)
class Polygon:
    """Regular polygon; radius is the circumradius, one corner on the sketch x axis."""
    radius: Length
    sides: int

    def corners(self):
        step = 2 * math.pi / self.sides
        return [(self.radius.mm * math.cos(i * step), self.radius.mm * math.sin(i * step))
                for i in range(self.sides)]

    def half_extent(self, along_x, along_y):
        return max(abs(x * along_x + y * along_y) for x, y in self.corners())

    def accept(self, writer):
        return writer.polygon(self)


@dataclass(frozen=True)
class Prism:
    """A profile on the plane through centre (sketch axes x_dir, y_dir),
    extruded symmetrically along x_dir x y_dir over the full length."""
    profile: object
    center: tuple
    x_dir: tuple
    axis: tuple
    length: Length

    @property
    def y_dir(self):
        return geometry.cross(self.axis, self.x_dir)

    def bounds(self, matrix):
        """World-axis (min, max) after rotating the prism by matrix."""
        center = geometry.apply(matrix, self.center)
        x_dir, y_dir, axis = (geometry.apply(matrix, v) for v in (self.x_dir, self.y_dir, self.axis))
        low, high = [], []
        for i in range(3):
            reach = abs(axis[i]) * self.length.mm / 2 + self.profile.half_extent(x_dir[i], y_dir[i])
            low.append(center[i] - reach)
            high.append(center[i] + reach)
        return low, high


@dataclass(frozen=True)
class CreateBody:
    name: str
    body: str
    prism: Prism

    def accept(self, writer):
        writer.create_body(self)


@dataclass(frozen=True)
class CutBody:
    """Cut a tool prism from one body only, so neighbouring pieces keep their material."""
    name: str
    target: str
    tool: str
    prism: Prism

    def accept(self, writer):
        writer.cut_body(self)


@dataclass(frozen=True)
class JoinBodies:
    name: str
    target: str
    tools: tuple

    def accept(self, writer):
        writer.join_bodies(self)


@dataclass(frozen=True)
class PlaceBody:
    """Rigid move into print orientation: rows of a 3x4 matrix, translation in mm."""
    name: str
    body: str
    matrix: tuple

    def accept(self, writer):
        writer.place_body(self)


@dataclass
class PartRecipe:
    part_id: str
    stem: str
    title: str
    parameters: list = field(default_factory=list)
    steps: list = field(default_factory=list)

    @property
    def result_body(self):
        return self.steps[-1].body
