"use strict";
const SG_PCATS = [
  ["ua", "Україна", "Сучасне звучання української сцени: поп, етно, реп, рок"],
  ["world", "Світові хіти", "Стилі, які зараз звучать у світових чартах"],
  ["club", "Клуб", "Музика для танцполу: хаус, техно, транс і споріднені стилі"],
  ["rap", "Реп і трап", "Від кальянного репу до дриллу й фонку"],
  ["bass", "Бас-музика", "Драм-енд-бейс, дабстеп і все, де бас — головний герой"],
  ["chill", "Спокійне", "Фон для роботи, відпочинку й відео"],
];
const SG_PRESETS = [
  { cat: "ua", n: "Український поп-хіт", h: "Яскравий приспів, який хочеться співати, сучасний танцювальний біт і щільний бас", inst: false, lang: "uk", bpm: [118, 124], keys: ["A minor", "F# minor", "C minor"], dur: 150,
    p: ["modern ukrainian pop hit, catchy singalong chorus hook, emotional female vocals, bright plucked synths, warm piano chords, punchy four on the floor kick, deep round sub bass, clap on two and four, uplifting build before chorus, polished radio-ready mix",
      "contemporary eastern european pop, memorable vocal melody, male vocals with airy harmonies in chorus, glossy synth pads, groovy bassline locked with kick, snappy claps, big drop chorus, wide stereo, modern loud mix"],
    q: "сучасна українська поп-пісня про кохання і літні ночі, приспів, який легко запам'ятати" },
  { cat: "ua", n: "Етно-електроніка", h: "Українська народна мелодія, сопілка й етнічний вокал поверх глибокого хаус-біту", inst: false, lang: "uk", bpm: [120, 124], keys: ["D minor", "E minor", "G minor"], dur: 165,
    p: ["ukrainian ethno electronic, folk female vocal chants, sopilka flute melody, bandura plucks, deep house groove, rolling sub bass, organic percussion, hypnotic build, atmospheric reverb, modern club mix",
      "slavic folk meets deep house, haunting traditional vocal melody, ethnic flute hook, tribal toms, warm analog bassline, airy pads, driving four on the floor, cinematic breakdown and powerful drop"],
    q: "пісня в стилі етно-електроніки за мотивами українських народних пісень про Купальську ніч" },
  { cat: "ua", n: "Український реп", h: "Сучасний реп з чіткою подачею, мелодійним приспівом і жирним 808", inst: false, lang: "uk", bpm: [86, 94], keys: ["C minor", "G minor", "A minor"], dur: 150,
    p: ["modern ukrainian hip hop, confident male rap vocals, melodic sung chorus, dark piano loop, hard hitting drums, deep 808 bass with glide, crisp hi-hats, atmospheric pads, punchy street sound",
      "ukrainian rap, rhythmic flow, emotional hook, boom bap influenced drums, warm sampled keys, heavy kick and sub bass, vinyl texture, raw but polished mix"],
    q: "український реп про рідне місто, друзів і шлях до мети, мелодійний приспів" },
  { cat: "ua", n: "Поп-рок гімн", h: "Потужні гітари, жива барабанна установка і приспів-гімн для стадіону", inst: false, lang: "uk", bpm: [126, 140], keys: ["E minor", "D major", "B minor"], dur: 180,
    p: ["anthemic ukrainian pop rock, powerful male vocals, big singalong chorus, driving electric guitars, live drums with energetic fills, solid bass guitar, layered gang vocals, stadium energy",
      "uplifting alternative rock, emotional female vocals, soaring chorus melody, wide distorted guitars, pounding drums, melodic bass line, epic bridge, bright modern rock mix"],
    q: "енергійний рок-гімн про свободу, незламність і віру в перемогу" },
  { cat: "ua", n: "Ліричний R&B", h: "Ніжний вокал, теплі клавішні й м'який, але глибокий бас", inst: false, lang: "uk", bpm: [70, 84], keys: ["Eb major", "F minor", "Bb major"], dur: 150,
    p: ["smooth ukrainian r&b, soulful female vocals, lush rhodes chords, soft trap drums, deep warm 808, finger snaps, silky backing harmonies, intimate late night mood, polished mix",
      "romantic contemporary r&b, tender male vocals with falsetto, warm electric piano, mellow guitar licks, laid back groove, round sub bass, airy reverb, sensual atmosphere"],
    q: "ніжна R&B пісня про нічну розмову двох закоханих" },
  { cat: "ua", n: "Інді-фолк", h: "Акустична гітара, щирий вокал і тепле живе звучання", inst: false, lang: "uk", bpm: [92, 110], keys: ["G major", "C major", "A minor"], dur: 165,
    p: ["ukrainian indie folk, warm intimate vocals, fingerpicked acoustic guitar, soft kick and tambourine, upright bass, gentle strings, nostalgic melody, organic live recording feel",
      "indie folk pop, heartfelt female vocals, strummed acoustic guitar, piano, hand claps, warm bass, layered harmonies in chorus, cozy autumn mood"],
    q: "щемлива інді-фолк пісня про бабусин сад і дитинство" },
  { cat: "world", n: "Світовий поп-хіт", h: "Танцювальний поп з чартів: чіпляючий хук, диско-бас і блискучі синти", inst: false, lang: "en", bpm: [116, 124], keys: ["A minor", "C major", "F# minor"], dur: 165,
    p: ["global dance pop hit, irresistible vocal hook, female vocals, funky disco bassline, groovy guitar chops, shimmering synths, four on the floor beat, handclaps, euphoric chorus, crisp chart-topping mix",
      "modern synth pop, catchy chorus melody, male vocals, retro inspired synth bass, punchy drums, sparkling arpeggios, uplifting pre-chorus build, glossy radio production"],
    q: "танцювальна поп-пісня англійською про свободу й нічне місто" },
  { cat: "world", n: "Синтвейв 80-х", h: "Ретро-синтезатори, гейтований малий барабан і нічна атмосфера", inst: true, lang: "en", bpm: [96, 110], keys: ["A minor", "E minor", "D minor"], dur: 150,
    p: ["synthwave, retro 80s, analog synth arpeggios, gated reverb snare, driving pulsing bassline, lush polysynth pads, nostalgic lead melody, neon night drive atmosphere",
      "retrowave, dark outrun, heavy analog bass sequence, punchy drum machine, cinematic synth lead, chorus guitar, warm tape saturation, nostalgic and energetic"] },
  { cat: "world", n: "Реггетон", h: "Латинський ритм дембоу, гарячий вокал і низький бас", inst: false, lang: "es", bpm: [88, 96], keys: ["A minor", "G minor", "C# minor"], dur: 150,
    p: ["reggaeton, dembow rhythm, sensual male latin vocals, catchy chorus, deep 808 bass, plucked guitar melody, crisp percussion, summer club vibe, modern urban latin production",
      "latin urban pop, dembow groove, female vocals, tropical synth plucks, heavy sub bass, rimshots and shakers, danceable hook, polished loud mix"],
    q: "літня реггетон-пісня про танці до ранку" },
  { cat: "world", n: "Афробіти", h: "Розслаблений африканський грув, перкусія і теплий бас", inst: false, lang: "en", bpm: [100, 110], keys: ["F major", "A minor", "G major"], dur: 150,
    p: ["afrobeats, laid back groove, smooth male vocals, log drum bass, rhythmic percussion, shakers, mellow guitar riff, warm pads, catchy chant chorus, sunny vibe",
      "afropop, bouncy rhythm, female vocals, marimba melody, deep groovy bass, syncopated drums, call and response hooks, joyful summer energy"],
    q: "сонячна афробіт-пісня про літо й друзів" },
  { cat: "world", n: "K-pop", h: "Енергійний поп з різкими переходами, реп-вставками й мегаприспівом", inst: false, lang: "en", bpm: [120, 130], keys: ["C# minor", "F minor", "A minor"], dur: 165,
    p: ["k-pop style, energetic idol pop, group vocals, rap verse, explosive chorus hook, heavy synth bass, edm drop, sharp beat switches, bright layered production",
      "korean pop style, girl group vocals, catchy chant, trap influenced verses, big pop chorus, punchy 808, sparkling synths, dramatic bridge, high gloss mix"],
    q: "енергійна поп-пісня про впевненість у собі, з реп-куплетом" },
  { cat: "club", n: "Клубний хаус", h: "Класичний хаус для танцполу: піаніно, груві бас і вокальні чопи", inst: true, bpm: [124, 126], keys: ["A minor", "F minor", "G minor"], dur: 180,
    p: ["club house music, four on the floor kick, groovy rolling bassline, classic house piano chords, chopped vocal samples, open hi-hats, claps, filter sweeps, energetic build and drop, peak time dancefloor",
      "soulful house, uplifting chords, funky bass groove, shuffled percussion, vocal chops hook, warm analog stab, extended dj friendly intro, punchy club mix"] },
  { cat: "club", n: "Тек-хаус", h: "Сухий кач, басова лінія, що качає, і перкусія для пікового часу", inst: true, bpm: [125, 128], keys: ["G minor", "A minor", "F minor"], dur: 180,
    p: ["tech house, punchy kick, bouncy rolling bassline, groovy percussion, shuffled hi-hats, quirky vocal chop, tension riser, minimal stabs, hypnotic peak time groove",
      "tech house banger, heavy driving bass groove, rimshots and shakers, chopped vocal phrase, filtered build, big drop, tight club mix"] },
  { cat: "club", n: "Мелодик техно", h: "Темні арпеджіо, глибокі пади і гіпнотичний пульс", inst: true, bpm: [120, 124], keys: ["F minor", "D minor", "A minor"], dur: 210,
    p: ["melodic techno, hypnotic arpeggiated synth melody, deep pulsing bassline, driving kick, dark atmospheric pads, emotional breakdown, epic build, cinematic and euphoric",
      "melodic house and techno, evolving analog sequence, rolling sub bass, crisp percussion, haunting lead melody, spacious reverb, long tension build and release"] },
  { cat: "club", n: "Техно", h: "Жорсткий бочковий пульс, індустріальні звуки й гіпнотичний ритм", inst: true, bpm: [130, 136], keys: ["F minor", "E minor"], dur: 210,
    p: ["peak time techno, relentless pounding kick, rumbling sub bass, industrial percussion, hypnotic acid line, metallic stabs, dark warehouse atmosphere, driving energy",
      "hard techno, distorted kick, rolling bass, acid 303 squelch, fast hi-hats, warehouse rave energy, tension builds, raw powerful mix"] },
  { cat: "club", n: "Афро-хаус", h: "Племінна перкусія, етнічні мотиви й глибокий грув", inst: true, bpm: [120, 123], keys: ["A minor", "C minor"], dur: 195,
    p: ["afro house, tribal percussion, deep groovy bassline, ethnic vocal chants, kalimba melody, organic shakers and congas, hypnotic four on the floor, spiritual atmosphere",
      "organic afro house, rhythmic djembe, warm sub bass, haunting flute melody, chanted vocals, lush pads, rolling dancefloor groove"] },
  { cat: "club", n: "Транс", h: "Ейфорійні мелодії, суперсо-акорди і довгі наростання", inst: true, bpm: [136, 140], keys: ["A minor", "F# minor", "D minor"], dur: 210,
    p: ["uplifting trance, euphoric supersaw lead melody, rolling offbeat bassline, driving kick, emotional breakdown with piano, long build with snare roll, massive drop, festival atmosphere",
      "progressive trance, hypnotic plucked arpeggios, pulsing bass, airy pads, soaring lead, energetic rise, euphoric anthem"] },
  { cat: "club", n: "Фестивальний EDM", h: "Великі сцени: наростання, бочка-бум і потужний дроп", inst: true, bpm: [126, 128], keys: ["F minor", "G minor"], dur: 180,
    p: ["big room edm, festival anthem, huge build up with snare roll, explosive drop, massive kick, distorted lead synth, heavy sub bass, crowd energy, bright loud mix",
      "electro house, punchy drop, gritty bass stabs, catchy synth hook, sidechained chords, energetic risers, mainstage power"] },
  { cat: "club", n: "Діп-хаус", h: "Глибокий, теплий, неспішний грув для лаунжу й вечірок", inst: true, bpm: [118, 122], keys: ["A minor", "D minor", "Eb major"], dur: 195,
    p: ["deep house, warm jazzy chords, smooth rolling bassline, soft kick, shuffled hats, dreamy pads, subtle vocal snippets, relaxed sunset groove",
      "lounge deep house, mellow rhodes, deep sub bass, organic percussion, airy atmosphere, late night chill dance"] },
  { cat: "club", n: "UK garage", h: "Ламаний двостеп, пітчовані вокали й пружний бас", inst: true, bpm: [130, 134], keys: ["F minor", "G minor"], dur: 165,
    p: ["uk garage, 2-step shuffled drums, pitched vocal chops, bouncy sub bass, organ stabs, swung hi-hats, energetic club groove",
      "speed garage, skippy beat, warm rolling bass, chopped soulful vocals, bright chords, party vibe"] },
  { cat: "rap", n: "Кальянний реп", h: "Меланхолійний мелодійний реп з автотюном, східними мотивами й м'яким 808", inst: false, lang: "uk", bpm: [74, 86], keys: ["C# minor", "A minor", "F minor"], dur: 165,
    p: ["melodic lounge rap, melancholic auto-tuned male vocals, oriental flute and duduk-like melody, soft piano, slow trap groove, deep warm 808 bass, airy reverb, smoky night atmosphere, emotional hook",
      "emotional melodic rap, autotune vocals, eastern string melody, mellow guitar, laid back hi-hats, booming 808, romantic sad mood, catchy singalong chorus"],
    q: "мелодійний меланхолійний реп про нічне місто, кальян, дим і втрачене кохання" },
  { cat: "rap", n: "Трап", h: "Темний трап: 808 з глайдами, ролли хетів і зловісна мелодія", inst: true, bpm: [138, 146], keys: ["C minor", "F minor", "G# minor"], dur: 150,
    p: ["dark trap beat, hard hitting 808 with glides, rapid hi-hat rolls, crisp snare, sinister bell melody, eerie pads, half-time groove, heavy low end, aggressive energy",
      "modern trap, distorted 808 bass, triplet hi-hats, dark piano melody, choir pad, punchy kick, ominous atmosphere"],
    q: "агресивний трап про шлях нагору й віру в себе" },
  { cat: "rap", n: "Дрилл", h: "Ковзаючий 808, ламаний ритм і похмура атмосфера", inst: true, bpm: [140, 144], keys: ["C# minor", "F minor"], dur: 150,
    p: ["uk drill beat, sliding 808 bass, syncopated snares, skippy hi-hats, dark choir and string melody, menacing atmosphere, gritty street energy",
      "drill, gliding sub bass, triplet percussion, eerie piano, cinematic strings, aggressive bounce"],
    q: "жорсткий дрилл про вулиці й силу характеру" },
  { cat: "rap", n: "Фонк", h: "Ковбел-мелодія, перевантажений бас і ретро-семпли", inst: true, bpm: [130, 150], keys: ["C minor", "D minor"], dur: 135,
    p: ["drift phonk, aggressive cowbell melody, distorted 808 bass, memphis style vocal chops, hard drums, fast hi-hats, dark gritty atmosphere, car racing energy",
      "phonk, saturated bass, lo-fi memphis samples, cowbell riff, punchy kick, sinister mood"] },
  { cat: "rap", n: "Бум-бек", h: "Класичний хіп-хоп: живий брейкбіт, семпл і теплий бас", inst: false, lang: "uk", bpm: [86, 94], keys: ["A minor", "D minor"], dur: 150,
    p: ["classic boom bap hip hop, punchy dusty drums, jazzy sampled piano, warm upright bass, vinyl crackle, scratches, confident rap vocals, golden era vibe",
      "boom bap, swinging breakbeat, soulful horn sample, deep bassline, lyrical rap verses, catchy hook"],
    q: "класичний хіп-хоп про музику, мрії й старі двори" },
  { cat: "rap", n: "Емо-реп", h: "Сумна гітара, мелодійний вокал і м'який трап-біт", inst: false, lang: "uk", bpm: [138, 150], keys: ["E minor", "B minor"], dur: 150,
    p: ["emo rap, sad acoustic guitar loop, melodic auto-tuned vocals, soft trap drums, deep 808, emotional heartbreak mood, atmospheric reverb",
      "melancholic trap, clean electric guitar melody, emotional sung rap, gentle hi-hats, warm sub bass, lonely night atmosphere"],
    q: "сумна мелодійна пісня про розставання і безсонні ночі" },
  { cat: "bass", n: "Драм-енд-бейс", h: "Швидкий брейкбіт 174 BPM, ролінговий бас і енергія", inst: true, bpm: [172, 175], keys: ["F minor", "A minor", "D minor"], dur: 180,
    p: ["drum and bass, fast rolling breakbeat, deep reese bass, energetic amen chops, atmospheric pads, catchy lead melody, big drop, high energy dancefloor",
      "dancefloor drum and bass, punchy two-step drums, wobbling sub bass, bright vocal chops, euphoric synth hook, powerful build and drop"] },
  { cat: "bass", n: "Ліквід DnB", h: "Мелодійний і світлий драм-енд-бейс з піаніно й вокалом", inst: false, lang: "en", bpm: [172, 175], keys: ["Eb major", "F minor", "Bb major"], dur: 180,
    p: ["liquid drum and bass, soulful female vocals, lush piano chords, smooth rolling bassline, crisp breakbeat, warm pads, uplifting emotional melody",
      "liquid dnb, airy vocals, rhodes chords, deep sub bass, shuffling drums, dreamy atmosphere, feel good summer vibe"],
    q: "світла мелодійна пісня про літній світанок у місті" },
  { cat: "bass", n: "Нейрофанк", h: "Агресивний, технічний драм-енд-бейс з ричущим басом", inst: true, bpm: [172, 175], keys: ["F minor", "E minor"], dur: 165,
    p: ["neurofunk drum and bass, aggressive growling reese bass, technical precise drums, dark sci-fi atmosphere, metallic textures, heavy drop",
      "dark neuro dnb, distorted mid bass, tight snares, futuristic sound design, tension build, massive low end"] },
  { cat: "bass", n: "Дабстеп", h: "Півтемпний дроп, вобл-бас і важкий низ", inst: true, bpm: [140, 150], keys: ["F minor", "G minor"], dur: 165,
    p: ["dubstep, heavy wobble bass, half-time drop, growling mid bass, massive sub, punchy snare, cinematic build up, aggressive energy",
      "melodic dubstep, emotional supersaw chords, heavy bass drop, vocal chops, epic build, powerful low end"] },
  { cat: "bass", n: "Мелодик бас", h: "Емоційні синти, кінематографічний вступ і масивний бас-дроп", inst: true, bpm: [140, 150], keys: ["F minor", "F# minor", "G minor"], dur: 180,
    p: ["melodic bass music, heavy sub bass, deep distorted reese bass, cinematic atmosphere, dark emotional synth pads, plucked arpeggio lead, wide stereo, punchy kick and snappy snare, half-time drop, big build up with risers and snare roll",
      "emotional melodic bass, soaring lead melody, lush chords, growling bass layers, powerful drop, epic cinematic intro, modern loud mix"] },
  { cat: "bass", n: "Фьюче бас", h: "Яскраві акорди-хвилі, вокальні чопи й пружний бас", inst: true, bpm: [140, 160], keys: ["C major", "A minor"], dur: 150,
    p: ["future bass, wobbly supersaw chords, pitched vocal chops, punchy trap drums, deep sub bass, bright uplifting melody, sidechained energy",
      "future bass, colorful chord stabs, glitchy vocal hooks, snappy snare, booming 808, euphoric drop"] },
  { cat: "bass", n: "Брейкбіт", h: "Ламаний ритм, фанкові брейки й жирний бас", inst: true, bpm: [128, 136], keys: ["E minor", "A minor"], dur: 165,
    p: ["breakbeat, funky chopped drum breaks, fat analog bassline, acid stabs, energetic rave atmosphere, big build and drop",
      "nu skool breaks, rolling broken beat, deep bass groove, vocal shots, gritty synths, party energy"] },
  { cat: "chill", n: "Лоу-фай хіп-хоп", h: "Теплий джазовий лоу-фай для навчання й відпочинку", inst: true, bpm: [72, 86], keys: ["F major", "D minor", "Eb major"], dur: 150,
    p: ["lo-fi hip hop, mellow jazzy rhodes chords, dusty swing drums, warm round bass, vinyl crackle, soft guitar licks, cozy rainy day vibe",
      "chillhop, smooth piano melody, laid back boom bap drums, deep upright bass, tape saturation, relaxing study atmosphere"] },
  { cat: "chill", n: "Чілаут", h: "Повітряний, сонячний, спокійний ембієнт-грув", inst: true, bpm: [90, 105], keys: ["C major", "G major"], dur: 165,
    p: ["chillout, downtempo, airy pads, soft piano, gentle beat, warm bass, sunset beach atmosphere, relaxing and positive",
      "balearic chill, mellow guitar, soft electronic drums, deep warm bass, dreamy textures, peaceful mood"] },
  { cat: "chill", n: "Кіно і трейлер", h: "Епічний оркестр, хор і барабани для відео", inst: true, bpm: [80, 110], keys: ["D minor", "C minor"], dur: 150,
    p: ["epic cinematic trailer music, powerful orchestra, choir, massive taiko drums, brass stabs, rising strings, deep sub bass hits, heroic theme",
      "emotional cinematic score, piano and strings, slow build to epic climax, low brass, deep bass drones, booming percussion, inspiring"] },
];
function sgPresetsHtml() {
  const cat = SGS.pcat || "ua";
  return `<div class="sg-presets">
      <div class="sg-ptitle"><b>Готові стилі</b><span class="muted small">Детальний опис звучання, темп і тональність одним натисканням — з виразною мелодією й щільним басом</span></div>
      <div class="sg-pcats">${SG_PCATS.map(([k, n, h]) => `<button class="sg-pcat ${k === cat ? "on" : ""}" data-pcat="${k}" data-hint="${escapeHtml(h)}">${escapeHtml(n)}</button>`).join("")}</div>
      <div class="sg-chips sg-plist"></div>
      <div class="muted small sg-pinfo" hidden></div>
    </div>`;
}
function sgPresetsBind(st, m, o, api2) {
  const list = $(".sg-plist", m);
  const draw = () => {
    const cat = SGS.pcat || "ua";
    $$(".sg-pcat", m).forEach((b) => b.classList.toggle("on", b.dataset.pcat === cat));
    list.innerHTML = SG_PRESETS.map((p, i) => p.cat === cat ? `<button class="chip sg-preset ${st.preset === i ? "on" : ""}" data-pi="${i}" data-hint="${escapeHtml(tr(p.h))}">${escapeHtml(p.n)}</button>` : "").join("");
    $$(".sg-preset", list).forEach((b) => b.onclick = () => apply(+b.dataset.pi));
  };
  const pick = (a) => a[Math.floor(Math.random() * a.length)];
  const apply = (i) => {
    const p = SG_PRESETS[i];
    const again = st.preset === i;
    st.preset = i;
    st.pvar = again ? ((st.pvar || 0) + 1) % p.p.length : Math.floor(Math.random() * p.p.length);
    if (st.task === "text2music") {
      st.vocal = !p.inst;
      api2.setMode();
    }
    $("#sgg-prompt", m).value = p.p[st.pvar];
    st.planned = p.p[st.pvar];
    if (st.task === "text2music") {
      $("#sgg-bpm", m).value = p.bpm[0] + Math.round(Math.random() * (p.bpm[1] - p.bpm[0]));
      const ks = $("#sgg-key", m), k = pick(p.keys);
      if (![...ks.options].some((x) => x.value === k)) ks.add(new Option(k, k));
      ks.value = k;
      const d = $("#sgg-dur", m);
      d.value = o.device && o.device.recommended === "eco" ? Math.min(p.dur, 90) : p.dur;
      d.dispatchEvent(new Event("input"));
    }
    const lg = $("#sgg-lang", m);
    if (p.lang && [...lg.options].some((x) => x.value === p.lang)) lg.value = p.lang;
    if (p.q) $("#sgi-q", m).value = p.q;
    draw();
    const info = $(".sg-pinfo", m);
    const vocal = st.task !== "text2music" || st.vocal;
    const needText = vocal && !$("#sgg-lyrics", m).value.trim();
    info.hidden = false;
    info.innerHTML = `${escapeHtml(tr("Стиль підставлено. Натисніть цю саму кнопку ще раз — буде інший варіант опису, темпу й тональності."))}${needText && p.q && o.plan_ready ? ` <button class="btn ghost sm" id="sgp-lyr" data-hint="${escapeHtml(tr("Мовна модель напише текст під цей стиль, а опис звучання, темп і тональність залишаться"))}">${escapeHtml(tr("Скласти текст під цей стиль"))}</button>` : needText ? ` ${escapeHtml(tr("Для пісні з вокалом напишіть текст або виберіть «Інструменталка»."))}` : ""}`;
    const lb = $("#sgp-lyr", info);
    if (lb) lb.onclick = () => api2.lyricsFor(p.q);
  };
  $$(".sg-pcat", m).forEach((b) => b.onclick = () => { SGS.pcat = b.dataset.pcat; draw(); });
  draw();
}
