"""The kinds of Short the "Tạo Short" page makes (app/shortmaker.py), each with its own recipe.

The owner, 2026-12-22: the channel he learned from teaches many kinds - "có loại thì dùng ảnh sản phẩm rồi cho nhân vật dùng,
có loại thì short mô hình tí hon, có loại thì short gia đình, có loại thì gắn mặt". One recipe for all wrote a village story
whatever was asked. A new kind is one more entry here, nothing else.

The list was chosen from YouTube's own Shorts search of the last 90 days (2026-12-22, 22 kinds) and its rules on what earns
(support.google.com/youtube/answer/1311392). Left out on purpose: animals in distress and their rescue, and AI doctors or money
advisers (not paid for); glass-cutting ASMR, history vlogs, outfit changes, old photos coming alive (hardly watched in that search).


group, label, note   what the page says (Vietnamese)
voice         who is heard unless the owner chooses: narrator | talk (the people speak) | none (only the sounds)
own_style     the channel's drawing style and people belong to this kind; `style` says how it looks without them
search        what this kind is called when looking for Shorts of it
idea, write   what makes this kind work, for whoever finds the idea and whoever writes it
sheet, place  the words around a character's and a place's picture prompt
product       the owner gives photos of a product that must stay itself"""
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
                 "shows it changed. people: the tiny workers (figurines about 2 cm tall with helmets and work clothes, each of one look). places: the giant "
                 "object on its table, seen from very near. In every beat say how small the workers are beside the object. sound: close, crisp noises of the "
                 "material (cutting, brushing, pouring).",
        "sheet": "Reference picture of one tiny realistic figurine: {look}. Full body from head to shoes, standing, facing the camera, plain white "
                 "background, even light. One figurine only, no text, no logo.",
        "place": "{look}. Vertical 9:16 macro picture from very near, shallow depth of field, the object fills the frame. No people, no text, no logo."},
    "family": {
        "group": "Kể chuyện", "label": "Gia đình", "note": "Tình huống trong nhà ai cũng từng gặp: vợ chồng, bố mẹ con cái, ông bà. Nhân vật tự nói.", "voice": "talk", "own_style": False,
        "search": "funny or touching everyday family situations, husband and wife, parents and children",
        "style": "warm 3D animated family film look, soft rounded shapes, big expressive eyes, cosy home light",
        "idea": "A moment every family knows, seen from a funny or touching side: a misunderstanding, a small lie found out, a kindness done in secret. "
                "Nobody is humiliated or hit; children are never frightened or in danger.",
        "write": "A little scene played by the family: short everyday lines, a look or a silence before the turn, the laugh or the lump in the throat in the "
                 "last clip. At most one or two short lines a clip, said by one person."},
    "faces": {
        "group": "Vui, dễ thương", "label": "Đồ vật có mặt", "note": "Trái cây, đồ dùng, con vật có mắt miệng tự nói chuyện: than thở, cãi nhau, mách mẹo.", "voice": "talk", "own_style": False,
        "search": "talking fruits, talking food and objects with faces",
        "style": "photorealistic 3D render, real textures, big glossy eyes and a small lively mouth on the object, soft kitchen light",
        "idea": "Things that have a face and an opinion: a fruit left at the back of the fridge, a sponge tired of the pan, two kitchen tools quarrelling. "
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
        "write": "Clip 1: the trouble, close and ugly. Then one step a clip, hands doing it, what is used clearly seen; the last clip shows before and after. "
                 "The words say what to take, how much and how long. people: the person whose hands are seen."},
    "drama": {
        "group": "Kể chuyện", "label": "Phim ngắn nhiều tập", "note": "Một tập kịch tính, dừng đúng lúc gay cấn để người xem chờ tập sau.", "voice": "talk", "own_style": True,
        "search": "short drama episodes, animated drama series",
        "style": "cinematic 3D animated drama, expressive faces, strong side light",
        "idea": "One episode of a drama about a secret, a betrayal, a wrong put right. The people want opposite things. It has its own small answer and "
                "opens a bigger question.",
        "write": "Start in the middle of the quarrel or the discovery. Short sharp lines, faces near. Something is settled in this episode; the last clip opens the "
                 "next question on a face or a thing in a hand. No beating, no blood, nobody is humiliated for fun."},
    "horror": {
        "group": "Kể chuyện", "label": "Truyện ma", "note": "Chuyện rợn người kiểu dân gian hoặc đời thường, sợ vì không khí chứ không máu me.", "voice": "narrator",
        "own_style": True, "search": "ghost stories, animated horror stories",
        "style": "dark hand-painted animation, moonlight and one small lamp, mist, deep shadows but the people clearly seen",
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
    "mindset": {
        "group": "Tò mò, suy ngẫm", "label": "Người que ý nghĩa", "note": "Người que kể một bài học bằng hình ảnh ẩn dụ, ví dụ kỷ luật đấu với hứng thú.", "voice": "narrator",
        "own_style": False, "search": "stickman motivation, life lessons animation",
        "style": "minimal 2D animation, simple black stick figures on a plain pale background, one accent colour, clean thick lines",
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
        "idea": "Follow one thing on its way through a place nobody can see: a noodle through the body, water through a coffee machine, a key inside a lock. Only what is widely "
                "taught; no diagnosis, no cure, no diet advice.",
        "write": "Clip 1 from the outside, then in. One station a clip, in the true order, each with one plain fact and one everyday comparison. The last clip comes out again with "
                 "the most surprising fact. people may be empty.",
        "place": "{look}. Vertical 9:16 picture, seen from the inside with depth, clean and clear. No people, no text, no labels, no logo."},
    "cook": {
        "group": "Đã mắt", "label": "Nấu ăn bình yên", "note": "Bếp quê, mưa rơi, nấu một món từ đầu đến cuối, nghe tiếng bếp. Hợp kênh làng quê.", "voice": "none", "own_style": True,
        "search": "rainy day village cooking, cosy village cooking animation",
        "style": "soft hand-painted countryside animation, warm fire light, rain and green outside",
        "idea": "One simple dish of the countryside made in a warm kitchen while it rains or the evening falls: comfort, smell, somebody waited for.",
        "write": "One dish in its true order: picking, washing, cutting, the fire, the pot, the bowl; the dish looks the way that step really looks. The last clip is the first "
                 "spoon, or the person it was cooked for coming home. sound: rain, knife, fire, bubbling, near and clear."},
    "build": {
        "group": "Đã mắt", "label": "Lột xác", "note": "Đồ cũ nát hoặc nhà hoang được làm mới từng bước, cuối cùng khoe thành quả.", "voice": "none", "own_style": False,
        "search": "abandoned house renovation timelapse, restoration satisfying",
        "style": "photorealistic time-lapse film, fixed tripod view, natural light passing",
        "idea": "Something ruined (a rusty tool, a well, a hut, an old bicycle) becomes beautiful again in clear steps. The first look must be truly bad.",
        "write": "The same fixed view in every clip, so the change is seen; every clip starts from how the one before left it (continues is true where the rule of three allows). "
                 "Cleaning, repairing, painting, furnishing in the true order; the reveal at the end, with the first look beside it in the viewer's mind. people: one or two workers."},
}


def of(kind: str) -> tuple[str, dict]:
    """The kind asked for, or the story."""
    k = kind if kind in KINDS else "story"
    return k, {"style": "", "sheet": SHEET, "place": PLACE, "product": False, **KINDS[k]}


def listing() -> list[dict]:
    """For the page's menu."""
    return [{"key": k, "group": x["group"], "label": x["label"], "note": x["note"], "voice": x["voice"], "product": bool(x.get("product"))} for k, x in KINDS.items()]
