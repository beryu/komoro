"""Reopen actual CAD: C feature absence, hardware interfaces and wire sweep."""
from pathlib import Path
import hashlib,json,runpy
import FreeCAD as App, Part, Mesh
HERE=Path(__file__).resolve().parent;OUT=HERE/'generated'
base=runpy.run_path(str(HERE.parent/'generate.py'),run_name='library')
c=runpy.run_path(str(HERE/'c-design.py'))
lib=runpy.run_path(str(HERE.parents[1]/'FreeCAD/generate-keyboard-case.py'),run_name='split_library')
doc=App.openDocument(str(OUT/'folding-unibody-rev-a.FCStd'))
p={o.Name[6:]:o.Shape for o in doc.Objects if o.Name.startswith('Print_')}
r={o.Name[10:]:o.Shape for o in doc.Objects if o.Name.startswith('Reference_')}
box,folded=base['box'],base['folded']
report={'CAD_sha256':hashlib.sha256((OUT/'folding-unibody-rev-a.FCStd').read_bytes()).hexdigest(),'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'solids':{},'floor_pockets':{},'sweep':[]}
for n,s in p.items():
 assert s.isValid() and s.isClosed() and len(s.Solids)==1,n
 assert Mesh.Mesh(str(OUT/(n+'.stl'))).isSolid(),n
 report['solids'][n]={'valid_closed_single_solid':True,'closed_STL':True}
# Compare each reconstructed flat split floor only where those trays survive.
# The difference excludes mounting holes, USB and hardware recesses by design.
for side,offset in [('left',App.Vector(-148.55,0,0)),('right',App.Vector(20.05,6,0))]:
 d0=App.newDocument('Before');d1=App.newDocument('Flat')
 old,_=lib['_make_side'](d0,c['ROOT'],side)
 flat,_=lib['_make_side'](d1,c['ROOT'],side,legacy_bottom_features=False,legacy_ffc_opening=False)
 fill=flat.Shape.cut(old.Shape).translated(offset)
 shave=old.Shape.cut(flat.Shape).translated(offset)
 if side=='right':
  clip=box(20.05,-20,-2,180,125,60);fill=fill.common(clip);shave=shave.common(clip)
 missing=fill.cut(p[side+'_tray']).Volume
 remaining=shave.common(p[side+'_tray']).Volume
 assert missing<.001 and remaining<.001,(side,'legacy bottom',missing,remaining)
 report[side+'_legacy_bottom']={'missing_flat_fill_mm3':missing,'remaining_rib_mm3':remaining}
 for i,(px,py) in enumerate(lib['LEFT_MAGNET_POCKET_CENTERS']):
  x,y=(px-148.55,py) if side=='left' else (lib['MAGNET_MIRROR_X']-px+20.05,py+6)
  probe=Part.makeCylinder(lib['MAGNET_POCKET_DIAMETER']/2,lib['MAGNET_POCKET_DEPTH'],App.Vector(x,y,lib['BOTTOM_THICKNESS']-lib['MAGNET_POCKET_DEPTH']))
  gap=probe.cut(p[side+'_tray']).Volume
  assert gap<.001,(side,'floor pocket',i,gap)
  report['floor_pockets'][side+str(i)]=gap
 App.closeDocument(d0.Name);App.closeDocument(d1.Name)
# Check the full width of the fixed sensor exit and the old straight wall.
exit_slot=box(93.45,22.3,1.5,6.6,3.7,4.6)
old_slot=box(106.2,22.95,1.5,3.45,1.8,4.6)
assert exit_slot.common(p['right_tray']).Volume<.001,'sensor FFC blocked'
assert old_slot.cut(p['right_tray']).Volume<.001,'unused FFC slit still open'
report['sensor_FFC']={'open_width_mm':6.6,'closed_legacy_width_mm':3.45}
assert p['left_tray'].common(box(-28,0,-1.21,10,54,1.21)).Volume<.001
assert p['right_cable_cover'].cut(box(-16.01,13.79,-1.21,35.52,56.22,1.22)).Volume<.001
# Only two original power lids; no long upper or rear underside shroud.
assert set(p)=={'left_tray','left_plate','right_tray','right_plate','right_cable_cover','latch_cap','latch_slider','power_lid','power_rear_lid','battery_cap','trackball_cover'}
wires=[r['Power_wire_GND_nominal'],r['Power_wire_VBUS_nominal']]
wire=Part.makeCompound(wires)
fixed_names=['right_socket_assumed','right_SplitHeader_reference','right_PCB_reference','right_XIAO_reference','Keys_right','AAA_cell_reference','AAA_holder_assumed','AAA_contact_keepout_assumed','Hinge_hardware_front','Hinge_hardware_rear','Closure_magnets_right','Boost_module_assumed','PTC_assumed','Diode_assumed','Switch_assumed','Switch_knob_assumed','Power_disconnect_reserved','Trackball_visual_only']
fixed=Part.makeCompound([r[n] for n in fixed_names]+[s for n,s in p.items() if not n.startswith('left_')])
assert wire.common(fixed).Volume<.001,'wire hits stationary parts'
report['fixed_clearances_mm']={n:wire.distToShape(r[n])[0] for n in fixed_names}
report['wire_surface_gap_mm']=wires[0].distToShape(wires[1])[0]
assert report['wire_surface_gap_mm']>.03
moving=Part.makeCompound([p['left_tray'],p['left_plate']]+[r[n] for n in ('left_PCB_reference','Keys_left','Closure_magnets_left')])
minimum=100
for angle in sorted(set(range(0,181,5))|{175+i*.5 for i in range(11)}):
 moved=folded(moving,angle)
 overlap=wire.common(moved).Volume
 assert overlap<.001,('wire fold collision',angle,overlap)
 gap=wire.distToShape(moved)[0];minimum=min(minimum,gap)
 report['sweep'].append({'angle_deg':angle,'overlap_mm3':overlap,'wire_gap_mm':gap})
report['minimum_moving_gap_mm']=minimum
# Lids retain open screw bores; these checks catch mesh taper bore loss.
for name,points,z in [('power_lid',[(-13.2,15.85),(-2.5,15.85)],14.8),('power_rear_lid',[(-13.2,56.5),(-2.5,65)],14.8),('latch_cap',[(2.5,12.3),(17,12.3)],14.)]:
 for x,y in points:
  bore=Part.makeCylinder(1.09,1.8,App.Vector(x,y,z))
  assert bore.common(p[name]).Volume<.001,(name,'screw bore lost')
# The underside pocket is a constant vertical extrusion. Verify that the
# entire lead pair and joint envelopes fit through it and that a continuous
# roof, including all three inside bends, remains in the printed model.
plate, tray = p['right_plate'], p['right_tray']
clear = c['groove'](box,base['union'])
assert plate.BoundBox.ZMin >= 6.1 - 1e-6
assert clear.common(plate).Volume < 1e-6
leads = wire.common(box(1.15,0,6.1,160,100,30))
assert leads.Volume > 100 and leads.cut(clear).Volume < 1e-6
roof = clear.common(box(1.15,50,8.5,45,25,.85)).translated(App.Vector(0,0,.85))
assert roof.Volume > 90 and roof.cut(plate).Volume < 1e-6, roof.cut(plate).BoundBox
# Check the upper access using the complete XY footprint of the vertical
# runs and the bay. Include the free ends, independently of plate lift.
# The low approach to the bay is narrower beside the rear lid screw.
# Project the actual groove through the full height of the tray.
footprint = next(f for f in clear.Faces if f.BoundBox.ZMax < 6.001)
access = footprint.extrude(App.Vector(0,0,20)).translated(App.Vector(0,0,.1))
access = access.fuse(box(-10.3,66.8,6.1,5.5,2.9,20))
access = access.fuse(box(-5,67.95,6.1,6.15,1.75,20))
assert wire.cut(access).Volume < 1e-6, wire.cut(access).BoundBox
assert access.common(tray).Volume < 1e-6, access.common(tray).BoundBox
# The VBUS jacket passes above the outer portion of the GND termination.
gnd = box(41.5,69.63,6.1,3.15,1.70,1.75)
vbus = box(41.5,72.17,6.1,3.15,1.70,2.95)
joints = Part.makeCompound([gnd,vbus])
assert joints.cut(clear).Volume < 1e-6 and joints.common(tray).Volume < 1e-6
assert wires[1].distToShape(gnd)[0] >= .199
assert plate.common(box(45.95,62.5,6.1,14.2,14,8)).Volume < 1e-6
assert plate.common(box(41,80.06,6,6,2,7)).Volume < 1e-6
assert tray.common(box(41,80.06,0,6,2,6)).Volume < 1e-6
report['vertical_service'] = dict(
 wire_OD_mm=1, groove_width_mm=1.6, groove_height_mm=3.25, roof_min_mm=.85,
 joint_height_mm=dict(GND=1.75,VBUS=2.95), joint_footprint_mm=[3.15,1.70],
 VBUS_to_GND_joint_mm=wires[1].distToShape(gnd)[0],
 wire_clearance_mm=wire.distToShape(plate)[0],tray_clearance_mm=wire.distToShape(tray)[0],
 joint_clearance_mm=joints.distToShape(plate)[0],
 method='Open from above in the tray and below in the plate, with a continuous roof over the entire groove.')
assert report['vertical_service']['wire_clearance_mm'] >= .25
assert report['vertical_service']['tray_clearance_mm'] >= .30
assert report['vertical_service']['joint_clearance_mm'] >= .19
report['assembly']='Solder off-case. Lay GND below VBUS behind the cell, around the front of XIAO and lower the right plate vertically.'
report['limitations']=['nominal 1 mm OD only','no insulation compression or manufacturing tolerance','minimum bend is geometric, not wire supplier rating','no solder fillets, real USB plug, print strength or fatigue validation']
(OUT/'c-design-validation.json').write_text(json.dumps(report,indent=2)+'\n')
print('C_DESIGN_VALID',minimum,report['wire_surface_gap_mm'],flush=True)
