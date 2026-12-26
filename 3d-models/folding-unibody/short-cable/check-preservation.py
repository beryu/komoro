"""Audit the approved functional geometry against the previous C CAD."""
from pathlib import Path
import argparse,json,hashlib,runpy
parser=argparse.ArgumentParser(description="Compare saved C CAD to an explicit upstream pre-C baseline")
parser.add_argument("--baseline-cad",type=Path,required=True)
parser.add_argument("--baseline-commit",required=True)
args=parser.parse_args()
import FreeCAD as A,Part
out=Path(__file__).resolve().parent/'generated'
a=A.openDocument(str(args.baseline_cad));b=A.openDocument(str(out/'folding-unibody-rev-a.FCStd'))
report={'baseline_commit':args.baseline_commit,'baseline_CAD_sha256':hashlib.sha256(args.baseline_cad.read_bytes()).hexdigest(),'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'CAD_sha256':hashlib.sha256((out/'folding-unibody-rev-a.FCStd').read_bytes()).hexdigest(),'unchanged_reference_difference_mm3':{},'unchanged_part_difference_mm3':{},'protected_interfaces_difference_mm3':{}}
def delta(x,y):return x.cut(y).Volume+y.cut(x).Volume
expected_part=runpy.run_path(str(out.parent/'check-insert-geometry.py'))['expected_part']
fixed=runpy.run_path(str(out.parents[2]/'FreeCAD/fixed19.py'))
anchor=fixed['C']+A.Vector(20.05,6,0)
def with_walls(shape, builder):
 return fixed[builder](shape.translated(-anchor)).translated(anchor)
for o in a.Objects:
 if o.Name=='Reference_Fixed19_Inserts':
  d=delta(expected_part('Inserts',o.Shape),b.getObject(o.Name).Shape)
  assert d<.001,(o.Name,d)
  report['protected_interfaces_difference_mm3']['shifted_inserts']=d
  continue
 if o.Name.startswith('Reference_Power_wire_'):
  continue  # Replaced and checked with the full assembly in check-c-design.
 if o.Name.startswith('Reference_'):
  assert b.getObject(o.Name), o.Name
  d=delta(o.Shape,b.getObject(o.Name).Shape);assert abs(d)<.001,(o.Name,d)
  report['unchanged_reference_difference_mm3'][o.Name]=d
# Confine differences to mounts and the local right-side power return.
lib=runpy.run_path(str(out.parents[2]/'FreeCAD/generate-keyboard-case.py'),run_name='library')
for side,dx,dy in [('left',-148.55,0),('right',20.05,6)]:
 data=lib['_board_data'](out.parents[3]/'pcb'/lib['PCB_FILENAMES'][side])
 regions=[]
 for center in lib['MOUNT_CENTERS'][side]:
  x,y=data['transform'](center)
  regions.append(Part.makeBox(8,12,8,A.Vector(x+dx-4,y+dy-6,-.1)))
 if side=='right':
  # Include the radiused inside corners at the front of the XIAO.
  # Old wire sweeps and inherited under-floor passage, open saddle,
  # and the narrow U-shaped hood extension. Keep LED and reset apertures.
  for x,y,z,w,l,h in [(-11,66.5,1.5,58,3.7,4.6),(40.8,69,1.5,5.8,12.6,4.6),
                      (20.05,71.9,0,26.3,4,4.2),(-1.1,67.8,4.5,19.2,2.2,10.4),
                      (1,67.25,6.1,23.8,3.2,5.4),(22,51.2,6.1,2.8,18.9,4.1),
                      (22,51.2,6.1,23.7,3.25,4.1),(43,51.2,6.1,2.7,18,4.1),
                      (41,68.95,6.1,5.1,12.7,5)]:
   regions.append(Part.makeBox(w,l,h,A.Vector(x,y,z)))
 mask=regions[0].multiFuse(regions[1:]).removeSplitter()
 for suffix in ('tray','plate'):
  n=side+'_'+suffix
  before=a.getObject('Print_'+n).Shape
  after=b.getObject('Print_'+n).Shape
  # Compare to the two-screw baseline with only the specified material added.
  if n=='right_tray':
   for x in (-11,12):
    boss=Part.makeCylinder(2.5,3,A.Vector(x,19.8,0))
    before=before.fuse(boss.cut(Part.makeCylinder(.85,2.4,A.Vector(x,19.8,0))))
   # Reconstruct the PCB-following wall only inside the former 3.45 mm slit.
   wire=lib['_wire_from_records'](data['records'])
   clearance=lib['PCB_CLEARANCE']
   outer=Part.Face(lib['_offset_wire'](wire,clearance+lib['WALL_THICKNESS']))
   inner=Part.Face(lib['_offset_wire'](wire,clearance))
   wall=outer.cut(inner).extrude(A.Vector(0,0,4.6)).translated(A.Vector(dx,dy,1.5))
   restored=wall.common(Part.makeBox(3.45,2.1,4.6,A.Vector(106.2,22.65,1.5)))
   assert restored.Volume>28
   before=with_walls(expected_part('Tray',before.fuse(restored)), 'reinforce_split')
  d=delta(before.cut(mask),after.cut(mask))
  assert abs(d)<.001,(n,d,before.cut(mask).cut(after).BoundBox,after.cut(mask).cut(before).BoundBox)
  report['protected_interfaces_difference_mm3'][n+'_outside_mounts_and_return']=d
for n in ('latch_slider','battery_cap','power_lid','power_rear_lid','latch_cap'):
 d=delta(a.getObject('Print_'+n).Shape,b.getObject('Print_'+n).Shape);assert d<.001,(n,d)
 report['unchanged_part_difference_mm3'][n]=d
# The sloped cover adds material only above the right seat and along its
# old R0.35 lip. Preserve the complete former body after the insert cuts.
prior_cover=with_walls(expected_part('Cover',a.Print_trackball_cover.Shape), 'reinforce_split_cover')
current_cover=b.Print_trackball_cover.Shape
added=current_cover.cut(prior_cover)
shoulder=Part.makeBox(6.3,19.2,4.76,A.Vector(81.55+18.25,11-8.45,7.0))
d=prior_cover.cut(current_cover).Volume+added.cut(shoulder).Volume
assert added.Volume>0 and d<.001,('trackball cover',d)
report['protected_interfaces_difference_mm3']['trackball_cover_except_reliefs_slope_and_walls']=d
report['shoulder_added_mm3']=added.Volume
cover=a.getObject('Print_right_cable_cover').Shape
for x in (-11,12):
 for y in (19.8,64):
  cover=cover.fuse(Part.makeCylinder(2.5,.2,A.Vector(x,y,-.2)))
  cover=cover.cut(Part.makeCylinder(1.1,1.2,A.Vector(x,y,-1.2)))
d=delta(cover,b.getObject('Print_right_cable_cover').Shape)
assert d<.001,('unexpected cover changes',d)
report['protected_interfaces_difference_mm3']['cover_except_front_holes_and_seats']=d
for n in ('left_tray','right_tray'):
 for y in (-3,70):
  mask=Part.makeBox(34,9,9.7,A.Vector(-17,y,10))
  d=delta(a.getObject('Print_'+n).Shape.common(mask),b.getObject('Print_'+n).Shape.common(mask));assert d<.001,(n,y,d)
  report['protected_interfaces_difference_mm3'][n+str(y)]=d
for n,z in [('latch_cap',15.49),('power_lid',15.64),('power_rear_lid',15.64)]:
 mask=Part.makeBox(100,100,z+10,A.Vector(-50,-10,-10))
 d=delta(a.getObject('Print_'+n).Shape.common(mask),b.getObject('Print_'+n).Shape.common(mask));assert d<.001,(n,d)
 report['protected_interfaces_difference_mm3'][n]=d
# Preserve the upstream USB-C access reservations as well as its XIAO body.
root=Path(__file__).resolve().parents[3]
lib=runpy.run_path(str(root/'3d-models/FreeCAD/generate-keyboard-case.py'),run_name='library')
data=lib['_board_data'](root/'pcb'/lib['PCB_FILENAMES']['right'])
xiao=next(f for f in data['footprints'] if 'XIAO-nRF52840-Plus' in f['name'])
usb_end=lib['XIAO_ASSEMBLY_BODY'][0]/2+lib['XIAO_ASSEMBLY_CENTER_OFFSET'][0]-lib['XIAO_USB_INWARD_OVERLAP']+lib['XIAO_USB_OPENING_LENGTH']
cx,cy=lib['_local_point'](xiao,(usb_end-lib['XIAO_USB_OPENING_LENGTH']/2,0))
top_z=lib['BOTTOM_THICKNESS']+lib['PCB_THICKNESS']+lib['TOP_PLATE_GAP']
opening=lib['_rotated_box'](lib['XIAO_USB_OPENING_LENGTH'],lib['XIAO_USB_OPENING_WIDTH'],cx,cy,xiao['cad_angle'],lib['BOTTOM_THICKNESS']+lib['PCB_THICKNESS']+lib['XIAO_USB_CENTER_HEIGHT']-lib['XIAO_USB_OPENING_HEIGHT']/2,lib['XIAO_USB_OPENING_HEIGHT'])
hood_top=top_z+lib['XIAO_USB_SHELL_HEIGHT_FROM_PADS']+lib['XIAO_USB_SEATING_CLEARANCE']+lib['TOP_THICKNESS']
w=lib['XIAO_USB_PLUG_NOTCH_WIDTH']/2
notch=lib['_local_profile_prism'](xiao,lib['XIAO_USB_PLUG_NOTCH_START_X'],usb_end,[(-w,top_z-.1),(w,top_z-.1),(w,hood_top+.1),(-w,hood_top+.1)])
report['USB_reservations']={}
for label,region in [('opening',opening),('full_height_plug_notch',notch)]:
 region=region.translated(A.Vector(20.05,6,0))
 row={}
 for n in ('right_tray','right_plate'):
  prior=a.getObject('Print_'+n).Shape.common(region).Volume
  now=b.getObject('Print_'+n).Shape.common(region).Volume
  assert now<=prior+.001,(label,n,'USB access reduced',prior,now)
  row[n]={'baseline_overlap_mm3':prior,'current_overlap_mm3':now}
 wire=b.getObject('Reference_Power_wire_internal_reserved').Shape
 assert wire.common(region).Volume<.001,(label,'wire blocks USB')
 row['wire_gap_mm']=wire.distToShape(region)[0]
 report['USB_reservations'][label]=row
(out/'mechanical-preservation-validation.json').write_text(json.dumps(report,indent=2)+'\n')
print('MECHANICAL_INTERFACES_PRESERVED',len(report['unchanged_reference_difference_mm3']))
