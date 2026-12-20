#!/usr/bin/env python3
"""Classify the changes between BASE and SOURCE into RENAME vs REVIEW.

For every changed file it writes the "rename version" (BASE content + only the
changes that are provably mechanical) to OUT/mid/<new-path>, and a summary to
OUT/classes.json:

  {"rename": [paths whose rename version == source],   # RENAME-ONLY
   "review": [paths with real changes left],            # REVIEW (may be mixed)
   "delete": [old paths removed by moves],              # git rm on rename branch
   "added":  [...], "deleted": [...],                   # always REVIEW
   "moves":  {old: new}}

Usage:
  classify.py --repo <dir> --base origin/blessed --source <branch> --out <dir>
              [--map toec:ndro ...] [--rules rules.json] [--no-prettier]
              [--prettier-cwd <dir with node_modules>]

Rules (first match wins, see SKILL.md):
 1 R100 moves                        -> rename
 2 R<100 moves                       -> move on rename, content via 3-8
 3 token mapping per line            -> rename
 4 import symbol moved package       -> rename (new/removed symbols stay review)
 5 scss @use/@forward path, same alias -> rename
 6 whole file prettier == source     -> rename
 7 whitespace-only hunks (prettier-verified) -> rename
 8 relative import path changed by a move -> rename
Safety: HTML custom-tag balance, TS parse; on failure the file falls back.
"""
import argparse, difflib, json, os, re, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument('--repo', default='.')
ap.add_argument('--base', required=True)
ap.add_argument('--source', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--map', action='append', default=[])
ap.add_argument('--rules')
ap.add_argument('--no-prettier', action='store_true')
ap.add_argument('--prettier-cwd')
A = ap.parse_args()

rules = json.load(open(A.rules)) if A.rules else {}
tokens = [tuple(t) for t in rules.get('tokens', [])] + [tuple(m.split(':', 1)) for m in A.map]
if not tokens:
    sys.exit('need --map a:b or --rules with "tokens"')
pairs = []
for a, b in tokens:
    for x, y in ((a, b), (a[:1].upper() + a[1:], b[:1].upper() + b[1:]), (a.upper(), b.upper())):
        if (x, y) not in pairs:
            pairs.append((x, y))
scopes = rules.get('packageScopes') or sorted({f'@{a}/' for a, _ in tokens} | {f'@{b}/' for _, b in tokens})
target = rules.get('targetScope') or f'@{tokens[0][1]}/'
use_prettier = rules.get('prettier', True) and not A.no_prettier
pcwd = A.prettier_cwd or A.repo


def git(*a, text=True):
    r = subprocess.run(['git', '-C', A.repo, *a], capture_output=True)
    if r.returncode:
        sys.exit(f'git {a}: {r.stderr.decode()}')
    return r.stdout.decode() if text else r.stdout


def show(rev, p):
    return git('show', f'{rev}:{p}')


def norm(s, extra=()):
    for x, y in pairs:
        s = s.replace(x, y)
    for x, y in extra:
        s = s.replace(x, y)
    return s


# ---------------------------------------------------------------- prettier
_pcache = {}


def prettier(path, text):
    if not use_prettier:
        return None
    key = (path, text)
    if key not in _pcache:
        rel = os.path.relpath(os.path.join(A.repo, path), pcwd)
        r = subprocess.run(['npx', '--no-install', 'prettier', '--stdin-filepath', rel],
                           input=text.encode(), capture_output=True, cwd=pcwd)
        _pcache[key] = r.stdout.decode() if r.returncode == 0 else None
    return _pcache[key]


# ---------------------------------------------------------------- safety
CUSTOM_TAG = re.compile(r'<(/?)([a-z][a-z0-9]*-[a-z0-9-]+)\b([^>]*?)(/?)>', re.S)


def html_ok(t):
    depth = {}
    for m in CUSTOM_TAG.finditer(t):
        close, name, _, selfc = m.groups()
        if selfc:
            continue
        depth[name] = depth.get(name, 0) + (-1 if close else 1)
        if depth[name] < 0:
            return False
    return all(v == 0 for v in depth.values())


_ts = os.path.join(pcwd, 'node_modules', 'typescript')
TS_CHECK = r"""
const ts=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{
const f=ts.createSourceFile('x.ts',s,ts.ScriptTarget.Latest,true);
process.exit(f.parseDiagnostics&&f.parseDiagnostics.length?1:0)});"""


def ts_ok(t):
    if not os.path.isdir(_ts):
        return True
    r = subprocess.run(['node', '-e', TS_CHECK, _ts], input=t.encode(), capture_output=True)
    return r.returncode == 0


def safe(path, t):
    if path.endswith('.html'):
        return html_ok(t)
    if path.endswith('.ts'):
        return ts_ok(t)
    return True


# ---------------------------------------------------------------- rules 3/7/8: line merge
def ws_equal(a, b):
    return ''.join(a).split() == ''.join(b).split()


def line_merge(a, b, extra, allow_ws):
    """Return the rename version: base lines + changes that are mechanical."""
    mid = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal':
            mid += a[i1:i2]; continue
        if op == 'insert':
            continue  # new lines are review
        X, Y = a[i1:i2], b[j1:j2]
        NX = [norm(x, extra) for x in X]
        if allow_ws and ws_equal(NX, Y):  # rule 7: formatting-only hunk (after mapping)
            mid += Y; continue
        for op2, x1, x2, y1, y2 in difflib.SequenceMatcher(None, NX, Y, autojunk=False).get_opcodes():
            if op2 == 'equal':
                mid += Y[y1:y2]
            elif op2 != 'insert':
                mid += X[x1:x2]
    return ''.join(mid)


# ---------------------------------------------------------------- rule 4: TS imports
IMP = re.compile(r"import\s*(type\s+)?\{([^}]*)\}\s*from\s*(['\"])([^'\"]+)\3;?")


def sname(tok):
    return tok.strip().split(' as ')[-1].strip()


def parse_imps(t):
    return [(m, [s for s in m.group(2).split(',') if s.strip()], m.group(4)) for m in IMP.finditer(t)]


def filt(stmt, keep):
    m = IMP.match(stmt)
    kept = [p for p in m.group(2).split(',') if not p.strip() or sname(p) in keep]
    if not any(p.strip() for p in kept):
        return None
    return stmt[:m.start(2)] + ','.join(kept) + stmt[m.end(2):]


def in_scope(p):
    return any(p.startswith(s) for s in scopes)


def ts_imports(M, B):
    pm = {}
    for m, syms, p in parse_imps(M):
        for s in syms:
            pm[sname(s)] = p
    moved, targets = {}, []
    for m, syms, p in parse_imps(B):
        if not p.startswith(target):
            continue
        ok = [sname(s) for s in syms if sname(s) in pm and in_scope(pm[sname(s)]) and pm[sname(s)] != p]
        if ok:
            targets.append((m.group(0), p, ok))
        for s in ok:
            moved[s] = p
    if not moved:
        return M
    mst = parse_imps(M)
    edits, anchors = [], {}
    for m, syms, p in mst:
        rm = [sname(s) for s in syms if sname(s) in moved]
        if rm:
            keep = {sname(s) for s in syms} - set(rm)
            edits.append([m.start(), m.end(), filt(m.group(0), keep) if keep else None, []])
            for s in rm:
                anchors.setdefault(moved[s], len(edits) - 1)
    for text, p, ok in targets:
        existing = [m for m, _, pp in mst if pp == p]
        if existing:
            m = existing[0]
            old = {sname(s) for s in IMP.match(m.group(0)).group(2).split(',') if s.strip()}
            new = filt(text, set(ok) | old)
            have = {sname(s) for s in IMP.match(new).group(2).split(',') if s.strip()}
            if old - have:
                new = new.replace('}', ', ' + ', '.join(sorted(old - have)) + '}', 1)
            edits.append([m.start(), m.end(), new, []])
            continue
        if p in anchors:
            edits[anchors[p]][3].append(filt(text, set(ok)))
    out = M
    for s, e, rep, pre in sorted(edits, key=lambda x: -x[0]):
        if pre:
            rep = '\n'.join(pre + ([rep] if rep else []))
        if rep is None:
            e = e + 1 if out[e:e + 1] == '\n' else e
            out = out[:s] + out[e:]
        else:
            out = out[:s] + rep + out[e:]
    return out


# ---------------------------------------------------------------- rule 5: scss
USE = re.compile(r"^@(use|forward)\s+'([^']+)'(\s+as\s+(\S+))?;\s*$", re.M)


def scss_uses(M, B):
    bu = {}
    for m in USE.finditer(B):
        bu.setdefault(m.group(4) or os.path.basename(m.group(2)), m)
    def rep(m):
        b = bu.get(m.group(4) or os.path.basename(m.group(2)))
        if b and b.group(2) != m.group(2) and any(s in m.group(2) for s in scopes) and target in b.group(2):
            return b.group(0)
        return m.group(0)
    return USE.sub(rep, M)


# ---------------------------------------------------------------- main
os.makedirs(os.path.join(A.out, 'mid'), exist_ok=True)
entries = [l.split('\t') for l in git('diff', '-M', '--name-status', f'{A.base}...{A.source}').splitlines()]
moves = {e[1]: e[2] for e in entries if e[0].startswith('R')}
# rule 8 helper: module specifiers of moved files (path without extension)
stem = lambda p: re.sub(r'\.(ts|js|html|scss)$', '', p)
move_extra = []
for o, n in moves.items():
    so, sn = os.path.basename(stem(o)), os.path.basename(stem(n))
    if so != sn:
        move_extra.append((so, sn))
    if os.path.dirname(o) != os.path.dirname(n):
        move_extra.append((os.path.dirname(o), os.path.dirname(n)))

res = {'rename': [], 'review': [], 'delete': [], 'added': [], 'deleted': [], 'moves': moves, 'why': {}}
for e in entries:
    st = e[0]
    if st.startswith('A'):
        res['added'].append(e[1]); res['review'].append(e[1]); continue
    if st.startswith('D'):
        res['deleted'].append(e[1]); res['review'].append(e[1]); continue
    old, new = (e[1], e[2]) if st.startswith('R') else (e[1], e[1])
    if st.startswith('R'):
        res['delete'].append(old)
    B = show(A.source, new)
    if st == 'R100':                                   # rule 1
        mid, why = B, 'pure move'
    else:
        M0 = show(A.base, old)
        a, b = M0.splitlines(keepends=True), B.splitlines(keepends=True)
        mid = line_merge(a, b, move_extra, allow_ws=False)  # rules 3 + 8
        if new.endswith(('.ts', '.js')):
            mid = ts_imports(mid, B)                   # rule 4
        if new.endswith(('.scss', '.sass')):
            mid = scss_uses(mid, B)                    # rule 5
        why = 'mapping/imports'
        if mid != B:
            p = prettier(new, mid)                     # rule 6
            if p is not None and p == B:
                mid, why = B, 'prettier (whole file)'
        if mid != B:                                   # rule 7
            ws = line_merge(mid.splitlines(keepends=True), b, [], allow_ws=True)
            if ws != mid and (not use_prettier or prettier(new, ws) is not None):
                mid = ws
        if mid != B and not safe(new, mid):           # safety
            mid, why = M0, 'safety fallback (kept base, whole file REVIEW)'
    dst = os.path.join(A.out, 'mid', new)
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    open(dst, 'w').write(mid)
    (res['rename'] if mid == B else res['review']).append(new)
    res['why'][new] = why

json.dump(res, open(os.path.join(A.out, 'classes.json'), 'w'), indent=1)
print(f"files: {len(entries)}  RENAME-ONLY: {len(res['rename'])}  REVIEW: {len(res['review'])}  "
      f"(moves {len(moves)}, added {len(res['added'])}, deleted {len(res['deleted'])})")
for p in res['review']:
    print('REVIEW', p)
