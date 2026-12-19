#!/usr/bin/env python3
"""Draw this fork's keymap from the checked exports. No firmware or network access."""
import argparse
from dataclasses import dataclass
import hashlib
from html import escape
import json
from pathlib import Path
import re
import runpy
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OMIT = {'Enthium', 'Colemak', 'Dvorak'}
FINGERS = [hand + finger for hand in ('Left', 'Right')
           for finger in ('Pinky', 'Ringy', 'Middy', 'Index')]
SPEEDS = ['MouseSlow', 'MouseFast', 'MouseWarp']
MAC = ['macOS_left', 'macOS_right', 'macOS_lower']


def read_layout():
    layout = json.loads((ROOT / 'keymap.json').read_bytes())
    source = (ROOT / 'keymap.zmk').read_text()
    runpy.run_path(str(ROOT / 'build'))['check_layout'](layout, source)
    # Expand the layout's own aliases and OS conditionals, keeping the ZMK key
    # names readable by omitting vendor headers that turn them into HID numbers.
    local = re.sub(r'^[ \t]*#(?:include|pragma once).*$', '', source, flags=re.M)
    zmk = subprocess.check_output(
        ['clang', '-E', '-P', '-undef', '-nostdinc', '-x', 'assembler-with-cpp', '-'],
        input=local, text=True)
    layers = {}
    for name, body in re.findall(r'layer_(\w+)\s*\{\s*bindings\s*=\s*<(.*?)>;', zmk, re.S):
        keys = [' '.join(b.split()) for b in re.findall(r'&[^&]+', body)]
        if len(keys) != 80:
            raise ValueError(f'{name} has {len(keys)} expanded keys')
        layers[name] = keys
    if list(layers) != layout['layer_names']:
        raise ValueError('Expanded layer list differs from the JSON export')
    positions = {int(n): pos for pos, n in re.findall(r'#define POS_([LR]H_\w+) (\d+)', source)}
    if set(positions) != set(range(80)):
        raise ValueError('Expected all 80 Glove80 key positions')
    version = re.search(r"Sunaku's Keymap (\S+)", source)[1]
    return layers, positions, zmk, version


class UnicodeKeys:
    """Follow the actual mod-morphs and macOS Unicode Hex Input macros."""
    def __init__(self, zmk):
        self.chars = {}
        for name, body in re.findall(r'ZMK_MACRO\(((?:emoji|world)_\w+_macro), (.*?)\)', zmk):
            digits = ''.join(re.findall(r'&kp N?([0-9A-F])\b', body))
            if digits:
                self.chars[name] = bytes.fromhex(digits).decode('utf-16-be').lstrip('\ufe0f')
        self.morphs = {}
        for name, body in re.findall(r'\b((?:world|emoji)_\w+): [^{}]+\{([^{}]*)\}', zmk):
            if 'behavior-mod-morph' in body:
                normal, alternate = re.findall(r'<&(\w+)>', body)
                self.morphs[name] = (normal, alternate, set(re.findall(r'MOD_(\w+)', body)))
        for name in re.findall(r'\b(emoji_\w+): &none', zmk):
            self.chars[name] = ''

    def get(self, name, *mods):
        while name in self.morphs:
            normal, alternate, mask = self.morphs[name]
            name = alternate if mask.intersection(mods) else normal
        return self.chars[name]


@dataclass(frozen=True)
class Cap:
    main: str
    sub: str = ''
    kind: str = 'plain'


