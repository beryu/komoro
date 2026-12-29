#!/usr/bin/env python3
"""101.6 mm cable layout study derived from the checked base CAD.
Run after solve-cable.py, with FreeCAD's Python. Never modifies the base CAD.
"""
from pathlib import Path
import runpy, json, math, hashlib
import FreeCAD as App
import Part, Mesh
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
OUT=HERE/'generated'; OUT.mkdir(exist_ok=True)
ns=runpy.run_path(str(BASE/'generate.py'),run_name='geometry_library')
box,union,folded,V=(ns[n] for n in ('box','union','folded','V'))
old=App.openDocument(str(BASE/'generated/folding-unibody-rev-a.FCStd'))
shape=lambda n:old.getObject(n).Shape.copy()
oldcheck=json.loads((BASE/'generated/validation.json').read_text())
parts={n:shape('Print_'+n) for n in oldcheck['parts']}
refs={n[10:]:o.Shape.copy() for o in old.Objects if (n:=o.Name).startswith('Reference_') and hasattr(o,'Shape')}
# Coordinate reflection preserves the same body width, placing the cell on
# the right. Only the battery receives the +1 mm floor-height change.
def mirror(s):
    return s.mirror(V(1.75,0,0),V(1,0,0))
def battery(s):return mirror(s).translated(V(0,0,1))
# Keep the source PCB transforms. The switch rows register in Y while
# the unmodified right connector sits 6 mm ahead of the left connector.
# Keep the hinge and latch at the existing assembly coordinates.
# Remove the old central service region while retaining hinge end lands,
# latch mechanism, PCB-shaped shells and the previously hidden power route.
parts['right_tray']=parts['right_tray'].cut(box(-16.01,13.8,-.01,35.52,56.2,25))
# Underfloor chamber: cable centre Z2.4; roof Z3..4.5, battery floor Z4.5.
base=box(-16,13.8,0,35.5,56.2,4.5)
chamber=box(-14,15,-.21,31.5,51,3.21)
base=base.cut(chamber)
# The open transverse flex well replaces an enclosing wall at the hinge.
well=box(-18.1,35.8,1.5,21.1,13.7,45)
base=base.cut(well)
for y,h in ((14.,21.8),(49.5,20.5)):
    base=base.cut(box(-14.5,y,3.5,13.5,h,1.1))
# Front/rear power bays; no bridge across the flex well.
for y,h in ((14.,21.8),(49.5,20.5)):
    base=union([base,box(-16,y,4.5,1.5,h,10.3),box(-1,y,4.5,2,h,10.3)])
# Low removable battery cradle, translated and reflected from base design.
rails=union([box(-14.7,15.5,3.5,1.5,51,2.5),box(.2,15.5,3.5,1.,51,2.5),box(-13,14.5,3.5,13,1,2.5),box(-13,66.5,3.5,13,1,2.5)])
for y0,y1 in ns['BATTERY_CAP']['clip_intervals_y_mm']:
    rails=rails.cut(box(-14.71,y0-.2,4.,.81,y1-y0+.4,1.2))
base=union([base,battery(rails)])
parts['right_tray']=union([parts['right_tray'],base])
# Right lead drops around the unmodified PCB edge, then goes straight west
# below the battery; no 90-degree turn in the ribbon's own plane.
slot=box(16.,34.2,1.9,4.5,8.6,12.)
for p in ('right_tray','right_plate'):
    parts[p]=parts[p].cut(slot)
# Clear the cradle rail and stationary latch beside the right plate.
parts['right_plate']=parts['right_plate'].cut(box(17.8,13.8,5.9,2.,54.4,4.5))
parts['right_plate']=parts['right_plate'].cut(box(17.8,3.8,5.9,2.2,9.9,8.4))
parts['right_plate']=parts['right_plate'].cut(box(17.8,69.8,5.9,.5,4.4,2.))
# A direct opening on the moving side, above the PCB's inner edge.
parts['left_plate']=parts['left_plate'].cut(box(-24,40.2,10.9,6.2,8.6,5.))
# Raise the seats on the inside of the cover so both print beds stay flat.
parts['right_cable_cover']=box(-16,13.8,-1.2,35.5,56.2,1.)
for x,y in ((-11,19.8),(12,19.8),(-11,64),(12,64)):
    boss=Part.makeCylinder(2.5,3.5,V(x,y,0)).cut(Part.makeCylinder(.85,2.5,V(x,y,-.1)))
    parts['right_tray']=parts['right_tray'].fuse(boss)
    seat=Part.makeCylinder(2.5,.2,V(x,y,-.2))
    parts['right_cable_cover']=parts['right_cable_cover'].fuse(seat).cut(Part.makeCylinder(1.1,1.4,V(x,y,-1.3)))
