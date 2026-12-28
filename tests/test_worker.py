"""Cross-process session tests. Fake processor, real CLI worker/IPC lifecycle."""
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from sv2cli import worker
from sv2cli.errors import SVError
from sv2cli.io import write_json
from sv2cli.render import render


FAKE = """
from sv2cli import worker, render_worker
import sys, time
class Native:
    def __init__(self, path): self.jobs = 0
    def idle(self): pass
    def close(self): pass
def run(job, native):
    if job.get('fail'):
        raise worker.SVError('Bad score', 'project_load_mismatch')
    if job.get('wait'): time.sleep(10)
    native.jobs += 1
    render_worker.event('done', n=native.jobs)
worker.NativeSession = Native
render_worker.run = run
worker.main(*sys.argv[1:])
"""


@pytest.fixture
def local(tmp_path, monkeypatch):
    plugin = tmp_path/'test.vst3'
    host = tmp_path/'host'
    for path in (plugin,host):
        path.write_bytes(b'test')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setenv('SV2CLI_CONFIG', str(tmp_path/'settings.json'))
    monkeypatch.setenv('SV2CLI_PLUGIN', str(plugin))
    monkeypatch.setenv('SV2CLI_NATIVE_HOST', str(host))
    real = subprocess.Popen
    processes = []
    def launch(argv, **kwargs):
        assert argv[1:3] == ['-m','sv2cli.worker']
        p = real([sys.executable,'-c',FAKE,*argv[3:]], **kwargs)
        processes.append(p)
        return p
    monkeypatch.setattr(subprocess,'Popen',launch)
    def submit(session, i, timeout=5, **extra):
        folder = tmp_path/f'task-{i}'
        folder.mkdir()
        path = folder/'job.json'
        write_json(path,dict(work=str(folder),plugin=str(plugin),nativeHost=str(host),sampleRate=44100,**extra))
        worker.submit('default',session,path,timeout,False)
        return json.loads((folder/'worker.log').read_text())
    yield submit
    for p in processes:
        if p.poll() is None:
            p.kill()
        p.wait()


def test_reuse_status_and_clean_restart(local):
    assert worker.status('default')['status']=='stopped'
    first=worker.control('default','start')
    assert worker.control('default','start')==first
    for i in range(3):
        assert local(first['session'],i)==dict(event='done',n=i+1)
    status=worker.status('default')
    assert status['pid']==first['pid'] and status['jobs']==3
    assert worker.control('default','stop')==worker.control('default','stop')=={'status':'stopped'}
    new=worker.control('default','start')
    assert new['session']!=first['session']
    with pytest.raises(SVError) as exc:
        local(first['session'],4)
    assert exc.value.code=='worker_changed'
    assert local(new['session'],5)['n']==1
    worker.control('default','stop')


@pytest.mark.parametrize('params,code',[({'fail':True},'project_load_mismatch'),
                                         ({'wait':True,'timeout':.5},'render_timeout')])
def test_failed_worker_is_discarded(local,params,code):
    first=worker.control('default','start')
    with pytest.raises(SVError) as exc:
        local(first['session'],0,**params)
    assert exc.value.code==code
    worker._wait(lambda: worker.status('default')['status']=='stopped',3,'worker still running')


def test_render_routing_and_busy_lock(project, tmp_path, local, monkeypatch):
    src=tmp_path/'song.svp'
    project.save(src)
    def cold(*args): raise SVError('cold path','cold')
    def hot(*args): raise SVError('session path','hot')
    monkeypatch.setattr('sv2cli.render._worker',cold)
    monkeypatch.setattr(worker,'submit',hot)
    def expect(n,expected,**kwargs):
        with pytest.raises(SVError) as exc:
            render(src,tmp_path/f'{n}.wav',**kwargs)
        assert exc.value.code==expected
    expect(1,'cold')
    worker.control('default','start')
    expect(2,'hot')
    expect(3,'cold',cold=True)
    with worker._lock(worker.directory('default')/'client.lock') as locked:
        assert locked
        with pytest.raises(SVError) as exc:
            worker.control('default','stop')
        assert exc.value.code=='worker_busy'
    worker.control('default','stop')