CODES = {
    'GLOBE': 'Globe', 'LSHFT': 'Shift', 'RSHFT': 'R Shift',
    'LSFT': 'Shift', 'RSFT': 'R Shift', 'LALT': 'Opt', 'RALT': 'R Opt',
    'LCTL': 'Ctrl', 'LCTRL': 'Ctrl', 'RCTRL': 'R Ctrl', 'LGUI': 'Cmd', 'RGUI': 'R Cmd',
    'ESC': 'Esc', 'RET': 'Enter', 'ENTER': 'Enter', 'DEL': 'Del', 'DELETE': 'Del',
    'BACKSPACE': 'Bksp', 'BSPC': 'Bksp', 'INS': 'Ins', 'INSERT': 'Ins',
    'CAPS': 'Caps', 'HOME': 'Home', 'END': 'End', 'SPACE': 'Space', 'TAB': 'Tab',
    'PG_UP': 'PgUp', 'PAGE_UP': 'PgUp', 'PG_DN': 'PgDn', 'LEFT': '←', 'RIGHT': '→',
    'UP': '↑', 'DOWN': '↓', 'SLCK': 'ScrLk', 'KP_NUM': 'NumLk', 'PSCRN': 'PrtSc',
    'PAUSE_BREAK': 'Pause', 'K_APP': 'Menu', 'K_WWW': 'Web', 'K_CALC': 'Calc',
    'C_MUTE': 'Mute', 'C_VOL_DN': 'Vol −', 'C_VOL_UP': 'Vol +', 'C_PLAY': 'Play',
    'C_PREV': 'Prev', 'C_NEXT': 'Next', 'C_STOP': 'Stop', 'C_EJECT': 'Eject',
    'C_SLEEP': 'Sleep', 'K_POWER': 'Power', 'C_PP': 'Play/Ⅱ',
    'SCRL_UP': 'Roll ↑', 'SCRL_DOWN': 'Roll ↓', 'LPAR': '(', 'RPAR': ')',
    'SQT': "'", 'SINGLE_QUOTE': "'", 'LBKT': '[', 'RBKT': ']', 'GRAVE': chr(96),
    'MINUS': '-', 'EQUAL': '=', 'BSLH': '\\', 'FSLH': '/', 'SEMI': ';',
    'DOT': '.', 'COMMA': ',', 'PLUS': '+', 'SLASH': '/', 'MULTIPLY': '×', 'CLEAR': 'Clear',
}
SHIFT = dict(zip("1234567890-=[]\\;',./" + chr(96), '!@#$%^&*()_+{}|:"<>?~'))
ARROWS = {'UP': '↑', 'DOWN': '↓', 'LEFT': '←', 'RIGHT': '→'}
RGB = {'SPI': 'Rate +', 'SPD': 'Rate −', 'SAI': 'Sat +', 'SAD': 'Sat −', 'HUI': 'Hue +',
       'HUD': 'Hue −', 'BRI': 'Light +', 'BRD': 'Light −', 'EFF': 'Next', 'EFR': 'Prev',
       'TOG': 'On/off'}
SPECIAL = {
    '&none': Cap('–', '', 'off'), '&trans': Cap('·', '', 'pass'),
    '&kp 0': Cap('–', '', 'off'), '&kp GLOBE': Cap('Globe', '', 'accent'),
    '&kp RG(LGUI)': Cap('R⌘', '+ L⌘'),
    '&parang_left': Cap('(', '<', 'shift'), '&parang_right': Cap(')', '>', 'shift'),
    '&lower': Cap('Lower', '', 'accent'), '&out OUT_USB': Cap('USB', '', 'accent'),
    '&bootloader': Cap('Boot', 'loader', 'warn'), '&sys_reset': Cap('Reset', '', 'warn'),
    '&bt BT_CLR': Cap('Clear', 'BT slot', 'warn'), '&bt BT_CLR_ALL': Cap('Clear', 'all BT', 'warn'),
    '&linux_magic_sysrq': Cap('SysRq', 'Linux', 'warn'), '&select_none': Cap('Clear', 'select'),
    '&triple_backtick': Cap(chr(96) * 3), '&dot_dot': Cap('..'),
}
for action in ['select', 'extend']:
    for target in ['word', 'line']:
        SPECIAL[f'&{action}_{target}'] = Cap(action.title(), target)


def keycode(code):
    if code in CODES:
        return CODES[code]
    if re.fullmatch('[A-Z]|F[0-9]+|N[0-9]', code):
        return code.lstrip('N') if len(code) == 2 else code
    mods = re.findall(r'([LR][ACGS])\(', code)
    if mods:
        key = keycode(code.split('(')[-1].rstrip(')'))
        if mods == ['LS'] and key in SHIFT:
            return SHIFT[key]
        symbols = ''.join(s for m, s in zip('CASG', '⌃⌥⇧⌘') if 'L' + m in mods)
        return symbols + key
    raise ValueError(f'Unknown keycode {code}')


