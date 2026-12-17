# Tập 5 (Rơm Vàng, project 47): clip faults, root causes, code changes — for review

## Where things are
- Episode the owner watched: YouTube private https://youtu.be/yuTD0m-jxEo, file `D:/VideoFactory/flow_tap5/final/Tap5_RomVang.mp4` (10:23).
- Evidence page (each faulty clip, 2 frames of the clip before it, frames of the fault, script lines and who the script places there, the clip itself): http://100.88.44.57:8811 is the review page; **http://100.88.44.57:8812/** is the evidence page. Its source is `scratchpad/evid/build.py`.
- Clips: `D:/VideoFactory/flow_tap5/clips/` (Flow), `h3/` (MiniMax H3 on the 4090), `stills/` (single pictures). The replaced versions are in `clips/_orig/`.
- Prompts: `prompts/` (live), `prompts_before_*` (earlier versions). Rebuilt with the fixed writer (trial): `scratchpad/packtry/prompts/`.
- Code: repo `E:/Kaicode/video_factory`, branch `rent-no-local-models`. The commits for this review are **c16afc2..01945ac**:
  - fb5fdea `sides_words()`: who is on which side of a counter.
  - 1709e6a grey hair is never black beside a black moustache.
  - 01945ac covers four changes:
    - inserts keep the previous shot's place picture;
    - painted crowd people are not described again;
    - crowd specs carry sides;
    - `sides_of()` gives the side data;
    - new `app/flow_check.py` (the clip checker).
  - Tests are in `video_factory/tests/test_flow_pack.py`, 29 pass.

## What went wrong (18 clips to redo, about 127 s, about 380 Flow credits; Flow has 12 credits left until 2027-01-11)
| Clip | Seen | Engine |
|---|---|---|
| s003 | the telephone insert is on a window ledge over open fields, not the stall's counter | Flow |
| s004 | a stranger (young woman), 2 tables, 2 telephones, Bà Tư in front of the counter | Flow |
| s011 | Cường with black hair (shot 1 from behind, shot 2 a young black-haired man), a second table | Flow |
| s016 | Bà Tư missing, a beret man sitting at the counter on the camera's side | H3 |
| s020 | camera behind the counter: Cường and a villager on Bà Tư's side of it | Flow |
| s038 | Bà Tư out in front of the counter with the customers | Flow |
| s040 | Bà Sửu phoning in a village street (houses, power pole), the stall gone | Flow |
| s056 | Bà Sửu inside the stall at the phone, Bà Tư missing | H3 |
| s058 | at the end, Bà Sửu stands inside the counter like the keeper | Flow |
| s060 | Bà Sửu suddenly much older, houses behind her instead of the stall | Flow |
| s064 | Cường in a tan shirt; the script and the shot before have the white shirt | Flow |
| s066 | Cường with black hair, grey shirt, on a road at dusk (a still picture) | Klein still |
| s079 | Cường inside the counter beside Bà Tư; an evening scene drawn in bright daylight | H3 |
| s081 | Cường inside the counter beside Bà Tư | H3 |
| s141 | two Bà Tư | Flow + crowd plate |
| s158 | Bà Sửu stands inside the stall | Flow |
| s171 | Bà Tư missing, a maroon stranger inside the counter, a 2nd telephone on a post | H3 |
| s001 | (owner accepted the old black-hair version) | Flow |

## Root causes as I traced them
1. **Positions live only in words, and each clip is drawn alone.** The place picture is an empty set. The words are in frame terms ("right edge, seen from behind"), and those flip when the staging puts the camera on the other side. Nothing visual carries blocking from one clip to the next.
2. **The writer never said which side of the counter anyone was on.** From behind the counter, over a customer's shoulder ("rule a"), Flow puts that customer on the keeper's side. This is fixed in words (fb5fdea) but **not yet tested on Flow** because the credits ran out.
3. **Flow takes only 2 Characters.** Everyone else is words, so Flow adds or drops people freely. "Only these N people appear" is ignored. The crowd plates that paint the others in were then *also* described in words, which doubled Bà Tư in s141 (fixed in 01945ac).
4. **The staging picks a different view plate for an insert** (s003: "looking west"), and nothing keeps consecutive shots at the same place and time on one picture (fixed for inserts only).
5. **The H3 clips (s016, s056, s079, s081, s171) came from my scratch scripts, not from flow_pack.** Their start pictures were the storyboard's image_prompt drawn on the 4090, with daylight plates and no side rule. None of the fixes cover that path.
6. **Unexplained Flow drift:** s064's shirt and s060's aged face, even though the reference and the words are right. I have no fix.
7. **No check before assembly.** I assembled and uploaded without looking at every clip against the script. The new `flow_check` is meant to close this.

