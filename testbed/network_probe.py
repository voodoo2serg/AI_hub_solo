"""Run only inside the offline container. No production destinations are used."""
import errno,json,pathlib,socket

def probe():
    interfaces=[x.split(':',1)[0].strip() for x in pathlib.Path('/proc/net/dev').read_text().splitlines()[2:]]
    assert interfaces==['lo'], 'Expected a network=none namespace'
    checks=[]
    for channel,port in [('email',587),('telegram',443),('payment',443),('lms',8443)]:
        with socket.socket() as connection:
            connection.settimeout(1)
            result=connection.connect_ex(('192.0.2.1',port))
            assert result in {errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EPERM,errno.EACCES},result
            checks.append({'channel':channel,'blocked':True,'errno':result})
    print(json.dumps({'status':'PASS','scope':'OS namespace isolation, documentation IP only, no real provider requests','interfaces':interfaces,'checks':checks}))
if __name__=='__main__':probe()
