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
 # New wire trench is the sole intentional exception to the flat floor.
 trench=Part.makeCompound([c['tube'](c['path'](coords),c['CHANNEL_RADIUS']) for coords in c['ROUTES']])
 missing=fill.cut(trench).cut(p[side+'_tray']).Volume
 remaining=shave.common(p[side+'_tray']).Volume
 assert missing<.001 and remaining<.001,(side,'legacy bottom',missing,remaining)
 report[side+'_legacy_bottom']={'missing_flat_fill_mm3':missing,'remaining_rib_mm3':remaining}
 for i,(px,py) in enumerate(lib['LEFT_MAGNET_POCKET_CENTERS']):
  x,y=(px-148.55,py) if side=='left' else (lib['MAGNET_MIRROR_X']-px+20.05,py+6)
  probe=Part.makeCylinder(lib['MAGNET_POCKET_DIAMETER']/2,lib['MAGNET_POCKET_DEPTH'],App.Vector(x,y,lib['BOTTOM_THICKNESS']-lib['MAGNET_POCKET_DEPTH'])).cut(trench)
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
fixed_names=['right_PCB_reference','right_XIAO_reference','Keys_right','AAA_cell_reference','AAA_holder_assumed','AAA_contact_keepout_assumed','Hinge_hardware_front','Hinge_hardware_rear','Closure_magnets_right','Boost_module_assumed','PTC_assumed','Diode_assumed','Switch_assumed','Switch_knob_assumed','Power_disconnect_reserved','Trackball_visual_only']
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
for name,points,z in [('power_lid',[(-13.2,17),(-2.5,17)],14.8),('power_rear_lid',[(-13.2,56.5),(-2.5,65)],14.8),('latch_cap',[(2.5,12.3),(17,12.3)],14.)]:
 for x,y in points:
  bore=Part.makeCylinder(1.09,1.8,App.Vector(x,y,z))
  assert bore.common(p[name]).Volume<.001,(name,'screw bore lost')
# Moving the plate up is equivalent to translating both terminated
# leads down. These overlapping rectangular prisms are open at Z6.1;
# once a point is inside, its entire downward path remains clear.
plate, tray = p['right_plate'], p['right_tray']
assert plate.BoundBox.ZMin >= 6.1 - 1e-6
run = box(41.4,69.3,6.1,3.45,9.3,3.2)
bend = box(42.45,77.8,6.1,3.85,2.75,3.2)
clear = run.fuse(bend)
assert clear.common(plate).Volume < 1e-6
# The power bay at X<0 is outside the entire plate footprint.
leads = wire.common(box(plate.BoundBox.XMin-1,0,6.1,160,100,30))
assert leads.Volume > 10 and leads.cut(clear).Volume < 1e-6
# Assumed local solder + insulation envelopes, centred on pad rows
# 13/14. Include the outer tips of the PCB lands and the short wire ends.
joints = Part.makeCompound([box(41.5,y-.85,6.1,3.15,1.70,2.95)
                            for y in (70.48,73.02)])
assert joints.cut(clear).Volume < 1e-6
assert joints.common(tray).Volume < 1e-6
assert plate.common(box(45.95,62.5,6.1,14.2,14,8)).Volume < 1e-6
# Solid skin over the old through-hole, the bend and the rear seam.
for skin in (box(41,69,9.3,4.35,9.15,.9),box(42.45,77.8,9.3,3.85,2.75,.9),
             box(44.85,69.3,6.1,.50,8.5,4.1),
             box(46.30,77.9,6.1,.65,2.65,4.1)):
 assert skin.cut(plate).Volume < 1e-6, ('open wire pocket',skin.BoundBox)
back = box(42.45,80.55,0,3.85,1.05,10.2)
assert back.cut(tray).cut(plate).Volume < 1e-6
report['vertical_service'] = dict(
 wire_OD_mm=1, groove_height_mm=3.2, roof_mm=.90, rear_wall_mm=1.05,
 joint_envelope_xyz_mm=[3.15,1.70,2.95], wire_clearance_mm=leads.distToShape(plate)[0],
 joint_clearance_mm=joints.distToShape(plate)[0],
 method='Both leads and assumed joint envelopes fit in downward-open prisms throughout vertical removal.')
report['assembly']='Route leads first, solder and insulate at XIAO, lay the rear bend in the tray and lower the plate vertically.'
report['limitations']=['nominal 1 mm OD only','no insulation compression or manufacturing tolerance','minimum bend is geometric, not wire supplier rating','no solder fillets, real USB plug, print strength or fatigue validation']
(OUT/'c-design-validation.json').write_text(json.dumps(report,indent=2)+'\n')
print('C_DESIGN_VALID',minimum,report['wire_surface_gap_mm'],flush=True)