## The checker (`python -m app.flow_check 47 D:/VideoFactory/flow_tap5 <clip...> [--file clip=path]`)
- It takes two frames per scene and sends them to `llm.ask(role="visual")` with the script's people and their looks (from `out/assets.json`), the side expected for each, the light and the place's landmarks. The comparison against the staging is done in code (`judge()`).
- Run on the old clips:
  - **s004:** stranger, 2 telephones, 2 counters.
  - **s020:** Cường and Người làng 4 on the camera side.
  - **s141:** Bà Tư twice, 2 counters, Hạnh on the wrong side.
  - **s171:** stranger, 2 telephones.
  - **s018 (good):** passed.
  - **s072 (good):** first flagged forearms in an insert as strangers. The brief now excludes hands at the frame edge, but this was not re-run.
- Known limits:
  - For H3 clips the "side" is judged against the staging's camera, which those clips did not follow.
  - Faces are judged only by the description.
  - It does not judge the place for close-ups beyond the landmarks.

## Not done / questions for the reviewer
- **Blocking pictures** (one picture per place and time with everyone painted at their spot, used as the place picture for all clips there) were proposed and not built. s072 and s139, made that way, came out right. Is that the better primary fix than words?
- `crowd_4090.py`/`crowd_space.py` (scratch) do not yet read the spec's new `"sides"`.
- No Flow test of the word fixes yet. The owner offered 50 credits on a Mac Chrome (a different account, which has none of the uploaded Characters or Scenes). The plan was s020 (about 21 credits) and s004 (about 15).
- Should H3 on the 4090 remain a fallback at all, given points 5 and 6?
- `same_place_before` covers inserts only. Should every close shot at the same place and time also keep the previous clip's picture?

---

# Faults met while MAKING Tập 5 (2026-12-10 → 12-12), not only in the final clips

The sources are the owner's messages in the session and my replies at the time. Status codes:
- **code**: fixed in the app, with the commit.
- **data**: fixed only in this episode's files.
- **open**: not fixed.
- **dropped**: the route was abandoned.

## A. Director / script data (step that writes the storyboard)
| # | Fault the owner saw | Root cause as traced | Status |
|---|---|---|---|
| A1 | "Cường", "Cường (áo may ô)", "Cường (áo trắng)" confused the voice step | Characters have no id. An outfit variant is a new name. | code 12-10; still bit Flow later (A1→F6) |
| A2 | Bà Tư drawn with a brown scarf and brown blouse, unlike the channel sheet (checked scarf, purple blouse) | The 3D/draw step took the description from the script, not the channel cast. The check was told to ignore clothes. | code 12-10 (f5048b1 and around) |
| A3 | People missing in cut-out scenes | The director adds unnamed extras (e.g. "man in the queue") that have no sheet | code e917b83 (villager pool). The pool pictures then had backgrounds stuck to them (owner 12-11 03:59), fixed 4deca84 |
| A4 | Too many people per scene for Flow (2 Characters max) | Director writes crowd scenes freely | owner rule: director writes fewer crowd scenes or other angles. Is it in the director prompt? **open** |
| A5 | Floor plans: veranda pillar with no roof, short counter | Director's floor-plan step | code 7207402 |

## B. Cut-out / 3D route (12-10, dropped 12-10 23:59 by the owner)
- Bà Tư cut straight across the chest; Cường's body cut over the telephone. Cause: the 3D counter used as the mask did not match the painted plate. Fixed by fc180f2 (plate depth).
- People "stood like statues". Cause: only 3 bones, sway on an axis invisible for a flat cut-out, 1–1.5°. Fixed by 6f42347.
- Bà Tư drifted to the corner of the counter and looked glued to it.
- Cường answered the phone without holding it.
- Faces were not like the sheets (MPFB default body).
- Bà Tư and Bà Sửu lip sync did not run: small faces in wide shots. Fixed by 095d648.
- The 4090 app hung twice. Peer job store lock and nvidia-smi fixed by 69c6b24 and aff819a.
- **dropped:** the owner moved to video models.

## C. Characters and style
- **My mistake:** I re-drew the characters on a paid API instead of the free 4090 (owner 12-11 00:28).
- Characters are not in one drawing style (Thảo and Bà Tư look "3D"). The owner deferred this to the next episode, with Bà Sửu and Hạnh as the standard. **open**
- Flow Character Cường had one front, full-body picture only. Flow guessed the back and close views and drew black hair. The description said "salt-and-pepper". code 1fb87db, 1709e6a. It still happened in s011 and s066, so **open** (Flow "body" references: asked, not done).

## D. Dreamina / Seedance (12-11 morning, moved to Flow)
- The clip spoke Chinese. Lip sync broke after the ElevenLabs voice was laid over. Fix: ElevenLabs as the audio reference (6c5699e).
- Cường's face was too harsh, "like scolding". **My mistake:** I hand-wrote the prompt instead of using the director's acting notes (16cfa0f).
- Dreamina Free cannot buy Seedance, so about 1 clip a day. Moved to Google Flow.

