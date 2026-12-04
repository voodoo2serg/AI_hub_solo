"""Hard validation before canonical assistant output is committed; never executes text."""
import re
from collections import Counter
from fastapi import HTTPException
from sqlalchemy import select
from hub.control import table
from hub.policy import clean

VARIABLE = re.compile(r'\{\{\s*[A-Za-z_][A-Za-z0-9_.]{0,60}\s*\}\}')
PRICE = re.compile(r'\d[\d .,]*\s*(?:₽|руб\w*)', re.IGNORECASE)


def validate(db, job_id, answer):
    clean(answer)
    if len(answer) > 4000 or re.search(r'https?://|www\.|</?[A-Za-z][^>]*>', answer, re.IGNORECASE):
        raise HTTPException(422, 'output_not_allowed')
    request = db.execute(select(table('authoring_requests')).where(
        table('authoring_requests').c.job_id == job_id)).mappings().first()
    if request:
        source = request['spec']['text']
        if Counter(VARIABLE.findall(source)) != Counter(VARIABLE.findall(answer)):
            raise HTTPException(422, 'writer_variables_changed')
        permitted = {re.sub(r'\s+', '', x).lower() for x in PRICE.findall(source)}
        if any(re.sub(r'\s+', '', x).lower() not in permitted for x in PRICE.findall(answer)):
            raise HTTPException(422, 'writer_unverified_price')