def legend(binding, names, unicode_keys):
    if binding in SPECIAL:
        return SPECIAL[binding]
    action, *args = binding[1:].split()
    if action == 'kp':
        code, = args
        if code.startswith('KP_') and code != 'KP_NUM':
            return Cap(keycode(code[3:]), 'pad', 'pad')
        if code.startswith('C_BRI_'):
            return Cap('Light', {'UP': '+', 'DN': '−', 'AUTO': 'auto', 'MIN': 'min', 'MAX': 'max'}[code[6:]])
        label = keycode(code)
        if re.match('[⌃⌥⇧⌘]{3}', label):
            return Cap(label[:2], label[2:])
        return Cap(label, '', 'warn' if code in ('K_POWER', 'C_SLEEP') else 'plain')
    if action.endswith('_bilateral') or action == 'mt':
        return Cap(keycode(args[1]), keycode(args[0]), 'hold')
    if action in ('thumb', 'space', 'magic'):
        tap = 'Status' if action == 'magic' else keycode(args[1])
        return Cap(tap, names[int(args[0])], 'hold')
    if action in ('mo', 'tog', 'to'):
        layer = names[int(args[0])]
        if layer in SPEEDS:
            layer = layer.removeprefix('Mouse')
        return Cap(layer, {'mo': 'hold', 'tog': 'toggle', 'to': 'switch'}[action], 'switch')
    if action == 'sticky_key_modtap':
        return Cap(keycode(args[-1]), 'sticky', 'sticky')
    if action == 'sk':
        return Cap(keycode(args[0]), 'sticky', 'sticky')
    if action.startswith('capslock_'):
        return Cap('Caps', ('⇧' if 'shift' in action else '') + ARROWS[action.split('_')[-1].upper()], 'accent')
    if action in ('mmv', 'msc'):
        return Cap(ARROWS[args[0].split('_')[-1]], 'move' if action == 'mmv' else 'scroll',
                   'accent' if action == 'mmv' else 'plain')
    if action == 'mkp':
        return Cap({'LCLK': 'Left', 'RCLK': 'Right', 'MCLK': 'Mid', 'MB4': '4', 'MB5': '5'}[args[0]], 'click')
    if action == 'rgb_ug':
        return Cap(RGB[args[0][4:]], 'RGB')
    if re.fullmatch('bt_[0-3]', action):
        return Cap('BT ' + action[-1], '', 'accent')
    if action.startswith(('emoji_', 'world_')):
        normal = unicode_keys.get(action)
        shifted = unicode_keys.get(action, 'LSFT')
        if not normal:
            return SPECIAL['&none']
        if normal == '\u200d':
            return Cap('ZWJ')
        if 'skin_tone' in action:
            return Cap('✋' + normal, 'tone')
        if action in ('emoji_bald', 'emoji_red_hair', 'emoji_curly_hair', 'emoji_white_hair'):
            return Cap(action.split('_')[1].title(), 'hair')
        return Cap(normal, shifted if normal != shifted else '', 'shift')
    if re.fullmatch('(left|right)_[a-z]+_tap', action):
        return Cap(keycode(args[0]) if args[0] != '0' else '–', 'roll', 'roll')
    raise ValueError(f'Unmapped behavior {binding}')


# The main rows follow POS_LH/RH_C...R... in the export. The thumb columns
# fan inward, with T1 over T4, T2 over T5 and T3 over T6 on each side.
WIDTH, HEIGHT = 1472, 716


def geometry(position):
    hand, key = position.split('_')
    if key.startswith('T'):
        x, y, angle = [(505, 506, 11), (596, 529, 16), (685, 560, 21),
                       (489, 591, 11), (573, 613, 16), (655, 642, 21)][int(key[1]) - 1]
    else:
        col, row = int(key[1]), int(key[3])
        x = 62 + (6 - col) * 87
        y = 63 + (row - 1) * 84 + [16, 10, 0, 3, 29, 29][col - 1]
        angle = 0
    return (x, y, angle) if hand == 'LH' else (WIDTH - x, y, -angle)


