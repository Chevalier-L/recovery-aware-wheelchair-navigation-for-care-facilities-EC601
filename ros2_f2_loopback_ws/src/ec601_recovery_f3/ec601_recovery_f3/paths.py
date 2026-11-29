"""Metric bridge geometry and conservative cell/footprint intersection checks."""
from os import environ
import hashlib
import json
import math
from pathlib import Path

PACKAGE=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f2_loopback_ws/src/ec601_recovery_f3')
MAP=PACKAGE.parent/'ec601_loopback/maps/room.pgm'
HALF_LENGTH=.57
HALF_WIDTH=.395

def fixture_path(fixture_id='bridge-v1'):
 names={'bridge-v1':'bridge_fixture.json','bridge-restricted-v1':'bridge_restricted.json'}
 if fixture_id not in names:raise ValueError('unknown public fixture')
 return PACKAGE/'config'/names[fixture_id]

def load_fixture(fixture_id='bridge-v1'):
 data=json.loads(fixture_path(fixture_id).read_text())
 nodes={n['id']:(n['x'],n['y']) for n in data['nodes']}
 for edge in data['edges']:
  if not math.isclose(edge['distance'],math.dist(nodes[edge['source']],nodes[edge['target']]),abs_tol=1e-8):raise ValueError('declared distance differs from metric edge')
 return data

def load_map():
 with MAP.open('rb') as f:
  if f.readline().strip()!=b'P5':raise ValueError('expected installed P5 fixture')
  line=f.readline()
  while line.startswith(b'#'):line=f.readline()
  width,height=map(int,line.split())
  if int(f.readline())!=255:raise ValueError('unexpected map depth')
  raw=f.read()
 if len(raw)!=width*height:raise ValueError('incomplete map')
 return dict(width=width,height=height,resolution=.05,origin=(-5.,-5.),data=raw)

def densify(vertices):
 if len(vertices)<2:raise ValueError('path needs at least two points')
 result=[]
 for a,b in zip(vertices,vertices[1:]):
  length=math.dist(a,b)
  if length<1e-8:raise ValueError('duplicate consecutive anchor')
  yaw=math.atan2(b[1]-a[1],b[0]-a[0]);count=math.ceil(length/.1)
  result.extend((a[0]+(b[0]-a[0])*i/count,a[1]+(b[1]-a[1])*i/count,yaw) for i in range(count))
 result.append((*vertices[-1],result[-1][2]))
 return result

def catalog_path(fixture,which):
 nodes={n['id']:(n['x'],n['y']) for n in fixture['nodes']}
 return densify([nodes[n] for n in fixture['bridge'][which+'_nodes']])

def path_length(points):return sum(math.dist(a[:2],b[:2]) for a,b in zip(points,points[1:]))

def footprint(pose):
 x,y,a=pose;c,s=math.cos(a),math.sin(a)
 return [(x+c*dx-s*dy,y+s*dx+c*dy) for dx,dy in [(HALF_LENGTH,HALF_WIDTH),(HALF_LENGTH,-HALF_WIDTH),(-HALF_LENGTH,-HALF_WIDTH),(-HALF_LENGTH,HALF_WIDTH)]]

def polygons_intersect(a,b):
 for polygon in (a,b):
  for first,second in zip(polygon,polygon[1:]+polygon[:1]):
   nx,ny=-(second[1]-first[1]),second[0]-first[0]
   pa=[x*nx+y*ny for x,y in a];pb=[x*nx+y*ny for x,y in b]
   if max(pa)<min(pb)-1e-10 or max(pb)<min(pa)-1e-10:return False
 return True

def rectangle(box):return [(box[0],box[2]),(box[1],box[2]),(box[1],box[3]),(box[0],box[3])]

