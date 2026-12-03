"""ClamAV INSTREAM: fail closed on missing scanner, errors or unscanned content."""
import asyncio
import os
import struct
from fastapi import HTTPException

class ClamdScanner:
    async def scan(self,data):
        host=os.getenv("HUB_CLAMD_HOST","")
        if host not in {"clamav","mailu-antivirus","antivirus","mailu-antivirus-1","127.0.0.1","localhost"}:raise HTTPException(503,"scanner_not_configured")
        writer=None
        try:
            reader,writer=await asyncio.wait_for(asyncio.open_connection(host,3310),3)
            writer.write(b"zINSTREAM\0")
            for start in range(0,len(data),65536):
                chunk=data[start:start+65536];writer.write(struct.pack("!I",len(chunk))+chunk)
                await asyncio.wait_for(writer.drain(),3)
            writer.write(struct.pack("!I",0));await writer.drain()
            result=await asyncio.wait_for(reader.readuntil(b"\0"),15)
            if len(result)>1024 or result.rstrip(b"\0\n")!=b"stream: OK":raise HTTPException(422,"quarantined_file")
        except (OSError,asyncio.TimeoutError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):
            raise HTTPException(503,"scanner_unavailable") from None
        finally:
            if writer:writer.close();await writer.wait_closed()
