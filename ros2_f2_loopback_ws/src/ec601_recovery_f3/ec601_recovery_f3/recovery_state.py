"""Pure B2 time/outcome and synthetic assistance contracts; no ROS or policy rule."""
import json
import math
from pathlib import Path
import uuid

class RecoveryWindow:
 def __init__(self,horizon=240.):
  self.horizon=horizon;self.origin=None;self.terminal=None;self.completion_time=None
 @property
 def deadline(self):return None if self.origin is None else self.origin+self.horizon
 def blocked(self,stamp):
  if self.origin is None:self.origin=stamp
 def can_commit(self,now):return self.terminal is None and (self.deadline is None or now<self.deadline)
 def choose(self,now,*,clear_ready=False,request_due=False):
  if self.terminal:return 'TERMINAL'
  if self.deadline is not None and now>self.deadline:return 'DEADLINE'
  if self.can_commit(now) and clear_ready:return 'CLEAR'
  if self.can_commit(now) and request_due:return 'REQUEST'
  return 'WAIT'
 def complete(self,now,*,qualified):
  if self.terminal or not qualified or (self.deadline is not None and now>self.deadline):return False
  self.terminal='ARRIVED';self.completion_time=now;return True
 def expire(self,now):
  if self.terminal or self.deadline is None or now<=self.deadline:return False
  self.terminal='UNRESOLVED';return True
 def metrics(self,original_time,requests):
  elapsed=None if self.completion_time is None or self.origin is None else self.completion_time-self.origin
  unresolved=None if self.terminal is None else self.terminal!='ARRIVED'
  end=self.horizon if unresolved else elapsed
  delay=None if end is None else max(0.,min(end,self.horizon)-original_time)
  return dict(recovery_origin=self.origin,deadline_origin=self.origin,deadline=self.deadline,completion_time=self.completion_time,recovery_elapsed=elapsed,unresolved=unresolved,censored_delay=delay,requests=requests,individual_cost=None if delay is None else delay+30*requests+240*int(unresolved),objective='E[censored delay] + 30 E[requests] + 240 P(unresolved)')


def validate_assistance(event):
 keys={'schema_version','episode_id','request_id','initiated_at','status','stamp'}
 if not isinstance(event,dict) or set(event)!=keys or type(event['schema_version']) is not int or event['schema_version']!=1:raise ValueError('invalid assistance schema')
 if any(not isinstance(event[k],str) or not 1<=len(event[k])<=64 for k in ['episode_id','request_id']):raise ValueError('invalid assistance identity')
 if event['status'] not in ('REQUESTED','ACKNOWLEDGED','COMPLETED'):raise ValueError('invalid assistance status')
 if any(type(event[k]) not in (int,float) or not math.isfinite(event[k]) or event[k]<0 for k in ['initiated_at','stamp']) or event['stamp']<event['initiated_at']:raise ValueError('invalid assistance timestamp')
 return event

class AssistanceHistory:
 def __init__(self,episode):
  self.episode=episode;self.request=None;self.acknowledged_at=None;self.completed_at=None;self.cleared_at=None
 @property
 def count(self):return int(self.request is not None)
 @property
 def status(self):return 'COMPLETED' if self.completed_at is not None else 'ACKNOWLEDGED' if self.acknowledged_at is not None else 'REQUESTED' if self.request else 'NONE'
 def initiate(self,now):
  if self.request is None:self.request=dict(schema_version=1,episode_id=self.episode,request_id=uuid.uuid4().hex,initiated_at=now,status='REQUESTED',stamp=now)
  return dict(self.request)
 def apply(self,event,*,terminal=False):
  validate_assistance(event)
  if terminal or self.request is None or any(event[k]!=self.request[k] for k in ['episode_id','request_id','initiated_at']):return False
  if event['status']=='ACKNOWLEDGED' and self.acknowledged_at is None and self.completed_at is None:self.acknowledged_at=event['stamp'];return True
  if event['status']=='COMPLETED' and self.completed_at is None:self.completed_at=event['stamp'];return True
  return False
 def record(self):return dict(episode_id=self.episode,request=self.request,acknowledged_at=self.acknowledged_at,completed_at=self.completed_at,cleared_at=self.cleared_at,status=self.status)
 def restore(self,record):
  if record['episode_id']!=self.episode:raise ValueError('assistance episode mismatch')
  if record['request'] is not None:validate_assistance(record['request'])
  for key in ['request','acknowledged_at','completed_at','cleared_at']:setattr(self,key,record[key])

class AssistanceRegistry:
 """Single endpoint local journal; atomic replacement, no distributed delivery claim."""
 def __init__(self,path=None):
  self.path=Path(path) if path else None;self.records=json.loads(self.path.read_text()) if self.path and self.path.exists() else {}
 @property
 def logical_requests(self):return len(self.records)
 @property
 def completions(self):return sum(r['completed_at'] is not None for r in self.records.values())
 def save(self):
  if self.path:
   self.path.parent.mkdir(parents=True,exist_ok=True);temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(self.records,indent=2)+'\n');temp.replace(self.path)
 def receive(self,event,now):
  validate_assistance(event)
  if event['status']!='REQUESTED':raise ValueError('expected REQUESTED')
  key=event['request_id'];previous=self.records.get(key)
  if previous and previous['request']!=event:raise ValueError('request ID reused with changed facts')
  if not previous:
   if len(self.records)>=128:raise ValueError('bounded assistance registry full')
   self.records[key]=dict(request=dict(event),received_at=now,completed_at=None,deliveries=0)
  self.records[key]['deliveries']+=1;self.save()
  return {**event,'status':'ACKNOWLEDGED','stamp':now}
 def complete(self,event,now):
  validate_assistance(event);record=self.records.get(event['request_id'])
  if event['status']!='COMPLETED' or record is None or any(event[k]!=record['request'][k] for k in ['episode_id','initiated_at']):raise ValueError('completion has no matching request')
  if record['completed_at'] is None:record['completed_at']=now;self.save()
  return {**record['request'],'status':'COMPLETED','stamp':record['completed_at']}
