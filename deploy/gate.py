"""Operator-only YC promotion. Default is a read-only comparison. Never edit DNS."""
import argparse
import os
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess

FUNCTION=os.getenv('AELPROD_FUNCTION_ID','')
PROD='production'

def need(ok,label):
    if not ok:
        raise ValueError(label)

def snapshot(path):
    # A consistent, private SQLite Backup API export. Never send local data to YC.
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN')
        need(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'integrity')
        need(not db.execute('PRAGMA foreign_key_check').fetchall(),'foreign keys')
        need(db.execute('select count(*) from links').fetchone()[0]>0,'empty source')
        return hashlib.sha256('\n'.join(db.iterdump()).encode()).hexdigest()

def yc(*args):
    p=subprocess.run(['yc','serverless','function',*args,'--format','json'],
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=60)
    need(p.returncode==0,'YC command failed or status unknown. Check tags before any retry.')
    return json.loads(p.stdout)

def current(tag):
    a=yc('version','get-by-tag','--function-id',FUNCTION,'--tag',tag)
    if isinstance(a,dict) and 'versions' in a: a=a['versions']
    if isinstance(a,list): [a]=a
    need(a.get('function_id',a.get('functionId'))==FUNCTION and tag in a['tags'],'wrong tag')
    need(a['runtime']=='python312' and a['entrypoint']=='cloud_function.handler','wrong runtime')
    return a['id']

def check(a):
    need(re.fullmatch('[a-z0-9]{20}',FUNCTION),'set verified AELPROD_FUNCTION_ID')
    need(re.fullmatch('[a-f0-9]{40}',a.sha),'full source SHA required')
    need(all(re.fullmatch('[a-z0-9]{20}',v) for v in (a.new,a.old)) and a.new!=a.old,'version IDs')
    tag='rc-'+a.sha[:12]
    def tags():
        need(current(PROD)==a.old and current(tag)==a.new,'version moved')
    tags()
    digest=snapshot(a.backup)
    data=yc('invoke','--id',FUNCTION,'--tag',tag,'--data','{"aelprod_check_v20":true}')
    if isinstance(data,str): data=json.loads(data)
    need(all(data.get(k) is True for k in ('verified','admin','crew','isolated_write')),'private audit')
    need(data.get('reader_pages')==12 and data.get('release')=='2.1.2','interface mismatch')
    need(data.get('source')==a.sha and data.get('snapshot')==digest,'code or data mismatch')
    need(data.get('revision',0)>0 and data.get('routes',0)>0,'invalid migration')
    tags()
    print('MATCH source, private snapshot, redirects, RU/EN and isolated write')
    if a.promote is None:
        print('Comparison only. DNS, tags and services unchanged.')
        return
    need(a.promote==a.new and a.single_writer and data.get('writable') is True,'promotion blocked')
    # No remove-tag window. Exclusive management lock required during this step.
    yc('version','set-tag','--id',a.new,'--tag',PROD)
    need(current(PROD)==a.new,'tag not confirmed. Inspect before retry.')
    print('YC production tag confirmed. Check gateway and DNS separately.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('sha','new','old'): p.add_argument('--'+k,required=True)
    p.add_argument('--backup',required=True,type=Path)
    p.add_argument('--promote',metavar='REPEAT_NEW_VERSION_ID')
    p.add_argument('--single-writer',action='store_true',help='Confirm old writes are fenced and requests queued')
    try:
        check(p.parse_args())
    except Exception as e:
        raise SystemExit('STOP. Verify access, tags, backup and one writer. No automatic retry. '+type(e).__name__)
