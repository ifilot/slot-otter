"""Decode the programmed logic array of the Forge CPLD from its JEDEC fuse map.

Inputs (one WinCUPL build, pcb/cpld/logic/build/):
- slototter.jed: fuse map. WinCUPL annotates every product-term row
  ("NOTE PT n of MC m"). Each row has 96 fuses: 16 foldback inputs of the
  block, then 80 AND-array columns, two per switch-matrix line
  (column 2*mux = true, 2*mux+1 = complement). A 0 fuse is a connection.
- slototter.fit: which global-bus signal each block's 40 switch-matrix
  multiplexers select ("Multiplexer assignment for block X"), and the fitted
  equations, used to name what each product term does.

    python3 forge/jed_map.py          # self-check: every product term matches a fitted term
"""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.join(REPO, 'pcb', 'cpld', 'logic', 'build')
BLOCKS = 'ABCD'
sys.path.insert(0, HERE)


def block_of(mc):
    return BLOCKS[(mc - 1) // 16]


def parse_jed(path=os.path.join(BUILD, 'slototter.jed')):
    """[(mc, pt, foldback_bits[16], array_bits[80])] for every annotated product term."""
    txt = open(path).read()
    out = []
    for m in re.finditer(r'L(\d+)\s+([01\s]+?)\*\s*NOTE PT (\d+) of MC (\d+)', txt):
        bits = re.sub(r'\s', '', m.group(2))
        assert len(bits) == 96, (m.group(1), len(bits))
        out.append((int(m.group(4)), int(m.group(3)), bits[:16], bits[16:]))
    return out


def parse_mux(path=os.path.join(BUILD, 'slototter.fit')):
    """{block: {mux: (signal, ref_mc, kind)}}  kind 'p' = pin feedback, 'fb' = macrocell feedback."""
    txt = open(path).read()
    out = {}
    for b in BLOCKS:
        sec = txt.split(f'Multiplexer assignment for block {b}')[1].split('Multiplexer assignment')[0]
        sec = sec.split('Creating')[0].split('Input pin')[0]
        d = {}
        for m in re.finditer(r'^(\S+)\s+\(MC\d+\s+(?:P|FB)\)\s+:\s+MUX (\d+)\s+Ref \(([A-D])(\d+)(p|fb)\)',
                             sec, re.M):
            d[int(m.group(2))] = (m.group(1), int(m.group(4)), m.group(5))
        out[b] = d
    return out


def parse_equations(path=os.path.join(BUILD, 'slototter.fit')):
    """{lhs: [frozenset(literals)]}, literals like 'busy.Q', '!sck.Q', 'db0.PIN', 'a0', 'XXL_242'."""
    txt = open(path).read()
    body = txt.split('PLCC44 Pin/Node Placement')[0]
    body = body[body.rfind('------------------------------------', 0, body.find('bit1.D =')):]
    eqs = {}
    for m in re.finditer(r'^(!?[\w.]+)\s*=\s*(.*?);', body, re.M | re.S):
        lhs, rhs = m.group(1), m.group(2)
        terms = []
        for t in rhs.split('#'):
            lits = [x.strip().strip('()').strip() for x in t.split('&')]
            lits = [x for x in lits if x]
            if lits:
                terms.append(frozenset(lits))
        eqs[lhs] = terms
    return eqs


FOLDBACK_AT = {   # foldback expander node -> macrocell (fitter: "placed at foldback expander node 3xx")
    'XXL_242': 13, 'XXL_235': 14, 'XXL_234': [15, 30, 61], 'XXL_222': 16, 'XXL_226': [31, 47, 63],
    'XXL_219': [32, 48, 64], 'XXL_233': [46, 62],
}


def literal_of(block, col, mux):
    sig, ref, kind = mux[block][col // 2]
    name = sig if kind == 'p' else (sig + ('' if sig.startswith('XXL') else '.Q'))
    if kind == 'p' and sig.startswith('db'):
        name = sig + '.PIN'
    if kind == 'fb' and sig.startswith('db'):
        name = sig + '.Q'
    if kind == 'p' and sig in ('mosi', 'sck', 'pull_high'):
        name = sig + '.Q'                     # output pins fed back = their register
    return ('!' if col % 2 else '') + name


def foldback_name(block, idx):
    mc = BLOCKS.index(block) * 16 + idx + 1
    for name, at in FOLDBACK_AT.items():
        if mc == at or (isinstance(at, list) and mc in at):
            return name
    return None


def decode():
    mux = parse_mux()
    eqs = parse_equations()
    pts = []
    for mc, n, fold, arr in parse_jed():
        b = block_of(mc)
        lits = [literal_of(b, c, mux) for c in range(80) if arr[c] == '0']
        folds = [foldback_name(b, i) for i in range(16) if fold[i] == '0']
        cols = [c for c in range(80) if arr[c] == '0']
        fcols = [i for i in range(16) if fold[i] == '0']
        pts.append(dict(mc=mc, pt=n, block=b, cols=cols, fold_cols=fcols,
                        lits=frozenset(lits + folds)))
    # name each product term by matching it against the fitted equations
    by_lits = defaultdict(list)
    for lhs, terms in eqs.items():
        for t in terms:
            by_lits[_norm(t)].append(lhs)
    for p in pts:
        p['roles'] = by_lits.get(_norm(p['lits']), [])
    # keep only roles that belong to this macrocell, then give duplicates distinct roles
    import fit_map as fm
    for mc in range(1, 65):
        sig, pin_sig = fm.CELLS[mc][0], fm.CELLS[mc][1]
        own = set()
        for s_ in (sig, pin_sig, 'mosi' if mc == 11 else None):
            if not s_:
                continue
            s_ = {'tx7': 'mosi'}.get(s_, s_)
            if s_.startswith('result'):
                s_ = 'db' + s_[-1]
            own |= {f'{s_}.D', f'!{s_}.D', f'{s_}.C', f'{s_}.OE', s_, f'!{s_}'}
        for name, at in FOLDBACK_AT.items():
            if mc == at or (isinstance(at, list) and mc in at):
                own |= {name, f'!{name}'}
        mine = [p for p in pts if p['mc'] == mc]
        used = defaultdict(int)
        for p in mine:
            cands = [r for r in p['roles'] if r in own]
            need = {r: sum(1 for t in eqs.get(r, []) if _norm(t) == _norm(p['lits'])) for r in cands}
            pick = next((r for r in cands if used[r] < need[r]), cands[0] if cands else None)
            if pick:
                used[pick] += 1
            p['role'] = pick
            p['kind'] = ('clock' if pick and pick.endswith('.C') else 'oe' if pick and pick.endswith('.OE')
                         else 'foldback' if pick and pick.lstrip('!').startswith('XXL') and
                         mc in _fold_mcs(pick.lstrip('!')) else 'sum')
    return dict(mux=mux, pts=pts, eqs=eqs)


def _fold_mcs(name):
    at = FOLDBACK_AT.get(name)
    return [] if at is None else (at if isinstance(at, list) else [at])


def _norm(lits):
    out = set()
    for x in lits:
        x = x.replace('.PIN', '')
        out.add(x)
    return frozenset(out)


if __name__ == '__main__':
    d = decode()
    pts = d['pts']
    print(f"{len(pts)} product terms; switch-matrix lines used: "
          + ', '.join(f"{b} {len(d['mux'][b])}" for b in BLOCKS))
    bad = [p for p in pts if not p.get('role')]
    from collections import Counter
    print(Counter(p['kind'] for p in pts))
    for p in pts[:6]:
        print(p['block'], 'MC', p['mc'], 'PT', p['pt'], sorted(p['lits']), '->', p['role'], p['kind'])
    print('unmatched:', len(bad))
    for p in bad[:20]:
        print('  ', p['block'], 'MC', p['mc'], 'PT', p['pt'], sorted(p['lits']))
