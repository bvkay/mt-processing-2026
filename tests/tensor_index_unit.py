# -*- coding: utf-8 -*-
"""
Unit test for the View tensors list's index (mt_workbench.tensor_index, gui/tabs/tensors.py)

A scratch tf folder gets 40 tensor products written here: a CSV and a
JSON sidecar each, telluric and magnetic, with and without a tag, a base
stack, a reference stack, masks given as the script writes them (a block
per site, which `run_facts` turns into tuples) and as a list (which it
passes on). Beside them: a sidecar of an impedance with a CSV, a sidecar
cut short, a CSV with no sidecar. `find_products` is called as the tab
calls it, with a dict of its own that a new launch would not have, while
every sidecar the tensors module opens is counted. Its answer is compared
with `direct_products`, the listing as the tab made it before the index,
kept here as the reference: the stems, their order, the problems, the
facts (a tuple and a list taken as equal) and every text the tab shows
(`row_texts`, `title_of`, `facts_text`). No window is built and no
archive is read.

Usage:
    python tests/tensor_index_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. (first listing) the listing differs from the reference, or it does not
   write `tf/tensor_index.json`;
2. (a new launch) a second listing with a dict of its own opens any
   sidecar but the cut one, or differs from the reference;
3. (new, rewritten, deleted) after one product is added, one sidecar is
   rewritten with another size and its old modification time, one with
   the same size and another time, and one product is deleted, a new
   launch opens other sidecars than those two, the new one and the cut
   one, or differs from the reference; the next new launch opens any but
   the cut one;
4. (a damaged index) an index cut short, an index of JSON that is not an
   index, or an index of another version is used (the listing opens fewer
   sidecars than the folder holds) or gives a listing other than the
   reference, or is not replaced (the next new launch opens any but the
   cut one);
5. (masks) the facts of a new launch are not read from the index (it
   opens any sidecar but the cut one) or give other texts than those read
   from the sidecars for the masks as a block and as a list, or
   `facts_text` gives other text for masks as lists than as tuples;
6. (a folder not written) with `tensor_index.json` a folder, the listing
   raises or differs from the reference, or no save of the index was
   tried;
7. (stop and progress) a `stop` that answers True does not end the
   listing with `ReadStopped` before a sidecar is read, or a listing that
   reads sidecars gives no progress line naming how many of how many;
8. (no needless save) a new launch that finds every sidecar in the index
   (the cut one apart, which gives no entry) writes the index, or a
   second listing with the same dict writes it;
9. (a product deleted) after a product is deleted and the folder listed,
   the index still holds its stem, or the product is listed;
10. (a stopped read) a listing stopped after it has read one changed
    sidecar of two changes the index file (its text or its modification
    time);
11. (an index that reads and cannot be used) an index with a stamp of
    Infinity, or one nested 100,000 deep, makes the listing raise, is
    used (the listing opens fewer sidecars than the folder holds), gives
    a listing other than the reference or is not replaced (the next new
    launch opens any but the cut one); an entry whose facts lack the key
    "local" is used (its sidecar is not opened again) or the listing
    differs from the reference.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench.gui.tabs import tensors  # noqa: E402

SCRATCH = scratch_dir("tensor_index_unit")
TF = SCRATCH / "work" / "tf"
INDEX = TF / "tensor_index.json"
CUT = "cut_sidecar"

failures: list[str] = []
OPENED: list[str] = []  # the sidecars the tensors module opened


def check(ok: bool, msg: str) -> bool:
    """Print a PASS/FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        failures.append(msg)
    return bool(ok)


def counting_open(file, *args, **kwargs):
    """`open` as the tensors module sees it, recording each sidecar of the tf folder it opens."""
    if str(file).endswith(".json") and Path(file).parent.resolve() == TF.resolve():
        OPENED.append(Path(file).stem)
    return open(file, *args, **kwargs)


tensors.open = counting_open


# ------------------------------------------------------------------ the reference


