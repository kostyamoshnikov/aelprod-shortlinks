#!/usr/bin/env python3
"""Offline by default. Check only, or regenerate download fields in a staging checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import urllib.request

from apk_info import inspect_apk, certificate, require

HERE = Path(__file__).resolve().parent
VERSION = r'[0-9]{1,6}\.[0-9]{1,6}(?:\.[0-9]{1,6})?'
# Only distribution channels are mapped here. No release numbers in the mapping.
HOME = ('index.html','en/index.html')
APP = ('app/index.html','en/app/index.html')
LOCAL = {
 'aelita': {
   'AELITA': ('AELITA','ru.aelitaproduction.web', HOME + APP),
   'CREW': ('AELITA-CREW','ru.aelitaproduction.crew.web', ('admin/team/index.html',)),
   'Links': ('AELITA-Links','ru.aelprod.links.web', ('links/index.html',)),
   'Randomizer': ('randomizer/AELITA-Randomizer','ru.aelita.randomizer', ('randomizer/index.html',))},
 'orgculture': {
   'Orgculture': ('Orgculture','ru.orgculture.web', HOME+('app/index.html',)),
   'MEDIA': ('MEDIA','online.orgculture.media.web', ('media/index.html','en/media/index.html')),
   'Replika': ('stickers/Replika','ru.orgculture.replika', ('stickers/packs.js',))},
 'koroche': {'Koroche': ('Koroche','ru.korochedance.web',HOME+APP)},
 'abdulova': {'Abdulova': ('Abdulova','ru.katyaabdulova.web',HOME)},
 'bychkova': {'Bychkova': ('Bychkova','ru.yuliabychkova.web',HOME)}
}
DUAL = ('index.html','en.html','app/index.html','app/en.html')
REMOTE = {
 'kashtanka-artist-site': ('Kashtanka','Robot-Kashtanka',DUAL),
 'robot-kostya-site': ('Kostya','Robot-Kostya',DUAL),
 'theatre': ('Theatre','Interactive-Theatre',('build.py',))
}
SERVER = 'aelprod-shortlinks'
RELEASE_PACKAGES = {'Kashtanka':'ru.kashtankaartist.web','Kostya':'ru.robotkostya.web',
                    'Theatre':'io.github.treplevrobot.theatre'}
PROJECTS = (*LOCAL, SERVER, *REMOTE, 'society')


def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, 'Duplicate JSON field ' + key)
        out[key] = value
    return out


def once(text, regex, fn, label):
    result, count = re.subn(regex,fn,text,flags=re.S)
    require(count == 1, f'{label}: expected exactly one match, got {count}')
    return result


def attr(tag, name, value):
    return once(tag, r'(\s'+re.escape(name)+r'=")[^"]*(")',lambda m:m[1]+value+m[2],name)


def anchor(text, selector, href, filename):
    def fix(m):
        tag = attr(m[0],'href',href)
        if filename:
            tag = attr(tag,'download',filename)
        else:
            require(not re.search(r'\sdownload\b',tag),'Split page must not force a download')
        return tag
    return once(text,r'<a\b(?=[^>]*\s'+selector+r')[^>]*>',fix,selector)


def offer(text, key, v, url, filename):
    def fix(m):
        s = m[0]
        require(s.count('data-product="'+key+'"') == 1,'Wrong product '+key)
        if key == 'Links':
            def titles(match):
                return attr(attr(match[0],'data-ru','AELITA Links '+v),'data-en','AELITA Links '+v)
            s = once(s,r'<div id="mobile-offer"[^>]*>',titles,'Links labels')
            s = once(s,r'<strong class="mo-name">[^<]*</strong>',
                     '<strong class="mo-name">AELITA Links '+v+'</strong>', 'Links fallback')
        else:
            # Leave intentionally unnumbered names alone. Sync a numeric suffix if present.
            def title(t):
                return t[1]+re.sub(r'\s'+VERSION+'$', ' '+v, t[2])+t[3]
            s = once(s,r'(<strong class="mo-name">)([^<]*)(</strong>)',title,'fallback')
            def names(t):
                a=t[0]
                for lang in ('ru','en'):
                    a=once(a,r'( data-'+lang+r'=")([^"]+)(")',title,lang)
                return a
            s=once(s,r'<div id="mobile-offer"[^>]*>',names,'product labels')
        return anchor(s,'class="mo-get"',url,filename)
    return once(text,r'<!-- mobile-offer:start -->.*?<!-- mobile-offer:end -->',fix,'offer '+key)


def other_fields(text, key, v, file):
    name = Path(file).name
    if key == 'CREW':
        text = anchor(text,'id="team-apk"','/'+file,name)
        return once(text,r'(<a id="team-apk"[^>]*><span><strong>)[^<]*(</strong>)',
                    lambda m:m[1]+'AELITA CREW '+v+m[2],'CREW row')
    if key == 'Randomizer':
        def fix(m):
            tag=attr(attr(attr(m[1],'href','./'+name),'download',name),'data-en','Download Android APK '+v)
            return tag+'Скачать APK для Android '+v+'</a>'
        return once(text,r'(<a\b(?=[^>]*AELITA-Randomizer-)[^>]*>)[^<]*</a>',fix,'Randomizer')
    if key == 'Replika':
        def link(m):
            s = m[0]
            for label in ('Download','Скачать'):
                s=once(s,label+r' APK '+VERSION,label+' APK '+v,label)
            s=once(s,r"a\.href='[^']*'","a.href='https://orgculture.ru/"+file+"'",'Replika href')
            return once(s,r"a\.download='[^']*'","a.download='"+name+"'",'Replika file')
        return once(text,r'function androidLink\(\)\{[^{}]*\}',link,'Replika')
    return text


def version_tuple(v):
    require(isinstance(v,str) and re.fullmatch(VERSION,v), 'Invalid release version')
    return tuple(map(int,v.split('.')))


def locked_path(root, relative):
    p=root / relative
    require(p.resolve().is_relative_to(root.resolve()) and not p.is_symlink(),'Path outside project or symbolic link: '+str(relative))
    return p


def local_apk(root, item):
    v = item['versionName']
    if item['key']!='AELITA':
        return locked_path(root,item['file']).read_bytes(), []
    d = locked_path(root,'app/android-'+v)
    parts = sorted(x.name for x in d.glob('*.part'))
    require(parts == [f'p0{i}.part' for i in range(4)], 'Need exactly p00–p03.part')
    data=[locked_path(d,name).read_bytes() for name in parts]
    sizes = [len(f) for f in data]
    require(sizes[:3] == [12000000]*3 and 0 < sizes[3] <= 12000000, 'Invalid split size')
    index = locked_path(d,'index.html').read_text('utf-8')
    for literal in ('Android '+v+'</title>', '<h1>Android '+v+'</h1>', 'download="'+item['file']+'"',
                    'new Uint8Array('+str(sum(sizes))+')', 'i<4;', "fetch('p0'+i+'.part'",
                    'i===3?'+str(sizes[3])+':12000000', 'bytes.set(data,12000000*i)',
                    "digest!=='"+item['sha256']+"'", f'APK · {sum(sizes)/1e6:.2f} MB'):
        require(literal in index, 'Check split installer: '+literal)
    return b''.join(data),[dict(file=n,bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in zip(parts,data)]


def local_manifest(root, repo):
    doc=json.loads(locked_path(root,'apps-current.json').read_bytes(),object_pairs_hook=unique)
    entries=doc['apps']
    require(isinstance(entries,list) and len(entries)==len(LOCAL[repo]) and
            {i['key'] for i in entries}==set(LOCAL[repo]),repo+': unexpected, duplicate or missing app')
    for a in entries:
        key=a['key']
        prefix,package,paths=LOCAL[repo][key]
        v=a['versionName']
        version_tuple(v)
        require(a['package']==package and a['file']==f'{prefix}-{v}.apk', key+': wrong file or package')
        require(type(a['versionCode']) is int and a['versionCode']>0 and type(a['bytes']) is int and a['bytes']>0,
                key+': invalid manifest numbers')
        require(re.fullmatch('[a-f0-9]{64}',a['sha256']),key+': bad checksum field')
        if a.get('previousFile'):
            old=re.fullmatch(re.escape(prefix)+'-('+VERSION+r')\.apk',a['previousFile'])
            require(old and version_tuple(old[1])<version_tuple(v),key+': previousFile must be older')
        blob,parts=local_apk(root,a)
        actual=inspect_apk(blob)
        for field,value in actual.items():
            require(a.get(field)==value, key+': APK mismatch '+field)
        yield a,blob,parts,paths


def release(repo, live):
    key, prefix, paths = REMOTE[repo]
    if live:
        url='https://api.github.com/repos/treplevrobot-lang/'+repo+'/releases?per_page=100'
        with urllib.request.urlopen(url,timeout=25) as response:
            rows=json.load(response,object_pairs_hook=unique)
        rows=[r for r in rows if not r['draft'] and not r['prerelease'] and re.fullmatch('android-'+VERSION,r['tag_name'])]
        r=max(rows,key=lambda x:version_tuple(x['tag_name'][8:]))
    else:
        r=json.loads((HERE/'releases.json').read_bytes(),object_pairs_hook=unique)[repo]
    require(not r['draft'] and not r['prerelease'] and r['published_at'] and r['tag_name'].startswith('android-'),'Release is not final')
    v=r['tag_name'][8:]
    version_tuple(v)
    name=prefix+'-'+v+'.apk'
    assets=[a for a in r['assets'] if a['name']==name]
    require(len(assets)==1,'Missing or ambiguous GitHub APK')
    asset=assets[0]
    url='https://github.com/treplevrobot-lang/'+repo+'/releases/download/android-'+v+'/'+name
    require(asset['state']=='uploaded' and asset['size']>0 and asset['browser_download_url']==url and
            re.fullmatch('sha256:[a-f0-9]{64}',asset['digest']), 'Invalid release asset')
    return key,paths,dict(versionName=v, file=name, bytes=asset['size'],sha256=asset['digest'][7:],url=url)


class Plan:
    def __init__(self, base):
        self.base=base
        self.changes={}
        self.evidence={}
        self.links=None

    def change(self, repo, path, transform):
        p=locked_path(self.base/repo,path)
        old=p.read_bytes()
        new=transform(old.decode('utf-8')).encode('utf-8')
        if new!=old:
            require(p not in self.changes,'Conflicting transformations')
            self.changes[p]=(old,new)
            return True
        return False

    def cache(self, repo, path, pattern):
        self.change(repo,path,lambda t:once(t,pattern,lambda m:m[1]+str(int(m[2])+1)+m[3],'cache '+path))

    def local(self,repo):
        for a,blob,parts,paths in local_manifest(self.base/repo,repo):
            k,v,f=a['key'],a['versionName'],a['file']
            entry=dict(a,source='apps-current.json + AndroidManifest.xml',repo=repo,paths=list(paths))
            if parts:
                entry['parts']=parts
            if k=='Links':
                self.links=a,blob
                entry['certSHA256']=certificate(blob)
            self.evidence[k]=entry
            for path in paths:
                def sync(text):
                    if k not in ('Randomizer','Replika'):
                        url='/'+f
                        name=Path(f).name
                        if k=='AELITA':
                            url='/app/android-'+v+'/'+('?lang=en' if path.startswith('en/') else '')
                            name=None
                        text=offer(text,k,v,url,name)
                    return other_fields(text,k,v,f)
                changed=self.change(repo,path,sync)
                if changed and k=='Links':
                    self.cache(repo,'links/mobile-sw.js',r"(CACHE = FAMILY \+ ')(\d+)(')")
                if changed and k=='Replika':
                    self.cache(repo,'stickers/sw.js',r"(key='replika-assets-v)(\d+)(')")
                if changed and k=='Randomizer':
                    self.change(repo,'randomizer/sw.js',lambda s:once(s,r"(const CACHE='[^']*?-apk)(?:-[0-9.]+)?(')",
                        lambda m:m[1]+'-'+v+m[2],'Randomizer cache'))

    def server(self):
        require(self.links,'Select aelita together with aelprod-shortlinks')
        a,blob=self.links
        root=self.base/SERVER
        name=a['file']
        old=locked_path(root,'assets/Links-TWA-2.0.apk').read_bytes()
        prev=inspect_apk(old)
        cert=certificate(blob)
        associations=json.loads(locked_path(root,'assets/assetlinks.json').read_bytes())
        require(prev['package']==a['package'] and prev['versionCode']<a['versionCode'] and
                cert==certificate(old) and any(t['target']['package_name']==a['package'] and
                cert in t['target']['sha256_cert_fingerprints'] for t in associations),'Links update identity')
        self.evidence['Links']['secondary']={'repo':SERVER,'legacy':prev,'legacyCertSHA256':certificate(old),
                                            'path':'assets/'+name,'assetlinksMatch':True}
        dst=locked_path(root,'assets/'+name)
        if dst.exists():
            require(dst.read_bytes()==blob,'Existing server APK differs, will not overwrite')
        else:
            self.changes[dst]=(None,blob)
        def button(t):
            def render(m):
                match=re.search(r'href="/assets/AELITA-Links-('+VERSION+r')\.apk"',m[0])
                if match:
                    require(version_tuple(match[1])<=version_tuple(a['versionName']),'Server has newer Links')
                return ('<a href="/assets/'+name+'" download="'+name+'" id="apk" hidden>'
                        'Скачать для Android<span translate="no"> · '+a['versionName']+'</span></a>')
            return once(t,r'<a\b(?=[^>]*\sid="apk")[^>]*>.*?</a>', render,'server APK')
        if self.change(SERVER,'templates/home.html',button):
            self.cache(SERVER,'assets/mobile-sw.js',r"(CACHE='pwa-links-)(\d+)(')")
        def headers(s):
            before=('    if path == "/assets/Links-TWA-2.0.apk":\n'
                    '        response.headers["Content-Type"] = "application/vnd.android.package-archive"\n'
                    '        response.headers["Content-Disposition"] = \'attachment; filename="Links-TWA-2.0.apk"\'')
            after=('    apk = re.fullmatch(r"/assets/(Links-TWA-2\\.0\\.apk|AELITA-Links-[0-9]+\\.[0-9]+(?:\\.[0-9]+)?\\.apk)", path)\n'
                   '    if apk and response.status_code in (200, 206):\n'
                   '        response.headers["Content-Type"] = "application/vnd.android.package-archive"\n'
                   '        response.headers["Content-Disposition"] = f\'attachment; filename="{apk.group(1)}"\'')
            require(s.count(before)+s.count(after)==1,'Review server APK middleware')
            return s.replace(before,after)
        self.change(SERVER,'service.py',headers)

    def remote(self,repo,live,download_dir=None):
        k,paths,data=release(repo,live)
        verified=False
        if download_dir:
            blob=locked_path(download_dir,data['file']).read_bytes()
            info=inspect_apk(blob)
            require(info['package']==RELEASE_PACKAGES[k] and info['versionCode']>0, 'Release package or code mismatch')
            require(all(info[x]==data[x] for x in ('bytes','sha256','versionName')),'Release download mismatch')
            data.update(info)
            verified=True
        self.evidence[k]=dict(data,repo=repo,paths=list(paths),source='GitHub Releases '+('live' if live else 'snapshot'),
                              apkRead=verified)
        for path in paths:
            def patch(t):
                for v in re.findall(r'releases/download/android-('+VERSION+')/',t):
                    require(version_tuple(v)<=version_tuple(data['versionName']),'Release data older than links')
                return offer(t,k,data['versionName'],data['url'],data['file'])
            changed=self.change(repo,path,patch)
            if changed:
                require(verified,'Provide --release-apks before changing a theatre URL')

    def society(self):
        # A separate site. Audit only, using the package itself as the version source.
        root=self.base/'society'
        text=locked_path(root,'app/visitor.tsx').read_text('utf8')
        tags=re.findall(r'<a\b[^>]*href="/Love-Paravoz-[^>]*>.*?</a>',text,flags=re.S)
        require(len(tags)==1,'Check society button')
        tag=tags[0]
        filename=re.search(r'href="/(Love-Paravoz-[0-9.]+\.apk)"',tag)
        require(filename,'Unexpected society URL')
        name=filename[1]
        info=inspect_apk(locked_path(root,'public/'+name).read_bytes())
        v=info['versionName']
        require(info['package']=='ru.loveparavoz.society' and name=='Love-Paravoz-'+v+'.apk' and
                'download="'+name+'"' in tag and 'Скачать APK с озвучкой · '+v+"'" in tag and
                'Download APK with read aloud · '+v+"'" in tag,'Check society version')
        self.evidence['Society']=dict(info,file=name,repo='society',source='AndroidManifest.xml + TSX',paths=['app/visitor.tsx'])

    def apply(self):
        # Generate the complete plan before changing a single file. APK comes before its URL.
        temp={}
        try:
            for dest,(old,new) in self.changes.items():
                with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
                    temp[dest]=Path(handle.name)
                    handle.write(new)
                temp[dest].chmod(stat.S_IMODE(dest.stat().st_mode) if old is not None else 0o644)
            for dest,(old,new) in self.changes.items():
                require((dest.read_bytes() if dest.exists() else None)==old,'Concurrent change: '+str(dest))
            for dest,part in temp.items():
                os.replace(part,dest)
        finally:
            for part in temp.values():
                part.unlink(missing_ok=True)


def build(base, projects, live=False, downloads=None):
    plan=Plan(base)
    for repo in PROJECTS:
        if repo not in projects:
            continue
        if repo in LOCAL:
            plan.local(repo)
        elif repo==SERVER:
            plan.server()
        elif repo in REMOTE:
            plan.remote(repo,live,downloads)
        else:
            plan.society()
    return plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,help='Directory containing the selected checkouts')
    parser.add_argument('--project',action='append',choices=PROJECTS,help='Repeat for a subset. Defaults to all.')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--write',action='store_true',help='Regenerate inside staging only')
    modes.add_argument('--check',action='store_true',help='Fail on drift, default')
    parser.add_argument('--live-releases',action='store_true',help='Read public GitHub release metadata instead of the saved snapshot')
    parser.add_argument('--release-apks',type=Path,help='Directory with the three GitHub APKs for full checks')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    base=args.root.resolve()
    projects=args.project or PROJECTS
    plan=build(base,projects,args.live_releases,args.release_apks)
    drift=[str(p.relative_to(base)) for p in plan.changes]
    if args.write and drift:
        plan.apply()
        plan=build(base,projects,args.live_releases,args.release_apks)
        require(not plan.changes,'Non-idempotent result')
    result={'status':('updated' if args.write else 'drift') if drift else 'ok',
            'changed' if args.write else 'drift':drift,'apps':plan.evidence}
    if args.report:
        target=args.report.resolve()
        require(not any(target.is_relative_to((base/p).resolve()) for p in PROJECTS),'Report must stay outside the source trees')
        with target.open('x',encoding='utf-8') as out:
            json.dump(result,out,ensure_ascii=False,indent=2)
            out.write('\n')
    print(result['status'],len(plan.evidence),'apps',*drift,sep='\n')
    return 1 if plan.changes else 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('ERROR:',exc,file=sys.stderr)
        sys.exit(2)
