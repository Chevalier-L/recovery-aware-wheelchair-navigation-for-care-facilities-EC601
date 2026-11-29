import math
import pytest
from ec601_obstacles.geometry import ray_box, compose_ranges, validate_rectangle, classify_region, validate_scan

def test_rectangle_intersections():
 assert ray_box((0,0),(1,0),(2,3,-1,1))==(2,3)
 assert ray_box((0,2),(1,0),(2,3,-1,1)) is None
 assert ray_box((2.5,0),(1,0),(2,3,-1,1))==(0,0.5)
 assert ray_box((0,0),(-1,0),(2,3,-1,1)) is None

def test_nearer_wall_and_inactive_restore():
 raw=[1.,8.,float('inf')]
 assert compose_ranges(raw,0,.1,(0,0,0),(2,3,-1,1),.05,10)[0]==1
 assert compose_ranges(raw,0,.1,(0,0,0),None,.05,10)==raw
 assert compose_ranges([8.],0,.1,(0,0,0),(2,3,-1,1),.05,10)==[2.]

def test_rectangle_rejects_unknown_invalid_geometry():
 for x,y,l,w in [(float('nan'),0,1,1),(4.7,0,1,1),(0,0,-1,1),(0,0,0,1)]:
  with pytest.raises(ValueError):validate_rectangle(x,y,l,w)
 assert validate_rectangle(-.6,-2,.4,1.2)==pytest.approx((-.8,-.4,-2.6,-1.4))

def test_coverage_requires_finite_evidence():
 box=(2,3,-.5,.5)
 angles=[-.2+i*.02 for i in range(21)]
 assert classify_region([8.]*21,angles,(0,0,0),box)[0]=='CLEAR'
 assert classify_region([float('inf')]*21,angles,(0,0,0),box)[0]=='UNKNOWN'
 assert classify_region([2.5]*21,angles,(0,0,0),box)[0]=='BLOCKED'
 assert classify_region([1.]*21,angles,(0,0,0),box)[0]=='UNKNOWN'

def test_invalid_scan_metadata_and_ranges():
 validate_scan([1.]*360,-math.pi,math.pi,math.pi/180,.05,15)
 for data in [([float('nan')]*360,-math.pi,math.pi,math.pi/180,.05,15),([1.]*360,0,1,0,.05,15),([1.]*3,0,math.pi,.1,.05,15)]:
  with pytest.raises(ValueError):validate_scan(*data)


def test_rotated_and_diagonal_geometry():
 assert ray_box((0,0),(math.sqrt(.5),math.sqrt(.5)),(2,3,2,3))==pytest.approx((math.sqrt(8),math.sqrt(18)))
 assert compose_ranges([8.],0,.1,(0,0,math.pi/2),(-1,1,2,3),.05,10)==pytest.approx([2.])
 assert compose_ranges([8.],0,.1,(0,0,0),(20,21,-1,1),.05,10)==[8.]

def test_insufficient_or_partial_coverage_is_unknown():
 assert classify_region([8.]*3,[0,.01,.02],(0,0,0),(2,3,-.5,.5))[0]=='UNKNOWN'


def test_gate_rejects_unobservable_critical_region():
 from types import SimpleNamespace
 from time import monotonic
 from unittest.mock import Mock
 from ec601_obstacles.nodes import Gate
 scan=SimpleNamespace(header=SimpleNamespace(frame_id='base_scan',stamp=None),ranges=[float('inf')]*360,angle_min=-math.pi,angle_increment=math.pi/180)
 gate=SimpleNamespace(health={'valid':True},health_wall=monotonic(),scan=scan,scan_wall=monotonic(),fresh=Mock(),pose=lambda *args:(-2.,-2.,0.),buffer=Mock())
 with pytest.raises(ValueError,match='critical_region_unobservable'):Gate.sensors(gate)
 gate.buffer.lookup_transform.assert_not_called()