# The obsolete moving-side underfloor loop is now a solid tray floor.
parts['left_tray']=union([parts['left_tray'],box(-28,0,-1.2,10,54,4.7)])
parts.pop('left_cable_cover')
parts['left_plate']=parts['left_plate'].fuse(box(-20,40.5,6.1,2,8,4.8))
# Two separate lids are intentional: a connecting strap would obstruct flex.
parts['power_lid']=box(-16,14,14.8,17,21.8,1.5)
parts['power_rear_lid']=box(-16,49.5,14.8,17,20.5,1.5)
for name,yy in (('power_lid',17.),('power_rear_lid',65.)):
    for xx in (-13.2,-2.5):
        if name=='power_rear_lid' and xx==-13.2:yy=56.5
        else:yy=15.85 if name=='power_lid' else 65.
        boss=Part.makeCylinder(2.5,3.5,V(xx,yy,11.3)).cut(Part.makeCylinder(.85,3.6,V(xx,yy,11.2)))
        if name=='power_lid':
            boss=boss.cut(box(-17,12,11,17,2,4))
        parts['right_tray']=parts['right_tray'].fuse(boss)
        parts[name]=parts[name].cut(Part.makeCylinder(1.1,1.7,V(xx,yy,14.7)))
parts['battery_cap']=battery(parts['battery_cap'])
# Open-bottom notch frees the fixed lead beneath the side rail. The upper
# 2.3 mm rail stays continuous and the cover can lift off without unplugging.
parts['battery_cap']=parts['battery_cap'].cut(box(18.2,34.05,10.8,2.3,14.75,2.9))
for n in ('AAA_holder_assumed','AAA_contact_keepout_assumed','AAA_cell_reference'):
    refs[n]=battery(refs[n])
refs['AAA_holder_visual_only']=refs['AAA_holder_assumed']
# Envelope of each part after lead forming and insulation. Locate the boost on
# a flat pad, with 0.5 mm reserved under the PCB for insulating attachment.
refs['Boost_module_assumed']=box(-12.2,28.05,4.7,10,7.5,4.8)
refs['Boost_wired_envelope']=box(-13,27.9,4.7,11.8,7.75,6.0)
refs['Power_disconnect_reserved']=box(-12.75,18.65,4.0,11,9,7)
refs['PTC_assumed']=box(-9.7,50.3,4.0,8.2,14.2,3.6)
refs['Diode_assumed']=box(-13.8,50.3,4.0,3.5,8.3,3.1)
refs['Switch_assumed']=box(-14,59.5,9,3.9,8.8,3.5)
refs['Switch_knob_assumed']=box(-18,61.9,10,4,4,2)
refs['Switch_wired_envelope']=box(-10.1,61.1,9.6,3.5,5.6,1.5)
parts['right_tray']=parts['right_tray'].cut(box(-16.1,61.4,9.5,2.2,5,3))
# Rear power wiring is a new routing reservation, not the obsolete right bay.
refs.pop('Power_wire_internal_reserved',None)
refs.pop('Split_cable_storage_reserved',None)
# C exterior and internal XIAO wiring are built from versioned geometry only.
c_design=runpy.run_path(str(HERE/'c-design.py'))
c_receipt=c_design['apply'](parts,refs,ns)

# Actual female body envelope, separate from the existing header references.
for side,cx,cy in (('left',-33.85,44.5),('right',34.25,38.5)):
    refs[side+'_socket_assumed']=box(cx-1.525,cy-5.905,8.12,3.05,11.81,5.08)
# Keep the original folding tray, hinge and wiring. Only the local
# trackball features are shared with the split design.
mount_file=BASE.parent/'FreeCAD/fixed19.py'
fixed=runpy.run_path(str(mount_file))
anchor=V(20.05,0,0)+fixed['C']
mount, _, _ = fixed['configured_fixed_mount'](parts['right_tray'].translated(-anchor))
parts['right_tray'] = mount.pop('Tray').translated(anchor)
parts['trackball_cover'] = mount.pop('Cover').translated(anchor)
# With the bottom cover off, pass the two FFSD ends upward before fitting
# the battery holder. The left end uses the open hinge well.
right_service=box(13.7,31.8,-.1,5.8,19.4,24)
left_service=box(-15,36.4,-.1,6,13,24)
boost_seat=box(-13,27.9,3.4,11.8,7.75,.8)
# Anchor the switch casing to the side wall with an insulating adhesive shim.
switch_shim=box(-14.5,59.5,9,.5,8.8,3.5)
refs['Switch_shim']=switch_shim.cut(box(-15,61.4,9.5,2,5,3.0))
parts['right_tray']=parts['right_tray'].fuse(boost_seat).cut(right_service).cut(left_service)
# Four 0.86 mm power leads lie under the holder on the fixed side of the
# hinge. The channel leaves 0.45 mm of roof above the FFSD chamber. Open
# saddles on either end let the leads be laid in after soldering.
loom_channel=box(3.7,30.4,3.45,5.3,34.3,1.1)
loom_saddles=[box(-1.15,y,4.5,10.15,5.2,10.4) for y in (30.4,58.5)]
parts['right_tray']=parts['right_tray'].cut(loom_channel)
for saddle in loom_saddles:
    parts['right_tray']=parts['right_tray'].cut(saddle)
