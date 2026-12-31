from __future__ import annotations

import random
import re

OPEN = {
    "ua_pop": "A modern, emotional pop instrumental with a catchy radio-ready hook, driven by punchy drums, a round bass, warm piano and wide polished synths",
    "dance_pop": "A bright, contemporary dance-pop instrumental with an irresistible hook, driven by punchy drums, a groovy bassline and glossy synths",
    "kpop": "A glossy, high-energy K-pop instrumental with a bold synth hook, driven by hard-hitting drums and a thick synth bass",
    "ua_poprap": "A melodic, wistful pop rap instrumental built on a soft piano loop, driven by crisp trap drums and a deep 808 bass",
    "ua_pophouse": "A melancholic pop house instrumental built on a tender piano riff, driven by a steady four-on-the-floor kick and a warm bassline",
    "ua_slap": "A bouncy slap house instrumental with a dark pluck riff, driven by a punchy four-on-the-floor kick and a thick bouncing bass",
    "ua_wave": "A nostalgic new wave indie pop instrumental with shimmering chorus guitars, driven by a tight drum machine and a pulsing bass guitar",
    "ua_rap": "A gritty modern rap instrumental built on a dark piano loop, driven by hard drums and a deep 808 bass",
    "ethno": "A hypnotic ethno electronica instrumental with wooden flute and plucked folk strings, driven by a deep house groove and organic percussion",
    "hiphop": "A hard-hitting modern hip-hop instrumental built on a chopped soulful sample, driven by knocking live drums and a deep, round bass",
    "hiphop_old": "A classic 1990s old-school hip-hop instrumental built on a dusty jazz sample, driven by a funky breakbeat, a fat bassline and DJ scratches",
    "hiphop_new": "A modern new-school hip-hop instrumental with a bright, melodic synth loop, driven by rapid hi-hat rolls, a hard clap and a distorted sliding 808",
    "boombap": "A raw boom bap instrumental built on a jazzy electric piano sample, driven by swinging, dusty drums and an upright bass",
    "trap": "A dark, hard-hitting trap instrumental with an eerie bell melody, driven by a booming distorted 808, rapid hi-hat rolls and a sharp clap",
    "drill": "A menacing drill instrumental with haunting strings and piano, driven by sliding 808 bass, syncopated snares and skittering hi-hats",
    "phonk": "An aggressive drift phonk instrumental with a distorted cowbell melody, driven by a pounding kick and a saturated 808 bass",
    "emorap": "A moody emo rap instrumental built on a sad clean electric guitar loop, driven by crisp trap drums and a deep 808",
    "lounge_rap": "A smoky lounge rap instrumental with nylon guitar and soft piano, driven by a slow trap groove and a warm 808",
    "rnb": "A smooth contemporary R&B instrumental with silky electric piano chords, driven by a laid-back pocket of soft drums and a deep bass",
    "lofi": "A cozy lo-fi hip-hop instrumental with a mellow electric piano, driven by dusty, relaxed drums and a soft bass under vinyl crackle",
    "chillout": "A serene chillout instrumental with nylon guitar and airy pads, driven by soft downtempo drums and a warm bass",
    "ballad": "An intimate piano ballad instrumental with an expressive grand piano, supported by swelling strings, gentle live drums and a warm bass",
    "cinematic": "An epic cinematic orchestral instrumental with soaring strings and heroic brass, driven by massive percussion and a powerful choir",
    "indie_folk": "A warm indie folk instrumental with fingerpicked acoustic guitar, supported by upright bass, brushed drums and gentle strings",
    "rock": "An explosive rock instrumental performed by a live band, driven by loud distorted electric guitar riffs, pounding acoustic drums and an overdriven bass guitar",
    "poprock": "An anthemic pop rock instrumental performed by a live band, driven by big electric guitars, energetic acoustic drums and a solid bass guitar",
    "hardrock": "A heavy hard rock instrumental performed by a live band, driven by gritty high-gain guitar riffs, thunderous drums and a growling bass guitar",
    "indierock": "An upbeat indie rock instrumental performed by a live band, driven by jangly electric guitars, tight acoustic drums and a melodic bass guitar",
    "poppunk": "A fast pop punk instrumental performed by a live band, driven by palm-muted power chords, relentless acoustic drums and a punchy bass guitar",
    "metal": "A crushing modern metal instrumental performed by a live band, driven by down-tuned high-gain riffs, rapid double-kick drums and a thick bass guitar",
    "house": "An uplifting club house instrumental with lively piano chords, driven by a solid four-on-the-floor kick, open hi-hats and a groovy bassline",
    "techhouse": "A punchy tech house instrumental with a rolling bassline and short vocal chops, driven by a tight four-on-the-floor kick and crisp percussion",
    "deephouse": "A warm deep house instrumental with lush electric piano chords, driven by a soft four-on-the-floor kick, shuffling hats and a deep bass",
    "afrohouse": "A hypnotic afro house instrumental with kalimba and organic percussion, driven by a steady four-on-the-floor kick and a deep bass",
    "ukgarage": "A skippy UK garage instrumental with chopped vocal samples and organ stabs, driven by shuffled two-step drums and a deep sub bass",
    "techno": "A relentless peak-time techno instrumental with a hypnotic acid synth line, driven by a pounding four-on-the-floor kick and a rumbling bass",
    "melodic_techno": "An emotional melodic techno instrumental with evolving analog arpeggios, driven by a deep four-on-the-floor kick and a rolling bass",
    "trance": "An uplifting trance instrumental with a soaring supersaw lead, driven by a fast four-on-the-floor kick and an offbeat rolling bass",
    "edm": "A festival-sized EDM instrumental with a huge anthemic synth lead, driven by a hard four-on-the-floor kick and a powerful drop",
    "dnb": "A high-energy drum and bass instrumental driven by fast, chopped breakbeats at 174 BPM and a heavy, distorted reese bassline",
    "dnb_rave": "A frantic jump-up drum and bass instrumental driven by relentless amen breakbeats at 175 BPM, an aggressive wobbling bassline and hoover rave stabs",
    "dnb_trap": "A hybrid trap and drum and bass instrumental that moves between half-time trap sections with distorted 808s and explosive drops of fast breakbeats at 172 BPM",
    "drumstep": "A massive drumstep instrumental driven by heavy half-time drums at 174 BPM, growling dubstep wobble bass and huge supersaw chords",
    "liquid": "A soulful liquid drum and bass instrumental with lush piano chords, driven by smooth, fast breakbeats at 174 BPM and a deep rolling bass",
    "neuro": "A dark neurofunk drum and bass instrumental driven by razor-sharp fast breakbeats at 174 BPM and a snarling, modulated reese bass",
    "dubstep": "A brutal dubstep instrumental driven by a half-time beat with a cracking snare, screaming growl basses and a massive wobbling drop",
    "melodic_bass": "An emotional melodic dubstep instrumental with soaring supersaw chords, driven by half-time drums and a massive sustained bass",
    "future_bass": "A euphoric future bass instrumental with lush, pulsing supersaw chords and pitched vocal chops, driven by punchy trap-style drums",
    "breakbeat": "A funky breakbeat instrumental driven by a chopped live drum break, a squelching acid bassline and bold synth stabs",
    "synthwave": "A nostalgic 1980s synthwave instrumental with a soaring analog lead, driven by gated drums and a pulsing arpeggiated bass",
    "reggaeton": "A sensual reggaeton instrumental with a plucked guitar hook, driven by a tight dembow rhythm and a deep bass",
    "afrobeats": "A sunny Afrobeats instrumental with clean highlife guitar, driven by syncopated percussion, log drums and a warm bass",
}
FEEL = {"dark": "The mood is dark and brooding.", "low": "The sound is deep, low and heavy.", "bright": "The mood is bright and uplifting."}
PARTS = ("Intro", "Verse", "Chorus", "Verse", "Chorus", "Bridge", "Chorus", "Outro")
LEAST, MOST = 30, 240


