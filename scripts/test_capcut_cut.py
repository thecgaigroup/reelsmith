"""Acceptance tests for capcut_cut.py (CapCut-style engine). Fixtures are generated with ffmpeg lavfi sources and
beats.py synth (no real media in the repo). Face and text detectors are stood in by colour-marker detectors so the
fail-closed safe-zone and OCR paths run without YuNet/RapidOCR; a real-YuNet test runs when the model is present."""
import json
import math
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capcut_cut as cc  # noqa: E402
import capcut_beatfit  # noqa: E402
import beats  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

BPM = 128
# no magenta or cyan: those are the stand-in face and text markers
COLOURS = [(200, 40, 40), (40, 160, 60), (40, 70, 200), (210, 160, 30), (120, 40, 90), (40, 110, 150), (220, 100, 30),
           (90, 120, 30), (160, 60, 60), (60, 60, 130), (160, 110, 80), (30, 120, 80), (190, 140, 100), (110, 40, 40),
           (50, 90, 170), (170, 170, 60), (100, 70, 140), (50, 100, 50), (210, 120, 120), (80, 80, 80)]


def ff(*args):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]


def texture(path, w, h, rgb):
    t = "(0.5+0.2*sin(X/9+sin(Y/13))+0.2*cos(Y/7+X/31)+0.1*sin(X*1.7)*sin(Y*1.3))"   # fine detail so blur is measurable
    r, g, b = rgb
    ff("-f", "lavfi", "-i", f"color=black:s={w}x{h}:d=1", "-vf",
       f"format=rgb24,geq=r='{r}*(0.55+0.45*{t})':g='{g}*(0.55+0.45*{t})':b='{b}*(0.55+0.45*{t})'", "-frames:v", "1", path)


def clip(path, tex, w, h, x="20", y="20", seconds=6):
    """A clip cut from a still texture by a crop window (moving window = real camera motion), with a 1 kHz tone."""
    ff("-loop", "1", "-framerate", "30", "-i", tex, "-f", "lavfi", "-i", f"sine=f=1000:d={seconds}",
       "-vf", f"crop={w}:{h}:x='{x}':y='{y}',format=yuv420p", "-t", seconds, "-r", 30,
       "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-c:a", "aac", "-shortest", path)


def photo(path, w, h, rgb, gray=False, seed=0):
    t = f"(0.5+0.25*sin(X/{11 + seed % 7}+sin(Y/{17 + seed % 5}))+0.25*cos(Y/{9 + seed % 4}+X/{29 + seed}))"
    r, g, b = rgb
    vf = f"format=rgb24,geq=r='{r}*(0.5+0.5*{t})':g='{g}*(0.5+0.5*{t})':b='{b}*(0.5+0.5*{t})'"
    if gray:
        vf += ",hue=s=0"
    ff("-f", "lavfi", "-i", f"color=black:s={w}x{h}:d=1", "-vf", vf, "-frames:v", "1", "-q:v", "3", path)


def marker_detector(lo, name):
    """Stand-in detector: bounding box of pixels matching an RGB colour test (one marker per frame)."""
    def det(rgb):
        m = lo(rgb.astype(np.int16))
        if m.sum() < 30:
            return []
        ys, xs = np.nonzero(m)
        box = (float(xs.min()), float(ys.min()), float(xs.max() - xs.min() + 1), float(ys.max() - ys.min() + 1))
        return [box + (0.95,)] if name == "face" else [box + (0.95, "ABC123")]
    det.name = f"marker-{name}"
    return det


PHOTO_COLOURS = [c for c in COLOURS if len(set(c)) > 1][::-1]


FACE = marker_detector(lambda a: (a[..., 0] > 215) & (a[..., 2] > 215) & (a[..., 1] < 60), "face")     # magenta
TEXT = marker_detector(lambda a: (a[..., 1] > 215) & (a[..., 2] > 215) & (a[..., 0] < 60), "text")     # cyan


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    return build_media(tmp_path_factory.mktemp("capcut"))


