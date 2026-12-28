"""Decode the actual saved PNG independently using system libzbar."""
from ctypes import CDLL, c_int, c_uint, c_ulong, c_void_p, c_char_p
from ctypes.util import find_library
from PIL import Image

def decode(path):
    z = CDLL(find_library('zbar') or 'libzbar.so.0')
    def fn(name, result, *args):
        f = getattr(z,'zbar_'+name)
        f.restype, f.argtypes = result, args
        return f
    ptr = c_void_p
    with Image.open(path) as im:
        assert im.format == 'PNG' and im.width == im.height and im.width >= 290
        w,h = im.size
        raw = im.convert('L').tobytes()
    scan = fn('image_scanner_create',ptr)()
    img = fn('image_create',ptr)()
    try:
        fn('image_set_format',None,ptr,c_ulong)(img,int.from_bytes(b'Y800','little'))
        fn('image_set_size',None,ptr,c_uint,c_uint)(img,w,h)
        fn('image_set_data',None,ptr,c_char_p,c_ulong,ptr)(img,raw,len(raw),None)
        assert fn('scan_image',c_int,ptr,ptr)(scan,img) == 1
        symbol = fn('image_first_symbol',ptr,ptr)(img)
        assert symbol and fn('symbol_get_type',c_int,ptr)(symbol)==64
        return fn('symbol_get_data',c_char_p,ptr)(symbol).decode()
    finally:
        fn('image_destroy',None,ptr)(img)
        fn('image_scanner_destroy',None,ptr)(scan)