def direct_products(tf_dir) -> list[dict]:
    """The listing as the tab made it from the sidecars alone, with no index: the reference."""
    tf_dir = Path(tf_dir)
    names = set(os.listdir(tf_dir)) if tf_dir.is_dir() else set()
    products = []
    for stem in (name[:-5] for name in names if name.endswith(".json") and f"{name[:-5]}.csv" in names):
        path = tf_dir / f"{stem}.json"
        try:
            with open(path, encoding="utf-8") as handle:
                facts, problem = tensors.run_facts(json.load(handle)), None
            if facts is None:
                continue
        except (OSError, ValueError, AttributeError, TypeError, KeyError) as exc:
            facts, problem = None, f"{path.name} cannot be read ({type(exc).__name__}: {exc})"
        products.append({"stem": stem, "csv": tf_dir / f"{stem}.csv", "facts": facts, "problem": problem})

    def order(product: dict) -> tuple:
        facts = product["facts"] or {}
        return (product["facts"] is None,
                *(str(facts.get(key) or "") for key in ("local", "base", "reference", "start", "kind", "tag")),
                product["stem"])

    return sorted(products, key=order)


def plain(value):
    """Return a value with every tuple made a list, so that facts that went through JSON compare."""
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    return value


def view(products: list[dict]) -> list[tuple]:
    """Return what the tab takes from a listing: stem, csv, problem, facts and the three texts, in order."""
    out = []
    for p in products:
        f = p["facts"]
        texts = None if f is None else (tensors.row_texts(f), tensors.title_of(f), tensors.facts_text(f))
        out.append((p["stem"], str(p["csv"]), p["problem"], plain(f), texts))
    return out


def listing(**keywords) -> tuple[list[dict], list[str]]:
    """Return a listing made with a dict of its own, as a new launch makes it, and the sidecars it opened."""
    OPENED.clear()
    products = tensors.find_products(TF, {}, **keywords)
    return products, sorted(OPENED)


def same_as_reference(products: list[dict], label: str) -> bool:
    """Check a listing against the reference, naming the first row that differs."""
    got, want = view(products), view(direct_products(TF))
    first = next((k for k, (a, b) in enumerate(zip(got, want)) if a != b), None)
    return check(got == want, f"{label}: {len(got)} rows equal to the reference of {len(want)}"
                 + ("" if first is None else f"; row {first} differs: {got[first][0]} against {want[first][0]}"))


# ------------------------------------------------------------------ the products


def sidecar(k: int) -> dict:
    """Return the sidecar of product k, of the keys `scripts/process_intersite.py` writes."""
    kind = "telluric" if k % 3 else "magnetic"
    local, base = f"L{k % 7:02d}", f"B{k % 4}"
    start = f"2024-03-{1 + k % 9:02d}T0{k % 10}:00:00+00:00"
    side = {
        "kind": kind, "local": local, "base_site": base, "remote": f"R{k % 5}", "inputs": [f"{base} ex", f"{base} ey"],
        "reference": {"site": f"R{k % 5}", "channels": ["hx", "hy"], "type": "site"},
        "window": {"start": start, "end": start.replace("T0", "T1"), "hours": 10.0 + k / 8},
        "tag": (None, "swap", "late")[k % 3], "counts": {"bands": 40 + k % 3},
        "flags": {name: {"rows": (k + j) % 6} for j, name in enumerate(
            ("flag_not_estimated", "flag_few_groups", "flag_low_coherence", "flag_off_diagonal",
             "flag_re_det_negative"))},
        "frames": {"sites": {local: {"role": "local", "azimuth_ex": 0.0, "azimuth_ey": 90.0, "layout_north": "magnetic",
                                     "declination": None if k % 2 else 7.5}}},
        "timing_check": None, "units": "dimensionless",
    }
    if k % 4 == 0:  # masks as the script writes them: a block per site
        side["masks"] = {"sites": {local: {"role": "local", "applied": ["a", "b"][: k % 3], "windows_masked": k},
                                   base: {"role": "base", "applied": [], "windows_masked": 0}}}
    elif k % 4 == 1:  # masks as a list, which run_facts passes on as it is
        side["masks"] = [[local, "local", 1, 3], [base, "base", 0, 0]]
    elif k % 4 == 2:
        side["masks"] = "masks.yaml was not read"
    if k % 10 == 5:
        side["base_site"] = None
        side["inputs"] = ["stackE ex", "stackE ey"]
        side["base_stack"] = {"members": [{"site": "B0"}, {"site": "B1", "dropped": True}, {"site": "B2"}]}
    if k % 10 == 7:
        side["reference"] = {"site": "stackH", "type": "stack", "members": [{"site": "R0"}, {"site": "R1"}]}
        side["remote"] = None
    return side