def build_media(d):
    """Clips (with a 1 kHz tone), photos (portrait, landscape, focus_x, twin, B&W copies) and a 128 BPM synth bed."""
    (d / "clips").mkdir(); (d / "photos").mkdir()
    beats.synth(str(d / "bed.mp3"), bpm=BPM, seconds=66)
    k = 0
    specs = [("01-venue_pan.mp4", "wide", 640, 360, "20+t*80", "100"), ("02-venue_b.mp4", "big", 360, 640, "40+t*60", "40"),
             ("03-booth_a.mp4", "big", 360, 640, "300-t*50", "60"), ("04-booth_b.mp4", "big", 360, 640, "30+t*55", "80"),
             ("05-people_a.mp4", "big", 360, 640, "60+t*60", "30"), ("06-people_b.mp4", "big", 360, 640, "320-t*60", "50"),
             ("07-moment_a.mp4", "big", 360, 640, "40+t*70", "70"), ("08-expo_a.mp4", "big", 360, 640, "20+t*60", "20"),
             ("09-expo_b.mp4", "big", 360, 640, "330-t*55", "90"), ("10-close_tilt.mp4", "tall", 360, 640, "40", "20+t*70"),
             ("11-close_b.mp4", "big", 360, 640, "50+t*60", "40")]
    for name, kind, w, h, x, y in specs:
        tex = d / f"tex_{k}.png"
        texture(tex, *{"wide": (1600, 600), "big": (900, 1000), "tall": (600, 1400)}[kind], COLOURS[k]); k += 1
        clip(d / "clips" / name, tex, w, h, x, y)
    tex = d / "tex_static.png"
    texture(tex, 900, 1000, (150, 90, 40))
    clip(d / "clips" / "08-expo_static.mp4", tex, 360, 640, "100", "100")     # no camera motion: needs a virtual move
    names = {"venue": 3, "booth": 3, "people": 6, "moment": 2, "expo": 3, "close": 2}
    n = 0
    for i, (ch, cnt) in enumerate(names.items()):
        for j in range(cnt):
            land = (j == 1)
            photo(d / "photos" / f"{i + 1:02d}-{ch}_p{j}.jpg", 640 if land else 360, 360 if land else 640, PHOTO_COLOURS[n], seed=n)
            n += 1
    # twins and B&W duplicates: collapse to the colour file
    shutil.copy(d / "photos" / "02-booth_p0.jpg", d / "photos" / "02-booth_p0-2.jpg")
    photo(d / "photos" / "03-people_p2_bw.jpg", 360, 640, PHOTO_COLOURS[8], gray=True, seed=8)     # B&W twin of p2
    photo(d / "photos" / "03-people_zz.jpg", 360, 640, PHOTO_COLOURS[9], gray=True, seed=9)        # B&W copy of p3
    # focus_x sidecar on a landscape photo -> hard crop
    (d / "photos" / "05-expo_p1.focus.json").write_text(json.dumps({"focus_x": 0.3}))
    return d


def plan_args(d, out, **kw):
    a = ["plan", "--clips", d / "clips", "--photos", d / "photos", "--track", d / "bed.mp3", "--bars", "30", "--seed", "1", "-o", out]
    for k, v in kw.items():
        a += [f"--{k}", str(v)]
    return [str(x) for x in a]


@pytest.fixture(scope="session")
def planned(media):
    out = media / "plan.json"
    cc.main(plan_args(media, out))
    return json.loads(out.read_text()), out


@pytest.fixture(scope="session")
def rendered(planned, media):
    plan, path = planned
    out = media / "out.mp4"
    cc.main(["render", str(path), "-o", str(out)])
    return out


@pytest.fixture(scope="session")
def qa_clean(rendered, planned, media):
    qa = media / "qa.json"
    rc = cc.main(["qa", str(rendered), str(planned[1]), "-o", str(qa)], det=FACE, ocr=TEXT)
    return rc, json.loads(qa.read_text())