# The front saddle ends at Y=35.6. The old chamber wall ended at 35.8,
# leaving a 0.2 mm strip. Extend it toward the flex well and tie its foot
# into the adjacent battery floor. Keep the full lay-in opening.
wall_end=box(-1,35.6,3.25,2,2.6,11.55)
wall_foot=box(.75,35.6,3.25,2.6,2.6,1.25)
parts['right_tray']=union([parts['right_tray'],wall_end,wall_foot])
# Open the low passage where the ribbon starts crossing toward the shifted
# socket. Over the loom the relief stops below the original Z3 roof.
for clearance in (box(-2.2,35.72,1.72,5.05,8.43,1.53),
                  box(-2.2,34.9,1.72,7.07,9.25,1.25)):
    parts['right_tray']=parts['right_tray'].cut(clearance)
refs['Power_loom_under_holder']=box(4.0,30.6,3.50,4.7,33.9,.88)
refs.pop('Trackball_reserved_envelope',None)
refs['Trackball_visual_only']=mount.pop('Ball').translated(anchor)
for name,solid in mount.items():
    refs['Fixed19_'+name]=solid.translated(anchor)
retention = runpy.run_path(str(HERE/'power-retention.py'))
parts.update(retention['apply'](parts))
cable=runpy.run_path(str(HERE/'cable.py'))
power_source = {f'Print_{n}': s for n, s in parts.items()}
power_source.update({f'Reference_{n}': s for n, s in refs.items()})
power_source['Cable_ribbon_open'] = cable['solid'](0)
power = runpy.run_path(str(HERE/'power-fit/model.py'),
                       init_globals={'RETAINED': True, 'SOURCE_SHAPES': power_source})
for group in ('U1', 'F1', 'D1', 'SW1', 'J1'):
    refs['PowerFit_'+group] = Part.makeCompound(
        [s for n,s in power['geometry'].items() if power['groups'][n] == group])
for name in power['wires']:
    refs['PowerFit_wire_'+name] = power['geometry'][name]
key_positions = {side: {(round(abs(s.CenterOfMass.x), 4), round(s.CenterOfMass.y, 4))
                        for s in refs[f'Keys_{side}'].Solids} for side in ('left', 'right')}
common_switch_sites = len(key_positions['left'] & key_positions['right'])
assert common_switch_sites == oldcheck['key_counts']['right'], key_positions
print('FIXED19',anchor,flush=True)

doc=App.newDocument('Folding101Layout')
check={'revision':'101.6 mm cable layout study / unprinted','axis_z_mm':18.5,'key_counts':oldcheck['key_counts'],'parts':{},
 'sources_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (mount_file,Path(__file__),HERE/'c-design.py',HERE/'power-retention.py',HERE/'power-fit/model.py',BASE/'generated/folding-unibody-rev-a.FCStd',BASE.parent/'FreeCAD/generate-keyboard-case.py')},
 'battery_service':{'cell_center_x_mm':10.,'cell_center_z_mm':12.,'cover_top_z_mm':19.},
 'right_PCB_translation_y_mm':0., 'aligned_switch_sites':common_switch_sites, 'ball_center_mm':[anchor.x,anchor.y,fixed['h']],
 'c_design':c_receipt,
 'unverified':['mated connector height','real solder joints and USB plug','wire insulation and bend durability','ribbon strain and fatigue','printed fit']}
preview={}
def feature(n,s,color=(.8,.8,.77)):
    o=doc.addObject('Part::Feature',n);o.Shape=s
    if o.ViewObject:o.ViewObject.ShapeColor=color
    return o
def meshdata(s):
    vs,ts=s.tessellate(.08)
    return {'vertices':[[v.x,v.y,v.z] for v in vs],'triangles':[list(t) for t in ts]}
