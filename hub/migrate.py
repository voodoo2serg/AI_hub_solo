import os,pathlib
from hub.db import Store
if __name__=='__main__':
    url=os.environ.get('HUB_DATABASE_URL') or pathlib.Path(os.environ['HUB_DATABASE_URL_FILE']).read_text().strip()
    Store(url).migrate()
    print('Applied g1_0001; no destructive downgrade is provided')