# 1 ---------------------------------------------------------------------------------------------- beat fit
def test_beat_fit_on_synth_bed(media, tmp_path):
    g = capcut_beatfit.fit(str(media / "bed.mp3"))
    assert abs(g["bpm"] - BPM) <= 0.1
    L = 60 / BPM
    off = min(g["phase_s"] % L, L - g["phase_s"] % L)          # synth kicks sit on t = k * L
    assert off <= 0.025 and g["kick_R"] >= 0.4
    ff("-f", "lavfi", "-i", "anoisesrc=color=brown:seed=3:d=70:a=0.3", "-f", "lavfi", "-i", "sine=f=220:d=70",
       "-filter_complex", "[0][1]amix=inputs=2", "-ar", "48000", tmp_path / "nokick.mp3")
    w = []
    cc.beat_grid(str(tmp_path / "nokick.mp3"), "auto", 30, w)
    assert any(x.startswith("kick_R < 0.25") for x in w)


# 2 ---------------------------------------------------------------------------------------------- plan
def test_plan_numbers_and_determinism(planned, media, tmp_path):
    plan, path = planned
    shots, L = plan["shots"], 60 / plan["bpm"]
    assert sum(s["beats"] for s in shots) == plan["bars"] * 4 == 120
    assert 28 <= len(shots) <= 36
    secs = [s["frames"] / 30 for s in shots]
    assert all(secs[0] > x for x in secs[1:]) and 3.5 <= secs[0] <= 4.5 and secs[-1] < secs[0]
    assert 0.7 <= statistics.median(secs) <= 2.0
    assert 0.4 <= sum(x <= 1.0 for x in secs) / len(secs) <= 0.6
    assert all(0.5 - 1 / 30 <= s["frames"] / 30 <= 1.0 + 1 / 30 for s in shots if s["type"] == "photo")
    assert plan["plan_checks"] == []
    again = tmp_path / "again.json"
    cc.main(plan_args(media, again))
    assert again.read_bytes() == path.read_bytes()
    tilt = tmp_path / "tilt.json"
    cc.main(plan_args(media, tilt, hook="tilt-up"))
    t = json.loads(tilt.read_text())
    assert [s for s in t["shots"][1:]] == [s for s in plan["shots"][1:]]
    assert t["shots"][0]["mode"] == "tilt" and t["shots"][0]["dir"] == "up" and t["hook"] == "tilt-up"


# 3 ---------------------------------------------------------------------------------------------- photos
def test_photos_unique_ordered_and_runs(planned):
    plan, _ = planned
    ph = [s for s in plan["shots"] if s["type"] == "photo"]
    assert len({s["src"] for s in ph}) == len(ph)
    dropped = {d[0] for d in plan["photos_dropped"]}
    assert {"02-booth_p0-2.jpg", "03-people_p2_bw.jpg", "03-people_zz.jpg"} <= dropped
    assert "02-booth_p0.jpg" in {s["src"] for s in ph} or "02-booth_p0.jpg" not in dropped
    order = [cc.CHAPTERS.index(s["src_chapter"]) for s in ph]
    assert order == sorted(order)
    rv = rp = 0
    for s in plan["shots"]:
        if s["type"] == "photo":
            rp += 1; rv = 0
            assert rp <= 4 or s.get("burst")
        else:
            rv += 1; rp = 0
            assert rv <= 2
    assert any(s.get("burst") and s["chapter"] == "people" for s in ph)


