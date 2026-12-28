"""Profile-local, single-client render sessions. No network listener or PID signalling."""
from contextlib import contextmanager, redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid

from .config import config_path, profile
from .errors import SVError
from .io import configure_utf8, read_json, write_json
from .native_transport import NativeSession, library_path


def directory(name):
    # Do not put a command mailbox next to an arbitrary project/config file.
    base = Path(os.environ.get('LOCALAPPDATA', Path.home()/'.cache'))
    key = json.dumps([str(config_path().resolve()), name]).encode()
    return base/'sv2cli'/'workers'/hashlib.sha256(key).hexdigest()[:24]


@contextmanager
def _lock(path):
    """Use an OS lock so a dead worker cannot leave a live session behind."""
    with path.open('a+b') as f:
        f.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        except PermissionError:
            yield False
        else:
            yield True


def _running(root):
    if not root.exists():
        return False
    with _lock(root/'server.lock') as acquired:
        return not acquired


def _retry(operation):
    # Windows may briefly deny access during atomic replacement.
    for attempt in range(20):
        try:
            return operation()
        except (PermissionError, SVError) as exc:
            if attempt == 19 or (isinstance(exc, SVError) and not isinstance(exc.__cause__, PermissionError)):
                raise
            time.sleep(.01)


def _publish(path, value):
    _retry(lambda: write_json(path, value, force=True))


def status(name):
    root = directory(name)
    if not _running(root):
        return {'status': 'stopped'}
    if not (root/'state.json').exists():
        return {'status': 'starting'}
    return _retry(lambda: read_json(root/'state.json'))


def _identity(cfg):
    plugin = Path(cfg.get('plugin') or '').resolve()
    if not cfg.get('plugin') or not plugin.exists():
        raise SVError('VST3 instrument plugin not found', 'plugin_missing')
    host = library_path(cfg)
    return dict(nativeHost=host, plugin=str(plugin),
                nativeHostSHA256=hashlib.sha256(Path(host).read_bytes()).hexdigest())


def _wait(test, timeout, message):
    deadline = time.monotonic() + timeout
    while not test():
        if time.monotonic() >= deadline:
            raise SVError(message, 'worker_timeout')
        time.sleep(.05)


def control(name, action):
    if action == 'status':
        return status(name)
    root = directory(name)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _lock(root/'client.lock') as acquired:
        if not acquired:
            raise SVError('Worker is busy', 'worker_busy')
        current = status(name)
        if action == 'stop':
            if current['status'] != 'stopped':
                (root/(current['session']+'.stop')).touch()
                _wait(lambda: not _running(root), 15, 'Worker shutdown timed out')
            return {'status': 'stopped'}
        if action != 'start':
            raise SVError('Unknown worker action')
        if current['status'] != 'stopped':
            return current
        _identity(profile(name))
        token = uuid.uuid4().hex
        log = root/'server.log'
        with log.open('wb') as stream:
            process = subprocess.Popen(
                [sys.executable, '-m', 'sv2cli.worker', name, token],
                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                start_new_session=os.name != 'nt')
        def ready():
            if process.poll() is not None:
                raise SVError(f'Worker startup failed: {log.read_text("utf8",errors="replace")[-800:]}',
                              'worker_start_failed')
            return (root/'state.json').exists() and status(name).get('session') == token
        try:
            _wait(ready, 30, f'Worker startup timed out. See {log}')
        except BaseException:
            if process.poll() is None:
                process.kill()
                process.wait()
            raise
        return status(name)


def _progress(stream, summary):
    while True:
        pos = stream.tell()
        line = stream.readline()
        if not line.endswith(b'\n'):
            stream.seek(pos)
            break
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not summary or event.get('event') != 'native_render_progress':
            print(json.dumps(event, ensure_ascii=False), file=sys.stderr, flush=True)


def submit(name, session, job_path, timeout, summary):
    root = directory(name)
    token = uuid.uuid4().hex
    log = job_path.with_name('worker.log')
    deadline = time.monotonic() + timeout
    request = root/(session+'-'+token+'.request')
    reply = root/(token+'.reply')
    with _lock(root/'client.lock') as acquired:
        if not acquired:
            raise SVError('Worker is busy', 'worker_busy')
        if status(name).get('session') != session:
            raise SVError('Worker stopped or restarted', 'worker_changed')
        log.touch(exist_ok=False)
        try:
            _publish(request, {'job': str(job_path), 'deadline': deadline})
            with log.open('rb') as stream:
                while True:
                    _progress(stream, summary)
                    if reply.exists():
                        value = _retry(lambda: read_json(reply))
                        _progress(stream, summary)
                        if 'error' in value:
                            raise SVError(f"{value['error']}. Worker log: {log}", value['code'])
                        return
                    if time.monotonic() >= deadline:
                        raise SVError(f'Render timed out. Worker discarded. Log: {log}', 'render_timeout')
                    if not _running(root) and not reply.exists():
                        raise SVError(f'Worker exited during rendering. Log: {log}', 'worker_exited')
                    time.sleep(.08)
        finally:
            # Revoking the request also cancels a blocked native render.
            _retry(lambda: request.unlink(missing_ok=True))
            _retry(lambda: reply.unlink(missing_ok=True))


def _watch(request, deadline, finished):
    while not finished.wait(.1):
        if not request.exists() or time.monotonic() >= deadline:
            os._exit(2)


def _serve(name, token, native, identity):
    from .render_worker import run
    root = directory(name)
    state = dict(session=token, pid=os.getpid(), jobs=0, sampleRate=None, **identity)
    def publish(phase):
        _publish(root/'state.json', dict(state, status=phase))
    publish('ready')
    stop = root/(token+'.stop')
    previous = None
    while True:
        native.idle()
        time.sleep(.04)
        if stop.exists():
            stop.unlink()
            return
        request = next((p for p in root.glob(token+'-*.request') if p != previous), None)
        if request is None:
            continue
        previous = request
        reply = root/(request.stem.split('-', 1)[1]+'.reply')
        try:
            command = _retry(lambda: read_json(request))
        except SVError as exc:
            if isinstance(exc.__cause__, FileNotFoundError):
                continue
            raise
        path = Path(command['job'])
        finished = threading.Event()
        threading.Thread(target=_watch, args=(request,command['deadline'],finished), daemon=True).start()
        try:
            publish('busy')
            job = read_json(path)
            if (job['nativeHost'] != identity['nativeHost'] or
                    str(Path(job['plugin']).resolve()) != identity['plugin'] or
                    Path(job['work']) != path.parent):
                raise SVError('Worker configuration mismatch', 'worker_mismatch')
            with path.with_name('worker.log').open('a',encoding='utf8') as stream, redirect_stdout(stream):
                run(job, native)
            state.update(jobs=native.jobs, sampleRate=job['sampleRate'])
            publish('ready')
        except Exception as exc:
            finished.set()
            publish('failed')
            _publish(reply, {'error': str(exc), 'code': getattr(exc,'code','render_failed')})
            # Never admit work after an uncertain state change or failed audio gate.
            os._exit(1)
        finished.set()
        _publish(reply, {'ok': True})


def main(name, token):
    configure_utf8()
    root = directory(name)
    with _lock(root/'server.lock') as acquired:
        if not acquired:
            raise SVError('Worker already running', 'worker_busy')
        identity = _identity(profile(name))
        native = NativeSession(identity['nativeHost'])
        _serve(name, token, native, identity)
        native.close()


if __name__ == '__main__':
    main(*sys.argv[1:])
    os._exit(0)
