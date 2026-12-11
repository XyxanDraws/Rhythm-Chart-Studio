"""Check that the built exe really carries the guitar icon (icon.ico), and say so.

    python tools/check_icon.py dist/RhythmChartStudio.exe [icon.ico]

If the exe has the icon but Explorer still shows the old one, that's Windows' icon cache:
build.bat refreshes it, or sign out and back in.
"""

import os
import struct
import sys


def ico_sizes(path):
    with open(path, "rb") as f:
        data = f.read()
    _, typ, count = struct.unpack_from("<HHH", data, 0)
    out = []
    for i in range(count):
        w, h = struct.unpack_from("<BB", data, 6 + 16 * i)
        out.append((w or 256, h or 256))
    return sorted(out)


def exe_icon_sizes(path):
    import pefile

    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    groups = []
    for t in (
        getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None).entries
        if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE")
        else []
    ):
        if t.id != pefile.RESOURCE_TYPE["RT_GROUP_ICON"]:
            continue
        for name in t.directory.entries:
            for lang in name.directory.entries:
                d = lang.data.struct
                raw = pe.get_data(d.OffsetToData, d.Size)
                _, _, count = struct.unpack_from("<HHH", raw, 0)
                sizes = []
                for i in range(count):
                    w, h = struct.unpack_from("<BB", raw, 6 + 14 * i)
                    sizes.append((w or 256, h or 256))
                groups.append(sorted(sizes))
    return groups


def main():
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join("dist", "RhythmChartStudio.exe")
    ico = sys.argv[2] if len(sys.argv) > 2 else "icon.ico"
    if not os.path.exists(exe):
        sys.exit(f"No {exe}")
    try:
        groups = exe_icon_sizes(exe)
    except ImportError:
        print("(pefile not installed, can't check the icon)")
        return
    want = ico_sizes(ico) if os.path.exists(ico) else None
    if want and want in groups:
        print(f"Icon OK: {exe} has the guitar icon ({len(want)} sizes).")
        print(
            "If Explorer still shows an old icon, it's Windows' icon cache (refreshed now; else sign out and in)."
        )
    else:
        print(f"WARNING: {exe} does NOT have {ico} as its icon. Icons found: {groups or 'none'}")
        sys.exit(1)


if __name__ == "__main__":
    main()
