"""Public availability during migration. Only anonymous GET /healthz, no retries or redirects."""
import argparse
import datetime
import re
import time
from verify_release import public

def monitor(samples,delay,sha=None,fetch=public):
    failed=0
    for i in range(samples):
        started=time.monotonic()
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
        try:
            status,h,body=fetch('/healthz')
            rev=h.get('x-aelprod-revision','')
            marked=bool(re.fullmatch('[a-f0-9]{40}',rev))
            ok=status==200 and body==b'ok' and (not sha or rev==sha)
            label=rev[:12] if marked else 'no-sha'
        except Exception as e:
            ok=False
            label=type(e).__name__
        failed+=int(not ok)
        print(stamp,'OK' if ok else 'FAIL',label,round(1000*(time.monotonic()-started)),'ms',flush=True)
        if i+1<samples: time.sleep(max(0,delay-time.monotonic()+started))
    return int(failed>0)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--samples',type=int,default=120)
    p.add_argument('--interval',type=int,default=10)
    p.add_argument('--sha')
    a=p.parse_args()
    if a.samples<1 or a.interval<5 or (a.sha is not None and not re.fullmatch('[a-f0-9]{40}',a.sha)):
        p.error('Check samples, interval (>=5 s) or full source SHA')
    raise SystemExit(monitor(a.samples,a.interval,a.sha))