def write_product(stem: str, side: dict) -> None:
    """Write a product's CSV and sidecar."""
    (TF / f"{stem}.csv").write_text("period,xx_re\n1.0,0.5\n", encoding="utf-8")
    (TF / f"{stem}.json").write_text(json.dumps(side, indent=1), encoding="utf-8")


def build() -> list[str]:
    """Write the tf folder; return the stems of the tensor products."""
    shutil.rmtree(SCRATCH / "work", ignore_errors=True)
    TF.mkdir(parents=True)
    stems = []
    for k in range(40):
        stem = f"P{k:02d}_te"
        write_product(stem, sidecar(k))
        stems.append(stem)
    write_product("Z_rr-R_20240301-0000", {"edi": "Z.edi", "engine": "aurora"})  # an impedance: left out
    text = json.dumps(sidecar(3), indent=1)
    (TF / f"{CUT}.csv").write_text("period\n1.0\n", encoding="utf-8")
    (TF / f"{CUT}.json").write_text(text[: len(text) // 2], encoding="utf-8")
    (TF / "stray.csv").write_text("a\n1\n", encoding="utf-8")
    return stems


# ------------------------------------------------------------------ the criteria


def index_state() -> tuple[str, int]:
    """Return the index file's text and modification time."""
    return INDEX.read_text(encoding="utf-8"), INDEX.stat().st_mtime_ns


def more_criteria(count: int) -> None:
    """Criteria 8 to 11: the saves, a deleted product, a stopped read and an index that cannot be used."""
    saves = []
    real_save = tensors.tensor_index._save

    def recording(*args, **kwargs):
        saves.append(args[0])
        return real_save(*args, **kwargs)

    tensors.tensor_index._save = recording
    try:
        listing()  # the index as the folder is now
        saves.clear()
        kept = {}
        OPENED.clear()
        tensors.find_products(TF, kept)
        opened = sorted(OPENED)
        check(opened == [CUT] and not saves, f"8 a new launch that found every entry in the index opened {opened} "
                                             f"and wrote the index {len(saves)} times")
        tensors.find_products(TF, kept)
        check(len(saves) == 0, f"8 a second listing with the same dict wrote the index ({len(saves)} saves in all)")
    finally:
        tensors.tensor_index._save = real_save

    gone = "P39_te"
    for suffix in (".csv", ".json"):
        (TF / f"{gone}{suffix}").unlink()
    products, _opened = listing()
    held = json.loads(INDEX.read_text(encoding="utf-8")).get("products", {})
    check(gone not in held and gone not in {p["stem"] for p in products},
          f"9 after {gone} was deleted the index holds it: {gone in held}; listed: "
          f"{gone in {p['stem'] for p in products}}")
    count -= 1

    changed = ["P05_te", "P06_te"]
    for stem in changed:
        path = TF / f"{stem}.json"
        later = path.stat().st_mtime_ns + 7_000_000_000
        os.utime(path, ns=(later, later))
    before = index_state()
    asked = []

    def stop() -> bool:
        asked.append(1)
        return len(asked) >= 2

    OPENED.clear()
    try:
        tensors.find_products(TF, {}, stop=stop)
        stopped = "not stopped"
    except tensors.ReadStopped:
        stopped = "stopped"
    opened = sorted(OPENED)
    check(stopped == "stopped" and opened == changed[:1] and index_state() == before,
          f"10 a listing {stopped} after it read {opened} left the index as it was: {index_state() == before}")
    listing()

    good = INDEX.read_text(encoding="utf-8")
    infinite = json.loads(good)
    first = sorted(infinite["products"])[0]
    infinite["products"][first]["mtime_ns"] = float("inf")
    for label, damaged in (("with a stamp of Infinity", json.dumps(infinite)),
                           ("nested 100,000 deep", "[" * 100_000 + "]" * 100_000)):
        INDEX.write_text(damaged, encoding="utf-8")
        try:
            products, opened = listing()
        except Exception as exc:  # noqa: BLE001 (the criterion: nothing raises)
            check(False, f"11 an index {label}: the listing raised {type(exc).__name__}")
            continue
        check(len(opened) == count, f"11 an index {label}: the listing opened {len(opened)} of {count} sidecars")
        same_as_reference(products, f"11 an index {label}")
        products, opened = listing()
        check(opened == [CUT], f"11 an index {label} was replaced: the next new launch opened {opened}")

    INDEX.write_text(good, encoding="utf-8")  # a whole index again, whatever the cases above left
    lacking = json.loads(good)
    stem = next(s for s, entry in sorted(lacking["products"].items()) if entry["facts"])
    del lacking["products"][stem]["facts"]["local"]
    INDEX.write_text(json.dumps(lacking), encoding="utf-8")
    try:
        products, opened = listing()
    except Exception as exc:  # noqa: BLE001 (the criterion: nothing raises)
        check(False, f"11 facts without local: the listing raised {type(exc).__name__}: {exc}")
        return
    check(opened == sorted([CUT, stem]), f"11 facts of {stem} without local: the listing opened {opened}")
    try:
        same_as_reference(products, "11 facts without local")
    except KeyError as exc:  # the texts of facts without a key cannot be made
        check(False, f"11 facts without local: the texts of the listing raised KeyError: {exc}")


def main() -> int:
    """Run the criteria and return 1 on any failure."""
    print(__doc__.split("**This test fails if**")[1].rstrip())
    print()
    started = time.time()
    stems = build()

    products, opened = listing()
    same_as_reference(products, "1 the first listing")
    check(INDEX.is_file(), f"1 the first listing wrote {INDEX.name}: {INDEX.is_file()}")

    products, opened = listing()
    check(opened == [CUT], f"2 a new launch opened {len(opened)} sidecars: {opened[:6]}")
    same_as_reference(products, "2 a new launch")

    write_product("P40_te", sidecar(40))
    bigger = sidecar(1)
    bigger["tag"] = "rewritten"
    first_path = TF / f"{stems[1]}.json"
    first_status = first_path.stat()
    first_path.write_text(json.dumps(bigger, indent=1), encoding="utf-8")
    os.utime(first_path, ns=(first_status.st_atime_ns, first_status.st_mtime_ns))
    path = TF / f"{stems[2]}.json"
    text = path.read_text(encoding="utf-8")
    swapped = text.replace('"late"', '"LATE"') if '"late"' in text else text.replace('"swap"', '"SWAP"')
    size = path.stat().st_size
    path.write_text(swapped, encoding="utf-8")
    later = path.stat().st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(later, later))
    for suffix in (".csv", ".json"):
        (TF / f"{stems[3]}{suffix}").unlink()
    products, opened = listing()
    want = sorted([CUT, "P40_te", stems[1], stems[2]])
    check(first_path.stat().st_mtime_ns == first_status.st_mtime_ns and first_path.stat().st_size
          != first_status.st_size, "3 the first rewrite kept the sidecar's time and changed its size")
    check(path.stat().st_size == size and swapped != text, "3 the second rewrite kept the sidecar's size")
    check(opened == want, f"3 after the changes a new launch opened {opened} (expected {want})")
    same_as_reference(products, "3 after the changes")
    check(stems[3] not in {p["stem"] for p in products}, f"3 the deleted {stems[3]} is not listed")
    products, opened = listing()
    check(opened == [CUT], f"3 the next new launch opened {opened}")

    count = len([n for n in os.listdir(TF) if n.endswith(".json") and n != INDEX.name
                 and (TF / f"{n[:-5]}.csv").exists()])
    good = INDEX.read_text(encoding="utf-8") if INDEX.is_file() else json.dumps({"version": "", "products": {}})
    other = json.loads(good)
    other["version"] = "another"
    for label, damaged in (("cut short", good[: len(good) // 3]), ("not an index", json.dumps([1, 2, 3])),
                           ("of another version", json.dumps(other))):
        INDEX.write_text(damaged, encoding="utf-8")
        products, opened = listing()
        check(len(opened) == count, f"4 an index {label}: the listing opened {len(opened)} of {count} sidecars")
        same_as_reference(products, f"4 an index {label}")
        products, opened = listing()
        check(opened == [CUT], f"4 an index {label} was replaced: the next new launch opened {opened}")

    first, opened = listing()
    from_sidecars = {p["stem"]: p for p in direct_products(TF)}
    kinds, differ = {"block": 0, "list": 0}, []
    for p in first:
        f = p["facts"]
        if f is None or not isinstance(f["masks"], list):
            continue
        kinds["block" if int(p["stem"][1:3]) % 4 == 0 else "list"] += 1
        direct = from_sidecars[p["stem"]]["facts"]
        if tensors.facts_text(f) != tensors.facts_text(direct) or tensors.row_texts(f) != tensors.row_texts(direct):
            differ.append(p["stem"])
    check(opened == [CUT] and not differ and kinds["block"] > 0 and kinds["list"] > 0,
          f"5 the texts from the index equal those from the sidecars for masks as a block and as a list "
          f"({kinds}; differ: {differ}; sidecars opened: {opened[:4]})")
    sample = next(p["facts"] for p in direct_products(TF) if p["facts"] and isinstance(p["facts"]["masks"], list)
                  and any(m[2] for m in p["facts"]["masks"]) and isinstance(p["facts"]["masks"][0], tuple))
    as_lists = {**sample, "masks": [list(m) for m in sample["masks"]]}
    check(tensors.facts_text(as_lists) == tensors.facts_text(sample) and "masks applied" in tensors.facts_text(sample),
          "5 facts_text gives the same text for masks as lists as for tuples")

    if INDEX.is_file():
        INDEX.unlink()
    INDEX.mkdir(exist_ok=True)
    saves = []
    index_module = getattr(tensors, "tensor_index", None)
    real_save = getattr(index_module, "_save", None)
    if index_module is not None:
        def recording(*args, **kwargs):
            saves.append(args[0])
            return real_save(*args, **kwargs)

        index_module._save = recording
    try:
        products, opened = listing()
        same_as_reference(products, "6 with the index a folder")
    except Exception as exc:  # noqa: BLE001 (the criterion: nothing raises)
        check(False, f"6 with the index a folder the listing raised {type(exc).__name__}: {exc}")
    finally:
        if index_module is not None:
            index_module._save = real_save
    check(len(saves) == 1, f"6 a save of the index was tried and failed quietly ({len(saves)} tries)")
    INDEX.rmdir()

    messages = []
    OPENED.clear()
    try:
        tensors.find_products(TF, {}, stop=lambda: True)
        check(False, "7 a stop that answers True did not end the listing")
    except Exception as exc:  # noqa: BLE001 (ReadStopped is what the criterion asks for)
        stopped = type(exc).__name__ == "ReadStopped"
        check(stopped and not OPENED, f"7 the stop ended the listing with {type(exc).__name__} after "
                                      f"{len(OPENED)} sidecar reads")
    try:
        tensors.find_products(TF, {}, progress=lambda percent, message: messages.append(message))
    except TypeError as exc:
        check(False, f"7 the listing takes no progress: {exc}")
    total = f"of {count:,} sidecars"
    check(bool(messages) and all(total in m for m in messages),
          f"7 the progress lines name how many of how many: {messages[:2]}")

    more_criteria(count)

    print(f"\n   mt_workbench from {mt_workbench.__file__}")
    if failures:
        print(f"\nFAIL  tensor_index_unit ({len(failures)} failure(s))")
        for msg in failures:
            print("  " + msg)
        return 1
    print(f"\nPASS  tensor_index_unit ({time.time() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
