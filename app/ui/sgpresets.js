"use strict";
const SG_PCATS = [
  ["ua", "Україна", "Сучасне звучання української сцени: поп, етно, реп, рок"],
  ["rock", "Рок", "Живі гітари й барабани: класичний рок, хард-рок, інді, поп-панк і метал"],
  ["world", "Світові хіти", "Стилі, які зараз звучать у світових чартах"],
  ["club", "Клуб", "Музика для танцполу: хаус, техно, транс і споріднені стилі"],
  ["rap", "Реп і трап", "Від кальянного репу до дриллу й фонку"],
  ["bass", "Бас-музика", "Драм-енд-бейс, дабстеп і все, де бас — головний герой"],
  ["chill", "Спокійне", "Фон для роботи, відпочинку й відео"],
];
const SG_PRESETS = [
  { cat: "ua", n: "Український поп-хіт", h: "Яскравий приспів, який хочеться співати, сучасний танцювальний біт і щільний бас", inst: false, lang: "uk", bpm: [118, 124], keys: ["A minor", "F# minor", "C minor"], dur: 150,
    p: ["ukrainian pop, catchy singalong chorus, emotional female vocals, bright plucked synths, grand piano chords, punchy four on the floor kick, deep sub bass, layered claps, uplifting pre-chorus build, polished radio-ready mix, wide stereo",
      "eastern european dance pop, memorable vocal hook, warm male vocals, airy chorus harmonies, glossy Juno synth pads, groovy synth bass, crisp claps, sidechain compression, big euphoric chorus, hi-fi modern master",
      "ukrainian pop ballad turning dance, intimate female vocals, felt piano intro, lush strings, soaring chorus melody, deep round bass, tight electronic drums, emotional, polished hi-fi"],
    f: ["intro", "inst - catchy hook", "build-up", "drop - euphoric", "inst", "outro"],
    q: "сучасна українська поп-пісня про кохання і літні ночі, приспів, який легко запам'ятати" },
  { cat: "ua", n: "Мелодійний поп-реп", h: "М'який біт, піаніно чи гітара по колу, глибокий 808 і співучий приспів", inst: false, lang: "uk", bpm: [82, 104], keys: ["A minor", "C minor", "D minor"], dur: 140,
    p: ["ukrainian melodic pop rap, emotional male vocals, half sung verses, catchy sad chorus, soft piano loop, deep 808 bass, crisp trap hi-hats, warm pads, intimate, polished modern mix",
      "melancholic pop rap, soft auto-tuned male vocal, clean electric guitar loop, round sub bass, laid back drums, airy backing vocals, late night mood, hi-fi"],
    f: ["intro - minimal", "inst", "inst - catchy hook", "inst", "outro"],
    q: "мелодійний український поп-реп про розставання, простий сумний приспів, який хочеться повторювати" },
  { cat: "ua", n: "Меланхолійний поп-хаус", h: "Сумна мелодія поверх рівного хаус-біту: можна і танцювати, і сумувати", inst: false, lang: "uk", bpm: [120, 126], keys: ["A minor", "C minor", "E minor"], dur: 150,
    p: ["ukrainian melancholic pop house, emotional female vocals, sad piano riff, four on the floor kick, deep round bass, airy pads, crisp claps, catchy chorus, sidechain, polished radio mix",
      "deep pop house, breathy male vocals, nostalgic keys loop, warm sub bass, soft shakers, wide reverb, bittersweet, modern hi-fi master"],
    f: ["intro", "inst", "build-up", "drop - emotional", "inst", "outro"],
    q: "сумна українська танцювальна пісня про любов, що минула, з приспівом, який запам'ятовується" },
  { cat: "ua", n: "Танцювальний ремікс", h: "Пружний бас, короткий плак-риф і вокал поверх клубного біту", inst: false, lang: "uk", bpm: [122, 128], keys: ["C minor", "F minor", "G minor"], dur: 150,
    p: ["slap house remix, ukrainian vocals, bouncy slap bass, dark pluck riff, punchy four on the floor kick, tight claps, vocal chops, big drop, loud club master",
      "car music remix, deep bouncing bass, minor key plucks, pitched vocal chops, crisp hats, energetic drop, modern dance mix"],
    f: ["intro - minimal", "build-up", "drop - bouncy", "breakdown", "build-up", "drop - high energy", "outro"],
    q: "танцювальний ремікс української пісні з пружним басом і темним рифом" },
  { cat: "ua", n: "Інді-поп, нова хвиля", h: "Гітара з хорусом, бас вісімками, драм-машина і холодні синтезатори", inst: false, lang: "uk", bpm: [128, 154], keys: ["E minor", "A minor", "B minor"], dur: 150,
    p: ["ukrainian indie pop, new wave, post-punk influence, deep detached vocals, chorus soaked clean guitar, driving eighth note bass, drum machine, cold nostalgic synths, melancholic, lo-fi charm, wide stereo",
      "darkwave indie pop, intimate female vocals, jangly guitar, pulsing bass guitar, vintage synth pads, tight snare, reverb, nostalgic"],
    f: ["intro", "inst", "inst - catchy hook", "inst", "outro"],
    q: "українська інді-пісня про нічне місто, самотність і старі фото" },
  { cat: "ua", n: "Етно-електроніка", h: "Українська народна мелодія, сопілка й етнічний вокал поверх глибокого хаус-біту", inst: false, lang: "uk", bpm: [120, 124], keys: ["D minor", "E minor", "G minor"], dur: 165,
    p: ["ukrainian ethno house, haunting folk female vocal, wooden flute melody, plucked folk strings, deep house groove, rolling sub bass, tribal toms, organic shakers, hypnotic, atmospheric reverb, hi-fi",
      "slavic folk electronica, traditional choir chant, ethnic flute hook, warm analog bassline, four on the floor kick, airy pads, cinematic breakdown, powerful drop, wide stereo"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"],
    q: "пісня в стилі етно-електроніки за мотивами українських народних пісень про Купальську ніч" },
  { cat: "ua", n: "Український реп", h: "Сучасний реп з чіткою подачею, мелодійним приспівом і жирним 808", inst: false, lang: "uk", bpm: [86, 94], keys: ["C minor", "G minor", "A minor"], dur: 150,
    p: ["ukrainian hip hop, confident male rap vocals, melodic sung chorus, dark grand piano loop, hard hitting drums, deep 808 bass with glides, crisp hi-hats, atmospheric pads, punchy modern mix",
      "ukrainian rap, rhythmic flow, emotional hook, boom bap drums, warm Rhodes electric piano, dusty sample texture, heavy kick, round sub bass, raw but polished mix"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "український реп про рідне місто, друзів і шлях до мети, мелодійний приспів" },
  { cat: "ua", n: "Поп-рок гімн", h: "Потужні гітари, жива барабанна установка і приспів-гімн для стадіону", inst: false, lang: "uk", bpm: [126, 140], keys: ["E minor", "D major", "B minor"], dur: 180,
    p: ["anthemic pop rock, powerful male vocals, huge singalong chorus, driving overdriven electric guitars, live drums with energetic fills, solid bass guitar, gang vocals, stadium energy, wide stereo",
      "alternative rock, emotional female vocals, soaring chorus melody, wall of distorted guitars, pounding live drums, melodic picked bass, epic bridge, bright hi-fi rock production"],
    f: ["intro", "inst - main riff", "build-up", "inst - anthemic", "breakdown", "inst - explosive", "outro"],
    q: "енергійний рок-гімн про свободу, незламність і віру в перемогу" },
  { cat: "ua", n: "Ліричний R&B", h: "Ніжний вокал, теплі клавішні й м'який, але глибокий бас", inst: false, lang: "uk", bpm: [70, 84], keys: ["Eb major", "F minor", "Bb major"], dur: 150,
    p: ["contemporary r&b, soulful female vocals, lush Rhodes electric piano chords, soft trap drums, deep warm 808, finger snaps, silky backing harmonies, late night intimate mood, polished warm mix",
      "romantic r&b, tender male falsetto vocals, warm electric piano, clean guitar licks, laid back groove, round sub bass, airy reverb, sensual, hi-fi"],
    f: ["intro - dreamy", "inst - main theme", "inst - variation", "outro - fade out"],
    q: "ніжна R&B пісня про нічну розмову двох закоханих" },
  { cat: "ua", n: "Інді-фолк", h: "Акустична гітара, щирий вокал і тепле живе звучання", inst: false, lang: "uk", bpm: [92, 110], keys: ["G major", "C major", "A minor"], dur: 165,
    p: ["indie folk, warm intimate vocals, fingerpicked acoustic guitar, brushed drums, tambourine, upright bass, gentle string quartet, nostalgic melody, organic live recording, warm analog",
      "folk pop, heartfelt female vocals, strummed acoustic guitar, felt piano, hand claps, warm bass, layered chorus harmonies, cozy, natural room sound"],
    f: ["intro - dreamy", "inst - main theme", "inst - variation", "outro - fade out"],
    q: "щемлива інді-фолк пісня про бабусин сад і дитинство" },
  { cat: "rock", n: "Рок", h: "Перевантажені гітари, жива барабанна установка, бас-гітара й мелодійна гітарна партія", inst: false, lang: "uk", bpm: [118, 136], keys: ["E minor", "A minor", "D major", "G major"], dur: 180,
    p: ["classic rock, confident male vocals, driving overdriven electric guitars, punchy live drums, melodic bass guitar, catchy chorus, guitar solo, warm analog rock production",
      "modern rock, powerful female vocals, crunchy rhythm guitars, tight live drums, groovy bass guitar, big chorus, melodic lead guitar, punchy wide mix"],
    f: ["intro - guitar riff", "inst - main riff", "build-up", "inst - chorus riff", "guitar solo", "inst - chorus riff", "outro"],
    q: "рок-пісня про дорогу, друзів і свободу" },
  { cat: "rock", n: "Хард-рок", h: "Важкі рифи на дисторшн-гітарах, потужна ритм-секція й орган на фоні", inst: false, lang: "uk", bpm: [104, 126], keys: ["E minor", "A minor", "D minor"], dur: 180,
    p: ["hard rock, gritty male vocals, heavy distorted guitar riffs, pounding live drums, driving bass guitar, hammond organ, fiery guitar solo, raw energetic production",
      "hard rock anthem, raspy female vocals, massive palm muted riffs, big live drums with crash cymbals, thick bass, shredding guitar solo"],
    f: ["intro - heavy riff", "inst - riff", "build-up", "inst - heavy chorus", "guitar solo", "inst - heavy chorus", "outro"],
    q: "важкий рок про силу й незламність" },
  { cat: "rock", n: "Інді-рок", h: "Чисті дзвінкі гітари, рівний біт і легкий перевантажений гітарний акцент", inst: false, lang: "uk", bpm: [120, 138], keys: ["D major", "A major", "B minor", "F# minor"], dur: 170,
    p: ["indie rock, laid back male vocals, jangly clean electric guitars, steady four on the floor drums, melodic bass, dreamy reverb, catchy chorus, garage rock production",
      "indie rock, airy female vocals, shimmering clean guitars, driving drums, warm bass, nostalgic chorus, lo-fi garage feel"],
    f: ["intro - clean guitars", "inst - verse groove", "build-up", "inst - chorus", "breakdown", "inst - chorus", "outro"],
    q: "інді-рок про літо, місто й перше кохання" },
  { cat: "rock", n: "Поп-панк", h: "Швидкий темп, енергійні пауер-акорди й приспів, який співає весь зал", inst: false, lang: "uk", bpm: [160, 180], keys: ["D major", "E major", "A major"], dur: 160,
    p: ["pop punk, energetic male vocals, fast power chord guitars, fast punk drums, punchy bass, gang vocal chorus, youthful energy, tight bright production",
      "pop punk, bratty female vocals, fast distorted guitars, driving punk beat, melodic bass, huge singalong chorus"],
    f: ["intro - fast riff", "inst - verse", "build-up", "inst - fast chorus", "breakdown", "inst - fast chorus", "outro"],
    q: "поп-панк про юність, школу й мрії" },
  { cat: "rock", n: "Метал", h: "Важкі низькі рифи, подвійна бочка, хор і мелодійне гітарне соло", inst: false, lang: "uk", bpm: [132, 160], keys: ["E minor", "D minor", "C# minor"], dur: 180,
    p: ["melodic metal, powerful clean male vocals, heavy downtuned guitar riffs, double kick drums, galloping bass, epic choir, melodic guitar solo, crushing modern production",
      "symphonic metal, soaring female vocals, heavy distorted guitars, fast double bass drums, orchestral strings and choir, epic guitar solo"],
    f: ["intro - epic choir", "inst - heavy riff", "build-up", "inst - epic chorus", "guitar solo", "inst - epic chorus", "outro"],
    q: "епічний метал про боротьбу і перемогу" },
  { cat: "world", n: "Світовий поп-хіт", h: "Танцювальний поп з чартів: чіпляючий хук, диско-бас і блискучі синти", inst: false, lang: "en", bpm: [116, 124], keys: ["A minor", "C major", "F# minor"], dur: 165,
    p: ["dance pop, irresistible vocal hook, confident female vocals, funky disco bassline, groovy disco rhythm guitar chops, shimmering synths, four on the floor beat, handclaps, euphoric chorus, crisp chart-ready master",
      "synth pop, catchy chorus melody, smooth male vocals, retro analog synth bass, punchy drum machine, sparkling arpeggios, uplifting pre-chorus, sidechain compression, glossy hi-fi production",
      "nu-disco pop, sultry female vocals, string stabs, slap bass groove, vocoder harmonies, sparkling hi-hats, feel-good summer energy, polished wide mix"],
    f: ["intro", "inst - catchy hook", "build-up", "drop - euphoric", "inst", "outro"],
    q: "танцювальна поп-пісня англійською про свободу й нічне місто" },
  { cat: "world", n: "Синтвейв 80-х", h: "Ретро-синтезатори, гейтований малий барабан і нічна атмосфера", inst: true, lang: "en", bpm: [96, 110], keys: ["A minor", "E minor", "D minor"], dur: 150,
    p: ["synthwave, 80s retro, analog synth arpeggios, gated reverb snare, LinnDrum beat, driving pulsing bassline, lush Juno polysynth pads, nostalgic soaring lead melody, neon night drive, warm tape saturation",
      "outrun retrowave, heavy analog bass sequence, punchy drum machine, cinematic synth lead, chorus guitar, sweeping pads, nostalgic and energetic, wide stereo"],
    f: ["intro", "inst - main theme", "build-up", "inst - soaring lead", "breakdown - dreamy", "inst - main theme", "outro"] },
  { cat: "world", n: "Реггетон", h: "Латинський ритм дембоу, гарячий вокал і низький бас", inst: false, lang: "es", bpm: [88, 96], keys: ["A minor", "G minor", "C# minor"], dur: 150,
    p: ["reggaeton, dembow rhythm, sensual male latin vocals, catchy chorus hook, deep 808 bass, nylon guitar melody, crisp rimshots and shakers, summer club vibe, polished urban latin mix",
      "latin urban pop, dembow groove, sultry female vocals, tropical marimba plucks, heavy sub bass, perreo energy, danceable hook, loud modern master"],
    f: ["intro", "inst - catchy hook", "build-up", "drop - euphoric", "inst", "outro"],
    q: "літня реггетон-пісня про танці до ранку" },
  { cat: "world", n: "Афробіти", h: "Розслаблений африканський грув, перкусія і теплий бас", inst: false, lang: "en", bpm: [100, 110], keys: ["F major", "A minor", "G major"], dur: 150,
    p: ["afrobeats, laid back groove, smooth male vocals, log drum bass, shakers and congas, mellow highlife guitar riff, warm pads, catchy chant chorus, sunny, hi-fi",
      "afropop, bouncy rhythm, joyful female vocals, marimba melody, deep groovy bass, syncopated percussion, call and response hook, summer energy, polished mix"],
    f: ["intro", "inst - catchy hook", "build-up", "drop - euphoric", "inst", "outro"],
    q: "сонячна афробіт-пісня про літо й друзів" },
  { cat: "world", n: "K-pop", h: "Енергійний поп з різкими переходами, реп-вставками й мегаприспівом", inst: false, lang: "en", bpm: [120, 130], keys: ["C# minor", "F minor", "A minor"], dur: 165,
    p: ["k-pop, energetic idol pop, bright group vocals, rap verse, explosive chorus hook, heavy synth bass, edm drop, sharp beat switches, layered harmonies, high gloss production",
      "k-pop girl group, confident vocals, catchy chant, trap verses, big pop chorus, punchy 808, sparkling synths, dramatic bridge, polished loud mix"],
    f: ["intro", "inst - catchy hook", "build-up", "drop - euphoric", "inst", "outro"],
    q: "енергійна поп-пісня про впевненість у собі, з реп-куплетом" },
  { cat: "club", n: "Клубний хаус", h: "Класичний хаус для танцполу: піаніно, груві бас і вокальні чопи", inst: true, bpm: [124, 126], keys: ["A minor", "F minor", "G minor"], dur: 180,
    p: ["club house, four on the floor kick, groovy rolling bassline, classic M1 house piano chords, chopped vocal samples, open hi-hats, claps, filter sweeps, sidechain compression, peak time energy, hi-fi club mix",
      "soulful house, uplifting organ stabs, funky bass groove, shuffled percussion, catchy vocal chop hook, warm analog chords, dj friendly intro, punchy wide mix"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "club", n: "Тек-хаус", h: "Сухий кач, басова лінія, що качає, і перкусія для пікового часу", inst: true, bpm: [125, 128], keys: ["G minor", "A minor", "F minor"], dur: 180,
    p: ["tech house, punchy kick, bouncy rolling bassline, groovy percussion, shuffled hi-hats, quirky vocal chop, minimal stabs, tension riser, hypnotic peak time groove, tight club mix",
      "tech house, heavy driving bass groove, rimshots and shakers, chopped vocal phrase, filtered build, big drop, sidechain compression, warehouse energy, hi-fi"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "club", n: "Мелодик техно", h: "Темні арпеджіо, глибокі пади і гіпнотичний пульс", inst: true, bpm: [120, 124], keys: ["F minor", "D minor", "A minor"], dur: 210,
    p: ["melodic techno, hypnotic arpeggiated synth melody, deep pulsing bassline, driving kick, dark atmospheric pads, emotional breakdown, epic build, cinematic, euphoric, wide stereo",
      "melodic house and techno, evolving analog sequence, rolling sub bass, crisp percussion, haunting lead melody, spacious reverb, long tension and release, hi-fi"],
    f: ["intro", "inst - hypnotic", "build-up", "drop", "breakdown", "build-up", "drop - peak energy", "outro"] },
  { cat: "club", n: "Техно", h: "Жорсткий бочковий пульс, індустріальні звуки й гіпнотичний ритм", inst: true, bpm: [130, 136], keys: ["F minor", "E minor"], dur: 210,
    p: ["peak time techno, relentless pounding 909 kick, rumbling sub bass, industrial percussion, hypnotic acid line, metallic stabs, dark warehouse atmosphere, driving, hi-fi",
      "hard techno, distorted kick, rolling bass, acid 303 squelch, fast hi-hats, warehouse rave energy, tension builds, raw powerful mix"],
    f: ["intro", "inst - hypnotic", "build-up", "drop", "breakdown", "build-up", "drop - peak energy", "outro"] },
  { cat: "club", n: "Афро-хаус", h: "Племінна перкусія, етнічні мотиви й глибокий грув", inst: true, bpm: [120, 123], keys: ["A minor", "C minor"], dur: 195,
    p: ["afro house, tribal percussion, deep groovy bassline, ethnic vocal chants, kalimba melody, congas and shakers, hypnotic four on the floor, spiritual atmosphere, warm hi-fi",
      "organic afro house, djembe rhythms, warm sub bass, haunting wooden flute melody, chanted vocals, lush pads, rolling groove, wide stereo"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "club", n: "Транс", h: "Ейфорійні мелодії, суперсо-акорди і довгі наростання", inst: true, bpm: [136, 140], keys: ["A minor", "F# minor", "D minor"], dur: 210,
    p: ["uplifting trance, euphoric supersaw lead melody, rolling offbeat bassline, driving kick, emotional piano breakdown, long build with snare roll, massive drop, festival atmosphere, wide stereo",
      "progressive trance, hypnotic plucked arpeggios, pulsing bass, airy pads, soaring lead, energetic rise, euphoric anthem, hi-fi"],
    f: ["intro", "build-up", "breakdown - emotional", "build-up - euphoric", "drop - euphoric", "outro"] },
  { cat: "club", n: "Фестивальний EDM", h: "Великі сцени: наростання, бочка-бум і потужний дроп", inst: true, bpm: [126, 128], keys: ["F minor", "G minor"], dur: 180,
    p: ["big room edm, festival anthem, huge build up with snare roll, explosive drop, massive kick, distorted lead synth, heavy sub bass, crowd energy, bright loud master",
      "electro house, punchy drop, gritty bass stabs, catchy synth hook, sidechained chords, energetic risers, mainstage power, wide stereo"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "club", n: "Діп-хаус", h: "Глибокий, теплий, неспішний грув для лаунжу й вечірок", inst: true, bpm: [118, 122], keys: ["A minor", "D minor", "Eb major"], dur: 195,
    p: ["deep house, warm jazzy chords, smooth rolling bassline, soft kick, shuffled hats, dreamy pads, subtle vocal snippets, relaxed sunset groove, warm analog",
      "lounge deep house, mellow Rhodes electric piano, deep sub bass, organic percussion, airy atmosphere, late night groove, hi-fi"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "club", n: "UK garage", h: "Ламаний двостеп, пітчовані вокали й пружний бас", inst: true, bpm: [130, 134], keys: ["F minor", "G minor"], dur: 165,
    p: ["uk garage, 2-step shuffled drums, pitched vocal chops, bouncy sub bass, organ stabs, swung hi-hats, energetic club groove, crisp mix",
      "speed garage, skippy beat, warm rolling bass, chopped soulful vocals, bright chords, party vibe, wide stereo"],
    f: ["intro - minimal", "build-up", "drop - groovy", "breakdown - atmospheric", "build-up", "drop - high energy", "outro"] },
  { cat: "rap", n: "Кальянний реп", h: "Меланхолійний мелодійний реп з автотюном, східними мотивами й м'яким 808", inst: false, lang: "uk", bpm: [74, 86], keys: ["C# minor", "A minor", "F minor"], dur: 165,
    p: ["melodic rap, melancholic auto-tuned male vocals, oriental duduk melody, soft grand piano, slow trap groove, deep warm 808 bass, airy reverb, smoky late night atmosphere, emotional catchy hook, polished mix",
      "emotional lounge rap, autotune vocals, eastern string melody, mellow nylon guitar, laid back hi-hats, booming 808, romantic sad mood, singalong chorus, warm hi-fi"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "мелодійний меланхолійний реп про нічне місто, кальян, дим і втрачене кохання" },
  { cat: "rap", n: "Хіп-хоп", h: "Важкий біт, нарізаний на шматки теплий семпл і живий бас", inst: false, lang: "uk", bpm: [84, 98], keys: ["A minor", "C minor", "D minor", "F minor", "G major"], dur: 150,
    p: ["hip hop, chopped soul sample, dusty hard hitting drums, warm bass guitar, vinyl texture, confident male rap vocals, melodic hook, head nodding groove, punchy modern mix",
      "modern hip hop, sampled piano and strings loop, knocking kick and snare, deep round bass, vocal chops, laid back rap verses, soulful chorus, hi-fi"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "хіп-хоп про рідне місто, друзів і великі мрії" },
  { cat: "rap", n: "Хіп-хоп: стара школа", h: "Фанковий брейк, нарізаний семпл і живий бас у дусі 90-х", inst: false, lang: "uk", bpm: [90, 104], keys: ["A minor", "C minor", "D minor"], dur: 150,
    p: ["90s old school hip hop, funk drum break, chopped soul sample, vinyl scratches, fat bass guitar, confident male rap vocals, golden era",
      "classic east coast hip hop, dusty drums, upright bass, jazzy piano loop, scratched hook, head nodding groove, energetic rap verses"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "реп у стилі 90-х про вулиці дитинства" },
  { cat: "rap", n: "Хіп-хоп: нова школа", h: "Яскраві синтові петлі, перевантажений 808 і швидкі хети", inst: false, lang: "uk", bpm: [140, 160], keys: ["C minor", "F minor", "G minor"], dur: 140,
    p: ["new school hip hop, plugg beat, bright melodic synth loop, distorted sliding 808, fast hi-hat rolls, auto-tuned melodic rap, hard clap",
      "rage trap, aggressive synth lead, booming 808, bouncy drums, energetic auto-tuned vocals, modern loud mix"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "сучасний мелодійний реп про успіх і нічні поїздки" },
  { cat: "rap", n: "Трап", h: "Темний трап: 808 з глайдами, ролли хетів і зловісна мелодія", inst: true, bpm: [138, 146], keys: ["C minor", "F minor", "G# minor"], dur: 150,
    p: ["dark trap, hard hitting 808 with glides, rapid hi-hat rolls, crisp snare, sinister bell melody, eerie choir pads, half-time groove, heavy low end, aggressive, loud modern mix",
      "modern trap, distorted 808 bass, triplet hi-hats, dark grand piano melody, ominous strings, punchy kick, menacing atmosphere, hi-fi"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "агресивний трап про шлях нагору й віру в себе" },
  { cat: "rap", n: "Дрилл", h: "Ковзаючий 808, ламаний ритм і похмура атмосфера", inst: true, bpm: [140, 144], keys: ["C# minor", "F minor"], dur: 150,
    p: ["uk drill, sliding 808 bass, syncopated snares, skippy hi-hats, dark choir and string melody, menacing atmosphere, gritty street energy, punchy mix",
      "drill, gliding sub bass, triplet percussion, eerie grand piano, cinematic strings, aggressive bounce, hi-fi"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "жорсткий дрилл про вулиці й силу характеру" },
  { cat: "rap", n: "Фонк", h: "Ковбел-мелодія, перевантажений бас і ретро-семпли", inst: true, bpm: [130, 150], keys: ["C minor", "D minor"], dur: 135,
    p: ["drift phonk, aggressive cowbell melody, distorted 808 bass, memphis vocal chops, hard drums, fast hi-hats, dark gritty atmosphere, car racing energy, loud saturated mix",
      "phonk, saturated bass, lo-fi memphis samples, cowbell riff, punchy kick, sinister mood, wide stereo"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"] },
  { cat: "rap", n: "Бум-бек", h: "Класичний хіп-хоп: живий брейкбіт, семпл і теплий бас", inst: false, lang: "uk", bpm: [86, 94], keys: ["A minor", "D minor"], dur: 150,
    p: ["boom bap hip hop, punchy dusty drums, jazzy sampled piano, warm upright bass, vinyl crackle, turntable scratches, confident male rap vocals, golden era, warm analog",
      "boom bap, swinging breakbeat, soulful horn sample, deep bassline, lyrical rap verses, catchy hook, tape saturation"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "класичний хіп-хоп про музику, мрії й старі двори" },
  { cat: "rap", n: "Емо-реп", h: "Сумна гітара, мелодійний вокал і м'який трап-біт", inst: false, lang: "uk", bpm: [138, 150], keys: ["E minor", "B minor"], dur: 150,
    p: ["emo rap, sad acoustic guitar loop, melodic auto-tuned vocals, soft trap drums, deep 808, heartbreak mood, atmospheric reverb, polished mix",
      "melancholic trap, clean electric guitar melody, emotional sung rap, gentle hi-hats, warm sub bass, lonely night atmosphere, hi-fi"],
    f: ["intro - dark", "inst - hard", "inst - variation", "breakdown", "inst - hard", "outro"],
    q: "сумна мелодійна пісня про розставання і безсонні ночі" },
  { cat: "bass", n: "Драм-енд-бейс", h: "Швидкий брейкбіт 174 BPM, ролінговий бас і енергія", inst: true, bpm: [172, 175], keys: ["F minor", "A minor", "D minor"], dur: 180,
    p: ["drum and bass, fast rolling breakbeat, deep reese bass, energetic amen break chops, atmospheric pads, catchy lead melody, huge drop, dancefloor energy, hi-fi wide mix",
      "dancefloor drum and bass, punchy two-step drums, wobbling sub bass, bright vocal chops, euphoric synth hook, powerful build and drop, loud modern master"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Драм-енд-бейс: драйв", h: "Найенергійніший: шалений брейк, рейвові синти й агресивний бас", inst: true, bpm: [174, 176], keys: ["F minor", "E minor", "G minor"], dur: 165,
    p: ["jump up drum and bass, frantic breakbeat, aggressive wobble mid bass, hoover rave synth, massive dancefloor drop, relentless energy",
      "dancefloor drum and bass, amen break chops, screaming synth lead, punchy snare, heavy reese bass, festival energy"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Трап + драм-енд-бейс", h: "Треповий куплет із 808 і вибух у швидкий брейкбіт", inst: true, bpm: [170, 174], keys: ["F minor", "C minor", "G minor"], dur: 165,
    p: ["trap drum and bass, half-time trap verse, distorted 808, hi-hat rolls, fast breakbeat drop, dark synth lead",
      "hybrid trap and drum and bass, sliding 808, rapid hats, explosive amen drop, sinister melody"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Драмстеп: DnB + дабстеп", h: "Темп драм-енд-бейсу, важкий півтемп і вобл-бас дабстепу", inst: true, bpm: [170, 175], keys: ["F minor", "E minor", "G minor"], dur: 165,
    p: ["drumstep, half-time drums at drum and bass tempo, growling wobble bass, huge supersaw chords, brutal drop",
      "dubstep and drum and bass hybrid, heavy snare, screaming bass growls, fast hats, epic build up"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Ліквід DnB", h: "Мелодійний і світлий драм-енд-бейс з піаніно й вокалом", inst: false, lang: "en", bpm: [172, 175], keys: ["Eb major", "F minor", "Bb major"], dur: 180,
    p: ["liquid drum and bass, soulful female vocals, lush grand piano chords, smooth rolling bassline, crisp breakbeat, warm pads, uplifting emotional melody, hi-fi",
      "liquid dnb, airy vocals, Rhodes electric piano chords, deep sub bass, shuffling drums, dreamy atmosphere, feel good summer vibe, wide stereo"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"],
    q: "світла мелодійна пісня про літній світанок у місті" },
  { cat: "bass", n: "Нейрофанк", h: "Агресивний, технічний драм-енд-бейс з ричущим басом", inst: true, bpm: [172, 175], keys: ["F minor", "E minor"], dur: 165,
    p: ["neurofunk, aggressive growling reese bass, technical tight drums, dark sci-fi atmosphere, metallic textures, heavy drop, precise loud mix",
      "dark neuro drum and bass, distorted mid bass, snappy snares, futuristic sound design, tension build, massive low end, hi-fi"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Дабстеп", h: "Півтемпний дроп, вобл-бас і важкий низ", inst: true, bpm: [140, 150], keys: ["F minor", "G minor"], dur: 165,
    p: ["dubstep, heavy wobble bass, half-time drop, growling mid bass, massive sub, punchy snare, cinematic build up, aggressive, loud modern master",
      "melodic dubstep, emotional supersaw chords, heavy bass drop, vocal chops, epic build, powerful low end, wide stereo"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Мелодик бас", h: "Емоційні синти, кінематографічний вступ і масивний бас-дроп", inst: true, bpm: [140, 150], keys: ["F minor", "F# minor", "G minor"], dur: 180,
    p: ["melodic bass, heavy sub bass, deep distorted reese bass, cinematic atmosphere, dark emotional synth pads, plucked arpeggio lead, punchy kick, snappy snare, half-time drop, risers and snare roll, wide stereo",
      "emotional melodic bass, soaring lead melody, lush supersaw chords, growling bass layers, powerful drop, epic cinematic intro, loud hi-fi master"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Фьюче бас", h: "Яскраві акорди-хвилі, вокальні чопи й пружний бас", inst: true, bpm: [140, 160], keys: ["C major", "A minor"], dur: 150,
    p: ["future bass, wobbly supersaw chords, pitched vocal chops, punchy trap drums, deep sub bass, bright uplifting melody, sidechain compression, euphoric, hi-fi",
      "future bass, colorful chord stabs, glitchy vocal hooks, snappy snare, booming 808, euphoric drop, wide stereo"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "bass", n: "Брейкбіт", h: "Ламаний ритм, фанкові брейки й жирний бас", inst: true, bpm: [128, 136], keys: ["E minor", "A minor"], dur: 165,
    p: ["breakbeat, funky chopped drum breaks, fat analog bassline, acid stabs, rave atmosphere, big build and drop, punchy mix",
      "nu skool breaks, rolling broken beat, deep bass groove, vocal shots, gritty synths, party energy, hi-fi"],
    f: ["intro - atmospheric", "build-up", "drop - aggressive", "breakdown", "build-up", "drop - explosive", "outro"] },
  { cat: "chill", n: "Лоу-фай хіп-хоп", h: "Теплий джазовий лоу-фай для навчання й відпочинку", inst: true, bpm: [72, 86], keys: ["F major", "D minor", "Eb major"], dur: 150,
    p: ["lo-fi hip hop, mellow jazzy Rhodes chords, dusty swing drums, warm round bass, vinyl crackle, soft guitar licks, cozy rainy day, tape saturation",
      "chillhop, smooth felt piano melody, laid back boom bap drums, deep upright bass, warm analog, relaxing study atmosphere"],
    f: ["intro - dreamy", "inst - main theme", "inst - variation", "outro - fade out"] },
  { cat: "chill", n: "Чілаут", h: "Повітряний, сонячний, спокійний ембієнт-грув", inst: true, bpm: [90, 105], keys: ["C major", "G major"], dur: 165,
    p: ["chillout, downtempo, airy pads, soft grand piano, gentle beat, warm bass, sunset beach atmosphere, relaxing, positive, hi-fi",
      "balearic chill, mellow nylon guitar, soft electronic drums, deep warm bass, dreamy textures, peaceful, wide stereo"],
    f: ["intro - dreamy", "inst - main theme", "inst - variation", "outro - fade out"] },
  { cat: "chill", n: "Кіно і трейлер", h: "Епічний оркестр, хор і барабани для відео", inst: true, bpm: [80, 110], keys: ["D minor", "C minor"], dur: 150,
    p: ["epic cinematic trailer, powerful orchestra, choir, massive taiko drums, low brass stabs, staccato strings, deep sub bass hits, heroic theme, wide stereo, hi-fi",
      "emotional cinematic score, grand piano and strings, slow build to epic climax, low brass, deep bass drones, booming percussion, inspiring, wide stereo"],
    f: ["intro - ambient", "build-up", "inst - epic", "breakdown - emotional", "inst - explosive", "outro - fade out"] },
];
function sgPresetForm(st, dur) {
  const p = st.preset != null ? SG_PRESETS[st.preset] : null;
  if (!p || !p.f || st.prompt !== st.planned) return null;
  const f = p.f;
  if (dur > 100) return f;
  const b = f.find((x) => x.startsWith("build"));
  const main = f.find((x) => x.startsWith("drop") || x.startsWith("inst"));
  return [f[0], b, main, f[f.length - 1]].filter((x, i, a) => x && a.indexOf(x) === i);
}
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
    if (st.task === "text2music" || st.task === "arrange") {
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
    info.innerHTML = `${escapeHtml(tr("Стиль підставлено. Натисніть цю саму кнопку ще раз — буде інший варіант опису, темпу й тональності."))}${needText && p.q && o.plan_ready ? ` <button class="btn ghost sm" id="sgp-lyr" data-hint="${escapeHtml(tr("Програма напише текст під цей стиль, а опис звучання, темп і тональність залишаться"))}">${escapeHtml(tr("Скласти текст під цей стиль"))}</button>` : needText ? ` ${escapeHtml(tr("Для пісні з вокалом напишіть текст або виберіть «Інструментал (аудіо)»."))}` : ""}`;
    const lb = $("#sgp-lyr", info);
    if (lb) lb.onclick = () => api2.lyricsFor(p.q);
  };
  $$(".sg-pcat", m).forEach((b) => b.onclick = () => { SGS.pcat = b.dataset.pcat; draw(); });
  draw();
}
