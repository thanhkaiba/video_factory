"""The kinds of Short the "Tạo Short" page makes (app/shortmaker.py), each with its own recipe.

The owner, 2026-12-22: the channel he learned from teaches many kinds - "có loại thì dùng ảnh sản phẩm rồi cho nhân vật dùng,
có loại thì short mô hình tí hon, có loại thì short gia đình, có loại thì gắn mặt". One recipe for all wrote a village story
whatever was asked. A new kind is one more entry here, nothing else.

The first ones came from YouTube's own Shorts search (2026-12-22); the rest from looking at 54 Reels of a page that teaches them, picture by
picture, the same day: a search for words finds only what one can already name. What earns, by YouTube's rules
(support.google.com/youtube/answer/1311392). Left out on purpose: animals in distress and their rescue, and AI doctors or money
advisers (not paid for); glass-cutting ASMR, history vlogs, old photos coming alive (hardly watched in that search).


group, label, note   what the page says (Vietnamese)
voice         who is heard unless the owner chooses: narrator | talk (the people speak) | none (only the sounds)
own_style     the channel's drawing style and people belong to this kind; `style` says how it looks without them
search        what this kind is called when looking for Shorts of it
idea, write   what makes this kind work, for whoever finds the idea and whoever writes it
sheet, place  the words around a character's and a place's picture prompt
product       the owner gives photos of a product that must stay itself
shots         one clip holds several quick scenes (its beats), not one shot
cast          the most people in one clip (2: what Flow's Characters hold; its ingredients take a third picture)
sings         the video model itself makes the voice heard, and the words seen, that the beats ask for
kids          made for children: YouTube has to be told when it is posted
count         how many clips it is made of unless the owner chooses

family, legend and words follow three Reels the owner sent on 2026-12-22 (their pace and build, not their people or pictures)."""
from __future__ import annotations

SHEET = ("Character sheet of one person: {look}. Full body from head to shoes, standing straight, facing the camera, calm face, arms relaxed, "
         "plain white background, even light. One person only, no text, no logo.")
PLACE = "{look}. Vertical 9:16 picture, eye-level wide view, open floor in the middle. Nobody in the picture, no text, no logo."

