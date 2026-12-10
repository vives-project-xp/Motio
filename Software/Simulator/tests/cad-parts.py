"""Parametric CAD files of the print parts: a Fusion script and a SolidCraft design per part.

Both are built from the same recipe (tests/cad) out of the print manifests, as
step-parts.py does, but as a timeline with user parameters instead of one fixed solid.
Each .sc is rebuilt by solidcraft-cli and checked against its STEP (step-validation.json),
or, for a revision without a STEP, against its STL (print-*-validation.json).
"""
from pathlib import Path
import argparse
import hashlib
import json

from cad.fusion_writer import fusion_script
from cad.manifest_reader import read_part
from cad.solidcraft_build import (Reference, SolidCraftCli, check_parameter_follows, compare_with_reference,
                                  find_cli, only_body, require_healthy)
from cad.solidcraft_writer import solidcraft_script

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / 'exports'
MANIFESTS = {'all': ['print-manifest.json', 'print-pen2-manifest.json', 'print-revisions-manifest.json'],
             'pen2': ['print-pen2-manifest.json'], 'revisions': ['print-revisions-manifest.json']}
STEP_REPORT = 'step-validation.json'
STL_REPORTS = ['print-validation.json', 'print-pen2-validation.json', 'print-revisions-validation.json']


def report_parts(name):
    path = EXPORTS / name
    return json.loads(path.read_text(encoding='utf-8'))['parts'] if path.exists() else []


def read_references():
    """STEP where there is one (exact), else the STL of the part."""
    references = {entry['id']: Reference.from_stl(entry) for name in STL_REPORTS
                  for entry in report_parts(name) if 'id' in entry}
    references.update({entry['id']: Reference.from_step(entry) for entry in report_parts(STEP_REPORT)})
    return references


def read_recipes(manifest_names):
    for manifest in manifest_names:
        for item in json.loads((EXPORTS / manifest).read_text(encoding='utf-8'))['parts']:
            yield manifest, read_part(item)


def write_fusion(recipe):
    folder = EXPORTS / 'fusion' / recipe.stem
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{recipe.stem}.py'
    path.write_text(fusion_script(recipe), encoding='utf-8')
    return path


def build_solidcraft(cli, recipe, references):
    path = EXPORTS / 'solidcraft' / f'{recipe.stem}.sc'
    path.parent.mkdir(exist_ok=True)
    cli.build(solidcraft_script(recipe), path)
    measurement = cli.measure(path)
    require_healthy(measurement, path.name)
    body = only_body(measurement, path.name)
    reference = references.get(recipe.part_id)
    if reference:
        result = compare_with_reference(body, reference, path.name)
        verdict = f'matches {reference.file}'
    else:
        result = dict(volume_mm3=round(body['volume_mm3'], 6), reference_file=None)
        verdict = 'WARNING: no STEP or STL report to compare with; run print-parts.py first'
    result['parameter_check'] = check_parameter_follows(cli, path, recipe.parameters[0], body['volume_mm3'])
    result['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f'{path.name}: {len(recipe.parameters)} parameters, {verdict}', flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pen2-only', action='store_true')
    parser.add_argument('--revisions-only', action='store_true', help='Only PEN3 and KNOB2')
    parser.add_argument('--skip-solidcraft', action='store_true', help='Only write the Fusion scripts')
    args = parser.parse_args()
    scope = 'pen2' if args.pen2_only else 'revisions' if args.revisions_only else 'all'
    cli = None if args.skip_solidcraft else SolidCraftCli(find_cli())
    references = read_references()
    report = dict(units='mm', sources={}, parts=[])
    for manifest, recipe in read_recipes(MANIFESTS[scope]):
        report['sources'][manifest] = hashlib.sha256((EXPORTS / manifest).read_bytes()).hexdigest()
        entry = dict(id=recipe.part_id, parameters=len(recipe.parameters),
                     fusion_script=write_fusion(recipe).relative_to(EXPORTS).as_posix())
        if cli:
            entry['solidcraft'] = build_solidcraft(cli, recipe, references)
        report['parts'].append(entry)
    if cli:
        name = 'parametric-validation.json' if scope == 'all' else f'parametric-{scope}-validation.json'
        (EXPORTS / name).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"{len(report['parts'])} parametric parts exported.")


if __name__ == '__main__':
    main()
