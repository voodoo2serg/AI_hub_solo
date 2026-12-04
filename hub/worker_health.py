"""Worker liveness is independent of API/schema and model availability."""
import time
from sqlalchemy import insert,select,update
from hub.control import table,lock


def beat(store,state):
    if state not in {'ready','disabled','degraded'}:raise ValueError('invalid_worker_state')
    t=table('worker_health')
    with store.engine.begin() as db:
        lock(db)
        if not db.execute(update(t).where(t.c.id=='model-worker').values(seen=time.time(),state=state)).rowcount:
            db.execute(insert(t).values(id='model-worker',seen=time.time(),state=state))


def status(store):
    with store.engine.connect() as db:
        row=db.execute(select(table('worker_health')).where(table('worker_health').c.id=='model-worker')).mappings().first()
    if not row or time.time()-row['seen']>120:return {'status':'unavailable'}
    return {'status':row['state']}


if __name__=='__main__':
    from hub.config import Settings
    from hub.db import Store
    settings=Settings.environment();store=Store(settings.database_url)
    try:raise SystemExit(0 if status(store)['status'] in {'ready','disabled'} else 1)
    finally:store.engine.dispose()
