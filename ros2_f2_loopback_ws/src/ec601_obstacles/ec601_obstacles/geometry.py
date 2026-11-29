"""Deterministic planar geometry. No ROS, scenario schedules or policy inputs."""
import math

def validate_rectangle(x,y,length,width):
 if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (x,y,length,width)):
  raise ValueError('nonfinite/non-numeric rectangle')
 if not (.1<=length<=2 and .1<=width<=2):raise ValueError('dimensions outside [0.1,2] m')
 box=(x-length/2,x+length/2,y-width/2,y+width/2)
 if min(box)<-4.6 or max(box)>4.6:raise ValueError('rectangle outside allowed map interior')
 return box

def ray_box(origin,direction,box):
 near,far=0.,math.inf
 for pos,delta,lo,hi in zip(origin,direction,box[::2],box[1::2]):
  if abs(delta)<1e-12:
   if not lo<=pos<=hi:return None
  else:
   a,b=sorted(((lo-pos)/delta,(hi-pos)/delta));near=max(near,a);far=min(far,b)
   if near>far:return None
 return (near,far) if far>=0 else None

def validate_scan(ranges,amin,amax,inc,rmin,rmax):
 if not all(math.isfinite(v) for v in (amin,amax,inc,rmin,rmax)) or not (inc>0 and amax>amin and 0<rmin<rmax):raise ValueError('invalid scan metadata')
 if not 3<=len(ranges)<=2000 or abs(amin+(len(ranges)-1)*inc-amax)>inc*1.1:raise ValueError('inconsistent scan angle/count')
 if any(math.isnan(v) or v==-math.inf or (math.isfinite(v) and not rmin<=v<=rmax) for v in ranges):raise ValueError('invalid scan range')

def compose_ranges(raw,amin,inc,pose,box,rmin,rmax):
 result=list(raw)
 if box is None:return result
 for i,value in enumerate(raw):
  angle=pose[2]+amin+i*inc
  hit=ray_box(pose[:2],(math.cos(angle),math.sin(angle)),box)
  if hit and rmin<=hit[0]<=rmax and hit[0]<value:result[i]=hit[0]
 return result

def classify_region(ranges,angles,pose,box):
 hits=0;clear=[0,0,0];occluded=0
 for value,angle in zip(ranges,angles):
  angle+=pose[2];dx,dy=math.cos(angle),math.sin(angle)
  span=ray_box(pose[:2],(dx,dy),box)
  if span is None:continue
  if math.isfinite(value):
   x,y=pose[0]+value*dx,pose[1]+value*dy
   if box[0]-.005<=x<=box[1]+.005 and box[2]-.005<=y<=box[3]+.005:hits+=1
   elif value>span[1]+.03:
    ymid=pose[1]+((span[0]+span[1])/2)*dy
    band=max(0,min(2,int(3*(ymid-box[2])/(box[3]-box[2]))));clear[band]+=1
   else:occluded+=1
 if hits>=3:return 'BLOCKED',dict(hits=hits,clear_bands=clear,occluded=occluded)
 if hits==0 and occluded==0 and min(clear)>=3:return 'CLEAR',dict(hits=hits,clear_bands=clear,occluded=occluded)
 return 'UNKNOWN',dict(hits=hits,clear_bands=clear,occluded=occluded)
