"""Read the literal AndroidManifest.xml fields used by these release builds.
No code is executed from the APK. Not a substitute for apksigner verify.
"""
import hashlib
import io
import struct
import zipfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_manifest(data):
    def u16(p):
        return struct.unpack_from('<H', data, p)[0]

    def u32(p):
        return struct.unpack_from('<I', data, p)[0]

    require(u16(0) == 3 and u16(2) == 8 and u32(4) == len(data), 'Invalid binary XML')
    offset = 8
    strings = []
    while offset + 8 <= len(data):
        kind, header, size = struct.unpack_from('<HHI', data, offset)
        end = offset + size
        require(8 <= header <= size and end <= len(data), 'Invalid chunk')
        if kind == 1:
            count = u32(offset + 8)
            utf8 = bool(u32(offset + 16) & 256)
            base = offset + u32(offset + 20)
            require(not strings and count <= 100000 and offset+header+4*count <= base <= end, 'String pool')
            for i in range(count):
                p = base + u32(offset + header + 4*i)
                require(p < end, 'Invalid string')
                if utf8:
                    p += 2 if data[p] & 128 else 1
                    length = data[p]
                    p += 1
                    if length & 128:
                        length = ((length & 127) << 8) | data[p]
                        p += 1
                else:
                    length = u16(p)
                    p += 2
                    if length & 32768:
                        length = ((length & 32767) << 16) | u16(p)
                        p += 2
                    length *= 2
                require(p + length <= end and length <= 262144, 'Invalid string length')
                strings.append(data[p:p+length].decode('utf-8' if utf8 else 'utf-16le'))
        elif kind == 0x102:
            root = offset + header
            require(strings[u32(root + 4)] == 'manifest', 'Missing root element')
            start, width, count = struct.unpack_from('<HHH', data, root + 8)
            require(width >= 20 and root+start+count*width <= end, 'Invalid attributes')
            fields = {}
            for i in range(count):
                a = root + start + i * width
                ns, name = u32(a), strings[u32(a+4)]
                if name not in ('package', 'versionName', 'versionCode', 'versionCodeMajor'):
                    continue
                uri = '' if ns == 0xffffffff else strings[ns]
                require(uri == ('' if name == 'package' else 'http://schemas.android.com/apk/res/android')
                        and name not in fields, 'Invalid attribute ' + name)
                typ, value = data[a+15], u32(a+16)
                if name in ('versionCode','versionCodeMajor'):
                    require(typ in (16,17), 'Need numeric versionCode')
                    fields[name] = value
                else:
                    require(typ == 3, 'Need literal ' + name)
                    fields[name] = strings[value]
            require(fields.pop('versionCodeMajor', 0) == 0 and len(fields) == 3, 'Unsupported manifest fields')
            return fields
        offset = end
    raise ValueError('Missing manifest')


def inspect_apk(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        manifest = 'AndroidManifest.xml'
        require(archive.namelist().count(manifest) == 1 and archive.getinfo(manifest).file_size <= 4194304,
                'Invalid AndroidManifest.xml')
        fields = parse_manifest(archive.read(manifest))
    return dict(fields, bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())


def certificate(blob):
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.serialization.pkcs7 import load_der_pkcs7_certificates
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        blocks = [x for x in archive.namelist() if x.startswith('META-INF/') and x.endswith(('.RSA','.EC','.DSA'))]
        require(len(blocks) == 1 and archive.getinfo(blocks[0]).file_size < 1048576, 'Expected one certificate block')
        certs = load_der_pkcs7_certificates(archive.read(blocks[0]))
        require(len(certs) == 1, 'Expected one certificate')
        return certs[0].fingerprint(SHA256()).hex(':').upper()
