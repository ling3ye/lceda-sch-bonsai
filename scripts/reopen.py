"""Reopen the exact project and wait for the expected pages before readback."""
from contextlib import contextmanager
from pathlib import Path
import time
import eda
from edit_session import inventory, open_hidden, close_hidden
from emit import isolated
from groups import require


@contextmanager
def opened(reg, count):
    path = Path(reg['path'])
    row, known = inventory(path)
    require(row is None, '工程已打开')
    binding = open_hidden(path, known)
    sid = binding.session
    try:
        isolated(sid,reg,reg)
        deadline = time.monotonic()+30
        while True:
            state = eda.provision(sid,dict(op='probe'))
            if state.get('project')==reg['target']['project'] and len(state.get('pages') or [])==count:
                break
            require(time.monotonic()<deadline,'工程未就绪')
            time.sleep(.5)
        yield sid
    finally:
        require(close_hidden(binding)['status']=='closed','未关闭')


def operation(sid,t,pages,op,**opts):
    return eda.migration(sid,dict(target=t,expected=pages,op=op,**opts))
