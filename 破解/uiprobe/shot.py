import sys, os, ctypes, ctypes.wintypes as wt, subprocess, time
u=ctypes.WinDLL('user32'); g=ctypes.WinDLL('gdi32')
hdc=u.GetDC(0)
W=u.GetSystemMetrics(0); H=u.GetSystemMetrics(1)
print('screen', W, H)
mem=g.CreateCompatibleDC(hdc)
bmp=g.CreateCompatibleBitmap(hdc, W, H)
g.SelectObject(mem, bmp)

class BMI(ctypes.Structure):
    _fields_=[("biSize",wt.DWORD),("biWidth",wt.LONG),("biHeight",wt.LONG),
              ("biPlanes",wt.WORD),("biBitCount",wt.WORD),("biCompression",wt.DWORD),
              ("biSizeImage",wt.DWORD),("biXPelsPerMeter",wt.LONG),("biYPelsPerMeter",wt.LONG),
              ("biClrUsed",wt.DWORD),("biClrImportant",wt.DWORD),("bmiColors",wt.DWORD*3)]
bi=BMI(); bi.biSize=ctypes.sizeof(BMI); bi.biWidth=W; bi.biHeight=-H
bi.biPlanes=1; bi.biBitCount=24; bi.biCompression=0
size=((W*3+3)//4)*4*H
buf=ctypes.create_string_buffer(size)
g.GetDIBits(mem,bmp,0,H,buf,ctypes.byref(bi),0)
g.DeleteObject(bmp); g.DeleteDC(mem); u.ReleaseDC(0,hdc)
open('screen.raw','wb').write(buf.raw)
print('saved', size)
