"""Pinned optional Python/JS controls. Corpus and dependencies stay outside the package."""

import gzip
import hashlib
import json
import subprocess
import uuid

sp = subprocess
IMAGE = "docker.io/library/python:3.13-slim-trixie"
mut = {
    10: ("[::-1]", "[::1]"),
    25: ("i = 2", "i = 3"),
    39: ("n -= 1", "n -= 2"),
    69: (">= i", "> i"),
    75: ("i*j*k", "i+j+k"),
    76: ("power < x", "power <= x"),
    87: ("reverse=True", "reverse=False"),
    91: ("sentence[0:2]", "sentence[0:1]"),
    94: ("> maxx", "< maxx"),
    99: ("ceil(num)", "floor(num)"),
    105: ("reverse=True", "reverse=False"),
    108: ("x > 0", "x >= 0"),
    109: ("arr[min_index:]", "arr[min_index+1:]"),
    114: ("s += -num", "s += num"),
    118: ("len(word)-2", "len(word)-3"),
    119: ("check(S1) or", "check(S1) and"),
    124: ("month > 12", "month > 4"),
    126: ("> 2", "> 1"),
    127: ("r - l", "r - l + 1"),
    129: ("== 1:", "== 2:"),
    132: ("reverse()", "sort()"),
    135: ("arr[i]<arr", "arr[i]>arr"),
    137: ("return None", "return a"),
    144: ("int(a) * int(c)", "int(a) + int(c)"),
    145: ("neg = -1", "neg = 1"),
    154: ("pat = b + b", "pat = b"),
}


def corpus(root):
    if (
        hashlib.sha256((root / "humaneval.gz").read_bytes()).hexdigest()
        != "b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef"
    ):
        raise ValueError("wrong HumanEval snapshot")
    if not (root / "js/node_modules/jest/bin/jest.js").is_file():
        raise ValueError("missing Jest")
    py = python_tasks(root)
    js = [t for t in js_tasks(root) if t[0] in JS_NAMES]
    if len(py) != 60 or [t[0] for t in js] != JS_NAMES:
        raise ValueError("wrong Polyglot snapshot")
    for lang, tasks, grader in [
        ("python", py, python_grade),
        ("javascript", js, js_grade),
    ]:
        for t in tasks:
            yield dict(
                id=lang + "-" + t[0],
                level="easy" if t[0].startswith("fix") else "medium",
                track="classic",
                language=lang,
                task=t,
                grader=grader,
                root=root,
            )


def python_tasks(root):
    out = []
    for n, l in enumerate(gzip.open(root / "humaneval.gz")):
        if n not in mut:
            continue
        d = json.loads(l)
        name = d["entry_point"]
        a, b = mut[n]
        ref = d["prompt"] + d["canonical_solution"]
        bad = d["prompt"] + d["canonical_solution"].replace(a, b, 1)
        test = d["test"] + "\ncheck(" + name + ")\n"
        out.append(
            (
                f"fix{n}",
                bad,
                test,
                ref,
                "Repair this incorrect module, preserving its public contract and helpers.",
            )
        )
    for p in sorted((root / "polyglot/python/exercises/practice").iterdir()):
        if not p.is_dir():
            continue
        t = next(p.glob("*_test.py"))
        name = t.name[:-8]
        doc = "\n".join(
            x.read_text() for x in sorted((p / ".docs").glob("instructions*.md"))
        )
        out.append(
            (
                name,
                (p / (name + ".py")).read_text(),
                t.read_text(),
                (p / ".meta/example.py").read_text(),
                doc,
            )
        )
    return sorted(
        out, key=lambda t: (not t[0].startswith("fix"), len(t[3]) + len(t[2]) / 4)
    )


