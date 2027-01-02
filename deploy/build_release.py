"""Build only from committed files. No credentials or remote writes."""
import hashlib
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.github/apk-sync'))
from apk_info import inspect_apk, certificate
import json


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def build(out):
    rev = git('rev-parse', 'HEAD').decode().strip()
    if not re.fullmatch('[a-f0-9]{40}', rev):
        raise ValueError('Expected Git SHA')
    required = ['service.py', 'personal.py', 'deploy/yc/cloud_function.py', 'deploy/yc/ydb_state.py',
                'deploy/yc/key_wrap.py','deploy/yc/requirements.txt', 'templates/home.html', 'templates/base.html',
                'templates/book.html', 'assets/mobile-sw.js', 'assets/page-reader.js',
                'assets/assetlinks.json', 'assets/locale-ru-en.js', 'assets/links.js']
    files = {}
    raw = git('archive', '--format=zip', rev, '--', *required[:6], 'assets', 'templates')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            p = Path(entry.filename)
            if (p.is_absolute() or '..' in p.parts or any(x.startswith('.') for x in p.parts)
                    or (entry.external_attr >> 28) == 10 or
                    (p.as_posix() not in required[:6] and p.suffix.lower() not in
                     {'.html','.css','.js','.webmanifest','.json','.png','.jpg','.jpeg',
                      '.webp','.svg','.ico','.woff','.woff2','.txt','.apk','.map','.md'})):
                raise ValueError(f'Unexpected file {p}')
            files[p.as_posix()] = archive.read(entry)
    if set(required) - files.keys():
        raise ValueError('Missing runtime files')
    html = files['templates/home.html'].decode()
    [apk] = re.findall(r'href="/(assets/AELITA-Links-[\d.]+\.apk)"', html)
    info = inspect_apk(files[apk])
    name = 'AELITA-Links-' + info['versionName'] + '.apk'
    if apk != 'assets/'+name or f'download="{name}"' not in html:
        raise ValueError('Wrong APK version')
    if not any(t['target']['package_name'] == info['package'] and
               certificate(files[apk]) in t['target']['sha256_cert_fingerprints']
               for t in json.loads(files['assets/assetlinks.json'])):
        raise ValueError('Android association mismatch')
    for path in required[2:6]:
        files[Path(path).name] = files.pop(path)
    if info['package']!='ru.aelprod.links.web' or info['versionName']!='2.1.2' or info['versionCode']!=5:
        raise ValueError('Review new Android release')
    if info['sha256']!='36cfce9f5075ce7adf6158cde327e0edab0fc5724ae3e69c17829f14923ee91f':
        raise ValueError('Unapproved APK')
    files['REVISION'] = (rev+'\n').encode()
    out.mkdir(parents=True, exist_ok=True)
    artifact = out / 'aelprod.zip'
    with zipfile.ZipFile(artifact, 'w') as archive:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name)
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (out/'SHA256SUMS').write_text(f'{digest}  aelprod.zip\n')
    print(f'Built {rev} / Android {info["versionName"]} / {digest}. No deployment.')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