# Face, edge, primary ink and secondary ink. Each colour cue also has a text label.
INK = '#172f3d'
TEAL = '#00685f'
MUTED = '#455f6b'
PLAIN = ('#ffffff', '#b8c8cf', INK, MUTED)
PALETTE = {
    'plain': PLAIN,
    'hold': ('#d0f1e7', '#83c9b9', '#073f3c', TEAL),
    'accent': ('#00685f', '#004f49', '#ffffff', '#ffffff'),
    'speed': ('#573d91', '#38205f', '#ffffff', '#ffffff'),
    'switch': ('#e6ddfa', '#baa6e3', '#422575', '#5d3693'),
    'sticky': ('#ffedcd', '#e5bf7d', '#613a0a', '#824b08'),
    'warn': ('#ffe1d7', '#e4a58f', '#882b1b', '#882b1b'),
    'shift': (*PLAIN[:3], '#7040a0'),
    'pad': ('#e1efff', '#aac7e3', '#18446f', '#355d89'),
    'roll': ('#e1efff', '#aac7e3', '#18446f', '#355d89'),
    'off': ('#e1e8ea', '#d3dee1', '#798d99', MUTED),
    'pass': ('#f3f7f7', '#c1cfd5', '#728794', MUTED),
}


def text(x, y, value, size, colour=INK, weight=600, **kwargs):
    attrs = ' '.join(f'{k.replace("_", "-")}="{v}"' for k, v in kwargs.items())
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{colour}" {attrs}>{escape(value)}</text>')


def cap_size(label, maximum):
    if any(ord(c) > 0xffff for c in label) or '\ufe0f' in label:
        return maximum
    units = sum(1.1 if c in '⇧⌥⌃⌘←↑→↓' else .33 if c in 'iltr. /' else
                .91 if c in 'MWm' else .71 if c.isupper() else .59 for c in label)
    return min(maximum, int(69 / max(1, units)))


def draw_cap(pos, binding, cap):
    x, y, angle = geometry(pos)
    face, edge, ink, sub = PALETTE[cap.kind]
    group = [f'<g transform="translate({x} {y}) rotate({angle})" data-position="{pos}">',
             f'<title>{pos} · {escape(binding)}</title>']
    if cap.kind not in ('off', 'pass'):
        group.append(f'<rect x="-40" y="-32" width="80" height="76" rx="12" fill="{edge}"/>')
    dash = ' stroke-dasharray="5 4"' if cap.kind == 'pass' else ''
    group.append(f'<rect x="-40" y="-37" width="80" height="76" rx="12" '
                 f'fill="{face}" stroke="{edge}" stroke-width="1.6"{dash}/>')
    if cap.kind == 'shift' and cap.sub:
        group.append(text(0, -10, cap.sub, 23, sub))
        group.append(text(0, 26, cap.main, 34, ink))
    elif cap.sub:
        group.append(text(0, 0, cap.main, cap_size(cap.main, 34), ink, 700))
        group.append(text(0, 27, cap.sub, cap_size(cap.sub, 21), sub))
    else:
        group.append(text(0, 12, cap.main, cap_size(cap.main, 36), ink, 700))
    return ''.join(group) + '</g>'


def diagram(name, title, hint, keys, caps, positions, index):
    """Keep each image self-contained so it also works in an offline vault."""
    root = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" text-anchor="middle" '
            'font-family="Helvetica Neue, Arial, sans-serif" role="img">')
    parts = [root, f'<title>Glove80 · {escape(title)} · {escape(hint)}</title>',
             f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#f3f7f7" rx="28"/>',
             text(736, 113, f'GLOVE80   /   {index:02}', 21, TEAL, 700, letter_spacing=3),
             text(736, 184, title, min(53, int(570 / len(title))), INK, 700),
             '<path d="M700 217H772" stroke="#009889" stroke-width="6" stroke-linecap="round"/>']
    for i, line in enumerate(hint.split('\n')):
        parts.append(text(736, 273 + i * 35, line, 26, MUTED, 500))
    for i, (key, cap) in enumerate(zip(keys, caps)):
        parts.append(draw_cap(positions[i], key, cap))
    if name in SPEEDS:
        left, right = 'Mouse keys shown', 'Purple  ·  speed controls'
    elif name in FINGERS:
        left, right = 'Roll  ·  type both keys', 'Dotted  ·  inherited'
    elif name in ('Emoji', 'World'):
        left, right = 'Upper  ·  with left Shift', 'Lower  ·  unshifted'
    elif name in MAC + ['Typing', 'macOS']:
        left, right = 'Dotted  ·  inherited', 'Solid  ·  override'
    elif name == 'QWERTY':
        left, right = 'Teal  ·  tap above hold', 'Amber  ·  sticky Shift'
    elif name == 'Magic':
        left, right = 'Purple  ·  layers', 'Coral  ·  use with care'
    else:
        left, right = 'Left hand', 'Right hand'
    parts.extend([text(224, 642, left, 23, MUTED, 500),
                  text(1248, 642, right, 23, MUTED, 500), '</svg>'])
    svg = '\n'.join(parts) + '\n'
    if len(ET.fromstring(svg).findall('{*}g')) != 80:
        raise ValueError(f'Incomplete diagram for {name}')
    return svg