def python_grade(root, t, code):
    name = t[0]
    token = uuid.uuid4().hex
    cn = "agent-eval-" + token
    src = 'import sys, pathlib, unittest, runpy\nsys.path.insert(0,"/tmp")\n'
    if name == "paasio":
        src += (
            'pathlib.Path("test_utils.py").write_text('
            + repr(
                (
                    root / "polyglot/python/exercises/practice/paasio/test_utils.py"
                ).read_text()
            )
            + ")\n"
        )
    if name.startswith("fix"):
        src += f'exec(compile({(code + chr(10) + t[2])!r},"answer.py","exec"),{{}})\n'
    else:
        src += f'pathlib.Path("{name}.py").write_text({code!r})\npathlib.Path("test_case.py").write_text({t[2]!r})\nresult=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName("test_case"))\nif not result.testsRun or not result.wasSuccessful(): raise SystemExit(1)\n'
    src += f"print({token!r})\n"
    cmd = [
        "podman",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        cn,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=32m",
        "-w",
        "/tmp",
        "--pids-limit=24",
        "--memory=256m",
        "--cpus=1",
        "--ulimit=cpu=6:7",
        "--ulimit=fsize=1048576:1048576",
        "--timeout=12",
        "-i",
        IMAGE,
        "python",
        "-IB",
        "-",
    ]
    try:
        r = subprocess.run(
            cmd, input=src, text=True, errors="replace", capture_output=True, timeout=22
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["podman", "rm", "-f", cn], capture_output=True)
        return False, "timeout"
    if r.returncode == 125:
        raise RuntimeError(r.stderr[-350:])
    return r.returncode == 0 and token in r.stdout, r.stderr[-550:]


def js_tasks(root):
    for folder in sorted((root / "polyglot/javascript/exercises/practice").iterdir()):
        k = folder.name
        if k in ("grep", "parallel-letter-frequency", "promises", "robot-name"):
            continue
        test = (
            (folder / (k + ".spec.js"))
            .read_text()
            .replace("xtest(", "test(")
            .replace("test.skip(", "test(")
        )
        doc = "\n".join(
            x.read_text() for x in sorted((folder / ".docs").glob("instructions*.md"))
        )
        yield (
            k,
            (folder / (k + ".js")).read_text(),
            test,
            (folder / ".meta/proof.ci.js").read_text(),
            doc,
        )


def js_grade(root, t, code):
    k, _, test, _, _ = t
    js = """const fs=require('fs');const d=JSON.parse(fs.readFileSync(0,'utf8'));fs.writeFileSync('package.json',JSON.stringify({type:'module'}));fs.writeFileSync(d.k+'.js',d.code);fs.writeFileSync(d.k+'.spec.js',d.test);"""
    name = "muse-js-" + uuid.uuid4().hex
    cmd = [
        "podman",
        "run",
        "--name",
        name,
        "--rm",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=32m",
        "-w",
        "/tmp",
        "--pids-limit=32",
        "--memory=512m",
        "--cpus=1",
        "--ulimit=cpu=12:14",
        "--ulimit=fsize=1048576:1048576",
        "--timeout=20",
        "-i",
        "-v",
        str(root / "js/node_modules") + ":/opt/node_modules:ro",
        "docker.io/library/node:24-bookworm-slim",
        "sh",
        "-c",
        'node -e "$1" && node --experimental-vm-modules /opt/node_modules/jest/bin/jest.js --runInBand --no-cache --config=\'{"transform":{},"rootDir":"/tmp"}\' >out 2>&1; rc=$?; head -c 900 out; exit $rc',
        "run",
        js,
    ]
    try:
        r = sp.run(
            cmd,
            input=json.dumps(dict(k=k, code=code, test=test)),
            text=True,
            errors="replace",
            timeout=32,
            capture_output=True,
        )
    except sp.TimeoutExpired:
        sp.run(["podman", "rm", "-f", name], capture_output=True)
        return False, "timeout"
    if r.returncode == 125:
        raise RuntimeError(r.stderr[-350:])
    return r.returncode == 0 and "PASS " in r.stdout, r.stdout[:700]


JS_NAMES = [
    "alphametics",
    "beer-song",
    "binary",
    "book-store",
    "bottle-song",
    "bowling",
    "complex-numbers",
    "connect",
    "food-chain",
    "forth",
    "go-counting",
    "grade-school",
    "house",
    "killer-sudoku-helper",
    "list-ops",
    "meetup",
    "ocr-numbers",
    "palindrome-products",
    "phone-number",
    "pig-latin",
    "poker",
    "queen-attack",
    "rational-numbers",
    "react",
    "rectangles",
    "rest-api",
    "say",
    "scale-generator",
    "simple-linked-list",
    "space-age",
    "state-of-tic-tac-toe",
    "sum-of-multiples",
    "tournament",
    "transpose",
    "triangle",
    "twelve-days",
    "two-bucket",
    "variable-length-quantity",
    "wordy",
    "zebra-puzzle",
    "zipper",
]
