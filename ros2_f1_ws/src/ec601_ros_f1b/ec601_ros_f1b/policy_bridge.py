"""One owned venv subprocess, bounded JSONL I/O, no shell or package sharing."""
from os import environ
import os
from pathlib import Path
import selectors
import subprocess
from time import monotonic
from .protocol import MAX_LINE,decode,encode,validate_request,validate_response

WORKER_SCRIPT=Path(environ['EC601_WORKSPACE_ROOT'] + '/ros2_f1_ws/src/ec601_ros_f1b/ec601_ros_f1b/policy_worker.py')
VENV_PYTHON=environ['EC601_WORKSPACE_ROOT'] + '/.venv/bin/python'


class PolicyClient:
    def __init__(self,episode_id,fixture_id,stderr_path,*,command=None,timeout=1.0):
        self.episode_id,self.fixture_id,self.timeout=episode_id,fixture_id,timeout
        self.counter=0
        self.stderr_path=Path(stderr_path);self.stderr_path.parent.mkdir(parents=True,exist_ok=True)
        self.stderr=self.stderr_path.open('wb')
        self.process=subprocess.Popen(command or [VENV_PYTHON,'-I','-B',str(WORKER_SCRIPT)],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=self.stderr,bufsize=0,start_new_session=True)
        os.set_blocking(self.process.stdin.fileno(),False)
        os.set_blocking(self.process.stdout.fileno(),False)

    def query(self,op,sim_time,*,origin=None,state='HOLDING',blockage='BLOCKED',request_sent=False):
        self.counter+=1
        request=dict(schema_version=1,request_id=f'r{self.counter:06d}',episode_id=self.episode_id,sim_time=float(sim_time),
            origin=origin,state=state,op=op,fixture_id=self.fixture_id,request_sent=request_sent,
            observation=dict(synthetic=True,blockage=blockage))
        validate_request(request)
        if self.process.poll() is not None:raise RuntimeError('policy worker exited')
        pending=memoryview(encode(request));received=bytearray();deadline=monotonic()+self.timeout
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdin,selectors.EVENT_WRITE)
            selector.register(self.process.stdout,selectors.EVENT_READ)
            while True:
                remaining=deadline-monotonic()
                if remaining<=0:raise TimeoutError('policy IPC watchdog')
                ready=selector.select(remaining)
                if not ready:raise TimeoutError('policy IPC watchdog')
                for key,mask in ready:
                    if key.fileobj is self.process.stdin:
                        try:count=os.write(key.fd,pending)
                        except BrokenPipeError as error:raise RuntimeError('policy worker stdin closed') from error
                        pending=pending[count:]
                        if not pending:selector.unregister(self.process.stdin)
                    else:
                        data=os.read(key.fd,MAX_LINE+1)
                        if not data:raise RuntimeError('policy worker stdout closed')
                        received.extend(data)
                        if len(received)>MAX_LINE:raise ValueError('oversized IPC response')
                        if b'\n' in received:
                            line,extra=bytes(received).split(b'\n',1)
                            if extra:raise ValueError('unsolicited extra IPC response')
                            return validate_response(decode(line+b'\n'),request)

    def close(self):
        if self.process.stdin and not self.process.stdin.closed:self.process.stdin.close()
        try:self.process.wait(timeout=.25)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:self.process.wait(timeout=.25)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=.5)
        if self.process.stdout and not self.process.stdout.closed:self.process.stdout.close()
        if not self.stderr.closed:self.stderr.close()

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
