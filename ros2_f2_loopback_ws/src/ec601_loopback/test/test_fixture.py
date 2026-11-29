import math
import pytest
from ec601_loopback.fixture import path_points, pose_error, stationary, corridor_error, scan_matches_room


def test_paths_have_metric_geometry_and_turn():
    straight = path_points("straight")
    turn = path_points("turn")
    assert straight[0] == (-2.0, -2.0, 0.0)
    assert straight[-1] == (0.0, -2.0, 0.0)
    assert turn[0] == straight[0]
    assert turn[-1] == (0.0, 0.0, math.pi/2)
    assert any(0.1 < p[2] < 1.4 for p in turn)
    assert all(math.dist(a[:2],b[:2]) <= 0.101 for a,b in zip(turn,turn[1:]))
    with pytest.raises(ValueError): path_points("unreviewed")


def test_acceptance_requires_heading_velocity_and_position():
    assert pose_error((0,0,-math.pi+.01),(0,0,math.pi-.01))[1] == pytest.approx(.02)
    assert stationary([dict(t=0,x=0,y=0,v=0,w=0),dict(t=.5,x=.005,y=0,v=0,w=0)])
    assert not stationary([dict(t=0,x=0,y=0,v=.2,w=0),dict(t=.5,x=0,y=0,v=0,w=0)])
    assert not stationary([dict(t=0,x=0,y=0,v=0,w=0),dict(t=.5,x=.1,y=0,v=0,w=0)])
    assert corridor_error((0,0),path_points("turn")) == pytest.approx(0)


def test_room_scan_must_match_geometry_not_merely_exist():
    angles=[0,math.pi/2,math.pi,-math.pi/2]
    ranges=[6.8,6.8,2.8,2.8]
    assert scan_matches_room((-2,-2,0),angles,ranges)
    assert not scan_matches_room((-2,-2,0),angles,[math.inf]*4)
    assert not scan_matches_room((-2,-2,0),angles,[1]*4)
