"""Turns a PartRecipe into a self-contained Autodesk Fusion script."""
import json
from pathlib import Path

from . import geometry

TEMPLATE = Path(__file__).with_name('fusion_template.py')
RECIPE_LINE = 'RECIPE = {}\n'


def length(value):
    return {'expression': value.expression, 'mm': value.mm}


class FusionRecipeWriter:
    """Plain-data form of a recipe, as the Fusion script reads it."""

    def write(self, recipe):
        self.steps = []
        for step in recipe.steps:
            step.accept(self)
        parameters = [{'name': p.name, 'mm': p.mm, 'comment': p.comment} for p in recipe.parameters]
        return {'stem': recipe.stem, 'title': recipe.title, 'parameters': parameters, 'steps': self.steps}

    def create_body(self, step):
        self.steps.append({'kind': 'create', 'name': step.name, 'body': step.body, 'prism': self._prism(step.prism)})

    def cut_body(self, step):
        self.steps.append({'kind': 'cut', 'name': step.name, 'target': step.target, 'tool': step.tool,
                           'prism': self._prism(step.prism)})

    def join_bodies(self, step):
        self.steps.append({'kind': 'join', 'name': step.name, 'target': step.target, 'tools': list(step.tools)})

    def place_body(self, step):
        self.steps.append({'kind': 'place', 'name': step.name, 'body': step.body,
                           'matrix': [list(row) for row in step.matrix]})

    def circle(self, profile):
        return {'kind': 'circle', 'radius': length(profile.radius)}

    def rectangle(self, profile):
        return {'kind': 'rectangle', 'width': length(profile.width), 'height': length(profile.height)}

    def polygon(self, profile):
        corners = [list(geometry.tidy_vector(corner)) for corner in profile.corners()]
        return {'kind': 'polygon', 'radius': length(profile.radius), 'corners': corners}

    def _prism(self, prism):
        return {'profile': prism.profile.accept(self), 'center': list(prism.center),
                'x_dir': list(prism.x_dir), 'y_dir': list(geometry.tidy_vector(prism.y_dir)),
                'axis': list(prism.axis), 'length': prism.length.expression}


def fusion_script(recipe):
    template = TEMPLATE.read_text(encoding='utf-8')
    if template.count(RECIPE_LINE) != 1:
        raise ValueError(f'{TEMPLATE.name}: expected one line "{RECIPE_LINE.strip()}"')
    data = json.dumps(FusionRecipeWriter().write(recipe), indent=1, ensure_ascii=False)
    return template.replace(RECIPE_LINE, f'RECIPE = {data}\n')