def speed(zmk, index):
    pairs = re.findall(r'layers = <' + str(index) + r'>;\s*input-processors = <&zip_\w+ (\d+) (\d+)>;', zmk)
    if len(pairs) != 2 or pairs[0] != pairs[1]:
        raise ValueError('Review separate mouse movement and scrolling speeds')
    num, den = pairs[0]
    return (num if den == '1' else f'{num}/{den}') + '×'


def maps(layers, positions, zmk):
    names = list(layers)
    chars = UnicodeKeys(zmk)
    images = {}
    for name, keys in layers.items():
        if name in OMIT:
            continue
        title, hint = TITLES.get(name, (name, ''))
        caps = [legend(key, names, chars) for key in keys]
        if name in SPEEDS:
            if set(keys) != {'&trans'}:
                raise ValueError(f'Review new bindings on {name}')
            factor = speed(zmk, names.index(name))
            title = name.replace('Mouse', 'Mouse · ')
            hint = f'{factor} speed\nMovement and scroll'
            caps = [Cap(factor, 'hold', 'speed') if key == f'&mo {names.index(name)}'
                    else legend(key, names, chars) for key in layers['Mouse']]
        elif name in FINGERS:
            hand, finger = re.fullmatch('(Left|Right)(.*)', name).groups()
            title = hand + ' ' + {'Ringy': 'ring', 'Middy': 'middle'}.get(finger, finger.lower())
            trigger = next(i for i, b in enumerate(layers['QWERTY'])
                           if b.split()[0].replace('_', '').lower() == '&' + name.lower() + 'bilateral')
            home = legend(layers['QWERTY'][trigger], names, chars)
            hint = f'Hold {home.main} for {home.sub}\nHome row on QWERTY'
        if not hint:
            raise ValueError(f'Add an access hint for {name}')
        images[name] = diagram(name, title, hint, keys, caps, positions, names.index(name))
    return images


TITLES = {
    'QWERTY': ('QWERTY', 'Base layer\nmacOS shortcuts'),
    'Typing': ('Typing', 'N + scroll down\nToggle plain typing'),
    'Cursor': ('Cursor', 'Hold Backspace\nNavigate and select'),
    'Number': ('Number', 'Hold Delete\nDigits and operators'),
    'Function': ('Function', 'Hold Esc\nShortcuts and media'),
    'Symbol': ('Symbol', 'Hold Space\nPunctuation and pairs'),
    'Emoji': ('Emoji', 'Hold backslash\nUnicode Hex Input'),
    'World': ('World', 'Hold Page Up\nUnicode Hex Input'),
    'Mouse': ('Mouse', 'Hold Tab\nPointer and scroll'),
    'System': ('System', 'Hold Enter\nLighting and power'),
    'Lower': ('Lower', 'Hold left T6\nKeypad and toggles'),
    'Magic': ('Magic', 'Hold either Status key\nProfiles and modes'),
    'Gaming': ('Gaming', 'B + backslash\nToggle game controls'),
    'Factory': ('Factory', 'Magic + left T3\nStock layout mode'),
    'macOS': ('macOS', 'Magic + 4\nSwap Cmd and Ctrl'),
    'macOS_left': ('macOS · left', 'Cursor, Number\nor Function'),
    'macOS_right': ('macOS · right', 'Symbol, Mouse\nor System'),
    'macOS_lower': ('macOS · pad', 'Lower\nBoth home rows'),
}


