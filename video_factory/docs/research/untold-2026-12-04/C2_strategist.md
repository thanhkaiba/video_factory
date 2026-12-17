# C2 — Independent strategist's report: what to do with the English history channel

Written 2026-12-04. I read five files only: `00_context_facts`, `A1_breakouts`, `A2_topics`, `A3_industry` and
`A4_vietnam_edge`. I opened nothing else in the folder and did not use the browser. I made six web checks today; they
are listed at the end.

Three kinds of number appear below. **Measured** means someone read it on YouTube or in creators' Studio data.
**Vendor / modelled** means an estimate published by a company that sells creator tools. **My estimate** means my own
judgement; those are the weakest numbers here and are marked. Money is in US dollars. "Public views" are the counts
YouTube displays. Since 24 August 2026 they include autoplay previews, and for channels under 50,000 subscribers only
about half of them are the "engaged views" that analytics, earnings and the Partner Program use (one third-party
measurement, medium confidence).

## The answer in brief

**Recommendation.** Stop making the channel in its present form and run one capped test instead: twelve videos in four
weeks on a renamed English channel about named people inside settings the world already knows (imperial China, the
Three Kingdoms, Angkor, the Mongol court, Mansa Musa's Mali), about 20 minutes each, three a week, each one visibly
authored, with the same pictures re-voiced in Vietnamese as a second outlet. Read the result on Tuesday 19 January 2027
against thresholds fixed now, and if no video has reached 2,000 public views by then, stop English production and give
the machine back to work that already pays.

**Ranking.**

1. (e) The capped English test, with a Vietnamese re-voice of the same pictures.
2. (c) The same test, English only.
3. (a) Stop.
4. (d) A new Vietnamese-only channel. It moves above (a) only if the owner's own Studio shows about 0.7 USD or more per
   1,000 views on long Vietnamese videos.
5. (b) Continue unchanged.

**The odds, stated plainly (my estimates).** About 1 chance in 4 that the test ends in "double down", about 3 in 10 in
"one more round", about 4 in 10 in "stop". About 1 chance in 15 that the channel pays for its electricity and hardware
wear within a year; for the channel as it is today, under 1 in 100. The test risks at most about 40 USD in electricity
and wear (about 230 USD if all the text is priced at API rates), 120–230 hours of the 4090 and 12–15 hours of the owner's
own time.

---

## 1. The decision frame

### 1.1 What the owner is really choosing between

A video costs about one dollar of electricity, so this is not a decision about spending money. It is a decision about
three things that are scarce: hours on the one RTX 4090 (10–19 per video), the usage limit of the text subscription
(about 12 USD of text per video at API prices), and the owner's own attention, of which the present pipeline uses none.

Those three can go to one of three places.

| Use | What it buys |
|---|---|
| An English video | A ticket in a market where the normal result for a new AI-made history video is under 100 views, but where 1,000 views pay roughly five times what they pay in Vietnamese |
| A Vietnamese video | A ticket in a market where newcomers get thousands of views within weeks, at an assumed 0.25–1.00 USD per 1,000 |
| Nothing for this channel | The hours go back to the channels the owner already runs |

There is a second choice inside the first. YouTube's monetisation text lists as not monetisable "image slideshows,
templated storylines, or scrolling text with minimal or no narrative, commentary, or educational value" and
"AI-generated content made with generic or unoriginal templates giving the impression of mass production". The present
pipeline (one generated still per sentence, synthetic voice, automatic thumbnail, automatic
upload, the same structure every time) reads very close to that list. Views that do not survive the Partner Program
review are worth nothing. So the real alternatives are an authored channel that costs the owner about 40 minutes a
video, or no English channel. A fully automatic English channel is not on the menu.

### 1.2 What one 20-minute video costs

| Item | Figure | Basis |
|---|---|---|
| Machine time | 10–19 hours on the RTX 4090, of which pictures 9–15 | Context file |
| Stills | about 268, so 2.0–3.4 minutes of machine time per still | Computed |
| Electricity | about 0.5–1.6 USD | My assumption: 450–550 W at the wall, 0.12–0.15 USD per kWh |
| Wear on the card | about 0.5–1.9 USD | My assumption: 0.05–0.10 USD per hour under load |
| AI text | about 12 USD at API prices; no extra cash on the subscription, but it uses the limit | Context file |
| Owner's time, for the authored layer proposed in section 4 | 30–45 minutes | My proposal |
| **Cash** | **about 1 USD** | |
| **Cash plus wear** | **about 3 USD** (1.0–3.5) | |
| **Fully loaded, text at API price** | **about 15 USD** (13–15.5) | |

One 4090 has 168 hours a week. At 10–19 hours a video that is 9–17 videos a week if the card did nothing else and
nothing ever failed. I would plan on 3 a week (30–57 hours, 18–34% of the card) and never schedule more than 5.

### 1.3 What a view is worth

Before the channel is in the Partner Program a view pays nothing. Its only value is progress towards the entry bar.

After that:

| Audience | Revenue per 1,000 engaged views (RPM) | Per 1,000 public views (about half to 60% are engaged) | Basis and confidence |
|---|---|---|---|
| English, mostly US, UK, Canada, Australia | 2–5, central 3 | 1.0–3.0, central 1.65 | Measured all-niche median 2.30 (AIR, 300 client channels, medium); modelled median for faceless history between 2 and 3 (Cook Studio, low–medium). I use less than A4's central 3.50 for that reason |
| English, about half rich-country | 1.2–3, central 2 | 0.6–1.8, central 1.1 | My blend of the above with the country tables |
| English, mostly India, South-East Asia, Africa | 0.3–1 | 0.15–0.6 | Country tables (low for any single cell; the 10–20 times gap between rich and poor markets is the stable finding) |
| Vietnamese | 0.25–1.0, central 0.5 | 0.13–0.6, central 0.28 | A4's assumption, not a measurement. The owner's own Studio has the real number |

Two deductions the files do not mention. A creator based in Vietnam has 30% withheld from the part of the earnings that
comes from US viewers once a tax form is on file, and 24% of all earnings if none is (checked today in a secondary
source; the rate shows in AdSense payment settings). And January pays least (measured median RPM 1.56 against 2.35 in
November).

For the arithmetic below I use **1.5 USD per 1,000 public views for English** (range 0.5–3.0; about 1.3 after US
withholding) and **0.3 for Vietnamese** (range 0.13–0.6). One English view is worth about five Vietnamese views, with a
range of two to ten.

### 1.4 What has to be true for the channel to pay for itself

**First the gate.** From 1 February 2027 a new entrant needs 1,000 subscribers and 8,000 qualified watch hours in the
last 365 days (checked today on YouTube's help page). Reaching the present 4,000-hour bar in the eight weeks left would
take a 100,000-view video and 1,000 subscribers almost at once, so 8,000 is the bar to plan for.

Watch hours: 8,000 hours is 480,000 minutes.

| Average view | Engaged views needed | Public views needed (55% engaged) |
|---|---|---|
| 5 minutes | 96,000 | about 175,000 |
| 7 minutes (35% of a 20-minute video) | 68,600 | about 125,000 |
| 9 minutes | 53,300 | about 97,000 |
| 12 minutes (27% of a 45-minute video) | 40,000 | about 73,000 |

Subscribers: across 17 small English channels in the files, one subscriber came per 65–640 public views, median about
one per 200. (Eight of those ratios are measured from total channel views; nine are my lower bounds from partial video
lists.) So 1,000 subscribers is about 200,000 public views, range 65,000–640,000.

**So the gate is roughly 200,000 public views within a year, and subscribers, not hours, are usually what binds.** At
three videos a week that is an average of about 1,300 public views per video. The median video of the new AI-made
channels in the files gets 12–250. A channel made of median videos never arrives: 150 videos at 100 views is 15,000.
The only routes are one video near 200,000, or about ten near 20,000.

**Then the business.** Public views per video needed to cover the video, once monetised:

| Cost covered | English at 1.5 per 1,000 | Vietnamese at 0.3 per 1,000 |
|---|---|---|
| Electricity (1 USD) | about 700 | about 3,300 |
| Electricity and wear (3 USD) | 2,000 | 10,000 |
| Fully loaded (15 USD) | 10,000 | 50,000 |

A year of three a week is 156 videos: 470 USD of electricity and wear (312,000 English public views) or 2,340 USD
fully loaded (1.56 million).

**Five things must all be true.**

1. Hits. About one video in ten above 10,000 public views, or one above 200,000 within the year.
2. Retention. An average view of 6–7 minutes on a 20-minute video. This is an assumption; nothing in the files measures
   how long viewers stay with AI narration.
3. Review. The channel passes the Partner Program review although it is AI-illustrated and AI-voiced.
4. Geography. About half the watch time from the US, UK, Canada and Australia.
5. Durability. The format is not cloned to death within weeks, as happened to the two "entire history" leaders (Ziro's
   median fell from 71K to 4.8K, Ethos's from about 70K to 19.5K, in three to five weeks; measured).

**My odds, as a chain of estimates:** the test ends in "double down" 27%; such a channel reaches the gate within the
year 45%; it passes the review 55%; it then earns more than electricity and wear 85%. Multiplied: about 6%, plus about
1% through the "one more round" path, so roughly 1 in 15. Covering the fully loaded cost needs a sustained 10,000
public views per video, which 2 of the 18 long-format channels opened in A1 have today; I put it at 1–3%.

Even success is modest money. At three videos a week and 1.5 USD per 1,000 public views:

| Mean public views per video | Per month | Who is at that level in the files |
|---|---|---|
| 5,000 | about 100 USD | Bowtie History (median 4.35K) |
| 20,000 | about 390 USD | Ethos now (last-10 median 19.5K, at one a day) |
| 80,000 | about 1,560 USD | Lot and Ledger's first month (8 videos, about 630K views) |

---

## 2. The options

### (a) Stop

- **Expected outcome.** No revenue, no cost. 30–60 machine-hours a week and the text limit go back to the owner's other
  channels. One automated channel fewer is exposed to policy sweeps.
- **Evidence for.** Base rates: 87% of long "entire history" videos sit under 300 views after 3–7 days and no history
  video outside the two leaders reached 10K (measured, 207 videos); 32 of 37 "forgotten kingdom" videos at the top of a popularity
  list were under 1,000 (measured); channels built on AI stills are the least often monetised of the styles tagged, 32%
  against 50% for photo documentary (vendor snapshot, weak). The entry bar doubles on 1 February. Even a good outcome
  pays a few hundred dollars a month.
- **Evidence against.** The cash at risk in a capped test is about 40 USD. English is the only market in the owner's
  portfolio that pays 1–3 USD per 1,000 public views rather than 0.1–0.6. The authored layer has to be learned anyway
  if the same engine feeds channels that are, or want to be, monetised.
- **Biggest risk.** Stopping without having tried the one cheap variant the evidence supports, and without learning
  what the engine must change to stay monetisable elsewhere.

### (b) Continue unchanged

- **Expected outcome.** 30–300 views per video, under 100 subscribers after three months, no realistic path to the
  gate. If it ever applied it would be reviewed as a templated AI slideshow.
- **Evidence for.** None that I can find for the positioning. Two tiny channels did get 17K and 19K with one eyewitness
  video each about Angkor, which is a famous place, not a little-known kingdom.
- **Evidence against.** The closest analogue, Monsoon Kingdoms (Southeast Asian kingdoms, in English, run from
  Vietnam): 42 hour-long videos, 7,872 views in total, 64 subscribers in 3.4 months (measured). Epoch: 150 videos
  including Aksum (10 views), Mali (5), Khmer (7), 19 subscribers (measured). A2's dead ends are this channel's stated
  niche: Swahili coast 62–1.2K, Majapahit and Srivijaya 108–4.2K, Aksum 1.5K–13K. The Makuria video now in production
  is of that kind. The channel's own 1 and 8 views fit, although two videos on a channel with no history prove little
  by themselves.
- **Biggest risk.** A slow bleed: months of 4090 time, and a channel history that tells YouTube the viewers it tried
  did not watch.

### (c) English channel, different format and subjects

**The format.** One named person, or one question, per video, inside a setting the audience already has an interest in;
told scene by scene, which is what one painted still per sentence is good at. Titles name the person and one startling
fact, or say that the record contradicts the legend. A2's finding carries this: the subjects that get through are
"built around a name the world already knows", and the "great but little-known kingdom" subjects are the dead ends.
People, not kingdoms.

**Length.** 18–22 minutes, which the pipeline makes today without new code. Of the 33 small-channel videos with 20K+
views in A2, 22 run 9–27 minutes; the two clusters I lean on run 20–26. In one small study, videos over 30 minutes
broke out least (3 of 68; low confidence). A 45-minute video needs the unbuilt change to one still per 10–15 seconds,
which moves the product closer to the "slideshow" wording, and watch hours are not the binding gate. If machine time
gets tight, a 12-minute version is the first thing to test: 13 of those 33 winners were 9–18 minutes.

**Subjects, in three series.**

| Series | What it is | Evidence (all measured on YouTube on 2026-12-04, found at the top of search) |
|---|---|---|
| A. Inside the palace | One life inside imperial China: a eunuch, a consort, an exam candidate, an emperor's working day | Lot and Ledger (2.79K subscribers, 8 videos in about a month, 21–26 minutes): five videos at 67K–192K. Mandates of History (254 subscribers): 51K and 33K. "1766: What Was Life Like for the Empress…" 195K. Six channels without a verified badge at 10K–137K in one month's search |
| B. Record against legend | Three Kingdoms figures: what the 3rd-century record says against the 14th-century novel | Final Fates (248 subscribers): 72K, 68K. Half Right History (327 subscribers): 66K, 12K, 10K. Both 20–25 minutes. About half the search results are non-English channels, so the English shelf is not full |
| C. The witness | One named traveller inside a place the world knows: Angkor, the Mongol court, Mansa Musa's Mali, Tokugawa Japan | Angkor: four tiny channels at 17K, 19K, 54K, 480K. Mansa Musa: 1.02M and 38K. First-hand accounts have a large idle supplier: Voices of the Past, 1.09M subscribers, 200K–1.5M per video, no upload for about a year |

Series C is also how the owner's original interest survives: a little-known kingdom enters through a witness or a name
the viewer already knows (Mali through Ibn Battuta and Mansa Musa, Champa through Angkor).

**Not to make.** "Entire history of X in N minutes" (flooded: 70–90 new long ones a day, median 42 views). "Forgotten
kingdom" explainers. Korea, Thailand, Indonesia and pre-1900 Vietnam in English (the audience watches in its own
language; Quang Trung in English: 7–272 views). Pre-colonial Philippines (18 small-channel videos this month at 33–1.5K).
Sleep-length videos. "Scientists just found…" titles (the largest numbers and the largest risk of a false claim).
50-minute "cruelest punishments" lists: the best hit-rate in the files (8 of 8 between 93K and 1.4M on one channel), but
one channel, advertiser-unfriendly, close to YouTube's "shock" wording, and 2.5 times the machine time.

- **Expected outcome (my estimates).** Each video has perhaps a 2.5% chance of 10,000 public views within two weeks
  (range 0.5–8%). Over twelve videos that is about a 26% chance of at least one, and about a 40% chance that nothing
  reaches 2,000. If it works, the usual good case is 100–400 USD a month.
- **Evidence for.** The table above, and the fact that nearly all of those channels had under 5,000 subscribers when
  read, several under 700.
- **Evidence against.** All of it was found at the top of search, so failures are not counted (A1 says so itself:
  hit-rates outside "entire history" are unknown). Inside the winners most videos still fail: Mandates of History 11 of
  14 under 700 views; chronovara 13 of 14 at 351 or fewer; the two Angkor eyewitness channels got 5–447 on everything
  else.
  Nobody watched the winners, so their narration language and production style are unverified; the best performer, Lot
  and Ledger, has titles in the pattern of a stick-figure comedy format, which this pipeline is not. Stated audience
  attitudes run against AI narration, and the big hits in neighbouring formats advertise "No AI".
- **Biggest risk.** Arriving late. What is visible at the top of this month's search is visible to every other operator,
  and both the Philippines wave and "entire history" were flooded within weeks. Second: winning the audience and failing
  the review.

### (d) Vietnamese-language channel

- **Expected outcome.** Views come far more easily and the gate is plausible in two to six months, but the money is
  small. At 0.3 USD per 1,000 public views a 20-minute video needs about 10,000 views to cover electricity and wear and
  about 50,000 to cover its text at API prices. My estimate: about a 30% chance of 1,000 subscribers within six months,
  then 20–250 USD a month.
- **Evidence for.** Depth of demand (high confidence): the lowest of the year's top 20 on Trần Hưng Đạo has 14,230
  views, on Champa 11,616. Newcomers break in within weeks: Sử Ký Nhân Hào, 8 weeks, 19 videos, median 32K. The same
  production style is accepted: SAY SỬ (60.6K subscribers) and Ngẫm Sử Việt carry YouTube's AI label. Seven of the
  eleven newcomers sampled passed 1,000 subscribers.
- **Evidence against.** The revenue figure is the weakest number in the whole file set. Only 3 of the 11 newcomers have
  a median above 10,000, and they were found through their hits. The ceiling is low: SAY SỬ's entire 15.1 million views
  would be about 7,600 USD at 0.5 per 1,000 (3,800–15,100). Subscribers are scarce (one per 242–745 views). Topics are
  cloned within days. The leaders publish 30–50 minutes every one to three days, which one 4090 cannot match without
  the unbuilt stills change. Reading Vietnamese is no edge there, since every competitor does. The owner already holds
  this exposure through other channels.
- **Biggest risk.** Winning the views and still not covering the machine: a busy channel that earns 20–100 USD a month.

### (e) Hybrid: an English-led slate, each picture set voiced twice

Pictures are 9–15 of the 10–19 machine-hours, so a second narration costs 1–4 hours and a translation. The slate should
be led by English demand, because the subjects that small English channels get through with (Chinese court, Three
Kingdoms, Mongols, Angkor and Champa) also sell in Vietnamese: Sử Vạn Quốc's Mongol empire 141K and Ottoman 215K, a
Chinese-history video at 50K in four days, Champa videos at 11K–346K. The reverse is not true: the subjects that sell
best in Vietnamese (national heroes, family names, the southern lands) are dead in English.

- **Expected outcome.** English side as in (c). Vietnamese side: a few hundred to a few thousand views per video on a
  new channel, more on an existing one, with perhaps a 10–15% chance per video of 30,000 or more (my estimate). It
  roughly doubles the chance that a picture set earns anything, and by 19 January it shows in which language the same
  pictures are wanted.
- **Evidence for.** The cost structure in the context file. YouTube's own help page describes separate channels per
  language as a normal strategy (checked today).
- **Evidence against.** That page says nothing about policy; nothing I found states that the same visuals re-voiced on
  a second channel are safe from the "repetitive content" review. Two channels to keep authored. Africa is untested in
  Vietnamese (one video at 17,384, one at 27). As far as I know the Kokoro voice has no Vietnamese; I assume the
  owner's Vietnamese channels already have a voice that plugs into this pipeline.
- **Biggest risk.** Complexity eating the owner's attention, which is the scarcest input in this plan. Second, a
  sanction on one channel reaching the other (YouTube's linked-channels wording; low–medium confidence).

(e) beats (c) by a small margin. If the Vietnamese voice is not already plug-and-play, drop it and run (c).

### Ranking

| Rank | Option | One-line reason |
|---|---|---|
| 1 | (e) Capped English test plus Vietnamese re-voice | Capped loss, the only shot at 1–3 USD per 1,000 views, and the pictures are sold twice |
| 2 | (c) Capped English test alone | The same bet without the hedge or the comparison |
| 3 | (a) Stop | Zero is better than a slow bleed and about equal to a standalone Vietnamese channel at an assumed 0.3 USD per 1,000 |
| 4 | (d) New Vietnamese-only channel | Likeliest to get views, least able to pay; duplicates what the owner has. Third if real Vietnamese RPM is 0.7 USD or more |
| 5 | (b) Continue unchanged | The one positioning the evidence rules out |

---

## 3. Recommendation and the experiment

**Stop making the channel in its present form and run one capped test instead: twelve videos in four weeks on a renamed
English channel about named people inside settings the world already knows, about 20 minutes each, three a week, each
visibly authored, with the same pictures re-voiced in Vietnamese. Read the result on Tuesday 19 January 2027 against the
thresholds below, and if no video has reached 2,000 public views by then, stop English production and give the machine
back to work that already pays.**

### Why

1. The present positioning is the one thing the evidence rules out. Demand follows names people already know; the
   channel promises names they do not.
2. English is thin, but it is where a view is worth about five times as much, and the owner already holds the cheap
   market.
3. The price of finding out is small and has a ceiling: about 40 USD of electricity and wear.
4. The February 2027 gate can only be reached through hits. Six weeks is long enough to see whether this production
   style can produce one, and short enough that a miss costs little.
5. The same pictures can be sold in two languages.
6. I am not recommending this because the expected money is good. On my estimates it is roughly break-even on cash.
   I am recommending it because the loss is capped, there is about a 1-in-4 chance of finding a path, a small chance
   of a large outcome, and the authored layer is needed by the rest of the factory under the 2026 policy anyway.

I would not run it in two cases: if the 4090's hours have a paying use today (see 5.1), or if the owner will not put
about 40 minutes and a name on each video. In either case the answer is (a).

### 3.1 Before the first upload (no machine time)

- Rename the channel and handle (section 4) and rewrite the About section.
- Retitle the two published videos; this is free. "They Hid Genghis Khan's Death to Finish a Siege" becomes
  "Genghis Khan Died in Secret. His Army Finished the Massacre Anyway." "The 350-Year-Old Trap That Sank Kublai's
  Fleet" becomes "How Vietnam Destroyed the Mongol Fleet in 1288 With a 350-Year-Old Trick". The second is also a free
  probe of the owner's home subject, where small English channels get 3K–21K.
- Let the Makuria video finish and publish it with a hook that names something known, for example "The African
  Kingdom That Stopped the Arab Conquest in 652" (my wording; fact-check it like the titles below). It is the control
  for the old positioning. Make no more of that kind.
- If the pipeline cannot yet take a hand-supplied image in place of a generated still, that is the one code change the
  test needs. Everything else in section 4 is script and settings. Do not build the 10–15-seconds-per-still change now.

### 3.2 The twelve videos

The hooks are from my own knowledge of the history, not from the research files. Each must pass the pipeline's
fact-check before a still is rendered, and the title changes if the check fails.

| # | Upload | Series | Working title | What the fact-check must confirm |
|---|---|---|---|---|
| 1 | Thu 10 Dec | A | Your Life as a Eunuch in the Forbidden City | Recruitment, ranks, numbers under the Qing; the memoir of Sun Yaoting |
| 2 | Sat 12 Dec | B | Zhuge Liang Never Borrowed the Arrows. The Record Gives the Trick to Another Man. | The Weilüe passage quoted in the notes to Sun Quan's biography (Ruxu, 213); the straw boats appear only in the novel |
| 3 | Tue 15 Dec | C | He Spent a Year Inside Angkor in 1296 and Wrote Down Everything He Saw | Zhou Daguan, August 1296 to July 1297, "A Record of Cambodia" |
| 4 | Thu 17 Dec | A | The Empress Who Cut Her Hair: How Qianlong Erased His Own Wife | Empress Nara, the southern tour of 1765, her death in 1766 and the reduced funeral |
| 5 | Sat 19 Dec | B | Lü Bu Was the Deadliest Warrior of the Three Kingdoms. He Died Tied Up, Bargaining for His Life. | The capture at Xiapi in the Records of the Three Kingdoms |
| 6 | Tue 22 Dec | C | An English Sailor Washed Up in Japan in 1600. He Died a Samurai. | William Adams: arrival in April 1600, rank under Tokugawa Ieyasu, death in 1620; "samurai" is the common description and is debated |
| 7 | Thu 24 Dec | A | Nine Days in a Brick Cell: The Exam That Decided Your Life in Imperial China | Three sessions of three days in the provincial examination cells |
| 8 | Sat 26 Dec | C | Ibn Battuta Reached Mansa Musa's Empire in 1352. He Was Not Impressed. | His stay under Mansa Sulayman, the welcome-gift passage; he also praised much, and the script must say so |
| 9 | Tue 29 Dec | A | When a Ming Emperor Died, His Concubines Were Expected to Die With Him | The early Ming practice and the order of 1464 that ended it |
| 10 | Thu 31 Dec | B | Sima Yi Played a Dying Old Man. Then He Took the Capital in One Morning. | The feigned illness (248) and the coup at the Gaoping tombs (249) |
| 11 | Sat 2 Jan | A | The Emperor Who Stopped Going to Work for More Than 20 Years | The Wanli emperor's withdrawal from audiences; sources differ on its length, so the check sets the number |
| 12 | Tue 5 Jan | C | A Friar Walked Into the Mongol Capital in 1254 and Found a Silver Tree That Poured Wine | William of Rubruck at Möngke's court; the fountain made by Guillaume Boucher |

Reserves, in this order: "In 1177 a Fleet From Champa Sailed Into Angkor and Killed Its King" (the owner's sources;
scholars dispute the details, and the script must say so); "Guan Yu Went From His Greatest Victory to Execution in Four
Months. Then China Made Him a God."; "Amanirenas: The One-Eyed Queen Who Fought Rome to a Standstill".

The series are spread over the weeks so that a good or bad week does not look like a good or bad series. If the first
upload slips, the whole calendar slips with it; keep the 14-day reading for every video.

### 3.3 Length, cadence, machine budget

- 18–22 minutes each, at the present one still per sentence.
- Tuesday, Thursday, Saturday. Twelve videos take 120–228 hours of the 4090 between about 6 December and 4 January,
  which is 17–32% of the card. The card could sustain 5 a week; the owner's 40 minutes per video and the policy both
  argue for 3. In A1 the channels with 288, 150 and 89 videos have medians of 12, 14 and 51 views.
- Keep one Short per video, linked to the long video where the feature is available. Count nothing from Shorts.
- From 6 January the 4090 does no work for this channel until the reading, unless a video has already crossed 10,000.

### 3.4 The Vietnamese re-voice

- Same stills, Vietnamese script adapted from the English one, Vietnamese title in the style that works there.
- Do the first six; do all twelve if each takes under two hours. Video 8 (Mali) is optional: Africa is untested in
  Vietnamese.
- A new Vietnamese-named channel gives the clean reading. If one of the owner's existing Vietnamese channels is about
  history, use it and skip the cold start. The owner knows which applies; I do not.

### 3.5 Which numbers to read on which day

| When | Read | What it says | Rule |
|---|---|---|---|
| 48 hours after each upload | Impressions, click-through rate, audience retention at 0:30, average view duration (Studio) | Whether YouTube tried the video, whether the title and thumbnail get the click, whether the opening holds | Under 300 impressions: no signal, change nothing. 1,000 or more impressions and click-through under 3%: swap once to a second title and thumbnail prepared in advance. Retention at 0:30 under 50% on two videos running: rewrite the opening before the next script |
| 7 days after each upload | Public views, engaged views, watch hours, subscribers gained, traffic sources, countries | Whether a breakout has started, and from where | A video at 1,000 public views on day 7: the next free slot goes to the same series |
| 14 days after each upload | The same | The score | Feeds the thresholds below |
| Tue 22 Dec | Videos 1–3 at 7 days or more | Packaging and openings | Fix those only. No decision about the channel |
| Sat 2 Jan | Videos 1–8 at 7 days or more, videos 1–5 at 14 | Distribution | If none of the eight has 500 public views and none has had 2,000 impressions, do not render video 12 and free the 4090; still take the final reading. If one has crossed 10,000, start scripting the next block in its series at once |
| **Tue 19 Jan 2027** | Every video is at least 14 days old | **The decision** | Section 3.6 |

The 3% and 50% lines are my rules of thumb. YouTube's help text says that half of all channels have a click-through
rate between 2% and 10% (from memory, not re-read today). With impressions under a few hundred none of these numbers
means anything, and the built-in title test cannot conclude.

### 3.6 Thresholds on 19 January

Read on the twelve new videos, in public views as displayed, with the Studio equivalents in brackets.

| Verdict | Condition | What follows |
|---|---|---|
| **Double down** | Any one of: (1) one video at 10,000 public views or more (about 5,000–6,000 engaged) with an average view of at least 5 minutes; (2) three videos at 2,000 or more; (3) 900 watch hours and 120 subscribers gained over the test, which is the six-week share of 8,000 hours and 1,000 subscribers | Continue at three to four a week, in the winning series only; next check on 2 March. See 3.8 |
| **Change** | Not the above, but any one of: best video between 2,000 and 9,999; two or more videos at 1,000 or more; 250 watch hours in total | One more block of eight videos, in the best series only (by median engaged views, ties broken by average view duration), with new packaging. Judge it by the "double down" conditions about 20 February, when its last video is 14 days old. No third block |
| **Stop** | None of the above: no video at 2,000, fewer than two at 1,000, under 250 watch hours | No more machine time for English. Leave the videos public; they cost nothing. Look once on 1 March: a video that has reached 10,000 by then reopens "change" |

Two qualifiers. If less than 30% of the watch time on the qualifying videos comes from the US, UK, Canada and Australia,
or if most of it sits on auto-dubbed tracks in low-paying languages (Studio has an audio-track filter), treat "double
down" as "change": those views are worth a tenth as much. And if the owner has not kept up the authored layer, treat
any verdict as "stop", because the views will not survive the review.

The Vietnamese side is read separately on the same day.

| Mean public views per re-voiced video at 14 days | Meaning | Action |
|---|---|---|
| 10,000 or more | The pictures would pay for themselves in Vietnamese alone at 0.3 USD per 1,000 | Keep a Vietnamese line whatever the English verdict, after checking the real RPM in Studio |
| 2,000–10,000 | Worth it only as a second voice on pictures already made | Continue only while English continues |
| Under 2,000 | No second market for this slate | Drop it |

### 3.7 The Partner Program bar from 1 February 2027

- Plan for 1,000 subscribers and 8,000 hours. The six-week thresholds above are set at or above that pace.
- The old bar matters in one case only. If on 19 January the channel already has 1,000 subscribers and 4,000 hours,
  which needs a video of about 100,000 public views during the test (I put that at 2–4%), apply the same day. YouTube's
  page says nothing about applications still pending on 1 February; one vendor says they are judged on the old bar
  (low confidence). Do not count on it.
- Aim first at the 500-subscriber tier: 500 subscribers, 3 public uploads in 90 days and 3,000 watch hours. It does not
  change in February, Vietnam is on the list, and YouTube reviews the channel "as a whole" at that point (all checked
  today). It pays no ad money, but it is the cheapest early test of the policy risk, at roughly 100,000 public views.
  YouTube does not say whether a channel in that tier later needs 8,000 hours to add ads.
- A rejection costs time: an appeal within 21 days, or a new application after 30 days, then 90 (checked today). Apply
  only when the ten newest and the ten most-viewed videos are all in the authored format.

### 3.8 What "double down" buys

Not a business yet. It buys six more weeks, to 2 March, at three to four videos a week in the series that worked. On
2 March the channel should have 250 subscribers and 2,000 watch hours in total, a little above the 12-week share of the
gate; if it does not, stop. In those weeks: the 500-tier application as soon as its numbers are met; one 40-minute
episode and one 12-minute episode in the winning series, to learn what length does to retention before building the
stills change; the owner's recorded voice on the author's note.
On my estimates about 4 in 10 such channels turn out to be one-hit channels (4 of the 18 in A1 are), 4 in 10 settle
near 100 USD a month, and fewer than 2 in 10 do better.

### 3.9 What the test can and cannot tell

Twelve videos are twelve lottery tickets. If the true chance of a 10,000-view video is 15% per video, the test finds
one 86% of the time; at 5%, 46%; at 1%, 11%. So a pass is strong evidence and a miss is weaker evidence, which is why
there is a middle band with exactly one extension. A miss still means stop: at a 5% hit rate, and if a hit averages
40,000 views, the channel averages about 2,000 views a video, which only just reaches the gate in a year and then only
just covers electricity and wear.
The test cannot rank the three series against each other with four or five videos each; it can only show whether any
of them is alive for this production style.

---

## 4. The name, the look, the voice and YouTube's policy

### The name

- Rename now. It costs nothing at zero subscribers. At least ten channels are called "Empire Untold" or "Empires
  Untold", and one with a near-identical handle (@EmpiresUntold3) has 114K subscribers and now posts in Hindi.
- First choice among the handles that were free on 4 December: **Witness to Empires** (@WitnessToEmpires). It is the
  only free one that states the format: people who were there, and the records they left. Conditions, from A3: never
  "Eyewitness" in the name, logo or series titles (DK's EYEWITNESS and "Eyewitness to History" are live US marks;
  WITNESS is a live mark for documentary production); the check covered the US register only; the handle check was the
  owner's and should be repeated on the day.
- Fallback: History Beyond Europe (@HistoryBeyondEurope). Least conflict, but it defines the channel by what it is not
  and keeps the "places you have not heard of" promise that the evidence says to drop.
- Not Silk & Gold (the plain handle is taken and a bourbon holds the US mark). Not Monsoon Thrones or Gold and Monsoon:
  they promise Southeast Asian kingdoms, the niche where Monsoon Kingdoms got 7,872 views from 42 videos.
- Keep it in proportion. The winners in the files have plain names (Ethos, Ziro, Final Fates, Lot and Ledger). The
  first twelve titles matter far more than the name.

### What YouTube's reviewers look at

The channel's main theme, the most-viewed videos, the newest videos, the videos with most watch time, titles,
thumbnails, descriptions and the About section; the rule is applied to the channel as a whole. Allowed, in YouTube's
words: AI used "to assist in delivering a unique, well-researched, or creative narrative", and series in which "each
video has a distinct storyline, focus, or concept". Not allowed: slideshows and templates "without adding the creator's
original, authentic insights or perspective". So the job is not to hide the tools. It is to make a person, a method and
a point of view visible in exactly the places the reviewer looks.

### In every video

1. **The source on screen.** At least once, show the real page, inscription, relief or period painting the story rests
   on (a public-domain scan, credited), with the passage highlighted and translated, and say where the popular version
   departs from it. In series B this is the whole episode. It is also the owner's one edge that a clone cannot copy:
   reading Asian sources that English-language operators do not read.
2. **An author's note.** 30–60 seconds at the end, first person, signed: what is certain, what is disputed, what was
   left out and why. Written by the owner, not generated.
3. **Reconstructions labelled as reconstructions.** A small "AI reconstruction" tag on painted scenes; real images
   carry a credit. Tick the "altered or synthetic content" box on every upload: the painted look is non-photorealistic,
   so the rule does not strictly require it, but a painting of a historical scene can be mistaken for a period artwork,
   YouTube states that disclosure alone does not limit reach or earnings, and repeated non-disclosure is punishable.
4. **Real material.** Three to six real images and one map per video, chosen by hand. The vendor snapshot, weak as it
   is, has photo-documentary channels monetised 50% of the time against 32% for AI stills.
5. **Names said correctly.** A pronunciation table per script for every proper noun (Zhuge Liang, Cao Cao, Qianlong,
   Möngke). A mangled name is the quickest way to be called AI slop by the viewers who know the subject.
6. **A description that reads like a bibliography.** Sources with edition and page for the three to five claims the
   video rests on; one paragraph on how it was made; corrections in a pinned comment.
7. **Short quotations only.** YouTube lists "content that exclusively features readings of other materials you did not
   originally create" under reused content. Keep quoted text under about a tenth of the script and prefer public-domain
   editions; modern translations are copyrighted.

### On the channel

8. **An About section that names a person.** A draft: "[Name] tells the history of the great courts of Asia and Africa
   through the people who were inside them and the records they left. Each film is researched, written and edited by
   [name] in [city] from the sources listed under the video; where the legend and the record disagree, the film says
   so. The illustrations are AI-generated reconstructions made under my direction and labelled as such; real artefacts
   and manuscripts are credited. The narration is a synthetic voice reading my script. Corrections: [address]."
9. **Three a week, not daily.**
10. **No fixed skeleton.** Openings, chapter counts and endings vary; a list of banned stock phrases in the script
    prompt; thumbnails composed per video by rule (one figure, one object, four words at most), not the automatic frame.
11. **The owner in the comments** for the first 48 hours of each video, answering and logging corrections. It is the
    cheapest visible proof of an author.
12. **Never "No AI"**, and no "scientists just found" titles. Misleading metadata is what the terminated fake-trailer
    channels were removed for.

### The look and the voice

- Keep painted stills. They suit a period before photography, they are non-photorealistic, and they are what the
  machine makes. I have not seen the videos; if the present look is the glossy oil-painting look most AI history
  channels share, pick one house style that is not the default and hold it.
- Keep the Kokoro voice for the test; changing it is engineering. If retention at 0:30 is the weak number, the voice is
  the first suspect.
- After a "double down": record the author's note in the owner's own voice, accent included. Later, consider a clone of
  the owner's own voice for the whole narration; YouTube's disclosure page lists "cloning one's own voice to create
  voice overs or dubs" among the things that need no disclosure.

### The factory

A reported network had 14 channels made with one automated engine demonetised in a day, and YouTube's policy page says
egregious behaviour can affect linked channels (vendor tallies and a sentence seen in summary; low–medium confidence).
The honest protection is not to hide the links but to make each channel pass on its own: keep this channel's templates
(fonts, subtitle style, intro, thumbnail layout) different from the owner's other channels, and carry the authored
layer over to them once it works here.

---

## 5. What would change my mind, and what nobody knows

### Three things that would change my mind

1. **The owner's own Studio numbers.** If the existing Vietnamese channels show 1 USD or more per 1,000 views on long
   videos, and a 4090-hour spent on them already earns more than about 0.5 USD, the machine has a better use and I
   would stop the English channel today. If Vietnamese RPM is 0.3 USD or less, drop the re-voice and forget (d).
2. **A denominator for the formats I chose.** A1 counted failures only for "entire history" and "forgotten kingdom".
   If the same views-blind count on this month's English uploads about imperial-China lives, Three Kingdoms figures and
   eyewitness accounts shows the same shape (median under 100 views, 10K reached by under 2%, and those few in two or
   three channels), my 1-in-4 is too high by a factor of three to five and I would not spend the machine time. This
   costs two searches and should be done before video 1 is rendered.
3. **Policy evidence in either direction.** Confirmation by YouTube or established press that the November 2026 wave
   removed AI-illustrated narrated history channels wholesale, or reached their owners' other channels, would make me
   stop to protect what is already monetised. A documented case of such a channel approved since July 2026 because of
   its sources and commentary would make me bolder.

### The three biggest unknowns

1. **The real hit-rate.** Every positive example was found at the top of search. Nobody watched the winners, so their
   narration language, their production style and whether their views are organic are unverified. Why Ziro and Ethos
   were picked up in early October and their imitators were not is invisible from outside.
2. **The real money per view.** History RPM is modelled by vendors; Vietnamese RPM is an assumption; the half-engaged
   share of public views is one third-party measurement; the audience's countries are unknown until the first hit.
3. **The review.** Whether an AI-illustrated, AI-voiced channel with sources, an author and labelled reconstructions
   passes in 2027. YouTube gives no threshold for "too much", enforcement in 2026 also caught human-made channels, and
   I found no documented case either way for this kind of channel.

---

## Appendix

### Weak evidence I relied on

- Every revenue figure. The measured ones come from tool vendors' client channels; the history ones are modelled.
- The 2.5% per-video chance of 10,000 views, and every probability built on it. They are my estimates.
- The subscriber rate of one per 200 public views: 17 channels, nine of them my lower bounds.
- The electricity and wear figures, and the 2–4 USD I allowed for a Vietnamese script adaptation.
- Cook Studio's monetisation shares by visual style: a vendor snapshot that under-represents very small channels.
- The November 2026 enforcement wave and the linked-channel cases: vendor tallies of public replies.
- That the winners in A2 are narrated in English and made with AI: inferred, not observed.
- The historical hooks in the twelve titles: from my own knowledge, to be confirmed by the fact-check.
- The 2–10% click-through range attributed to YouTube: from memory.

### What I could not verify

- Whether the handle @WitnessToEmpires is still free (the owner's check of 4 December; I did not use the browser).
- Whether the same visuals re-voiced on a second channel are safe under the "repetitive content" review.
- Whether this channel can upload a second audio track itself. If it can, one video could carry both languages and
  both audiences' watch hours would count towards one gate. It needs advanced features and a change to the burned-in
  subtitles. Worth 30 minutes in Studio, not worth building for the test.
- Whether the owner's Vietnamese voice plugs into this pipeline, and what the other Vietnamese channels are about.
- What the published videos look and sound like.

### Web checks made today

| Question | Result | Source |
|---|---|---|
| Entry bar from 1 February 2027 | 8,000 qualified watch hours in 365 days or 20M Shorts views in 90 days, plus 1,000 subscribers; existing members unaffected; fan-funding tier unchanged; nothing about pending applications | https://support.google.com/youtube/answer/12843009?hl=en |
| After a rejection | Appeal within 21 days, or re-apply after 30 days; 90 days after a second rejection | https://support.google.com/youtube/answer/72851?hl=en |
| The 500-subscriber tier | 500 subscribers, 3 public uploads in 90 days, 3,000 hours or 3M Shorts views; the channel is reviewed "as a whole"; Vietnam eligible; does not say whether ads unlock automatically later | https://support.google.com/youtube/answer/13429240?hl=en |
| Separate channels per language | Described by YouTube as one of two normal strategies; no word on policy or on re-publishing the same video | https://support.google.com/youtube/answer/6070467?hl=en |
| US withholding for a creator in Vietnam | 30% of earnings from US viewers with a tax form on file, 24% of all earnings without; vendor article citing Google's help pages, which I did not open | https://air.io/en/monetization/youtube-tax-info-w-8ben |
| Vietnamese RPM | Nothing usable found; it stays an assumption | — |
