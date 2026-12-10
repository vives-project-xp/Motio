"""Builds .sc files with solidcraft-cli and checks them against the STEP export."""
import json
import os
from dataclasses import dataclass
import shutil
import subprocess

CLI_ENVIRONMENT = 'MOTIO_SOLIDCRAFT_CLI'
VOLUME_TOLERANCE = 1e-5  # relative; both sides use exact circles, so they agree closely
LENGTH_TOLERANCE_MM = 1e-3
# An STL approximates circles with 96 sides, as the STEP comparison in step-parts.py allows.
STL_VOLUME_TOLERANCE = 0.01
STL_LENGTH_TOLERANCE_MM = 0.05


@dataclass(frozen=True)
class Reference:
    """An earlier export of the same part to compare a .sc against."""
    file: str
    dimensions_mm: list
    volume_mm3: float
    volume_tolerance: float
    length_tolerance_mm: float

    @classmethod
    def from_step(cls, entry):
        return cls(entry['file'], entry['dimensions_mm'], entry['volume_mm3'], VOLUME_TOLERANCE, LENGTH_TOLERANCE_MM)

    @classmethod
    def from_stl(cls, entry):
        return cls(entry['file'], entry['dimensions_mm'], entry['volume_mm3'],
                   STL_VOLUME_TOLERANCE, STL_LENGTH_TOLERANCE_MM)
PARAMETER_TEST_FACTOR = 1.05


def find_cli():
    path = os.environ.get(CLI_ENVIRONMENT) or shutil.which('solidcraft-cli')
    if not path:
        raise FileNotFoundError(f'solidcraft-cli not found: put it on PATH or set {CLI_ENVIRONMENT}, '
                                'or use --skip-solidcraft')
    return path


class SolidCraftCli:
    def __init__(self, executable):
        self.executable = executable

    def build(self, script, save_path):
        self._call(['run', '-', '--save', str(save_path), '--quiet'], json.dumps(script))

    def measure(self, design_path, parameters=()):
        arguments = ['eval', str(design_path)]
        for name, expression in parameters:
            arguments += ['--param', f'{name}={expression}']
        return json.loads(self._call(arguments))

    def _call(self, arguments, stdin_text=None):
        result = subprocess.run([self.executable, *arguments], input=stdin_text, capture_output=True,
                                text=True, encoding='utf-8')
        if result.returncode != 0:
            raise RuntimeError(f"solidcraft-cli {arguments[0]} failed:\n{result.stderr or result.stdout}")
        return result.stdout


def require(condition, message):
    if not condition:
        raise ValueError(message)


def only_body(measurement, name):
    bodies = measurement['bodies']
    require(len(bodies) == 1 and bodies[0]['closed'], f'{name}: expected one closed body, got {len(bodies)}')
    return bodies[0]


def require_healthy(measurement, name):
    """Every sketch fully constrained, so it follows its parameters, and no feature in trouble."""
    loose = [sketch['name'] for sketch in measurement['sketches'] if sketch['dof'] != 0]
    require(not loose, f'{name}: sketches not fully constrained: {loose}')
    troubled = [f['name'] for f in measurement['timeline'] if f['error'] or f['warning']]
    require(not troubled, f'{name}: features with an error or warning: {troubled}')


def compare_with_reference(body, reference, name):
    low, high = body['bbox']['min'], body['bbox']['max']
    size = [h - l for l, h in zip(low, high)]
    require(max(abs(v) for v in low) < LENGTH_TOLERANCE_MM, f'{name}: lowest corner {low} is not on the origin')
    size_error = max(abs(a - b) for a, b in zip(size, reference.dimensions_mm))
    require(size_error < reference.length_tolerance_mm,
            f'{name}: size {size} differs from {reference.file} {reference.dimensions_mm}')
    volume_error = abs(body['volume_mm3'] - reference.volume_mm3) / reference.volume_mm3
    require(volume_error < reference.volume_tolerance, f'{name}: volume differs from {reference.file} by {volume_error:.2e}')
    return dict(dimensions_mm=[round(v, 6) for v in size], volume_mm3=round(body['volume_mm3'], 6),
                faces=body['faces'], reference_file=reference.file,
                max_dimension_error_mm=round(size_error, 9), relative_volume_error=round(volume_error, 12))


def check_parameter_follows(cli, design_path, parameter, base_volume):
    """Rebuilds with one size changed: the timeline must not fail and the volume must change."""
    changed = round(parameter.mm * PARAMETER_TEST_FACTOR, 6)
    body = only_body(cli.measure(design_path, [(parameter.name, f'{changed} mm')]), design_path.name)
    require(abs(body['volume_mm3'] - base_volume) > 1e-6,
            f'{design_path.name}: changing {parameter.name} did not change the part')
    return dict(parameter=parameter.name, from_mm=parameter.mm, to_mm=changed,
                volume_mm3=round(body['volume_mm3'], 6))
