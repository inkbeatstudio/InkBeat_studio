import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "app" / "ui"

PRE = r"""
const fs=require('fs'),vm=require('vm');
const ui=process.argv[1];
const noop=()=>{};
const ctx={console,Math,JSON,Float32Array,Uint8Array,Map,Set,WeakMap,Promise,setTimeout,clearTimeout,setInterval,clearInterval,Blob:function(){},URL:{createObjectURL:()=>''},
document:{addEventListener:noop,getElementById:()=>null,querySelector:()=>null},window:{addEventListener:noop},localStorage:{getItem:()=>null,setItem:noop},
MENUS:{'Інструменти':()=>[]},DSP:{SCALES:{major:[1,0,1,0,1,1,0,1,0,1,0,1],minor:[1,0,1,1,0,1,0,1,1,0,1,0],chromatic:Array(12).fill(1)}},
KIT_SYN:new Set(['trap']),DRUM_KITS:[['trap','Трап']],toast:noop,navigator:{}};
vm.createContext(ctx);
for(const f of ['launchpad.js','loopstation.js'])vm.runInContext(fs.readFileSync(ui+'/'+f,'utf8'),ctx,{filename:f});
"""


def run(body):
    if not shutil.which("node"):
        pytest.skip("node")
    r = subprocess.run(["node", "-e", PRE + body, str(UI)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_keyboard_maps_to_pads():
    out = run(r"""
console.log(JSON.stringify([vm.runInContext('lpKeyPad("Digit1",false)',ctx),vm.runInContext('lpKeyPad("Comma",false)',ctx),vm.runInContext('lpKeyPad("KeyQ",true)',ctx),vm.runInContext('lpKeyPad("KeyP",false)',ctx)]));
""")
    assert out == [[4, 0], [7, 7], [1, 0], None]


def test_scale_layout_and_drum_quadrants():
    out = run(r"""
const o={layout:'scale',oct:3,key:0,scale:'major'};
const row=[...Array(8)].map((_,c)=>vm.runInContext(`lpNoteAt(7,${c},${JSON.stringify(o)})`,ctx));
const up=vm.runInContext(`lpNoteAt(6,0,${JSON.stringify(o)})`,ctx);
const d=[[7,0],[4,3],[3,4],[0,7]].map(([r,c])=>vm.runInContext(`lpDrumNote(${r},${c})`,ctx));
console.log(JSON.stringify({row,up,d}));
""")
    assert out["row"] == [48, 50, 52, 53, 55, 57, 59, 60]
    assert out["up"] == 53
    assert [x["q"] for x in out["d"]] == [0, 0, 3, 3]
    assert out["d"][0]["note"] == 36 and out["d"][1]["note"] == 51


def test_generated_banks_are_in_key_and_complete():
    out = run(r"""
const res={};
for(const g of ['trap','house','lofi','dnb','pop','afro','hiphop','techno']){
 const b=vm.runInContext(`lpGenBank("${g}",2,"minor")`,ctx);
 const sc=new Set([0,2,3,5,7,8,10].map(x=>(x+2)%12));
 let bad=0,count=0,empty=0;
 b.cols.forEach((col,c)=>col.forEach(cl=>{if(!cl.notes.length)empty++;if(!cl.drums)cl.notes.forEach(n=>{count++;if(!sc.has(n[2]%12))bad++;})}));
 res[g]={cols:b.cols.length,rows:b.cols.map(c=>c.length),bad,count,empty,bpm:b.bpm};
}
console.log(JSON.stringify(res));
""")
    for g, r in out.items():
        assert r["cols"] == 8 and r["rows"] == [8] * 8, g
        assert r["bad"] == 0 and r["count"] > 100 and r["empty"] == 0, (g, r)


def test_midi_writer_header():
    out = run(r"""
const b=vm.runInContext('IB.midiFile([{drums:true,notes:[[0,0.25,36,1],[1,0.25,38,0.8]]},{notes:[[0,1,60,0.7]],program:4}],120)',ctx);
console.log(JSON.stringify({head:String.fromCharCode(...b.slice(0,4)),ntr:b[11],len:b.length,last:[...b.slice(-4)]}));
""")
    assert out["head"] == "MThd" and out["ntr"] == 3 and out["last"] == [0, 255, 47, 0]


def test_beatbox_classifier_on_synthetic_hits():
    out = run(r"""
const sr=48000,N=sr*2,x=new Float32Array(N);let s=7;const rnd=()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return((s>>>0)/4294967296)*2-1};
const put=(t,kind)=>{const i0=Math.round(t*sr);let p=0;for(let k=0;k<sr*0.2;k++){const tt=k/sr;let v=0;
 if(kind==='kick')v=Math.sin(2*Math.PI*60*tt)*Math.exp(-tt/0.07)*0.8;
 if(kind==='hat'){const n=rnd();v=(n-p)*0.4*Math.exp(-tt/0.025);p=n}
 if(kind==='snare')v=(rnd()*0.35+Math.sin(2*Math.PI*190*tt)*0.7)*Math.exp(-tt/0.06);
 x[i0+k]+=v}};
const plan=[[0.1,'kick'],[0.5,'hat'],[0.75,'snare'],[1.1,'kick'],[1.35,'hat'],[1.6,'snare']];
plan.forEach(([t,k])=>put(t,k));
const h=vm.runInContext('lsOnsets',ctx)(x,sr);
console.log(JSON.stringify(h.map(e=>[Math.round(e.t*100)/100,e.kind])));
""")
    assert [k for _, k in out] == ["kick", "hat", "snare", "kick", "hat", "snare"]
    for (t, _), want in zip(out, [0.1, 0.5, 0.75, 1.1, 1.35, 1.6]):
        assert abs(t - want) < 0.02


def test_loop_helpers():
    out = run(r"""
const f=(e)=>vm.runInContext(e,ctx);
const b=f('lsBpmFromLen(2)'),b2=f('lsBpmFromLen(5.2)');
const st=['empty','rec','play','dub','stop'].map(s=>f(`lsNextState("${s}","play")`));
const st2=f('lsNextState("rec","dub")');
const q=f('lsQuant([{t:0.01,kind:"kick"},{t:0.26,kind:"hat"},{t:0.255,kind:"hat"},{t:1.99,kind:"snare"}],2,0.5,4)').map(h=>[h.t,h.kind]);
const d=new Float32Array(110);for(let i=0;i<110;i++)d[i]=i<100?1:0;const sm=f('lsSeam')(d,100,10);
console.log(JSON.stringify({b:[b.bpm,b.bars],b2:Math.round(b2.bpm),st,st2,q,seam:[sm.length,sm[0],sm[5],sm[50]]}));
""")
    assert out["b"] == [120, 1]
    assert 60 <= out["b2"] <= 180
    assert out["st"] == ["rec", "play", "dub", "play", "play"] and out["st2"] == "dub"
    assert out["q"] == [[0, "kick"], [0.25, "hat"], [0, "snare"]]
    assert out["seam"][0] == 100 and out["seam"][1] == 0 and abs(out["seam"][2] - 0.5) < 1e-6 and out["seam"][3] == 1


def test_pads_wired_into_ui():
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert 'id="mode-pad"' in html and 'id="mode-beatbox"' in html
    assert html.index("/ui/launchpad.js") < html.index("/ui/loopstation.js")
    assert html.index("/ui/hear.js") < html.index("/ui/launchpad.js")


def test_fft_and_feature_vector():
    out = run(r"""
const n=64,re=new Float32Array(n),im=new Float32Array(n);for(let i=0;i<n;i++)re[i]=Math.cos(2*Math.PI*5*i/n);
vm.runInContext('lsFFT',ctx)(re,im);
const mags=[...re].map((v,i)=>Math.hypot(v,im[i]));
const peak=mags.indexOf(Math.max(...mags.slice(0,32)));
const x=new Float32Array(4800);for(let i=0;i<x.length;i++)x[i]=Math.sin(2*Math.PI*60*i/48000)*Math.exp(-i/3000);
const v=vm.runInContext('lsVec',ctx)(x,0,48000,0.045);
console.log(JSON.stringify({peak,len:v.length,finite:v.every(Number.isFinite)}));
""")
    assert out["peak"] == 5 and out["len"] == 31 and out["finite"]


def test_user_trained_knn_separates_own_sounds():
    out = run(r"""
const sr=48000;let s=11;const rnd=()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return((s>>>0)/4294967296)*2-1};
const mk=(kind,j)=>{const x=new Float32Array(3072);let p=0;for(let k=0;k<x.length;k++){const t=k/sr;let v=0;
 if(kind==='a')v=Math.sin(2*Math.PI*(55+j*3)*t)*Math.exp(-t/0.06);
 if(kind==='b'){const n=rnd();v=(n-p)*0.5*Math.exp(-t/0.02);p=n}
 if(kind==='c')v=Math.sin(2*Math.PI*(900+j*20)*t)*Math.exp(-t/0.04)*0.6+rnd()*0.05;
 x[k]=v}return x};
const vec=vm.runInContext('lsVec',ctx),fit=vm.runInContext('lsFit',ctx),knn=vm.runInContext('lsKnn',ctx),loo=vm.runInContext('lsLoo',ctx);
const ex=[];for(const c of ['a','b','c'])for(let j=0;j<6;j++)ex.push({c,v:vec(mk(c,j),0,sr,0.045)});
const m=fit(ex);let ok=0,tot=0;for(const c of ['a','b','c'])for(let j=6;j<10;j++){tot++;if(knn(m,vec(mk(c,j),0,sr,0.045)).c===c)ok++}
console.log(JSON.stringify({acc:ok/tot,loo:loo(m)}));
""")
    assert out["acc"] >= 0.9 and out["loo"] >= 0.9


def test_capture_turns_recent_playing_into_loop():
    out = run(r"""
const cap=vm.runInContext('lpCaptureNotes',ctx),bd=0.5,h=[];
for(let i=0;i<8;i++)h.push({t:100+i*bd+0.01,d:0.12,p:i%2?38:36,v:0.9,drums:true,kit:'trap'});
h.push({t:101.02,d:1,p:60,v:0.7,drums:false,inst:'Плак'});
h.unshift({t:80,d:0.12,p:42,v:0.5,drums:true});
const free=cap(h,{bd,now:104.2,gap:4,t0:null,bars:0,quant:true});
const sync=cap(h,{bd,now:104.2,gap:4,t0:99,bars:0,quant:true});
console.log(JSON.stringify({free:free.map(p=>[p.drums,p.bars,p.notes.length,p.notes[0][0]]),sync:sync.map(p=>[p.drums,p.bars,p.notes[0][0]]),kit:free[0].notes[0][4]}));
""")
    assert out["free"] == [[True, 2, 8, 0], [False, 2, 1, 2]]
    assert out["sync"][0] == [True, 4, 2] and out["kit"] == "trap"


def test_launchpad_models_and_lights():
    out = run(r"""
const f=(n)=>{const m=vm.runInContext('lpModelOf',ctx)(n);return m?m.name:null};
const names=['LPX MIDI','MIDIIN2 (LPX MIDI)','Launchpad X LPX DAW','LPMiniMK3 MIDI','LPProMK3 MIDI','Launchpad MK2','Launchpad Pro','Launchpad Mini','APC MINI','Arturia KeyStep'].map(f);
const lm=vm.runInContext('lpLightMap',ctx)('ripple',[{r:3,c:3,color:'#fff',t:0,seed:1}],200);
const cross=vm.runInContext('lpLightMap',ctx)('cross',[{r:3,c:3,color:'#fff',t:0,seed:1}],200);
const diag=[...cross.keys()].some(k=>Math.floor(k/8)!==3&&k%8!==3);
const sc=vm.runInContext('LP_SCALES',ctx).every(([,,a])=>a[0]===0&&a.every((v,i)=>!i||v>a[i-1])&&a[a.length-1]<12);
console.log(JSON.stringify({names,ring:lm.size>0&&!lm.has(27),diag,sc}));
""")
    assert out["names"] == ["Launchpad X", None, None, "Launchpad Mini MK3", "Launchpad Pro MK3", "Launchpad MK2", "Launchpad Pro", "Launchpad", "APC mini", None]
    assert out["ring"] and not out["diag"] and out["sc"]


LIBPRE = PRE.replace("setTimeout,clearTimeout,", "setTimeout:()=>0,clearTimeout:()=>{},").replace(
    "for(const f of ['launchpad.js','loopstation.js'])", "ctx.api={get:async()=>({items:[],genres:[]})};ctx.tr=(s)=>s;ctx.escapeHtml=(s)=>String(s);\nfor(const f of ['library.js','launchpad.js','loopstation.js'])")


def run_lib(body):
    if not shutil.which("node"):
        pytest.skip("node")
    r = subprocess.run(["node", "-e", LIBPRE + body, str(UI)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_library_roles_and_kit_mapping():
    out = run_lib(r"""
const roles = ['kick','hat','drums','808','chords','arp','vox_loop','fx','full'].map((r)=>vm.runInContext('libRole',ctx)({role:r}));
const mk=(n)=>Array.from({length:n},(_,i)=>({b:'B'+i,it:{name:'x · '+i}}));
const kit={kick:mk(5),snare:mk(3),clap:mk(3),hat:mk(3),open:mk(2),perc:[{b:'R',it:{name:'Трап · Рімшот'}}],crash:mk(1),ride:mk(1)};
const pick=vm.runInContext('libKitPick',ctx);
const lay=vm.runInContext('lpPackLayout',ctx)(kit,0);
const inst=vm.runInContext('lpInstCached',ctx)('pk:808');
console.log(JSON.stringify({roles,k:pick(kit,36).b,k2:pick(kit,35).b,rim:pick(kit,37).b,oh:pick(kit,46).b,lay:lay.length,first:lay[0].b,inst}));
""")
    assert out["roles"] == ["oneshot", "oneshot", "drums", "bass", "chords", "melody", "vox", "fx", "full"]
    assert out["k"] == "B0" and out["k2"] == "B1" and out["rim"] == "R" and out["oh"] == "B0"
    assert out["lay"] == 16 and out["first"] == "B0"
    assert out["inst"] == {"type": "lpsample", "role": "808"}


def test_library_wired_everywhere():
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert html.index("/ui/hear.js") < html.index("/ui/library.js") < html.index("/ui/launchpad.js")
    lp = (UI / "launchpad.js").read_text(encoding="utf-8")
    ls = (UI / "loopstation.js").read_text(encoding="utf-8")
    assert "lpLibPick(slot)" in lp and "lpLoadPack(" in lp and 'id="lp-pack"' in lp
    assert "lsFromLib(tr)" in ls
