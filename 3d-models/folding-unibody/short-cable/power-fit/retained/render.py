"""Photograph the cover-off power assembly and the screw-down lid undersides."""
from math import pi
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE.parent / 'render.py'))
bpy, Matrix, shot, ink, OUT = (base[n] for n in ('bpy', 'Matrix', 'shot', 'ink', 'OUT'))
assembly = shot('01 Assembly - lids removed', 'assembly-cover-off.png',
    (12, 43, 5), (.36, -.16, 1), 105,
    lambda g,n: g not in ('M2_fasteners','Covers','Insulating_pads') and n != 'Trackball',
    'C / POWER ASSEMBLY', 'Covers removed  |  0.86 mm wires  |  positive stops and M2 lid clamps',
    [('J1  Disconnect', (.14,.63), (-7.5,24,8.3), ink),
     ('U1  5 V boost', (.335,.63), (-7.1,31.9,8.75), ink),
     ('F1  PTC', (.55,.66), (-5.6,56.8,7.6), ink),
     ('D1  Schottky', (.55,.725), (-12.05,54.3,7.1), ink),
     ('SW1  Captive slide switch', (.73,.68), (-13.3,65.2,12.5), ink),
     ('BT1  AAA + holder', (.36,.35), (10,42,17.2), ink),
     ('XIAO  5V / GND', (.69,.205), (33.5,66.5,10.9), ink)])

flip = Matrix.Translation((0,0,.018)) @ Matrix.Rotation(pi,4,'Y')
undersides = {'power_lid','power_rear_lid','Pad_U1','Pad_J1','Pad_D1','Pad_F1','Pad_SW1'}
retainers = shot('02 Retainers - underside', 'lid-retainers.png',
    (7, 42, 4), (-.61, -.12, 1), 74,
    lambda g,n: n in undersides,
    'C / SCREW-DOWN RETAINERS', 'Front and rear power lids shown underside-up  |  dark pads are insulating',
    [('J1  Housing clamp', (.17,.30), (9.8,23.3,10.1), ink),
     ('U1  PCB edge clamp', (.25,.70), (11.65,31.75,11.7), ink),
     ('D1  Body cradle pad', (.58,.36), (12.06,53.41,10.95), ink),
     ('F1  Body clamp', (.61,.72), (5.78,55.72,10.4), ink),
     ('SW1  Body clamp and side stops', (.69,.24), (12.15,64.25,5.5), ink)],
    poses={name: flip for name in undersides})

closed = shot('03 Fastened power assembly', 'power-lids-installed.png',
    (11, 43, 7), (.42, -.27, 1), 98,
    lambda g,n: n not in ('Trackball','battery_cap'),
    'C / FASTENED POWER LIDS', 'Power lids fastened by four existing M2 x 4 mm screws  |  cell lid lifted',
    [('Front screws', (.20,.63), (-2.5,15.85,16.6), ink),
     ('Rear screws', (.65,.67), (-2.5,65,16.6), ink)])
for scene in (assembly, retainers, closed):
    bpy.context.window.scene = scene
    bpy.ops.render.render(write_still=True, scene=scene.name)
bpy.context.window.scene = assembly
bpy.data.scenes.remove(bpy.data.scenes['Scene'])
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'power-assembly.blend'),compress=True)