def vault_note(guide):
    # Native embeds, section links and folding callouts work offline in Obsidian.
    guide = guide.removeprefix('# Glove80 Keymap\n\n')
    guide = guide.replace('../keymap.zmk', 'https://github.com/DestanT/glove80-keymaps/blob/main/keymap.zmk')
    guide = guide.replace(' &nbsp; ', ' ')
    guide = re.sub(r'!\[[^\]]+\]\(layers/(\w+\.svg)\)', r'![[attachments/Glove80/\1]]', guide)
    guide = re.sub(r'\[([^\]]+)\]\(#[\w-]+\)', r'[[#\1]]', guide)

    def fold(match):
        title, contents = match.groups()
        return f'> [!example]- {title}\n' + '\n'.join(
            ('> ' + line).rstrip() for line in contents.rstrip().splitlines())

    return re.sub(r'<details>\n<summary>(.*?)</summary>\n(.*?)</details>', fold, guide, flags=re.S)


NOTE_NAME = 'MoErgo - Glove80.md'
BEGIN = '<!-- Glove80 keymap start -->'
END = '<!-- Glove80 keymap end '


def refresh_note(current, guide):
    """Refresh only the maps. Personal content stays in the vault."""
    body = vault_note(guide)
    digest = hashlib.sha256(body.encode()).hexdigest()
    block = f'{BEGIN}\n{body}{END}{digest} -->'
    if current is None:
        return ('[[#Notes]] · [[#Test These]]\n\n' + block +
                '\n\n---\n\n## Notes\n\n### Test These\n')
    if current.count(BEGIN) != 1 or current.count(END) != 1:
        raise ValueError(f'Expected one marked keymap section in {NOTE_NAME}')
    before, _, tail = current.partition(BEGIN + '\n')
    previous, _, tail = tail.partition(END)
    checksum, delimiter, after = tail.partition(' -->')
    if not delimiter or checksum != hashlib.sha256(previous.encode()).hexdigest():
        raise ValueError('Check the edits inside the keymap section before refreshing')
    return before + block + after


def export_vault(vault, guide, images):
    if not (vault / '.obsidian').is_dir():
        raise ValueError('Pass the root of the Obsidian vault')
    note = vault / NOTE_NAME
    assets = vault / 'attachments' / 'Glove80'
    current = note.read_bytes().decode('utf-8') if note.exists() else None
    updated = refresh_note(current, guide)
    for name in images:
        file = assets / f'{name}.svg'
        if file.exists() and '<title>Glove80 · ' not in file.read_text():
            raise ValueError(f'Unrecognised file at {file}')
    write_images(assets, images)
    if updated != current:
        if (note.read_bytes().decode('utf-8') if note.exists() else None) != current:
            raise ValueError('The vault note changed during export. Retry after saving.')
        note.write_text(updated, encoding='utf-8')
    print(note)


def write_images(directory, images):
    directory.mkdir(parents=True, exist_ok=True)
    for name, svg in images.items():
        path = directory / f'{name}.svg'
        if not path.exists() or path.read_text() != svg:
            path.write_text(svg)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--vault', type=Path, help='also copy the reference to this Obsidian vault')
    options = cli.parse_args()
    layers, positions, zmk, version = read_layout()
    images = maps(layers, positions, zmk)
    guide = (HERE / 'guide.md.in').read_text()
    refs = re.findall(r'\]\(layers/(\w+)\.svg\)', guide)
    if sorted(refs) != sorted(images) or version not in guide:
        raise ValueError('Review reference/guide.md.in for layer or version changes')
    write_images(HERE / 'layers', images)
    (HERE / 'README.md').write_text('<!-- Generated locally. Edit guide.md.in instead. -->\n\n' + guide)
    print(f'{len(images)} diagrams · {len(layers) * 80} bindings checked · {version}')
    if options.vault:
        export_vault(options.vault, guide, images)


if __name__ == '__main__':
    main()