def _short(g: str) -> str:
    m = re.match(r"An? (.+?) instrumental", OPEN[g])
    return m.group(1) if m else g


def _rest(g: str) -> str:
    return OPEN[g].split(" instrumental", 1)[1].strip(" ,")


def opening(genres: list, way: str = "blend") -> str:
    ids = [g for g in genres if g in OPEN][:3] or ["ua_pop"]
    if len(ids) == 1:
        return OPEN[ids[0]]
    names = [_short(g) for g in ids]
    if way == "turns":
        text = f"A genre-switching instrumental whose verses are {names[0]}, {_rest(ids[0])}, while its choruses switch to {names[1]}, {_rest(ids[1])}"
        return text + (f", and whose intro and bridge are {names[2]}" if len(ids) > 2 else "")
    return f"A seamless fusion instrumental that blends {' and '.join(names)}, {_rest(ids[0])}, and with the signature sound of {names[1]}, {_rest(ids[1])}"


def form(seconds: int) -> str:
    n = 3 if seconds < 50 else 5 if seconds < 95 else 6 if seconds < 130 else 8
    parts = {3: ("Intro", "Chorus", "Outro"), 5: ("Intro", "Verse", "Chorus", "Verse", "Chorus"), 6: ("Intro", "Verse", "Chorus", "Verse", "Chorus", "Outro"), 8: PARTS}[n]
    return "\n\n".join(f"[{p} - instrumental]" for p in parts)


