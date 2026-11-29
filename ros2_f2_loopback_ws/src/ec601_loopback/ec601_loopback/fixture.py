"""Small metric fixtures and acceptance calculations, independent of ROS."""
import math

START=(-2.0,-2.0,0.0)
POSITION_TOLERANCE=.15
HEADING_TOLERANCE=math.radians(10)


def path_points(case):
    if case in ("straight","cancel"):
        end=0.0 if case=="straight" else 2.0
        count=round((end+2)/.1)
        return [(-2+(end+2)*i/count,-2.0,0.0) for i in range(count+1)]
    if case!="turn":raise ValueError("unknown declared path")
    points=[(-2+1.4*i/14,-2.0,0.0) for i in range(15)]
    for i in range(1,11):
        angle=-math.pi/2+math.pi/2*i/10
        points.append((-.6+.6*math.cos(angle),-1.4+.6*math.sin(angle),angle+math.pi/2))
    points.extend((0.0,-1.4+1.4*i/14,math.pi/2) for i in range(1,15))
    points[-1]=(0.0,0.0,math.pi/2)
    return points


def pose_error(pose,goal):
    return math.dist(pose[:2],goal[:2]),abs(math.atan2(math.sin(pose[2]-goal[2]),math.cos(pose[2]-goal[2])))


def corridor_error(pose,points):
    minimum=math.inf
    for a,b in zip(points,points[1:]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        u=max(0,min(1,((pose[0]-a[0])*dx+(pose[1]-a[1])*dy)/(dx*dx+dy*dy)))
        minimum=min(minimum,math.hypot(pose[0]-a[0]-u*dx,pose[1]-a[1]-u*dy))
    return minimum


def stationary(samples):
    if len(samples)<2 or samples[-1]["t"]-samples[0]["t"]<.49:return False
    first=samples[0]
    return all(abs(s["v"])<=.01 and abs(s["w"])<=.02 and math.hypot(s["x"]-first["x"],s["y"]-first["y"])<=.01 for s in samples)


def scan_matches_room(pose,angles,ranges):
    if len(angles)!=len(ranges) or len(angles)<4:return False
    x,y,yaw=pose
    for a,r in zip(angles,ranges):
        dx,dy=math.cos(a+yaw),math.sin(a+yaw)
        hits=[]
        if abs(dx)>1e-8:hits.append(((4.8 if dx>0 else -4.8)-x)/dx)
        if abs(dy)>1e-8:hits.append(((4.8 if dy>0 else -4.8)-y)/dy)
        expected=min(h for h in hits if h>=0)
        if not math.isfinite(r) or abs(r-expected)>.12:return False
    return True
