"""Nominal FFSD swept envelope between the staggered connector positions.

The free loop stays in the XZ design plane for the fold solver. A gradual
Y offset is distributed from the left PCB edge through the low right run.
The swept envelope is a clearance model, not a developable-strip proof.
"""
import math,json
from pathlib import Path
WIDTH=7.7978
THICKNESS=.7366
HERE=Path(__file__).resolve().parent

def rotate(p,angle):
    x,y,z=p;t=math.radians(angle)
    return (x*math.cos(t)+(z-18.5)*math.sin(t),y,18.5-x*math.sin(t)+(z-18.5)*math.cos(t))

LEFT_Y = 44.5
RIGHT_Y = 38.5
LOW_RUN = 16.3
RIGHT_CREST = 14.0
TERMINAL_Z = 12.5


def lateral_offset(t):
    """Smooth offset with zero slope at both ends of the diagonal run."""
    return (RIGHT_Y-LEFT_Y)*t*t*(3-2*t)


def points(angle):
    def line(a,b,n=10):
        return [tuple(a[j]+(b[j]-a[j])*i/n for j in range(3)) for i in range(n+1)]

    left = [rotate(p,angle) for p in line((-32.325,LEFT_Y,12.5),(-20,LEFT_Y,12.5))]
    paths = json.loads((HERE/'generated/cable-paths.json').read_text())
    free = paths[str(angle)]['points']
    low = line((0,LEFT_Y,2.4),(LOW_RUN,LEFT_Y,2.4),24)
    transition = free + low[1:]
    distance = [0.]
    for a,b in zip(transition,transition[1:]):
        distance.append(distance[-1]+math.hypot(b[0]-a[0],b[2]-a[2]))
    run = [(x,LEFT_Y+lateral_offset(d/distance[-1]),z)
           for (x,_,z),d in zip(transition,distance)]
    right = []
    for i in range(1,25):
        t=-math.pi/2+math.pi/2*i/24
        right.append((LOW_RUN+3*math.cos(t),RIGHT_Y,5.4+3*math.sin(t)))
    right += line((19.3,RIGHT_Y,5.4),(19.3,RIGHT_Y,RIGHT_CREST-3))[1:]
    for i in range(1,25):
        t=math.pi-math.pi/2*i/24
        right.append((22.3+3*math.cos(t),RIGHT_Y,RIGHT_CREST-3+3*math.sin(t)))
    right += line((22.3,RIGHT_Y,RIGHT_CREST),(25.,RIGHT_Y,RIGHT_CREST))[1:]
    beta=math.acos(1-(RIGHT_CREST-TERMINAL_Z)/6)
    for i in range(1,25):
        t=math.pi/2-beta*i/24
        right.append((25.+3*math.cos(t),RIGHT_Y,RIGHT_CREST-3+3*math.sin(t)))
    cx=25.+6*math.sin(beta)
    for i in range(1,25):
        t=-math.pi/2-beta+beta*i/24
        right.append((cx+3*math.cos(t),RIGHT_Y,TERMINAL_Z+3+3*math.sin(t)))
    right += line((cx,RIGHT_Y,TERMINAL_Z),(32.725,RIGHT_Y,TERMINAL_Z))[1:]
    return left + run[1:] + right


def sections(pts):
    out=[]
    for i,(x,y,z) in enumerate(pts):
        a=pts[max(0,i-1)]
        b=pts[min(len(pts)-1,i+1)]
        dx,dy,dz=(q-p for p,q in zip(a,b))
        planar=math.hypot(dx,dz)
        total=math.hypot(planar,dy)
        normal=(-dz/planar,0.,dx/planar)
        across=(-dx*dy/(planar*total),planar/total,-dz*dy/(planar*total))
        out.append([tuple(p+s*THICKNESS/2*n+w*WIDTH/2*d
                          for p,n,d in zip((x,y,z),normal,across))
                    for s,w in ((-1,-1),(-1,1),(1,1),(1,-1))])
    return out

def mesh(angle):
    rings=sections(points(angle));vertices=[p for ring in rings for p in ring];triangles=[]
    for i in range(len(rings)-1):
        for j in range(4):
            a=i*4+j;b=i*4+(j+1)%4;c=b+4;d=a+4
            triangles.extend([(a,b,c),(a,c,d)])
    triangles.extend([(0,2,1),(0,3,2)])
    n=len(vertices)-4;triangles.extend([(n,n+1,n+2),(n,n+2,n+3)])
    return {'vertices':vertices,'triangles':triangles}

def solid(angle):
    import FreeCAD as App,Part
    wires=[Part.makePolygon([App.Vector(*p) for p in ring+[ring[0]]]) for ring in sections(points(angle))]
    return Part.makeLoft(wires,True,True)