## E. Place pictures
- **My mistake:** a shallow review. 5 plates broke the story's fixed facts: an anime style, no banyan tree, flooded fields, mountains, an asphalt road (owner 12-11 05:28). Rejected and redrawn.
- The clip list showed a stale local thumbnail (030). The list now reads the uploaded plate. **data**
- Two adjacent clips in the same room differ (s053 has a barred window and a lamp on a shelf; s055 has a picture frame and a lamp on a table). One plate per view, not per room-and-time. **open** (see "blocking pictures")

## F. Flow production
| # | Fault | Cause | Status |
|---|---|---|---|
| F1 | "1991" read as "một nghìn" | Digits given to a model that speaks | code 6c5699e (spoken_vi) |
| F2 | The queue behind Cường missing in the first clips | **My mistake:** a hand-written prompt said "only 2 people" | code 16cfa0f (plan from storyboard) |
| F3 | Cường mouthed the narrator's line | "Nobody on screen speaks" was too general | code df687ae |
| F4 | Credit cap too tight, clips rejected | cap = 3 credits × s | code: +20% (owner rule) |
| F5 | Test batch made clips 2 and 3 before clip 1 | my choice of test | n/a |
| F6 | s040, s043, s049 got Cường áo trắng instead of the army shirt | Flow's @-name picker matched a prefix (`lang_rom_char_cuong` → `..._ao_trang`); the same for `tvl_up_lane` → `_v2` | code (asset names) + redone (data) |
| F7 | s005: the caller with black hair, Bà Tư in Bà Sửu's blouse | 2-Character limit plus a painted villager who looked like a Character | code 662365d; s005 moved to H3 |
| F8 | s005 sent to Flow twice | the collector missed a finished clip pushed down the grid; resend | fixed in gen_many (scratch tool, not the app) |
| F9 | Extra telephone (s009, s031, h56_2) | "one copy of each thing" ignored; plate already had a phone | eba1269 words. The data was patched by pasting a cleaned region over the frames. Root cause **open** |
| F10 | A house shrinks or vanishes mid-clip (owner 12-11 14:43) | not traced to a fix | **open** |
| F11 | s088 day → night inside one clip | each shot took its own light | code b343708 |
| F12 | s088 a person on one side, the telephone on the other, no ring | staging/handle | code 8a81db7. The ring was added in assembly |
| F13 | One scene split into many short clips | Flow max 10 s per clip; groups made by first scene | by design |
| F14 | Flow image edit down from 23:25, so s070 and s088 were stuck | Flow outage | waited |
| F15 | **My mistake:** I kept Flow drawing stills while clips waited ("Wtf, nãy giờ vẫn ảnh tĩnh") | wrong priority | — |
| F16 | **My mistake:** my probe in the Flow tab broke a running batch; tabs picked by index | — | rule: hands off, tabs by window.name |
| F17 | Out of credits reported as "agent didn't ask the price in 10 min" | Flow silently offers 360p at 7 credits instead | fixed in gen_many (scratch) |
| F18 | People on the wrong side of the counter, doubles, strangers | see the first part of this file | partly code fb5fdea/01945ac, untested |

## G. MiniMax H3 on the 4090
- Wrong shirt after a cut inside one clip. Now one shot per H3 run, from a start frame with everyone drawn.
- H3 invents speech in a wrong voice. Its audio is now dropped and narration is laid over.
- Image plus audio alone cut to an invented scene. AddGuide with a 5-frame clip works (memory h3-audio-guide).
- The extra telephone was baked into the start frame (h56_2).
- 46 min for 7 s at 768p.
- **Built by scratch scripts outside flow_pack:** daylight plates, no side rule, the faults in s016, s056, s079, s081 and s171. **open**

## H. Review, assembly, delivery
- The review page opened the phone keyboard on tap, and the video lagged. Fixed: the note box is hidden, and 480p light copies are served. The phone reaches the tailnet through a Singapore relay.
- **My mistake, the biggest:** I assembled and uploaded the episode without checking every clip against the script and against the clip before it. The owner found the jumbled positions and head counts. `flow_check` is the answer in code. The rule "no assembly before every clip passes" is not yet enforced anywhere. **open**

## Pattern across all of this (for the reviewer)
1. **The same fault kept coming back under a new route.** People were cut or doubled, Cường's hair turned black, extra props appeared, places were wrong. The cause was always that **the model is given words, not a picture, for where people and things are**. Every route that gave it a picture of the blocking worked: the cut-out route for positions, crowd plates for s072 and s139, H3 from a full start frame.
2. **Many fixes were words added to the prompt.** Flow ignores some of them ("only N people", "one telephone").
3. **I made fixes in scratch tools** (gen_many, crowd_4090, the H3 scripts). The app does not have them.
4. **Checks came after the owner looked, not before.**
