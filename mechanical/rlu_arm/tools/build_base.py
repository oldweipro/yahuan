"""Build the J1 unloaded test fixture with FreeCAD's bundled Python."""
import itertools
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as App
import Part
import MeshPart
from PIL import Image, ImageDraw
from render_previews import draw_scene, font

V = App.Vector
for folder in ('models/parts/stl', 'reports', 'images'):
    (ROOT / folder).mkdir(parents=True, exist_ok=True)

params = json.loads((ROOT / 'parameters.json').read_text())
case_top = params['servo_case_top_mm']
base_thickness = params['base_thickness_mm']
horn_face = params['servo_reference_horn_face_mm']
table_radius = params['turntable_diameter_mm'] / 2
table_thickness = params['turntable_thickness_mm']
mount_holes = list(itertools.product((23, 30), (-16, 16)))

def box(x, y, z, length, width, height):
    return Part.makeBox(length, width, height, V(x, y, z))

def cylinder(radius, height, x=0, y=0, z=0):
    return Part.makeCylinder(radius, height, V(x, y, z))

def cut(blank, tools):
    return blank.cut(Part.makeCompound(tools)).removeSplitter()

def translated(shape, z):
    result = shape.copy()
    result.translate(V(0, 0, z))
    return result

def prism_in_xz(points, y, width):
    vertices = [V(x, y, z) for x, z in points]
    return Part.Face(Part.makePolygon(vertices + vertices[:1])).extrude(V(0, width, 0))

# Preserve the previous cavity and the two broad-side cable windows.
width = params['base_width_mm']
depth = params['base_depth_mm']
base = box(-width / 2, -depth / 2, -base_thickness, width, depth, base_thickness)
walls = [
    box(-14, -14.35, 0, 48, 4, case_top),
    box(-14, 10.35, 0, 48, 4, case_top),
    box(-14, -10.35, 0, 3.33, 20.7, case_top),
    box(30.03, -10.35, 0, 3.97, 20.7, case_top),
    box(14, -20, 0, 20, 5.65, case_top),
    box(14, 14.35, 0, 20, 5.65, case_top),
]
window = prism_in_xz([(-8.5, 0), (13.5, 0), (13.5, 20),
                      (9.5, 24), (-4.5, 24), (-8.5, 20)], -15, 30)
base = base.multiFuse(walls).removeSplitter()
base = base.cut(window)
base = base.cut(cylinder(15.2, base_thickness, z=-base_thickness))
for x, y in mount_holes:
    base = base.cut(cylinder(1.7, base_thickness + case_top, x, y, -base_thickness))
    base = base.cut(cylinder(3.6, 4.2, x, y, -base_thickness))
base = base.removeSplitter()

cap = cut(box(14, -20, 0, 20, 40, 4),
          [cylinder(1.7, 4, x, y) for x, y in mount_holes])
horn_holes = [(8 * math.cos(i * math.tau / 8), 8 * math.sin(i * math.tau / 8)) for i in range(8)]
table = cut(cylinder(table_radius, table_thickness), [
    cylinder(params['horn_boss_clearance_mm'] / 2, table_thickness),
    *(cylinder(1.15, table_thickness, x, y) for x, y in horn_holes),
])

shaft = Part.read(str(ROOT / 'sources/servo_reference.step'))
servo = Part.makeCompound(shaft.Solids)
servo.translate(V(9.675, 0, 3.3))
horn = Part.read(str(ROOT / 'sources/main.step'))
horn.Placement = App.Placement(V(0, 0, -10.1), App.Rotation(V(1, 0, 0), 90)).multiply(horn.Placement)
horn.translate(V(0, 0, horn_face))
assert horn.isValid() and abs(horn.BoundBox.ZMax - horn_face - 2) < 0.001

printable = {
    'B01_FixedBase': ('底板和舵机座', base),
    'B02_Cap': ('舵机压盖', cap),
    'B03_Turntable': ('小转盘', table),
}
assembly = {
    'B01_FixedBase': ('固定底座', base),
    'B02_Cap': ('压盖', translated(cap, case_top)),
    'Servo': ('舵机外形参考', servo),
    'Horn': ('金属主舵盘', horn),
    'B03_Turntable': ('小转盘', translated(table, horn_face)),
}

def volume_overlap(a, b):
    return round(a.common(b).Volume, 6)

pairs = itertools.combinations(assembly, 2)
overlaps = {
    f'{a}/{b}': volume_overlap(assembly[a][1], assembly[b][1])
    for a, b in pairs
    if {a, b} != {'Servo', 'Horn'}
}
assert all(v < 0.001 for v in overlaps.values()), overlaps
# A solid cylinder bounds rotation of the table, including its centered
# fasteners. This check uses the assumed mating face and omits the cable.
rotor_envelope = cylinder(table_radius, table_thickness + 3, z=horn_face)
assert volume_overlap(rotor_envelope, base) < 0.001
assert volume_overlap(rotor_envelope, assembly['B02_Cap'][1]) < 0.001
assert table_radius < cap.BoundBox.XMin
for side in (-1, 1):
    window_gauge = box(-8.4, 10.36 if side > 0 else -14.34, .1, 21.8, 3.98, 19.8)
    assert volume_overlap(base, window_gauge) < 0.001

