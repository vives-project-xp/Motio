"""Turns a PartRecipe into a SolidCraft command script (solidcraft-cli run)."""
from . import geometry


def mm(value):
    return f'{value} mm'


class SolidCraftWriter:
    def __init__(self):
        self.commands = []

    def write(self, recipe):
        for parameter in recipe.parameters:
            self._add('parameters.add', name=parameter.name, expression=mm(parameter.mm),
                      unit='mm', comment=parameter.comment)
        for step in recipe.steps:
            step.accept(self)
        return {'commands': self.commands}

    def _add(self, command_id, **params):
        self.commands.append({'command': command_id, 'params': params})

    # Steps

    def create_body(self, step):
        self._extrude(step.name, step.body, step.prism)

    def cut_body(self, step):
        self._extrude(f'{step.name} gereedschap', step.tool, step.prism)
        self._add('solid.combine', target=step.target, tools=[step.tool], operation='cut', name=step.name)

    def join_bodies(self, step):
        self._add('solid.combine', target=step.target, tools=list(step.tools), operation='join', name=step.name)

    def place_body(self, step):
        self._add('solid.move', bodies=[step.body], matrix=[list(row) for row in step.matrix], name=step.name)

    # Profiles, drawn around the sketch origin

    def circle(self, profile):
        self._add('sketch.draw.dimensioned', command='sketch.circle.center',
                  params={'center': [0, 0], 'radius': profile.radius.mm},
                  dimensions={'radius': profile.radius.expression})

    def rectangle(self, profile):
        corner = [profile.width.mm / 2, profile.height.mm / 2]
        self._add('sketch.draw.dimensioned', command='sketch.rectangle.center',
                  params={'center': [0, 0], 'corner': corner},
                  dimensions={'width': profile.width.expression, 'height': profile.height.expression})

    def polygon(self, profile):
        half_angle = f'180 deg/{profile.sides}'
        # The command takes the radius to the edge midpoints and the angle of
        # the first edge midpoint; this puts corner p1 on the sketch x axis.
        self._add('sketch.polygon.circumscribed', center=[0, 0], sides=profile.sides,
                  radius=f'({profile.radius.expression})*cos({half_angle})', angle=180 / profile.sides)
        self._add('sketch.constraint.coincident', a='p1', b='x')

    def _extrude(self, name, body, prism):
        plane = {'origin': list(prism.center), 'x_dir': list(prism.x_dir), 'y_dir': list(geometry.tidy_vector(prism.y_dir))}
        self._add('sketch.create', plane=plane, name=f'{name} schets')
        prism.profile.accept(self)
        self._add('sketch.finish')
        self._add('solid.extrude', distance=prism.length.expression, direction='symmetric',
                  operation='new', name=name, body_name=body)


def solidcraft_script(recipe):
    return SolidCraftWriter().write(recipe)