def validate_path(points,grid,*,obstacle=None):
 if len(points)<2 or any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in points):raise ValueError('invalid path pose')
 if max(math.dist(a[:2],b[:2]) for a,b in zip(points,points[1:]))>.10001:raise ValueError('path discontinuity')
 samples=[];rotations=0
 # Sweep translations at <=0.025m and rotations at <=0.025rad. Each sample's
 # rectangle expands by a Lipschitz bound covering the intervals between samples.
 for first,second in zip(points,points[1:]):
  dist=math.dist(first[:2],second[:2]);delta=math.atan2(math.sin(second[2]-first[2]),math.cos(second[2]-first[2]))
  if abs(delta)>math.pi/2+.001:raise ValueError('unsupported heading discontinuity')
  count=max(1,math.ceil(dist/.025),math.ceil(abs(delta)/.025))
  rotations+=count if abs(delta)>.01 else 0
  margin=(dist+math.hypot(HALF_LENGTH,HALF_WIDTH)*abs(delta))/count/2+1e-6
  for i in range(count+1):
   u=i/count;samples.append(((first[0]+u*(second[0]-first[0]),first[1]+u*(second[1]-first[1]),first[2]+u*delta),margin))
 checked=0
 for pose,margin in samples:
  # Enlarge both body axes by a conservative Euclidean interpolation bound.
  x,y,a=pose;c,s=math.cos(a),math.sin(a);hl=HALF_LENGTH+margin;hw=HALF_WIDTH+margin
  poly=[(x+c*dx-s*dy,y+s*dx+c*dy) for dx,dy in [(hl,hw),(hl,-hw),(-hl,-hw),(-hl,hw)]]
  if obstacle and polygons_intersect(poly,rectangle(obstacle)):raise ValueError('swept footprint intersects obstacle')
  res=grid['resolution'];ox,oy=grid['origin'];minx=math.floor((min(v[0] for v in poly)-ox)/res);maxx=math.floor((max(v[0] for v in poly)-ox)/res);miny=math.floor((min(v[1] for v in poly)-oy)/res);maxy=math.floor((max(v[1] for v in poly)-oy)/res)
  if minx<0 or miny<0 or maxx>=grid['width'] or maxy>=grid['height']:raise ValueError('footprint outside map')
  for iy in range(miny,maxy+1):
   for ix in range(minx,maxx+1):
    checked+=1
    raw=grid['data'][(grid['height']-1-iy)*grid['width']+ix]
    if raw>=206:continue
    cell=rectangle((ox+ix*res,ox+(ix+1)*res,oy+iy*res,oy+(iy+1)*res))
    if polygons_intersect(poly,cell):raise ValueError('footprint intersects occupied or unknown cell')
 return dict(valid=True,footprint_samples=len(samples),rotation_samples=rotations,checked_cells=checked,length=path_length(points),max_step=max(math.dist(a[:2],b[:2]) for a,b in zip(points,points[1:])),map_sha256=hashlib.sha256(MAP.read_bytes()).hexdigest())

def connect(pose,alternative):
 if math.dist(pose[:2],alternative[0][:2])>.25:raise ValueError('connector exceeds declared anchor envelope')
 # Join 0.30m into the first alternative edge; never snap back to A.
 tail=[v[:2] for v in alternative[min(3,len(alternative)-2):]]
 return densify([pose[:2],*tail])

def validate_local(points,msg,transform):
 """Check the currently visible path prefix; static full-path sweep is separate."""
 tx,ty,yaw=transform;c,s=math.cos(yaw),math.sin(yaw);m=msg.metadata;checked=0
 for pose in points:
  poly=footprint(pose);local=[(c*(x-tx)+s*(y-ty),-s*(x-tx)+c*(y-ty)) for x,y in poly]
  ox,oy=m.origin.position.x,m.origin.position.y;res=m.resolution
  lo_x=math.floor((min(v[0] for v in local)-ox)/res);hi_x=math.floor((max(v[0] for v in local)-ox)/res);lo_y=math.floor((min(v[1] for v in local)-oy)/res);hi_y=math.floor((max(v[1] for v in local)-oy)/res)
  if min(lo_x,lo_y)<0 or hi_x>=m.size_x or hi_y>=m.size_y:break
  for iy in range(lo_y,hi_y+1):
   for ix in range(lo_x,hi_x+1):
    if msg.data[iy*m.size_x+ix]<253:continue
    if polygons_intersect(local,rectangle((ox+ix*res,ox+(ix+1)*res,oy+iy*res,oy+(iy+1)*res))):raise ValueError('local costmap blocks selected footprint')
  checked+=1
 if checked<3:raise ValueError('insufficient local costmap coverage')
 return checked


def validate_rotation(pose,target_yaw,grid,*,obstacle=None):
 delta=math.atan2(math.sin(target_yaw-pose[2]),math.cos(target_yaw-pose[2]));count=max(1,math.ceil(abs(delta)/.025))
 return validate_path([(pose[0],pose[1],pose[2]+delta*i/count) for i in range(count+1)],grid,obstacle=obstacle)


def continuation(pose,catalog):
 """Join the forward saved suffix from measured pose, without returning to A."""
 candidates=[]
 for index,(a,b) in enumerate(zip(catalog,catalog[1:])):
  dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
  if length<1e-12:continue
  u=max(0.,min(1.,((pose[0]-a[0])*dx+(pose[1]-a[1])*dy)/length))
  projected=(a[0]+u*dx,a[1]+u*dy)
  candidates.append((math.dist(pose[:2],projected),index,u))
 distance,index,u=min(candidates)
 if distance>.25:raise ValueError('continuation connector outside saved-route envelope')
 # Select a forward point ~0.30m beyond the projection, then the remaining suffix.
 forward=index+1;travel=(1-u)*math.dist(catalog[index][:2],catalog[index+1][:2])
 while forward<len(catalog)-1 and travel<.3:
  travel+=math.dist(catalog[forward][:2],catalog[forward+1][:2]);forward+=1
 tail=[p[:2] for p in catalog[forward:]]
 if math.dist(pose[:2],tail[0])<1e-8:tail=tail[1:]
 if not tail:raise ValueError('no remaining continuation; arrival requires qualified result')
 return densify([pose[:2],*tail])