# 4 ---------------------------------------------------------------------------------------------- fit modes
def test_fit_modes_and_no_black_bars(planned, rendered):
    plan, _ = planned
    ph = {s["src"]: s for s in plan["shots"] if s["type"] == "photo"}
    portrait = [s for s in ph.values() if s["src_h"] > s["src_w"]]
    land = [s for n, s in ph.items() if s["src_w"] > s["src_h"] and n != "05-expo_p1.jpg"]
    assert portrait and all(s["mode"] == "cover" for s in portrait)
    assert land and all(s["mode"] == "blurfill" for s in land)
    assert ph["05-expo_p1.jpg"]["mode"] == "crop"
    mids = {s["start_frame"] + s["frames"] // 2: s for s in plan["shots"]}
    seen = 0
    for f, fr in enumerate(cc.raw_frames(["-i", str(rendered)], "scale=270:480", 270, 480, "gray")):
        if f in mids:
            s = mids[f]; seen += 1
            for edge in (fr[0], fr[-1], fr[:, 0], fr[:, -1]):
                assert edge.mean() > 8, f"black edge in shot {s['i']} ({s['mode']})"
    assert seen == len(plan["shots"])


# 5 ---------------------------------------------------------------------------------------------- static photos
def test_photo_shots_are_static(qa_clean):
    rc, qa = qa_clean
    c = qa["checks"]
    assert c["photos_static"]["status"] == "PASS" and c["photos_static"]["worst"] <= 0.5
    assert c["photo_holds"]["status"] == "PASS"


# 6 ---------------------------------------------------------------------------------------------- cut on beat
def test_cuts_on_beat_in_render(qa_clean, planned):
    rc, qa = qa_clean
    c = qa["checks"]
    assert c["cut_on_beat_planned"]["status"] == "PASS"
    r = c["cut_on_beat_rendered"]
    assert r["status"] == "PASS" and r["within_1_frame"] == r["cuts"] == len(planned[0]["shots"]) - 1


# 7 ---------------------------------------------------------------------------------------------- whips
def test_whips(planned, qa_clean):
    plan, _ = planned
    shots = plan["shots"]
    seams = [k for k in range(len(shots) - 1) if shots[k]["whip_out"]]
    assert 3 <= len(seams) <= 6
    for k in seams:
        assert shots[k + 1]["whip_in"] and shots[k]["type"] != "photo" and shots[k + 1]["type"] != "photo"
    assert not any(s["type"] == "photo" and (s["whip_in"] or s["whip_out"]) for s in shots)
    f = cc.whip_filters(40, True, True, "x")
    assert len(f) == 8
    assert [int(x.split("sigma=")[1].split(":")[0]) for x in f] == [8, 24, 50, 90, 90, 50, 24, 8]
    assert all("sigmaV=0.01" in x for x in f) and "eq(n,36)" in f[0] and "eq(n,39)" in f[3] and "eq(n,0)" in f[4]
    w = qa_clean[1]["checks"]["whips"]
    assert w["status"] == "PASS" and w["whips"] == len(seams)
    assert all(r["blurred_frames"] == 8 for r in w["seams"] if r["whip"])


# 8 ---------------------------------------------------------------------------------------------- mid-motion
def test_mid_motion_and_virtual_move_warning(planned, qa_clean):
    plan, _ = planned
    assert any(w.startswith("virtual-move used for") for w in plan["warnings"])
    static = [s for s in plan["shots"] if s.get("src") == "08-expo_static.mp4"]
    assert static and all(not s["real_motion"] and s["mode"] == "pan" and s["amp"] > 0 for s in static)
    assert any(s["real_motion"] for s in plan["shots"] if s["type"] != "photo")
    mm = qa_clean[1]["checks"]["mid_motion"]
    assert mm["status"] == "PASS" and mm["cuts"]
    assert all(r["out"] >= cc.MOTION_MIN and r["inn"] >= cc.MOTION_MIN for r in mm["cuts"])


# 9 ---------------------------------------------------------------------------------------------- audio
def test_audio_loudness_and_no_clip_audio(qa_clean):
    c = qa_clean[1]["checks"]
    lo = c["loudness"]
    assert lo["status"] == "PASS", lo
    assert abs(lo["I"] + 14) <= 0.5 and lo["TP"] <= -1.5 and lo["short_term_p5_p95"] <= 3.5
    a = c["audio_content"]
    assert a["status"] == "PASS" and a["audio_streams"] == 1 and not a["tone_1k"]


# 10 --------------------------------------------------------------------------------------------- text-free
def test_crop_sidecar_and_no_text_filters(media, tmp_path, planned, rendered):
    plan, path = planned
    rj = json.loads(Path(str(rendered) + ".render.json").read_text())
    assert not any(cc.FORBIDDEN_FILTERS.search(" ".join(c)) for c in rj["commands"])
    # an ai- clip with no sidecar is flagged needs_crop; with one, the crop is honoured
    d = tmp_path / "m"; shutil.copytree(media / "clips", d / "clips"); shutil.copytree(media / "photos", d / "photos")
    shutil.copy(media / "bed.mp3", d / "bed.mp3")
    shutil.copy(d / "clips" / "03-booth_a.mp4", d / "clips" / "ai-03-booth_x.mp4")
    chap = {"venue": ["*-venue_*"], "booth": ["*-booth_*", "ai-*"], "people": ["*-people_*"], "moment": ["*-moment_*"],
            "expo": ["*-expo_*"], "close": ["*-close_*"]}                     # --chapters globs instead of prefixes
    (d / "chapters.json").write_text(json.dumps(chap))
    p1 = d / "p1.json"
    cc.main(plan_args(d, p1, chapters=d / "chapters.json"))
    j = json.loads(p1.read_text())
    assert j["clips"]["ai-03-booth_x.mp4"]["needs_crop"] is True
    used_ai = [s for s in j["shots"] if s.get("src") == "ai-03-booth_x.mp4"]
    assert used_ai and all(s["type"] == "ai" for s in used_ai)
    rc = cc.main(["qa", str(rendered), str(p1), "-o", str(tmp_path / "q.json")], det=FACE, ocr=TEXT)
    q = json.loads((tmp_path / "q.json").read_text())
    assert rc == 1 and q["checks"]["crop_sidecars"]["status"] == "FAIL"
    assert q["checks"]["crop_sidecars"]["needs_crop_without_sidecar"] == ["ai-03-booth_x.mp4"]
    (d / "clips" / "ai-03-booth_x.crop.json").write_text(json.dumps({"x": 0, "y": 40, "w": 360, "h": 560}))
    p2 = d / "p2.json"
    cc.main(plan_args(d, p2, chapters=d / "chapters.json"))
    j2 = json.loads(p2.read_text())
    assert j2["clips"]["ai-03-booth_x.mp4"]["needs_crop"] is False
    s = next(s for s in j2["shots"] if s.get("src") == "ai-03-booth_x.mp4")
    inp, fc = cc.shot_graph(s, j2)
    assert "crop=360:560:0:40" in fc


# 11 --------------------------------------------------------------------------------------------- fail-closed
def test_fail_closed_and_draft_never_exports(planned, media, tmp_path):
    plan, path = planned
    draft = tmp_path / "draft.mp4"
    cc.main(["render", str(path), "-o", str(draft), "--draft"])
    # no detector available: the safe-zone and OCR checks cannot be claimed, so they FAIL (fail-closed)
    rc = cc.main(["qa", str(draft), str(path), "-o", str(tmp_path / "qd.json")], det=False, ocr=False)
    q = json.loads((tmp_path / "qd.json").read_text())
    assert rc == 1 and q["approved"] is False and q["checks"]["format"]["draft"] is True
    assert q["checks"]["safe_zone_faces"]["status"] == "FAIL" and q["checks"]["ocr_no_text"]["status"] == "FAIL"
    assert "approved" in q and not q["approved"]
    r = subprocess.run([sys.executable, str(HERE / "export.py"), "run", str(draft), "--preset", "reels", "--out",
                        str(tmp_path / "exp"), "--unreviewed"], capture_output=True, text=True)
    assert r.returncode != 0 and "draft" in (r.stderr + r.stdout).lower()
    assert not (tmp_path / "exp").exists() or not any((tmp_path / "exp").iterdir())
    # the CLI exits 1 on a FAIL
    r = subprocess.run([sys.executable, str(HERE / "capcut_cut.py"), "qa", str(draft), str(path), "-o", str(tmp_path / "qc.json")],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "NOT APPROVED" in r.stdout


def test_clean_render_is_approved_with_detectors(qa_clean):
    rc, qa = qa_clean
    assert rc == 0 and qa["approved"] is True, qa["fails"]


# 12 --------------------------------------------------------------------------------------------- kick check
def test_independent_kick_check(qa_clean):
    k = qa_clean[1]["checks"]["kick_check"]
    assert k["status"] == "PASS" and k["median_ms"] <= 40 and k["share_within_40ms"] >= 0.6


# 13 --------------------------------------------------------------------------------------------- safe zone + OCR
def test_safe_zone_and_ocr_positive_controls(planned, rendered, tmp_path):
    plan, path = planned
    shots = plan["shots"]
    vids = [s for s in shots[1:-1] if s["type"] != "photo" and s["frames"] >= 40]
    fa, fb, fc_ = vids[1], vids[4], vids[7]
    t = lambda s: ((s["start_frame"] + 9) / 30, (s["start_frame"] + s["frames"] - 9) / 30)   # clear of the cut frames
    (a0, a1), (b0, b1), (c0, c1) = t(fa), t(fb), t(fc_)
    bad = tmp_path / "bad.mp4"
    ff("-i", rendered, "-f", "lavfi", "-i", "color=c=0xFF00FF:s=120x120", "-f", "lavfi", "-i", "color=c=0x00FFFF:s=300x60",
       "-f", "lavfi", "-i", "color=c=0xFF00FF:s=40x40", "-filter_complex",
       f"[0:v][1:v]overlay=480:1500:shortest=1:enable='between(t,{a0},{a1})'[v1];"
       f"[v1][2:v]overlay=300:700:shortest=1:enable='between(t,{b0},{b1})'[v2];"
       f"[v2][3:v]overlay=500:1700:shortest=1:enable='between(t,{c0},{c1})'[v]",
       "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "copy", bad)
    shutil.copy(str(rendered) + ".render.json", str(bad) + ".render.json")
    rc = cc.main(["qa", str(bad), str(path), "-o", str(tmp_path / "q1.json")], det=FACE, ocr=TEXT)
    q = json.loads((tmp_path / "q1.json").read_text())["checks"]
    assert rc == 1
    sz = q["safe_zone_faces"]
    assert sz["status"] == "FAIL" and any(h["zone"] == "in the bottom 672 px" and h["shot"] == fa["i"] for h in sz["hits"])
    assert any(h["shot"] == fc_["i"] for h in sz["minor"])
    assert q["ocr_no_text"]["status"] == "FAIL" and any(h["shot"] == fb["i"] for h in q["ocr_no_text"]["hits"])
    adj = [dict(shot=h["shot"], frame=h["frame"], kind="face", reason="guitar body, not a face")
           for h in sz["hits"] if h["zone"] != "minor"]
    adj += [dict(shot=h["shot"], frame=h["frame"], kind="text", reason="stage prop, adjudicated")
            for h in q["ocr_no_text"]["hits"]]
    (tmp_path / "adjudication.json").write_text(json.dumps(adj))
    rc = cc.main(["qa", str(bad), str(path), "-o", str(tmp_path / "q2.json"), "--adjudication", str(tmp_path / "adjudication.json")],
                 det=FACE, ocr=TEXT)
    q2 = json.loads((tmp_path / "q2.json").read_text())
    assert q2["checks"]["safe_zone_faces"]["status"] == "PASS" and q2["checks"]["ocr_no_text"]["status"] == "PASS"
    assert rc == 0, q2["fails"]
    # zone rules
    assert cc.face_zone(400, 300, 120, 120) == "ok"
    assert cc.face_zone(400, 1200, 120, 120) == "in the bottom 672 px"
    assert cc.face_zone(900, 800, 100, 100) == "on the right rail"
    assert cc.face_zone(400, 1500, 40, 40) == "minor"
    assert cc.face_zone(400, 1210, 120, 30, margin=24) != "ok"


def test_photo_composer_moves_faces_and_redacts_text(media, planned, tmp_path):
    plan, _ = planned
    p = tmp_path / "face.png"
    photo(p, 360, 640, (60, 120, 60))
    # "text" = cyan/black stripes: legible to the stand-in OCR until pixelation averages them away
    ff("-i", p, "-f", "lavfi", "-i", "color=c=0xFF00FF:s=40x40", "-f", "lavfi", "-i",
       "color=c=black:s=90x20,format=rgb24,geq=r=0:g='255*mod(floor(X/4),2)':b='255*mod(floor(X/4),2)'",
       "-filter_complex", "[0][1]overlay=160:560[a];[a][2]overlay=20:40", "-frames:v", "1", tmp_path / "face2.png")
    shot = dict(i=0, type="photo", src="face2.png", path=str(tmp_path / "face2.png"), orient=1, src_w=360, src_h=640, frames=21,
                mode="cover", geom=dict(kind="cover", zoom=1.0, fx=0.5, fy=0.5))
    fr = cc.render_still(shot, plan)
    faces = FACE(fr)
    assert faces and cc.face_zone(*faces[0][:4]) != "ok"          # default composition puts the face low
    w = []
    cc.compose_photos([shot], plan, w, det=FACE, ocr=TEXT)
    assert shot["compose"]["found"] and shot["redact_src"]
    fr = cc.render_still(shot, plan)
    assert all(cc.face_zone(*f[:4], margin=cc.COMPOSE_MARGIN) in ("ok", "minor") for f in FACE(fr))
    assert not TEXT(fr)                                            # the cyan "text" was pixelated + blurred away


@pytest.mark.skipif(cc.face_detector() is None, reason="YuNet model or OpenCV not installed")
def test_real_yunet_runs_on_render(rendered, planned, tmp_path):
    rc = cc.main(["qa", str(rendered), str(planned[1]), "-o", str(tmp_path / "q.json")], ocr=TEXT)
    q = json.loads((tmp_path / "q.json").read_text())
    assert q["checks"]["safe_zone_faces"]["detector"] == "yunet"


# 14 --------------------------------------------------------------------------------------------- hook modes
def test_hook_tilt_up_vs_pan(planned, media, tmp_path):
    plan, _ = planned
    tilt = tmp_path / "tilt.json"
    cc.main(plan_args(media, tilt, hook="tilt-up"))
    t = json.loads(tilt.read_text())
    assert plan["hook"] == "pan" and plan["shots"][0]["mode"] == "pan"
    assert [s["beats"] for s in t["shots"]] == [s["beats"] for s in plan["shots"]] and t["total_beats"] == plan["total_beats"]
    assert all(t["shots"][0]["frames"] > s["frames"] for s in t["shots"][1:])
    h = t["shots"][0]
    assert h["mode"] == "tilt" and h["real_motion"] is False and h["geom"]["y0"] > h["geom"]["y1"]   # window rises
    p = plan["shots"][0]
    assert p["geom"]["kind"] == "cover" and p["real_motion"] is True or (p["geom"]["y0"] == p["geom"]["sh"] - 1920)


def test_photo_hold_formula():
    assert cc.photo_hold_beats(134) == 1.5 and abs(1.5 * 60 / 134 - 0.67) < 0.01
    assert cc.photo_hold_beats(128) == 1.5 and cc.burst_hold_beats(134) == 1.5
    assert cc.burst_hold_beats(120) == 1.0 and cc.photo_hold_beats(170) == 2.0


def test_beats_grid_fit_engine_and_lock_frames(media, tmp_path):
    g = beats.make_grid(str(media / "bed.mp3"), engine="fit")
    assert g["engine"] == "fit-constant" and abs(g["bpm"] - BPM) <= 0.1
    L = 60 / g["bpm"]
    cuts = [g["phase_s"] + k * L + 0.010 for k in range(16, 44)]
    r = beats.beat_lock(g["beats"], cuts, fps=30)
    assert r["on_beat"] == 28 and r["locked"]
    assert all(abs(o["ms"] - 10) < 1.5 and abs(o["frames"] - 0.3) < 0.05 for o in r["offsets"])
    (tmp_path / "g.json").write_text(json.dumps(g)); (tmp_path / "c.json").write_text(json.dumps(cuts))
    out = subprocess.run([sys.executable, str(HERE / "beats.py"), "lock", str(tmp_path / "g.json"), str(tmp_path / "c.json")],
                         capture_output=True, text=True).stdout
    assert "ms" in out and "frames" in out and "+0.30 frames" in out