for n,s in parts.items():
    s=s.removeSplitter();parts[n]=s
    assert s.isValid() and len(s.Solids)==1,(n,'invalid/disconnected',len(s.Solids))
    o=feature('Print_'+n,s)
    if n in ('right_tray','trackball_cover','battery_cap','power_lid','power_rear_lid'):
        import MeshPart
        m=MeshPart.meshFromShape(Shape=s,LinearDeflection=.025,AngularDeflection=.11,Relative=False)
    else:
        m=Mesh.Mesh(s.tessellate(.08))
    m.write(str(OUT/(n+'.stl')))
    ns0=runpy.run_path(str(BASE.parent/'FreeCAD/generate-keyboard-case.py'),run_name='split_library') if n==next(iter(parts)) else ns0
    ns0['_close_stl_roundoff'](OUT/(n+'.stl'))
    assert Mesh.Mesh(str(OUT/(n+'.stl'))).isSolid(),n
    step_path = OUT/(n+'.step')
    Part.export([o],str(step_path))
    step_path.write_text('\n'.join(line.rstrip() for line in step_path.read_text().splitlines())+'\n')
    print('EXPORTED', n, flush=True)
    bb=s.BoundBox;check['parts'][n]={'volume_mm3':s.Volume,'size_mm':[bb.XLength,bb.YLength,bb.ZLength],'valid_solid':True,'closed_STL':True}
    preview[n]=meshdata(s)
for n,s in refs.items():
    feature('Reference_'+n,s);preview[n]=meshdata(s)
for n in ('Keys_left_closed','Trackball_visual_only'):
    if n not in preview:preview[n]=json.loads((BASE/'generated/preview-mesh.json').read_text())[n]
# Mechanical changes must still pass the original sampled full opening arc.
left=union([parts[n] for n in ('left_tray','left_plate')])
right=union([s for n,s in parts.items() if not n.startswith('left_') and n!='latch_slider'])
check['sweep']=[]
for angle in sorted(set(range(0,181,5))|{175+i*.5 for i in range(11)}):
    overlap=folded(left,angle).common(right).Volume
    check['sweep'].append({'angle_deg':angle,'case_overlap_mm3':overlap})
    assert overlap<.001,('cases collide',angle,overlap)
for side in ('left','right'):
    own=union([s for n,s in parts.items() if n.startswith(side+'_')])
    assert own.common(refs[side+'_PCB_reference']).Volume<.001,(side,'PCB obstructed')
for n in ('AAA_holder_assumed','AAA_cell_reference','AAA_contact_keepout_assumed'):
    overlap=refs[n].common(right).Volume
    assert overlap<.001,(n,'battery blocked',overlap)
# Validate the actual, continuous ribbon, not disconnected lead boxes.
check['interconnect']={'assembly_length_nominal_mm':101.6,'connector_body_length_total_mm':6.1,
 'ribbon_width_max_mm':cable['WIDTH'],'ribbon_thickness_max_mm':cable['THICKNESS'],
 'minimum_bend_radius_design_assumption_mm':3.,'mated_exit_z_assumption_mm':12.5,
 'length_tolerance_mm':3.175,'manufacturer_cycle_rating':'not established',
 'length_tolerance_fit':'nominal cable only; shorter/longer samples not yet simulated','sweep':[]}
for angle in (0,45,90,135,180):
    ribbon=cable['solid'](angle)
    assert ribbon.isValid() and len(ribbon.Solids)==1,('invalid ribbon',angle)
    moving=folded(left,angle)
    blockers=Part.makeCompound([moving,right,folded(refs['left_PCB_reference'],angle),refs['right_PCB_reference'],refs['AAA_cell_reference'],refs['AAA_holder_assumed']])
    overlap=ribbon.common(blockers).Volume
    check['interconnect']['sweep'].append({'angle_deg':angle,'case_PCB_cell_holder_overlap_mm3':overlap})
    print('CABLE_CHECK',angle,overlap,flush=True)
    assert overlap<.001,('Cable obstructed',angle,overlap)
for n,a in (('Cable_ribbon_open',0),('Cable_ribbon_closed',180)):
    feature(n,cable['solid'](a));preview[n]=cable['mesh'](a)
# CAD-only bounds include case/key/reference illustrations, not hidden reserves.
for closed in (False,True):
    ss=[folded(s,180) if closed and n.startswith('left_') else s for n,s in parts.items()]
    for n in ('Keys_left_closed' if closed else 'Keys_left','Keys_right','AAA_cell_reference','AAA_holder_visual_only','Trackball_visual_only'):
        if n in refs:ss.append(folded(refs[n],180) if closed and n=='Keys_left_closed' else refs[n])
    bb=Part.makeCompound(ss).BoundBox
    check['closed_size_mm' if closed else 'open_size_mm']=[bb.XLength,bb.YLength,bb.ZLength]
doc.recompute();doc.saveAs(str(OUT/'folding-unibody-rev-a.FCStd'))
(OUT/'validation.json').write_text(json.dumps(check,indent=2)+'\n')
(OUT/'preview-mesh.json').write_text(json.dumps(preview,separators=(',',':')))
print('SHORT_CABLE_LAYOUT_COMPLETE')
