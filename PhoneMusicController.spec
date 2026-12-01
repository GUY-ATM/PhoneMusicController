# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = []
binaries = []
hiddenimports = []
tmp_ret = collect_all('qfluentwidgets')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
# BLE（ESP32 直连通道）
# bleak 有官方 hook（hooks_contrib/stdhooks/hook-bleak.py），但只管旧的 dotnet 后端；
# Windows 实际走 WinRT 后端，需要自己收集：
#   · winrt 是命名空间包，所有 .pyd 扩展平铺在 winrt/ 顶层（_winrt*.pyd），
#     collect_all 的 hiddenimports 里带 winrt._winrt*，能把这些扩展模块打进去，
#     同时收到 msvcp140.dll 等依赖；
#   · winrt.windows.* 下各有 __init__.py 的子包，再用 collect_submodules 逐个补全。
tmp_ret = collect_all('bleak')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('winrt')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
for _sub in ('winrt.runtime', 'winrt.windows.foundation',
             'winrt.windows.foundation.collections',
             'winrt.windows.storage.streams', 'winrt.windows.devices.radios',
             'winrt.windows.devices.enumeration',
             'winrt.windows.devices.bluetooth',
             'winrt.windows.devices.bluetooth.advertisement',
             'winrt.windows.devices.bluetooth.genericattributeprofile'):
    hiddenimports += collect_submodules(_sub)
hiddenimports = sorted(set(hiddenimports))
# 窗口、托盘与 EXE 统一使用 music 图标（黑底 + 纯白音符）
datas += [('music.png', '.'), ('music.ico', '.')]
# 连接页的设备展示图（用户提供的透明 PNG，原样打包，不做任何图像处理）
datas += [('assets', 'assets')]


a = Analysis(
    ['phone_music_controller.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PhoneMusicController',
    icon='music.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
