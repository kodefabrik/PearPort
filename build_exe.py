#!/usr/bin/env python3
"""Build PearPort standalone executable using PyInstaller."""

import io
import os
import subprocess
import sys
import xml.etree.ElementTree as ET


def main():
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    spec_file = os.path.join(project_root, 'pearport.spec')
    if not os.path.exists(spec_file):
        print('Error: pearport.spec not found in project root.')
        sys.exit(1)

    try:
        import PyInstaller
        print(f'PyInstaller {PyInstaller.__version__} found.')
    except ImportError:
        print('PyInstaller not installed. Run: pip install pyinstaller')
        sys.exit(1)

    try:
        import pymobiledevice3  # noqa: F401
        print('pymobiledevice3 found.')
    except ImportError:
        print('Error: pymobiledevice3 not installed. Run: pip install -r requirements.txt')
        sys.exit(1)

    ico_path = os.path.join(project_root, 'src', 'static', 'img', 'favicon.ico')
    svg_path = os.path.join(project_root, 'src', 'static', 'img', 'favicon-silver.svg')
    if not os.path.exists(ico_path):
        if os.path.exists(svg_path):
            print('Generating favicon.ico from favicon-silver.svg...')
            try:
                _svg_to_ico(svg_path, ico_path)
                print(f'Created {ico_path}')
            except Exception as e:
                print(f'Warning: Could not generate .ico ({e}). Building without icon.')
        else:
            print(f'Warning: {svg_path} not found. Building without icon.')

    key_path = os.path.join(project_root, 'carto_key.txt')
    has_key = os.path.exists(key_path) and os.path.getsize(key_path) > 0
    if not has_key:
        print('Warning: no carto_key.txt. The Standard map will say "API key required". See the README.')

    print('\nBuilding PearPort executable...\n')
    result = subprocess.run(
        [sys.executable, '-m', 'PyInstaller', '--clean', spec_file],
        cwd=project_root,
    )

    if result.returncode != 0:
        print('\nBuild failed. Check the output above for errors.')
        sys.exit(1)

    exe_name = 'PearPort.exe' if sys.platform == 'win32' else 'PearPort'
    exe_path = os.path.join(project_root, 'dist', exe_name)
    print(f'\nBuild successful!\nExecutable: {exe_path}')
    if os.path.exists(exe_path):
        print(f'Size: {os.path.getsize(exe_path) / 1_048_576:.1f} MB')
    print(f'Standard map API key: {"included" if has_key else "MISSING"}')


def _svg_to_ico(svg_path: str, ico_path: str) -> None:
    """Convert an SVG file to a multi-size ICO using aggdraw + Pillow.

    Renders the SVG path at its native viewBox dimensions on a transparent
    canvas, then downsamples to all standard ICO sizes. Works on Windows,
    macOS, and Linux without any system-level dependencies.
    """
    import aggdraw
    from PIL import Image

    tree = ET.parse(svg_path)
    root = tree.getroot()
    ns = '{http://www.w3.org/2000/svg}'

    vb_x, vb_y, vb_w, vb_h = [float(v) for v in root.get('viewBox').split()]

    path_el = root.find(f'.//{ns}path')
    if path_el is None:
        path_el = root.find('.//path')
    if path_el is None:
        raise ValueError(f'No <path> element found in {svg_path}')

    d = path_el.get('d')
    fill = path_el.get('fill', '#000000')

    # Render at native viewBox resolution; offset so content starts at (0, 0)
    canvas_w, canvas_h = int(vb_w) + 2, int(vb_h) + 2
    base = Image.new('RGBA', (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = aggdraw.Draw(base)
    draw.symbol((-vb_x, -vb_y), aggdraw.Symbol(d), None, aggdraw.Brush(fill))
    draw.flush()

    # Fit into a 256×256 square with transparent padding (preserve aspect ratio)
    icon256 = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    thumb = base.copy()
    thumb.thumbnail((256, 256), Image.LANCZOS)
    icon256.paste(thumb, ((256 - thumb.width) // 2, (256 - thumb.height) // 2))

    # Pillow generates all sizes by downsampling from the 256×256 source
    icon256.save(
        ico_path,
        format='ICO',
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )


if __name__ == '__main__':
    main()