KINDS: dict[str, dict] = {
    "story": {
        "group": "Kể chuyện", "label": "Kể chuyện", "note": "Một chuyện nhỏ có cú lật ở cuối, theo nét vẽ và nhân vật của kênh.", "voice": "narrator", "own_style": True,
        "search": "short stories like the channel's own",
        "idea": "A small story with a surprise at the end.",
        "write": "One story: something at stake in the first clip, pushed further in each, turned around in the last."},
    "product": {
        "group": "Hữu ích, bán hàng", "label": "Sản phẩm", "note": "Bạn đưa ảnh sản phẩm, nhân vật dùng nó trong một tình huống thật. Hợp để gắn link bán hàng.", "voice": "narrator",
        "own_style": False, "product": True,
        "search": "Shorts that show a product of this sort being used at home, reviews and useful finds",
        "style": "photorealistic everyday video, natural window light, real skin and materials, phone-camera feel",
        "idea": "The owner's product solves one small annoying thing everybody knows. The annoyance is seen first, the product arrives as the "
                "answer, the result is seen with the eyes. Never invent what the product can do.",
        "write": "Clip 1 shows the annoyance, not the product. The product comes in by clip 2, is used by hand step by step, and its result is "
                 "seen beside how it was. Set `product` true in every clip where the product is in the picture. The product is held and used the way its "
                 "photos show it can be. Say only what the owner's facts say: no numbers, health effects, prices or comparisons of your own, and "
                 "nobody claims to be a real customer. The last clip invites people to look at the link in the description."},
    "tiny": {
        "group": "Đã mắt", "label": "Mô hình tí hon", "note": "Người thợ bé xíu làm việc trên đồ vật khổng lồ, quay cận cảnh, nghe tiếng động đã tai.", "voice": "none", "own_style": False,
        "search": "miniature worlds, tiny people working on giant food or objects, satisfying",
        "style": "photorealistic macro video of a miniature set, shallow depth of field, soft studio light, crisp real textures",
        "idea": "Tiny workers build, repair, clean or cook something that is giant beside them (a cake, a fruit, a shoe, a phone). The joy is in the "
                "scale, the real materials and a job done from start to end.",
        "write": "One job from bare start to finished reveal, a clear step in each clip; every step changes the object for all to see and the next clip "
                 "shows it changed. The object is something everybody has at home. people: the tiny workers (figurines about 2 cm tall with helmets and work clothes, each of one look). places: the giant "
                 "object on its table, seen from very near. In every beat say how small the workers are beside the object. sound: close, crisp noises of the "
                 "material (cutting, brushing, pouring).",
        "sheet": "Reference picture of one tiny realistic figurine: {look}. Full body from head to shoes, standing, facing the camera, plain white "
                 "background, even light. One figurine only, no text, no logo.",
        "place": "{look}. Vertical 9:16 macro picture from very near, shallow depth of field, the object fills the frame. No people, no text, no logo."},
    "family": {
        "group": "Kể chuyện", "label": "Gia đình 3D", "note": "Bố mẹ và em bé 3D trong tình huống nhà nào cũng gặp. Cắt nhanh 2 giây một cảnh, diễn bằng nét mặt.",
        "voice": "none", "own_style": False, "shots": True, "cast": 3, "count": 2,
        "search": "funny 3d animated family, parents and baby at night, husband and wife",
        "style": "3D animated family film look, soft rounded faces, very big expressive eyes, real cloth and hair, warm bedside light",
        "idea": "One tiny trouble every parent or couple knows (three in one bed, the last piece of cake, who gets up at night), told by faces alone so that anybody in "
                "any country laughs. Nobody is humiliated or hit; a child is never frightened or in danger.",
        "write": "Quick cuts of about 2 seconds: a very near face, then the one small thing that causes it (a baby's foot in mum's cheek), then the other's face, then everybody "
                 "from straight above; each goes one step further. A strong contrast helps (a huge muscular father and a tiny stubborn daughter). No waiting shots. The last cut is the calm face that caused it all, close to the very first picture, so the "
                 "video runs round. The family wears the same home clothes throughout; say in each beat who is seen and what the face does.",
        },
    "faces": {
        "group": "Vui, dễ thương", "label": "Đồ vật có mặt", "note": "Trái cây, đồ dùng, con vật có mắt miệng tự nói chuyện: than thở, cãi nhau, mách mẹo.", "voice": "talk", "own_style": False,
        "search": "talking fruits, talking food and objects with faces",
        "style": "photorealistic 3D render, real textures, big glossy eyes and a small lively mouth on the object, soft kitchen light",
        "idea": "Things that have a face and an opinion: a fruit left at the back of the fridge, a sponge tired of the pan, a grumpy leaf scolding whoever overwaters it, two kitchen tools quarrelling. "
                "What they say is something true and useful or funny about daily life. No medical claims.",
        "write": "people: the things with faces (each: what it is, its colours, its eyes, its mouth, its mood); no human face is seen, at most a hand. The first "
                 "clip starts on a face saying something cheeky straight at the viewer. Each thing has its own way of talking.",
        "sheet": "Character sheet of one thing with a face: {look}. The whole thing seen from the front, looking at the camera, plain white background, "
                 "even light. One character only, no human, no text, no logo."},
    "tips": {
        "group": "Hữu ích, bán hàng", "label": "Mẹo vặt", "note": "Một vấn đề trong nhà, cách làm từng bước, kết quả thấy ngay.", "voice": "narrator", "own_style": False,
        "search": "household tips, cleaning and kitchen tricks",
        "style": "photorealistic close video of hands at work, bright clean home light",
        "idea": "One household trouble, solved with ordinary things, with a result one can see. Only tricks that are widely known to work and are safe: never "
                "mix cleaning chemicals, nothing with electricity, gas, medicine or food safety.",
        "write": "Clip 1: the trouble, close and ugly. Then one step a clip, only the hands and the thing in the picture, what is used clearly seen; the last clip shows the dirty and the clean half in ONE picture. "
                 "The words say what to take, how much and how long. people: the person whose hands are seen."},
    "drama": {
        "group": "Kể chuyện", "label": "Phim ngắn nhiều tập", "note": "Một tập kịch tính, dừng đúng lúc gay cấn để người xem chờ tập sau.", "voice": "talk", "own_style": True,
        "search": "short drama episodes, animated drama series",
        "style": "cinematic 3D animated drama, expressive faces, strong side light",
        "idea": "One episode of a drama about a secret, a betrayal, a wrong put right. The people want opposite things. It has its own small answer and "
                "opens a bigger question.",
        "write": "Start in the middle of the quarrel or the discovery. Short sharp lines, faces near. Something is settled in this episode; the last clip opens the "
                 "next question on a face or a thing in a hand. No beating, no blood, nobody is humiliated for fun."},
    "legend": {
        "group": "Kể chuyện", "label": "Truyền thuyết giấy cắt", "note": "Truyện cổ, tích xưa bằng giấy cắt nhiều lớp trên nền bản đồ cổ. Mỗi đoạn gói 4-5 cảnh nhanh.",
        "voice": "narrator", "own_style": False, "shots": True, "count": 3,
        "search": "folk tale and legend animations, history in paper cut style",
        "style": "layered paper-cut collage, hand-cut edges with soft drop shadows between the layers, on an aged parchment map with faint grid lines, a compass rose and "
                 "small sailing ships; muted ochre, teal, brick red and cream",
        "idea": "A legend, a folk tale or a scene of old history whose turns can be seen as pictures: a banishment, a voyage, a gift, a return. Tell it as it is "
                "handed down; say it is a legend. Where versions differ, take the best known.",
        "write": "The whole legend from the wrong done to the reward, each clip one part of it. In every clip the beats are 4 or 5 quick scenes of about 2 to 2.5 seconds, each a "
                 "NEW picture of the story with one big thing that moves (a boat slides over paper waves, a seed drops and a vine unfolds, a sail rises), and says how it turns into "
                 "the next: a layer slides away, a page folds, the camera flies along the map. People are big paper puppets jointed at the arms, their feelings plain in face and hand. "
                 "places: the map with the lands of the tale as paper islands and palaces. Clothes, houses and boats of that country and time. continues is false.",
        "sheet": "Paper-cut puppet of one person: {look}. Whole figure from head to feet, standing, facing the camera, layered coloured paper with cut edges and small shadows, plain "
                 "cream background. One figure only, no text, no logo.",
        "place": "{look}. Vertical 9:16 layered paper-cut picture on an aged parchment map, seen from a little above, open room in the middle. Nobody in the picture, no text, no logo."},
    "horror": {
        "group": "Kể chuyện", "label": "Truyện ma", "note": "Chuyện rợn người kiểu dân gian hoặc đời thường, sợ vì không khí chứ không máu me.", "voice": "narrator",
        "own_style": True, "search": "ghost stories, animated horror stories",
        "style": "simple 2D animation with few lines, people with big round eyes, dark background, moonlight and one small lamp, mist, deep shadows but the people clearly seen",
        "idea": "An uncanny thing in an ordinary place, a rule that must not be broken, a detail that is wrong. No blood, no gore, no child in danger, no real case.",
        "write": "Clip 1: the detail that is wrong. The dread grows by what is nearly seen: a sound, a shadow, a door. The last clip shows what it was, and that it is not "
                 "over. In every clip something can be clearly seen: dark, never black."},
    "pets": {
        "group": "Vui, dễ thương", "label": "Thú cưng như người", "note": "Mèo, chó làm việc nhà, nấu ăn, đi làm. Dễ xem, không cần lời.", "voice": "none", "own_style": False,
        "search": "ai cat stories, funny cats doing human things",
        "style": "photorealistic 3D render, soft real fur, big expressive eyes, warm cosy light",
        "idea": "A cat, a dog or a family of them lives like people: cooks, minds a shop, goes to work, helps an old neighbour. Kind and funny. Never an animal hurt, "
                "abandoned, crying in danger or rescued: YouTube does not pay for those.",
        "write": "people: the animals (breed, fur, markings, eyes, what each wears), walking and using their paws like hands. One small wish or trouble, tried twice, solved in an "
                 "unexpected sweet way. All is told by faces and gestures.",
        "sheet": "Character sheet of one animal character: {look}. Whole body from head to paws, standing, facing the camera, plain white background, even light. One animal "
                 "only, no human, no text, no logo."},
    "baby": {
        "group": "Vui, dễ thương", "label": "Em bé tinh nghịch", "note": "Em bé hoạt hình làm việc người lớn hoặc cãi lý ngây thơ. Hài nhẹ.", "voice": "talk", "own_style": False,
        "search": "funny ai baby videos, cute talking baby",
        "style": "3D animated family film look, round soft shapes, big bright eyes, clean pastel light (clearly animated, never like a real child)",
        "idea": "A cartoon baby or toddler takes a grown-up thing very seriously: runs a shop, scolds dad, gives a report. The joke is in the logic. Always safe, fully dressed, "
                "a grown-up near; never water, heights, fire, choking food, crying in fear.",
        "write": "One situation, the baby sure of being right, the grown-up losing the argument. Short lines with a child's logic; the last line tops it."},
    "words": {
        "group": "Vui, dễ thương", "label": "Học từ cho bé", "note": "Trái cây, con vật, màu sắc lần lượt đi ra, chữ 3D bật lên, đọc tên. Đăng YouTube ở chế độ dành cho trẻ em.",
        "voice": "none", "own_style": False, "shots": True, "sings": True, "kids": True, "count": 6,
        "search": "learn english words for kids, fruits and animals names for toddlers",
        "style": "3D animated video for toddlers, glossy soft shapes, huge sparkling eyes, small smile, tiny arms and shoes, one plain pastel background without a horizon, soft "
                 "studio light",
        "idea": "One small set of English words a toddler knows by sight (farm animals, fruits, colours, shapes, things that go), 3 words a clip. The set is right and "
                "complete enough to be useful; no brand, no known cartoon character.",
        "write": "Every clip: the camera never moves; 3 characters come one after another. Each walks in from one side, stops in the middle facing us, its English name pops up "
                 "above its head in big puffy 3D capital letters of its own colour while a bright friendly voice says the word once, it does one happy hop, walks out on the "
                 "other side as the next comes in. In every beat write the word exactly as it is spelled, in capitals. Describe each character fully in its beat (people is empty). "
                 "The same background colour in all clips. sound: the voice saying the words, soft steps, a small chime.",
        },
    "mindset": {
        "group": "Tò mò, suy ngẫm", "label": "Người que ý nghĩa", "note": "Người que kể một bài học bằng hình ảnh ẩn dụ, ví dụ kỷ luật đấu với hứng thú.", "voice": "narrator",
        "own_style": False, "search": "stickman motivation, life lessons animation",
        "style": "minimal 2D animation, simple stick figures, black and white only, one single glowing yellow point that carries the meaning, clean thick lines",
        "idea": "One truth about effort, time, money habits or people, shown as a contest or a picture anybody understands without words (two figures digging, one of them "
                "every day). Not a saying read aloud.",
        "write": "people: the stick figures, told apart by one coloured thing each. The same task is seen getting on over time, the lead changes, the end proves the point by what "
                 "happens and not by telling it. No financial or medical advice.",
        "sheet": "Model sheet of one simple stick figure: {look}. Whole figure standing, facing the camera, plain white background. One figure only, no text, no logo."},
    "whatif": {
        "group": "Tò mò, suy ngẫm", "label": "Nếu như...", "note": "Đổi một điều trong đời thường rồi đẩy hậu quả lên dần.", "voice": "narrator", "own_style": False,
        "search": "what if animations, what would happen if",
        "style": "clean 2D cartoon, bold outlines, bright flat colours with soft shading",
        "idea": "One rule of the world changes (you hear every lie, it rains for a thousand years, you are as small as an ant). It is fun at once, then it has a price.",
        "write": "Clip 1 shows the change at work. Each clip a bigger consequence that follows from the one before; the last one turns the wish on its head. Speak to the viewer as "
                 "'you'. When real science is told, only what is well established."},
    "inside": {
        "group": "Tò mò, suy ngẫm", "label": "Bên trong 3D", "note": "Đi vào bên trong cơ thể, máy móc, đồ ăn để xem chuyện gì xảy ra.", "voice": "narrator", "own_style": False,
        "search": "what happens inside your body when you eat, 3d inside animation",
        "style": "polished 3D scientific animation, see-through surfaces, glowing details, dark clean background",
        "idea": "Follow one thing on its way through a place nobody can see: a noodle through the body, water through a coffee machine, a key inside a lock; or somebody eats or drinks a thing and we see at once what it does in there. Only what is widely "
                "taught; no diagnosis, no cure, no diet advice.",
        "write": "Clip 1 from the outside, then in. One station a clip, in the true order, each with one plain fact and one everyday comparison. The last clip comes out again with "
                 "the most surprising fact. people may be empty.",
        "place": "{look}. Vertical 9:16 picture, seen from the inside with depth, clean and clear. No people, no text, no labels, no logo."},
    "cook": {
        "group": "Đã mắt", "label": "Nấu ăn bình yên", "note": "Bếp quê, mưa rơi, nấu một món từ đầu đến cuối, nghe tiếng bếp. Hợp kênh làng quê.", "voice": "none", "own_style": True,
        "search": "rainy day village cooking, cosy village cooking animation",
        "style": "soft hand-painted countryside animation, warm fire light, rain and green outside",
        "idea": "One simple dish of the countryside made in a warm kitchen while it rains or the evening falls: comfort, smell, somebody waited for.",
        "write": "One dish in its true order: picking, washing, cutting, the fire, the pot, the bowl; the dish looks the way that step really looks. Mostly near and from straight above the pot or the board, one ingredient dropped in at a time, few wide views. The last clip is the first "
                 "spoon, or the person it was cooked for coming home. sound: rain, knife, fire, bubbling, near and clear."},
    "build": {
        "group": "Đã mắt", "label": "Lột xác", "note": "Đồ cũ nát hoặc nhà hoang được làm mới từng bước, cuối cùng khoe thành quả.", "voice": "none", "own_style": False,
        "search": "abandoned house renovation timelapse, restoration satisfying",
        "style": "photorealistic time-lapse film, fixed tripod view, natural light passing",
        "idea": "Something ruined (a rusty tool, a well, a hut, an old bicycle) becomes beautiful again in clear steps. The first look must be truly bad.",
        "write": "The same fixed view in every clip, so the change is seen; every clip starts from how the one before left it (continues is true where the rule of three allows). "
                 "Cleaning, repairing, painting, furnishing in the true order; the reveal at the end, with the first look beside it in the viewer's mind. people: one or two workers."},
    "rescue": {
        "group": "Đã mắt", "label": "Bàn tay khổng lồ", "note": "Làng tí hon gặp nạn (đập vỡ, ruộng nứt), bàn tay người thật thò vào sửa, dân mini reo mừng.", "voice": "none",
        "own_style": False, "count": 3, "search": "giant hand saves tiny village, miniature rescue satisfying",
        "style": "photorealistic miniature diorama, macro lens, real water, soil and tools, one real human hand of true size",
        "idea": "A tiny village has a trouble one big hand can put right with a real tool: a cracked dam, a dry field, a fallen bridge, a flooded lane. Danger to things, not to "
                "bodies: nobody drowns or is hurt.",
        "write": "Clip 1: the trouble already happening, the tiny people waving. Then the hand comes in with one real tool and does the job step by step, close (drill, pour, glue, press). "
                 "Last clip: it works again, everybody cheers, the hand waves or taps them gently. In every beat say how small the houses and people are beside the hand. people: at most "
                 "two of the villagers; the hand is described in the beats.",
        "sheet": "Reference picture of one tiny realistic villager figurine: {look}. Full body, standing, facing the camera, plain white background, even light. One figurine only, no "
                 "text, no logo.",
        "place": "{look}. Vertical 9:16 macro picture of a miniature diorama from a little above, shallow depth of field. No people, no hand, no text, no logo."},
    "miniature": {
        "group": "Đã mắt", "label": "Tay người xây nhà mini", "note": "Không có thợ tí hon: đôi tay thật đặt gạch, đổ sàn, lợp mái, xong một căn nhà mini.", "voice": "none",
        "own_style": False, "shots": True, "count": 3, "search": "mini house building real bricks hand made satisfying",
        "style": "photorealistic macro video of hands building a real miniature, daylight, true brick, cement and wood",
        "idea": "Two hands build one small real thing from nothing: a village house, a well, a bridge, a kitchen, a cow shed. The style of building belongs to the channel's country.",
        "write": "One step a scene in the true order of building (ground, footing, wall, frame, roof, plaster, paint, plants), about 2 seconds each, every scene one step further than the "
                 "last. Only hands and tools are seen. The last scene: the finished thing with a light on or water running. people is empty.",
        "place": "{look}. Vertical 9:16 macro picture of an outdoor work spot from a little above, empty ground in the middle. No people, no hands, no text, no logo."},
    "grow": {
        "group": "Đã mắt", "label": "Vòng đời cây quả", "note": "Máy quay đứng yên: hạt nứt mầm, ra lá, ra hoa, quả xanh rồi chín. Hợp kênh quê, nông sản.", "voice": "none",
        "own_style": False, "shots": True, "count": 2, "search": "seed to fruit time lapse, plant growing timelapse",
        "style": "photorealistic macro time-lapse, one fixed camera, dark rich soil, soft moving daylight, drops of water",
        "idea": "One plant people know from its fruit but not from its flower (peanut, pineapple, lotus, dragon fruit, rice): the surprise is how it really grows.",
        "write": "The camera never moves. One stage a scene, about 1.5 to 2 seconds, in the plant's TRUE order and shapes: seed cracks, root, sprout, leaves, bud, flower, small green fruit, "
                 "ripe fruit; the last scene cuts or opens it. Get the botany right (a peanut flowers above the ground and fruits below it). people is empty.",
        "place": "{look}. Vertical 9:16 picture, a cut through the soil in the lower half, open air above, very near. Nothing planted yet, no people, no text, no logo."},
    "wool": {
        "group": "Đã mắt", "label": "Thế giới bằng len", "note": "Bếp, tay, chảo, món ăn đều bằng len móc hoặc một chất liệu lạ, nấu đủ các bước.", "voice": "none", "own_style": False,
        "shots": True, "count": 2, "search": "crochet cooking stop motion, wool food asmr",
        "style": "stop-motion look, everything made of knitted and crocheted wool with visible stitches, soft window light",
        "idea": "One everyday job done in a world made of one single stuff (wool, felt, paper, clay): frying an egg, washing dishes, making noodles. Even fire, water and steam are made of it.",
        "write": "One step a scene, about 1.5 to 2 seconds, near and from above; in every beat say what the thing, the hand and the liquid are made of. sound: the REAL sound of the "
                 "job (sizzle, crack, pour). people is empty, or one doll of the same stuff.",
        "place": "{look}. Everything in it is made of wool with visible stitches. Vertical 9:16 picture from a little above. No people, no text, no logo."},
    "window": {
        "group": "Mơ màng, kỳ ảo", "label": "Ngoài cửa sổ tàu", "note": "Góc khách ngồi trong toa tàu, bên ngoài đổi từ đồng cỏ sang đáy biển rồi thành phố lạ.", "voice": "none", "own_style": False,
        "count": 3, "search": "train window dream view, magical train ride",
        "style": "photorealistic cinematic view from a passenger's seat, soft inside light, reflections on the glass, wide wonder outside",
        "idea": "One calm ride whose outside becomes impossible: fields, then the sea floor with whales passing, then a city in the clouds. The seat, the cup, the curtain never change.",
        "write": "The same seat and window in every clip; only the outside changes, and always through something natural (a tunnel, fog, a wave over the glass). One wonder a clip, slow. "
                 "sound: rails, soft hum, what is outside heard through glass. people is empty or one traveller seen from behind.",
        "place": "{look}. Vertical 9:16 picture from the passenger's seat toward the window. Nobody in the picture, no text, no logo."},
    "ride": {
        "group": "Mơ màng, kỳ ảo", "label": "Tôi đang lái", "note": "Nhìn qua tay lái xe máy, thuyền, xe trâu đi qua cảnh kỳ vĩ. Một cú máy liền.", "voice": "none", "own_style": False, "count": 2,
        "search": "pov motorcycle ride beautiful road", "style": "photorealistic first-person view, wide lens, real light and wind, no cuts",
        "idea": "The viewer's own hands on the bars, oars or reins, going through one breathtaking place: a sea of clouds, a flooded forest, terraces at harvest. One surprise ahead.",
        "write": "One long unbroken ride: the hands and the bars stay at the bottom of the picture all the time, the road goes on from clip to clip (continues is true where the rule allows). "
                 "Something appears small and far, grows, and is passed very near. Speed is safe, the road is empty of people. people is empty.",
        "place": "{look}. Vertical 9:16 first-person picture over the handlebar or the bow, the way ahead open. No other people, no text, no logo."},
    "wonder": {
        "group": "Mơ màng, kỳ ảo", "label": "Điều lạ trên tay", "note": "Bàn tay hứng một điều không thể: đám mây trong túi ni lông, mặt trăng trong gáo nước.", "voice": "none", "own_style": False,
        "count": 1, "search": "impossible things in hand, holding a cloud",
        "style": "photorealistic phone video held in one hand, natural light, slight hand shake, everything looks truly filmed",
        "idea": "One impossible small thing met with bare hands in a plain real place: a cloud caught in a plastic bag, the moon lifted out of a bucket, rain that falls only on the palm. "
                "Clearly a dream or a play: never a false disaster, animal, person or news.",
        "write": "One unbroken shot from the holder's eyes: the thing is found, touched, it answers the touch in a way that feels true (weight, wet, light on the fingers), then goes. "
                 "people is empty; the hands are described in the beats.",
        "place": "{look}. Vertical 9:16 picture from eye height, as a phone would film it. Nobody in the picture, no text, no logo."},
    "elder": {
        "group": "Vui, dễ thương", "label": "Ông bà phi thường", "note": "Cụ bà nhảy sào, cụ ông trượt ván: đám đông ngỡ ngàng rồi vỡ oà.", "voice": "none", "own_style": False, "shots": True, "count": 1,
        "search": "grandma amazing sport, old man surprises everyone",
        "style": "3D animated family film look, warm sunny light, big lively faces (clearly animated)",
        "idea": "An old woman or man everybody smiles at does something nobody expects, beautifully: a pole vault, a drum solo, a bicycle trick. The joy is theirs; nobody mocks them, "
                "nobody falls or is hurt.",
        "write": "Quick scenes: the young ones look and nudge each other; the elder sets the stick down; run-up; the leap at its highest, held a moment; landing; the whole yard "
                 "roars; the last cut, a small calm smile or a wink straight at us."},
    "morph": {
        "group": "Đã mắt", "label": "Đồ vật biến hình", "note": "Chiếc vali mở ra thành xe máy, hộp gỗ mở ra thành căn bếp.", "voice": "none", "own_style": False, "count": 1,
        "search": "transforming suitcase, amazing folding invention",
        "style": "photorealistic studio film, clean background, real metal and wood, crisp mechanical detail",
        "idea": "A plain thing unfolds, part by part, into a useful bigger one (a suitcase into a scooter, a stool into a boat). An invention for fun, not for sale: never say it can be bought.",
        "write": "One unbroken shot: one hand presses or pulls one thing, then every part folds out in an order the eye can follow, nothing appears from nowhere; it locks, and it is used "
                 "for a second. sound: clicks, springs, a last solid clunk. people is empty or one pair of hands."},
    "compare": {
        "group": "Hữu ích, bán hàng", "label": "Chỉ tay so sánh", "note": "Nhân vật cầm que chỉ hai ảnh A và B phía trên, giải thích khác nhau thế nào.", "voice": "narrator", "own_style": False, "count": 4,
        "search": "which one is better comparison, right vs wrong",
        "style": "clean 2D cartoon on one plain pastel background, bold outlines, two framed pictures side by side in the upper half",
        "idea": "Two things people mix up or choose between, put side by side (ripe or not, cotton or polyester, right or wrong way). Only differences anybody can see or that are well "
                "known; no health advice, no attack on a brand.",
        "write": "In every clip: the same small guide stands at the bottom and points with a stick at A, then at B, in the two frames above. One difference a clip. The first clip shows "
                 "both and asks which; the last one answers. Say in the beats exactly what each frame shows."},
    "outfit": {
        "group": "Hữu ích, bán hàng", "label": "Phối đồ hai người", "note": "Hai cô trước tủ trắng thử từng bộ, chỉ mẹo phối. Hợp Tủ Đồ Xinh.", "voice": "narrator", "own_style": False, "shots": True, "count": 4,
        "search": "phối đồ công sở, outfit ideas what to wear",
        "style": "photorealistic bright room with a white wardrobe, soft daylight, full-length view, tidy modest everyday clothes",
        "idea": "One dressing question many women have (short legs, office on Monday, one shirt three ways), answered by two grown women of different build trying it on.",
        "write": "Both women are adults and fully, modestly dressed in every scene; a change of clothes happens by a cut or a spin, never shown. Each scene one outfit, "
                 "head to shoes, about 2 to 3 seconds; what changed is said in the narration. people: the two women; their first outfit in look, the others in the beats with every "
                 "garment and colour."},
    "babytalk": {
        "group": "Vui, dễ thương", "label": "Hai bé nói tiếng Anh", "note": "Hai em bé hoạt hình trò chuyện câu ngắn, học tiếng Anh giao tiếp.", "voice": "none", "own_style": False, "sings": True, "kids": True, "count": 4,
        "search": "english conversation for kids, babies talking english",
        "style": "3D animated film for toddlers, two chubby cartoon children with big eyes, pastel room (clearly animated, never like real children)",
        "idea": "One tiny daily talk a beginner can use today: sharing a snack, saying sorry, asking for help. Simple right English, 3 to 5 words a sentence.",
        "write": "Each clip two short sentences: one child asks, the other answers; write in the beats who says what, word for word, and the sentence as it stands at the bottom in big clear "
                 "letters. The same sentence comes back in the last clip in a funny way. Safe, dressed, happy. sound: the two bright child voices, room noise."},
    "mannequin": {
        "group": "Tò mò, suy ngẫm", "label": "Tái hiện bằng ma-nơ-canh", "note": "Người nhựa một màu đóng lại một chuyện có thật hoặc tình huống khó. Không vẽ mặt ai.", "voice": "narrator", "own_style": False, "count": 6,
        "search": "3d mannequin documentary reenactment",
        "style": "clean 3D render, plain faceless mannequins each of one flat colour, white empty studio floor, soft shadows, a few simple props",
        "idea": "How something happened or works among people, told without any face: an escape, a famous trick, a rescue, a mistake at work. Well-known facts only, no living private "
                "person named, no gore.",
        "write": "people: the mannequins, told apart by colour alone and called by their role. Each clip one move of the story, seen from an angle that makes who is where plain; a prop "
                 "or two, nothing else. The narration keeps to what is established and says when it is not certain.",
        "sheet": "Model sheet of one faceless mannequin: {look}. Whole figure standing, smooth plastic of one colour, no face, no hair, plain white background. One figure only, no text, "
                 "no logo."},
    "nature": {
        "group": "Tò mò, suy ngẫm", "label": "Đại dương, muông thú", "note": "Một câu hỏi lạ về loài vật, ví dụ cá voi ngủ thế nào, rồi lời giải.", "voice": "narrator", "own_style": False, "count": 5,
        "search": "ocean animals facts, is this whale sleeping",
        "style": "photorealistic nature film, true animal shapes and sizes, deep blue water light",
        "idea": "A strange true sight of nature that looks like something else (whales asleep standing up), asked as a question and explained. Well-established facts only. Not a rescue, not "
                "an animal in pain or fear.",
        "write": "Clip 1: the strange sight and the question. Then the wrong guess, the real reason in two plain steps, and one fact to tell a friend. The narration says once that the "
                 "pictures are drawn by AI. Animals have the right number of limbs and move as they really do. people is empty."},
}


def of(kind: str) -> tuple[str, dict]:
    """The kind asked for, or the story."""
    k = kind if kind in KINDS else "story"
    return k, {"style": "", "sheet": SHEET, "place": PLACE, "product": False, "shots": False, "cast": 2, "sings": False, "kids": False, "count": 6, **KINDS[k]}


def listing() -> list[dict]:
    """For the page's menu."""
    return [{"key": k, "group": x["group"], "label": x["label"], "note": x["note"], "voice": x["voice"], "product": bool(x.get("product")), "count": x.get("count", 6)} for k, x in KINDS.items()]