doc = App.newDocument('J1Base')
part_group = doc.addObject('App::DocumentObjectGroup', 'PrintParts')
part_group.Label = '打印件'
assembly_group = doc.addObject('App::DocumentObjectGroup', 'Assembly')
assembly_group.Label = '装配参考'
part_reports = []

for key, (label, shape) in printable.items():
    assert shape.isValid() and len(shape.Solids) == 1, key
    shape.check(True)
    item = doc.addObject('PartDesign::Feature', key)
    item.Label = key + ' | ' + label
    item.Shape = shape
    part_group.addObject(item)
    item.Visibility = False
    bounds = shape.BoundBox
    on_plate = shape.copy()
    on_plate.translate(V(-bounds.XMin, -bounds.YMin, -bounds.ZMin))
    mesh = MeshPart.meshFromShape(Shape=on_plate, LinearDeflection=.10,
                                  AngularDeflection=.18, Relative=False)
    assert mesh.isSolid(), key
    mesh.write(str(ROOT / 'models/parts/stl' / (key + '.stl')))
    Part.export([item], str(ROOT / 'models/parts' / (key + '.step')))
    part_reports.append({
        'part': key,
        'label': label,
        'bbox_print_mm': [round(bounds.XLength, 3), round(bounds.YLength, 3), round(bounds.ZLength, 3)],
        'quantity': 1,
        'material': 'PETG',
        'mesh_closed': True,
        'solid_valid': True,
        'solid_volume_cm3': round(shape.Volume / 1000, 3),
    })

assembly_objects = []
for key, (label, shape) in assembly.items():
    item = doc.addObject('PartDesign::Feature', 'Assembly_' + key)
    item.Label = label
    item.Shape = shape
    assembly_group.addObject(item)
    assembly_objects.append(item)

doc.recompute()
model_path = ROOT / 'models/J1_Base.FCStd'
doc.saveAs(str(model_path))
Part.export(assembly_objects, str(ROOT / 'models/J1_Base.step'))
App.closeDocument(doc.Name)
reopened = App.openDocument(str(model_path))
for key in printable:
    assert reopened.getObject(key).Shape.isValid()
App.closeDocument(reopened.Name)
for backup in (ROOT / 'models').glob('J1_Base.*.FCBak'):
    backup.unlink()

report = {
    'revision': params['revision'],
    'parts': part_reports,
    'assembly_overlap_mm3': overlaps,
    'rotation_envelope_clear': True,
    'connector_window_gauge_clear': True,
    'native_reopen_passed': True,
    'physical_fit_verified': False,
    'reference_horn_face_mm': horn_face,
}
report_path = ROOT / 'reports/verification.json'
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))

from plate_utils import pack, write_plate

plate_items = [(key, 1) for key in printable]
plates = pack(plate_items)
assert len(plates) == 1
report['plate'] = write_plate('01_J1_Base_PETG', plates[0]['items'], ROOT)
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))

def render_item(key, label, shape, lift):
    vertices, faces = translated(shape, lift).tessellate(.35)
    colors = {'Servo': 'HARDWARE', 'B03_Turntable': 'P06'}
    color_key = colors.get(key, key)
    return {'vertices': [[v.x, v.y, v.z] for v in vertices], 'faces': faces,
            'part': color_key, 'label': label}

def render():
    canvas = Image.new('RGB', (1560, 810), (246, 246, 240))
    draw = ImageDraw.Draw(canvas)
    draw.text((48, 26), 'J1 底座空载试转', font=font(40), fill=(32, 51, 60))
    views = [('装好后的底座', {}), ('从下向上装配', {
        'Servo': 18, 'B02_Cap': 39, 'Horn': 60, 'B03_Turntable': 82
    })]
    for index, (title, offsets) in enumerate(views):
        x = 35 + index * 750
        draw.rounded_rectangle((x, 115, x + 727, 730), radius=20, fill=(231, 236, 232))
        draw.text((x + 22, 133), title, font=font(28), fill=(32, 51, 60))
        scene = [render_item(key, label, shape, offsets.get(key, 0))
                 for key, (label, shape) in assembly.items()]
        draw_scene(canvas, scene, (x + 14, 185, 699, 519), az=-58, el=26)
    draw.text((49, 755), '青色为 B03 小转盘。金属主舵盘位于它下方，舵机壳体由底座与压盖固定。', font=font(23), fill=(75, 94, 99))
    canvas.save(ROOT / 'images/J1_Base.png')

render()
print(json.dumps(report, ensure_ascii=False, indent=2))
