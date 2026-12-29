"""Request a Pages build for an Actions-authored commit, then verify public bytes."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import time
import requests

def check(site, run, n):
    # Query string avoids a stale CDN response. Both URLs point at the same release.
    query=dict(v=run,check=n)
    for path, local in [("tide-live.json","tide-live.json"),("","index.html"),("next.html","next.html")]:
        r=requests.get(site+path,params=query,timeout=12,headers={'Cache-Control':'no-cache'})
        if r.status_code!=200:
            return False
        content=r.content
        if path=='tide-live.json':
            if r.json().get('run')!=run:
                return False
        if content.strip()!=(Path('docs')/local).read_bytes().strip():
            return False
    print("Verified public HTML and data:",site,"run",run,flush=True)
    return True

def main():
    data=json.loads(Path('docs/tide-live.json').read_text())
    repo=os.environ['GITHUB_REPOSITORY']
    owner,name=repo.split('/')
    site=f'https://{owner.lower()}.github.io/{name}/'
    if sys.argv[1]=='build':
        for attempt in range(3):
            result=subprocess.run(['gh','api','--method','POST',f'repos/{repo}/pages/builds','--silent'])
            if result.returncode==0:
                print('Requested Pages build',flush=True)
                break
            time.sleep(8)
        else:
            print('::warning::Pages build request not accepted, checking site first.')
    for i in range(15):
        try:
            if check(site,data['run'],i):
                with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:
                    print(f"\n[网站已核对]({site}?v={data['run']}) · {data['run']}",file=f)
                return
        except (requests.RequestException,ValueError):
            pass
        time.sleep(10)
    raise SystemExit('Live homepage, alternate page or data does not match the commit.')

if __name__ == '__main__':
    main()