def request(req: dict) -> dict:
    from .arranger import fusion as FU, mood as MD, profiles as PR, prompt as PP

    text = str(req.get("prompt") or "").strip()[:500]
    said = PP.parse(text)
    mixed = FU.wanted(req)
    seed = int(req.get("seed") if req.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1)) & 0x7FFFFFFF
    if mixed:
        ids = mixed
    elif req.get("surprise") and not text and not req.get("preset"):
        ids = [random.Random(seed).choice(sorted(OPEN))]
    else:
        ids = [PR.match(text, req.get("preset") or req.get("profile"))]
    way = FU.way(req) if len(ids) > 1 else "blend"
    lo, hi = FU.meet(ids) if way == "turns" else FU.fuse(ids[0], ids[1:])["bpm"]
    bpm = req.get("bpm") or said.get("bpm") or random.Random(f"{seed}:bpm").randint(int(lo), int(hi))
    seconds = int(max(LEAST, min(MOST, round(float(req.get("seconds") or said.get("seconds") or req.get("default_seconds") or 90)))))
    mood = req.get("mood") if req.get("mood") in FEEL else MD.parse(text)
    start = opening(ids, way) + (f". {FEEL[mood]}" if mood else "") + (f". It follows this idea: {text}." if text else "")
    key = str(req.get("key") or said.get("key") or "")
    return {"genres": ids, "way": way, "name": " + ".join(PR.PROFILES[g]["name"] for g in ids), "bpm": int(round(float(bpm))), "seconds": seconds, "seed": seed, "keyscale": key if re.fullmatch(r"[A-G][#b]? (major|minor)", key) else "",
            "caption": start, "opening": opening(ids, way) + (f". {FEEL[mood]}" if mood else ""), "lyrics": "[Instrumental]"}


VOICES = (
    (r"saxophone|\bsax\b", "Саксофон", 65), (r"trumpet", "Труба", 56), (r"flute", "Флейта", 73), (r"violin", "Скрипка", 40), (r"\bstrings?\b|orchestra", "Струнні", 48),
    (r"organ", "Орган", 16), (r"lead guitar|guitar solo|guitar lead", "Соло-гітара", 29), (r"kalimba", "Калімба", 108), (r"bells?\b", "Дзвони", 14), (r"supersaw|synth lead|lead synth|synth", "Синтезатори", 81),
)
PLAIN = {"drums": "Ударні", "bass": "Бас", "guitar": "Гітара", "piano": "Клавіші", "synth": "Синтезатор", "strings": "Струнні", "brass": "Мідні духові", "woodwinds": "Дерев'яні духові", "organ": "Орган", "backing": "Підспів"}
SUNG = (r"vocal (chop|sample)|chopped vocal|pitched[- ]up", "Вокальні семпли", 53)


def voice(caption: str, kind: str) -> tuple[str, int] | None:
    text = caption.lower()
    if kind == "vocals":
        return (SUNG[1], SUNG[2]) if re.search(SUNG[0], text) else ("Голос і соло", 53)
    found = sorted((m.start(), name, prog) for pat, name, prog in VOICES if (m := re.search(pat, text)))
    names = list(dict.fromkeys(name for _, name, _ in found))
    if not names:
        return "Мелодія", 81
    return "Мелодія: " + ", ".join(x.lower() for x in names[:2]), found[0][2]


def composer() -> str | None:
    from . import extra_models as XM

    return next((k for k in ("song_plan_17", "song_plan") if XM.path(k) is not None), None)


def ready() -> bool:
    from . import extra_models as XM

    return XM.path("song") is not None and composer() is not None


def make(req: dict, progress=None, stopped=None) -> dict:
    import threading
    import uuid

    from . import compose as CM, extra_models as XM, project as P, sidecar

    say = progress or (lambda f, m=None: None)
    a = request(req)
    say(0.01, "Композитор складає план музики…")
    who = composer()
    got = sidecar.run("song", "compose", {**{k: a[k] for k in ("caption", "opening", "seconds", "seed", "bpm", "keyscale", "lyrics")}, "models": str(CM.models_dir(who))},
                      lambda f: say(0.01 + 0.29 * f, "Композитор складає план музики…"))
    plan = got["plan"]
    title = str(req.get("title") or "").strip()[:60] or a["name"]
    song = CM.song({"task": "text2music", "title": title, "prompt": plan["caption"], "instrumental": True, "codes": got["codes"], "duration": a["seconds"], "bpm": plan["bpm"], "key": plan.get("keyscale"),
                    "ts": plan["timesignature"], "seed": a["seed"], "steps": 8}, P.workspace() / "_generated", lambda f: say(0.3 + 0.28 * f, "Музиканти грають і записують…"))
    say(0.58, "Розкладаю запис на доріжки й ноти…")
    job = P.Job(id=uuid.uuid4().hex[:10], inputs=[str(song)], mode="mix", model="all" if XM.path("allinst") is not None else "best", title=title,
                made={**{k: a[k] for k in ("genres", "way", "seed", "seconds")}, "caption": plan["caption"], "bpm": int(plan["bpm"]), "keyscale": plan.get("keyscale"), "song": song.name})
    fail: list = []

    def work():
        try:
            P.analyze(job)
        except BaseException as e:
            fail.append(e)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    try:
        while t.is_alive():
            t.join(0.4)
            say(0.58 + 0.41 * job.progress, "Розкладаю запис на доріжки й ноти…")
    except BaseException:
        job.cancel = True
        t.join(60)
        raise
    if fail:
        raise fail[0]
    return {"pid": job.project_id, "title": title, "genre": a["name"], "bpm": int(plan["bpm"]), "seed": a["seed"], "seconds": a["seconds"], "live": True, "song": song.name}
