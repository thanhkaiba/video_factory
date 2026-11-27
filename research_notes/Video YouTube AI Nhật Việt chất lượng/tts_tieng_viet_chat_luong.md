# Local Vietnamese TTS ranked by output quality (research date: 2026-11-27)

Conventions used below: **[AR]** = author-reported number (model's own authors), **[3P]** = third-party benchmark (not by the model's authors, but still a single unreplicated source), **[AN]** = anecdotal/opinion. Licence is listed only as a note and was not used for ranking. HF "downloads" figures are the Hugging Face API `downloads` field read on 2026-11-27 (a recent-window counter, not all-time).

## 1. Which local models sound best in Vietnamese? (quality evidence per model)

### Takeaway
No single trustworthy, independent, human-rated Vietnamese leaderboard exists as of Nov 2026; the best available evidence is one small third-party benchmark (ViTTS-Bench, 50 sentences, PhoWhisper WER) plus author-reported tables. On that evidence the quality-first shortlist for cloned YouTube narration is: **F5-TTS-Vietnamese-1000h (hynt)** and **IndexTTS-2 Vietnamese** for intelligibility + clone similarity, **Vietnamese OmniVoice fine-tunes (g-omnivoice / KhanhTTS)** for highest reported clone similarity, **VieNeu-TTS v3 Turbo** for 48 kHz preset North/Central/South voices and the easiest pipeline integration (weaker cloning), and **ZeroTTS** as a very new, strong-on-paper preset-voice option (no cloning in the open release). viXTTS/XTTS-v2 and VietTTS are now clearly behind on WER, especially on short sentences.

### Cited Findings

#### 1a. The only cross-model third-party benchmark found: ViTTS-Bench [3P]
- Setup: 7 models, 50 shared sentences pre-written as spoken words (no digits/abbreviations), WER via `vinai/PhoWhisper-large`, authors' recommended settings, fixed seed, same 8 s phone-recorded reference for all cloning models, RTF on one NVIDIA H200. Undated beyond "2026". Run by a single individual (GitHub yoonjae26) who also built the test set and a normalizer; no human MOS. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- Results table (reference B = author's phone recording) — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md):

| Model | WER | WER short sent. | WER tongue twisters | Runaway silence | Voice sim (ECAPA) | UTMOS22 | RTF | VRAM |
|---|---|---|---|---|---|---|---|---|
| IndexTTS-2 Vietnamese (dinhthuan) | 1.8% | 0.0% | 12.2% | 0/50 | 0.741 | 1.99 | 1.063 | 8.9 GB |
| F5-TTS-Vietnamese-1000h (hynt) | 3.0% | 0.0% | 14.9% | 0/50 | 0.731 | 2.21 | 0.219 | 0.8 GB |
| VieNeu-TTS v3 Turbo | 3.3% | 6.7% | 18.9% | 0/50 | 0.656 | 2.16 | 0.101 | 0.9 GB |
| Piper vi_VN-vais1000-medium | 5.7% | 4.4% | 39.2% | 0/50 | (0.198, no cloning) | 2.37 | 0.037 (CPU) | – |
| MMS-TTS vie (Meta) | 6.9% | 11.1% | 28.4% | 0/50 | (0.318, no cloning) | 2.74 | 0.013 | 0.4 GB |
| viXTTS (capleaf) | 9.2% | 24.4% | 41.9% | 0/50 | 0.638 | 2.20 | 0.202 | 2.3 GB |
| VietTTS (dangvansam, CosyVoice-based) | 12.0% | 13.3% | 41.9% | 0/50 | 0.728 | 2.39 | 0.395 | 1.7 GB |

- Reference audio changes results: with a different reference (a viXTTS sample file), IndexTTS-2 produced ~28 s of trailing silence on 5/50 sentences, viXTTS short-sentence WER was 46.7% and its voice similarity went from worst (0.638) to best (0.812); F5 / VieNeu / IndexTTS-2 WER were 2.3% / 2.8% / 1.9%. The top-three WER ordering was stable across both references. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- The benchmark states its own limits: ASR WER measures intelligibility not naturalness; UTMOS22 is English-trained and cloning models copy the reference's recording conditions (the phone reference itself scores 1.82), so UTMOS is only comparable among cloning models; no human MOS. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- Its summary recommendation: VieNeu v3 Turbo as "best all-rounder for products", IndexTTS-2 for clarity if speed/VRAM are not constraints, F5-TTS "nearly as clear and light, but non-commercial". — [ViTTS-Bench repo](https://github.com/yoonjae26/vietnamese-tts)

#### 1b. Per-model evidence

**F5-TTS Vietnamese fine-tunes**
- hynt/F5-TTS-Vietnamese-ViVoice ("F5-TTS-Vietnamese-1000h"): fine-tune of F5-TTS_Base on 1000 h (viVoice + VLSP 2021/22/23), music removed with Demucs, 1–30 s clips, lowercase text with punctuation kept; trained ~1.5 months on one RTX 3090; no metrics on the card. Licence note: CC-BY-NC-SA-4.0. Created 2025-07-10, HF downloads 85,829 and 76 likes (2026-11-27). — [hynt/F5-TTS-Vietnamese-ViVoice](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice)
- [3P] WER 3.0%, 0% on short sentences, ECAPA similarity 0.731, RTF 0.219, 0.8 GB VRAM. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- Conflicting evidence [3P, different checkpoint/settings]: the MixiSpeech paper (arXiv 2610.25394, Oct 2026) used "F5-TTS Vietnamese (1000h)" and "(200h)" checkpoints from `namprice227/F5-TTS-Vietnamese1000h-Pretrain` through a vendored F5 implementation at NFE 64 / CFG 2.0, and got WER 32.88% / 35.81% (PhoWhisper-large, PhoAudiobook test) and blind human scores of only 2.90 / 2.60 naturalness and 2.15 / 2.05 intelligibility (5-point, 176 ratings per system), versus XTTS-v2 Vietnamese (thivux/XTTS-v2-vietnamse) at WER 6.05% and 4.52 naturalness / 4.81 intelligibility / 4.71 speaker similarity. The paper itself calls these "contextual external references" and does not claim checkpoint-native sampling behaviour. — [MixiSpeech, arXiv 2610.25394](https://arxiv.org/pdf/2610.25394)
- zalopay/vietnamese-tts: F5-TTS trained on "200+ hours public Vietnamese voice and YouTube", checkpoint `model_960000.pt`, example inference uses nfe_step=32 and cross_fade 0.15 s; no metrics. Licence note: CC-BY-4.0. Created 2025-03-31. — [zalopay/vietnamese-tts](https://huggingface.co/zalopay/vietnamese-tts)
- EraX-Smile-UnixSex-F5: F5-based, fine-tuned on 2.7M+ Vietnamese-only samples, ~12 epochs "some until almost overfit" (as relayed by a Replicate re-host readme); HF repo is gated (HTTP 401 on the card), created 2025-04-18, licence note cc-by-nc-4.0. — [replicate tuannha/f5-tts-vi readme](https://replicate.com/tuannha/f5-tts-vi/readme); [HF API metadata](https://huggingface.co/api/models/erax-ai/EraX-Smile-UnixSex-F5)
- F5-TTS + ChunkFormer ASR reached the highest speaker similarity in the VLSP 2025 voice-conversion task at WER 12.95 (vs ZipVoice pairing WER 12.84 but low similarity); a voice-conversion setting, not directly comparable to TTS WER. — [VLSP 2025 VC overview](https://aclanthology.org/2025.vlsp-1.13.pdf)
- VLSP 2026 ViNV-TTS shared-task baseline is a Vietnamese F5-TTS fine-tuned with non-verbal tag tokens (evaluated with ECAPA-TDNN similarity and a Vietnamese Zipformer ASR) — indicates F5 is the Vietnamese research community's default baseline in 2026. — [vinv-tts-baseline](https://github.com/trantranuit/vinv-tts-baseline)

**IndexTTS-2 Vietnamese (dinhthuan/index-tts-2-vietnamese)**
- Fine-tune of IndexTeam/IndexTTS-2 (GPT semantic generator + S2Mel + BigVGAN); zero-shot cloning from a ≤15 s prompt, optional emotion mixing, fp16 inference; [AR] "~4.3 MOS @ 22 kHz" on an internal Vietnamese validation set; "not robust to noisy transcripts; clean text is required". Licence note: Apache-2.0 tag but commercial use needs IndexTTS authors' permission. Created 2025-11-17. — [dinhthuan/index-tts-2-vietnamese](https://huggingface.co/dinhthuan/index-tts-2-vietnamese)
- [3P] Lowest WER (1.8%) and highest clone similarity (0.741) in ViTTS-Bench, but slower than real time on an H200 (RTF 1.063), 8.9 GB VRAM, and reference-dependent runaway silence (5/50 with one reference). — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- An audiobook tool's docs single out IndexTTS2 as an example of a "reliably accurate and stable" model for which ASR validation can be disabled (general, not Vietnamese-specific). — [tts-audiobook-tool](https://github.com/anethema/tts-audiobook-tool)
- An MLX conversion for Apple Silicon exists (fp16, ~2.0 GB); its card notes Vietnamese long-form ASR "still showed minor tone/word-ending differences". — [vanch007/mlx-indextts2-vietnamese-fp16](https://huggingface.co/vanch007/mlx-indextts2-vietnamese-fp16)

**OmniVoice (k2-fsa) and Vietnamese fine-tunes**
- Base model: 0.8B-parameter diffusion-LM-style non-autoregressive zero-shot TTS, 600+ languages, voice cloning from a few seconds plus prompt-free "voice design" (gender/age/pitch/accent); RTF 0.0319 at 16 steps on an H20 GPU; paper published 2026-04-01. Long-form generation is not addressed in the paper. — [OmniVoice paper, arXiv 2604.00688](https://arxiv.org/html/2604.00688v2)
- [AR] Vietnamese on MiniMax-Multilingual-24 (Whisper-large-v3): OmniVoice WER 1.373 / SIM-o 0.804; MiniMax 0.880 / 0.743; ElevenLabs 73.415 / 0.369. On FLEURS-102 Vietnamese CER 2.63 vs 3.49 for ground truth. — [OmniVoice paper](https://arxiv.org/html/2604.00688v2)
- [AR by a fine-tuner, unnamed held-out Vietnamese test set, ASR unstated] WER / SIM / "MOS": k2-fsa/OmniVoice 0.0712 / 0.892 / 7.709; kjanh/KhanhTTS-OmniVoice 0.0375 / 0.888 / 7.678; VieNeu v3 Turbo 0.0551 / 0.778 / 7.570; g-group-ai-lab/g-omnivoice 0.0259 / 0.890 / 7.685 (their own model). The "MOS" scale is unexplained. Licence note: Apache-2.0, audio tokenizer under Boson Higgs Audio 2 Community License. — [danhcao/v-omnivoice card](https://huggingface.co/danhcao/v-omnivoice)
- KhanhTTS-OmniVoice: fine-tuned on ~1500 h Vietnamese + English, ~500k steps, `pip install omnivoice`, 24 kHz, fp16; card says released for research and discourages production use without testing. Created 2026-05-16, HF downloads 2,001, 39 likes. — [kjanh/KhanhTTS-OmniVoice](https://huggingface.co/kjanh/KhanhTTS-OmniVoice)
- termanteus/omnivoice-vietnamese is described as fine-tuned on 1,000 h of Vietnamese; g-omnivoice is gated. — [termanteus/omnivoice-vietnamese](https://huggingface.co/termanteus/omnivoice-vietnamese); [g-group-ai-lab/g-omnivoice](https://huggingface.co/g-group-ai-lab/g-omnivoice)
- [AR by a competitor] ZeroTTS's benchmark has base OmniVoice at WER 4.13% on raw (un-normalized) Vietnamese text, highest voice similarity (0.950 WavLM-SV), 0.34 s excess silence, and CPU RTF 6.12 (GPU-oriented). — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)

**VieNeu-TTS (pnnbao97)**
- Version status: v1 (0.3B / 0.5B) and v2 are deprecated; v3 Turbo is the current open-source default (48 kHz, PyTorch GPU or torch-free ONNX CPU, bilingual En–Vi); v3 Nano is a 48M-param 24 kHz preview with lower quality; full v3 "coming soon"; v4 is proprietary and API-only (vieneu.io, OpenAI-compatible endpoint) with claimed "near-original voice cloning fidelity" and no published numbers. — [VieNeu-TTS README](https://raw.githubusercontent.com/pnnbao97/VieNeu-TTS/main/README.md)
- v3 Turbo: original architecture trained from scratch on ~10,000 h English–Vietnamese speech, Qwen3 backbone + MOSS-Audio-Tokenizer-Nano 48 kHz codec, sea-g2p phonemizer/normalizer; 23 preset voices on the HF card (North: 13, Central: 2 — Ngọc Trân, Quang Sơn; South: 8) tagged News / Storytelling / Natural; the GitHub README says 25. Cloning from a 3–8 s clip with automatic denoise; experimental cues `[cười] [thở dài] [hắng giọng]`; temperature ≈ 0.8 recommended for stability; `style` argument ignored. Licence note: Apache-2.0. Created 2026-06-05, HF downloads 2,381,887, 118 likes. — [VieNeu-TTS-v3-Turbo card](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo); [VieNeu-TTS README](https://raw.githubusercontent.com/pnnbao97/VieNeu-TTS/main/README.md)
- [AR] Speed on RTX 3060 12 GB: RTF 0.10 single sentence, 0.011–0.02 batched; CPU RTF 0.55–0.62 fp32, 0.35–0.37 int8; 1.1 GB peak VRAM at 16 streams; a long `infer()` auto-batches its chunks. No WER/SIM/MOS published by the author. Built-in OpenAI-compatible server: `POST /v1/audio/speech`, `/v1/models`, `/v1/voices`, `/health`. — [VieNeu-TTS README](https://raw.githubusercontent.com/pnnbao97/VieNeu-TTS/main/README.md)
- [3P] WER 3.3% (6.7% on short sentences), clone similarity 0.656 (lowest of the cloning models except viXTTS), RTF 0.101, 0.9 GB. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md); a second source also has it lowest on SIM (0.778 vs ~0.89 for OmniVoice variants) — [danhcao/v-omnivoice](https://huggingface.co/danhcao/v-omnivoice)
- Older VieNeu 0.5B: a project issue (Nov 2026) notes a 2048-token context shared by text and audio codes, forcing sentence-level splitting. — [claude-film-lab issue #8](https://github.com/danny-exnodes/claude-film-lab/issues/8)

**ZeroTTS (zeroweight-ai)**
- 202M-param Vietnamese model, ONNX, CPU-first streaming (RTF ~0.5 on CPU, ~70 ms to first audio), uses MOSS-Audio-Tokenizer-Nano; reads dates/numbers/acronyms from raw text without a normalizer; samples include long-form narration and code-switched news. Licence note: MIT. HF mirror created 2026-11-08 (canonical repo cited as zeroweight-ai/ZeroTTS). — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)
- [AR, own benchmark ZeroBench-TTS, raw text] WER 1.03% vs OmniVoice 4.13%, XTTS-v2-vietnamse 16.42%, viXTTS 18.40%; UTMOSv2 2.91 vs 2.76 / 2.43 / 2.35; WavLM-SV similarity 0.936 vs 0.950 / 0.940 / 0.935; excess silence 0.029 s vs 0.340 / 0.532 / 0.233 s. Subset WER: monolingual Vietnamese 0.16%, code-switch 0.97%, acronyms/dates/numbers 1.75%. F5, ZipVoice, VieNeu and IndexTTS-2 are not in this comparison. — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)
- Important limitation: "Voice cloning is not available in this release" — the voice encoder is not published; only shipped preset voices can be used locally. — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)

**ZipVoice Vietnamese**
- hynt/ZipVoice-Vietnamese-2500h: 123M-param flow-matching model fine-tuned on 2500 h (PhoAudiobook, viVoice, TeacherDinh-UEH), espeak-ng vi tokenizer, stopped at 525k steps; no metrics on card. Licence note: CC-BY-NC-SA-4.0. Created 2025-08-07, HF downloads 91, 35 likes. — [hynt/ZipVoice-Vietnamese-2500h](https://huggingface.co/hynt/ZipVoice-Vietnamese-2500h)
- contextboxai/ViZipvoice: fine-tuned on ~7000 h (≈6500 h Vietnamese + 500 h English), character tokenizer, 24 kHz Vocos, checkpoint at 1.86M steps, 30 bundled reference voices with transcripts, wrapper normalizes with soe-vinorm, splits sentences, slows 1–4-word sentences, merges with crossfade; no metrics. Licence note: Apache-2.0. Created 2026-06-05, HF downloads 2,398. — [contextboxai/ViZipvoice](https://huggingface.co/contextboxai/ViZipvoice)
- General (English) evidence: the ZipVoice paper reports better WER and UTMOS than F5-TTS with comparable SIM-o, and ZipVoice-Distill 23.7× faster than F5-TTS on an H20 GPU. — [ZipVoice paper, arXiv 2506.13053](https://arxiv.org/pdf/2506.13053)

**Viterbox (dolly-vn, Chatterbox-based)**
- Fine-tune of Chatterbox Multilingual with extended Vietnamese vocabulary on 3,000+ h (viVoice ~1000 h, PhoAudiobook ~1200 h, Dolly-Audio ~800 h); 24 kHz; cloning from 3–10 s; `exaggeration` expressiveness control (0–2), cfg_weight, repetition_penalty; max ~40 s per generation with automatic sentence split + crossfade; no metrics. Licence note: CC BY-NC 4.0. Created 2025-12-05, HF downloads 60, 20 likes. — [dolly-vn/viterbox](https://huggingface.co/dolly-vn/viterbox)
- Official Chatterbox Multilingual's 23 languages do not include Vietnamese (list on the Viterbox card). — [dolly-vn/viterbox](https://huggingface.co/dolly-vn/viterbox)

**viXTTS / XTTS-v2**
- viXTTS: XTTS-v2.0.3 fine-tuned on viVoice, 6 s cloning, 18 languages incl. Japanese; known limitation stated by authors: "subpar performance for input sentences under 10 words" (inconsistent output, odd trailing sounds). Licence note: Coqui Public Model License. Created 2024-04-04, 100 likes. — [capleaf/viXTTS](https://huggingface.co/capleaf/viXTTS)
- [3P] WER 9.2% overall, 24.4–46.7% on short sentences. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md); [AR by competitor] 18.40% WER on raw text — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS); but a different XTTS-v2 Vietnamese fine-tune (thivux) scored best overall (4.68/5) in the MixiSpeech blind human test — [MixiSpeech](https://arxiv.org/pdf/2610.25394)
- PhoAudiobook paper (June 2025): 941 h dataset; benchmarks VALL-E, VoiceCraft, XTTS-v2; VALL-E and VoiceCraft did better on short sentences. — [arXiv 2506.01322](https://arxiv.org/abs/2506.01322)

**Fish Speech / Fish Audio S1, S2**
- [AR] Vietnamese on MiniMax Multilingual Testset: Fish Audio S2 WER 7.410 / SIM 0.740; Fish Audio S1 WER 78.130 / SIM 0.664 (i.e. S1 is effectively unusable for Vietnamese); MiniMax 0.880 / 0.743. — [Fish Audio S2 Technical Report, arXiv 2603.08823](https://arxiv.org/html/2603.08823v2)

**Higgs Audio**
- The Higgs TTS 3 (4B) model card lists Vietnamese in its top tier of supported languages ("WER/CER under 5" group). No Vietnamese-specific third-party test found. — [bosonai/higgs-tts-3-4b](https://huggingface.co/bosonai/higgs-tts-3-4b)

**Piper / MMS (non-cloning baselines)**
- Piper vi_VN-vais1000-medium WER 5.7% but 39.2% on tongue twisters; MMS-TTS vie 6.9%; both tiny and fast (RTF 0.037 CPU / 0.013). — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)

#### 1c. Summary matrix (quality-first; evidence class in brackets)

| Model | Best quality evidence found | Cloning | Accents | VRAM / speed | Long text | Local API | Licence note |
|---|---|---|---|---|---|---|---|
| F5-TTS-Vietnamese-1000h (hynt) | WER 3.0%, SIM 0.731 [3P]; contradicted by 32.9% WER on another checkpoint/config [3P] | Yes, ref ≤ ~10 s + exact transcript | Follows reference | 0.8 GB, RTF 0.22 (H200) | Chunk + crossfade (F5 infer_process) | F5 CLI/Gradio; no native OpenAI server found | CC-BY-NC-SA |
| IndexTTS-2 Vietnamese | WER 1.8%, SIM 0.741 [3P]; MOS ~4.3 [AR] | Yes, ≤15 s prompt, emotion mixing | Follows reference | 8.9 GB, RTF 1.06 (H200) | Sentence-level; runaway-silence risk | Via TTS-WebUI / TTS-Audio-Suite extensions | Apache tag, commercial needs permission |
| g-omnivoice / KhanhTTS-OmniVoice | WER 2.59% / 3.75%, SIM 0.89 [AR] | Yes + voice design | Follows reference | 0.8B params; base RTF 0.03 GPU | Not documented | `omnivoice` package | Apache + Higgs tokenizer licence |
| VieNeu-TTS v3 Turbo | WER 3.3%, SIM 0.656 [3P]; WER 5.5%, SIM 0.778 [AR by competitor] | Yes (3–8 s) but weakest similarity | 23–25 presets N/C/S | 0.9–1.1 GB, RTF 0.10; CPU 0.35–0.6 | Auto-chunk + batch | Built-in OpenAI-compatible | Apache-2.0 |
| ZeroTTS | WER 1.03% raw text, UTMOSv2 2.91 [AR] | Not in open release | Preset voices only | CPU RTF 0.5 | Long-form sample shown | Python/ONNX | MIT |
| ViZipVoice (7000 h) / ZipVoice-2500h | No numbers | Yes | Follows reference | 123M params | Sentence split + crossfade | Gradio/CLI | Apache / CC-BY-NC-SA |
| Viterbox | No numbers | Yes (3–10 s), expressiveness knob | Follows reference | Not stated | ≤40 s per gen, auto split | Python | CC BY-NC |
| Fish Audio S2 | WER 7.41, SIM 0.740 [AR] | Yes | – | – | – | – | – |
| viXTTS | WER 9.2–18.4% [3P/AR]; poor on <10 words | Yes (6 s) | Follows reference | 2.3 GB, RTF 0.20 | – | openedai-speech-style XTTS servers | CPML |
| VietTTS (CosyVoice-based) | WER 12.0% [3P] | Yes, 24 voices | – | 1.7 GB, RTF 0.40 | – | – | CC BY-NC model |
| Piper / MMS | WER 5.7% / 6.9% [3P] | No | Fixed voice | CPU real-time | – | Speaches (Piper) | CC-BY / CC-BY-NC |

### Inferences
- Proposed quality ranking for cloned long-form narration (my synthesis, not a measured ranking): (1) F5-TTS-Vietnamese-1000h — best balance of low WER, perfect short-sentence behaviour, good similarity, tiny VRAM; (2) IndexTTS-2 Vietnamese — best raw accuracy/similarity and emotion control, but slow, heavy, and needs a silence guard; (3) Vietnamese OmniVoice fine-tunes — highest reported similarity and good WER, but only author-reported; (4) VieNeu v3 Turbo — best when a curated preset Northern/Southern voice is acceptable instead of a clone (48 kHz, fastest, simplest); (5) ViZipVoice / Viterbox — plausible contenders with large training sets but zero published numbers, so they must be auditioned; (6) viXTTS/VietTTS — superseded. ZeroTTS is a wildcard: strongest author numbers, but three weeks old, no cloning, and benchmarked only against weaker baselines.
- The F5 contradiction (3.0% vs 32.9% WER) most plausibly reflects a different checkpoint, vendored code and sampling settings rather than the hynt model's true quality, but it shows F5 Vietnamese output is highly sensitive to checkpoint/vocab/reference handling; a pipeline must verify its own setup with ASR round-trip.
- For Shorts (many short, punchy sentences), models with poor short-sentence WER (viXTTS, to a lesser extent VieNeu at 6.7%) are riskier than F5/IndexTTS-2 (0%).
- Accent choice: only VieNeu ships labelled North/Central/South presets; for cloning models, accent is determined by the reference clip, so a Northern or Southern reference is the control knob.
- Because VieNeu's sampling rate is 48 kHz and most others are 22–24 kHz, VieNeu may sound "cleaner" in a mix even where its cloning similarity is lower; this is not captured by any metric above.

### Gaps
- No Vietnamese evidence found in this session for Qwen3-TTS, CosyVoice 3, VibeVoice, MOSS-TTS (31 languages, list not checked), Chatterbox Multilingual V3 (official list on the Viterbox card excludes Vietnamese, but V3's list was not verified), GPT-SoVITS Vietnamese, Dia, or Higgs Audio v2 specifically. The Fish S2 report gives no Vietnamese figures for Qwen3-TTS or CosyVoice 3. My unverified recollection is that Qwen3-TTS and CosyVoice 3 do not officially list Vietnamese; treat as unconfirmed.
- No human MOS / listening test comparing the current top candidates (F5-1000h, IndexTTS-2-vi, OmniVoice-vi, VieNeu v3, ZeroTTS, ViZipVoice, Viterbox) exists that I could find. All rankings rest on ASR-WER and embedding similarity.
- No measured long-form (8–15 min) stability data — drift, loudness consistency, prosody monotony — for any Vietnamese model.
- No per-model data on tone/diacritic-specific errors or on Northern-vs-Southern accent fidelity when cloning.
- EraX-Smile card is gated (401); its quality claims could not be read directly. ZeroTTS's full `docs/BENCHMARKS.md` and ZeroBench-TTS composition were not inspected. termanteus/omnivoice-vietnamese card returned 401.
- Demo samples were not listened to (text-only research); no first-hand audio judgement is included.

## 2. What do Vietnamese creators and the VN AI community actually use and recommend in 2026?

### Takeaway
Evidence retrievable by web search is thin and mostly blog/GitHub-level: VieNeu-TTS is the most visible and most downloaded Vietnamese-specific open model, F5-TTS Vietnamese fine-tunes are the default choice for self-hosted voice cloning, and ElevenLabs remains the convenience benchmark. Facebook groups, J2TEAM and voz threads were not reachable, so "what creators really use" is only weakly supported.

### Cited Findings
- Popularity proxy (HF API, 2026-11-27): VieNeu-TTS-v3-Turbo 2,381,887 downloads / 118 likes; hynt F5-TTS-Vietnamese-ViVoice 85,829 / 76; ViZipVoice 2,398; KhanhTTS-OmniVoice 2,001; viXTTS 1,147 / 100 likes; IndexTTS-2-vi 153; ZipVoice-2500h 91; Viterbox 60. — [HF API: VieNeu](https://huggingface.co/api/models/pnnbao-ump/VieNeu-TTS-v3-Turbo); [HF API: hynt F5](https://huggingface.co/api/models/hynt/F5-TTS-Vietnamese-ViVoice); [HF API: viXTTS](https://huggingface.co/api/models/capleaf/viXTTS)
- [AN] A Vietnamese blog post dated 2026-05-14 compares F5-TTS, XTTS v2 and ElevenLabs: ElevenLabs "most stable"; F5-TTS recommended when you have a GPU, high volume, or don't want to send voices out; XTTS v2 "khá ổn" for internal voiceover on weaker machines. It names the most common mistake as using a non-Vietnamese F5 checkpoint, followed by noisy/reverberant reference clips and reference transcripts that differ by a few words (voice becomes distorted). — [trancongthang.vn](https://trancongthang.vn/article/voice-clone-vi-2026)
- [AN] unikorn.vn calls VieNeu "the best open-source Vietnamese TTS project currently" (single author opinion); a mochiai.vn 2026 post groups VieNeu, VietTTS and viXTTS as strong starting points. — [unikorn.vn](https://unikorn.vn/p/vieneu-tts); [mochiai.vn](https://mochiai.vn/vi/blog/stt-tts-giong-noi-2026)
- [AN] A Vietnamese YouTube-production project (Nov 2026) chose VieNeu 0.5B for final narration and Piper only for draft timing, but purely on licence grounds; its planned listening comparison was never run. — [claude-film-lab issue #8](https://github.com/danny-exnodes/claude-film-lab/issues/8)
- Reported complaints with F5 Vietnamese: a user found local runs dropped words and emitted "ừm" sounds while the HF Space read fine; the developer attributed it to missing lowercasing and vinorm normalization (vinorm fails on Windows; vi_cleaner suggested as a weaker substitute). — [hynt/F5-TTS-Vietnamese-100h discussion #6](https://huggingface.co/hynt/F5-TTS-Vietnamese-100h/discussions/6)
- F5 copies noise from the reference; the Vietnamese F5 repo advises a clean, uninterrupted reference under 10 s. — [nguyenthienhy/F5-TTS-Vietnamese](https://github.com/nguyenthienhy/F5-TTS-Vietnamese)
- A reference clip longer than ~12 s gets clipped by F5 while the transcript is not, causing fast speech and mis-ordered words. — [SWivid/F5-TTS issue #1207](https://github.com/SWivid/F5-TTS/issues/1207)
- F5 fine-tuners report that larger, accurately transcribed data lowers WER and hallucination. — [SWivid/F5-TTS issue #849](https://github.com/SWivid/F5-TTS/issues/849)
- Trailing-silence / "keeps generating" failures are real and invisible to WER (IndexTTS-2 5/50 with one reference; OmniVoice 0.34 s and XTTS 0.53 s mean excess silence). — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md); [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)
- viXTTS authors themselves flag odd trailing sounds on sentences under 10 words. — [capleaf/viXTTS](https://huggingface.co/capleaf/viXTTS)

### Inferences
- The community pattern appears to be: VieNeu for "works out of the box, has ready Vietnamese voices"; F5 Vietnamese (hynt) for cloning a specific voice; XTTS/viXTTS is legacy. OmniVoice fine-tunes and ViZipVoice (both mid-2026) are the newer wave gaining traction (thousands of downloads within months).
- Most reported "robotic/garbled" F5 complaints trace to pipeline hygiene (normalization, lowercase, reference length/transcript) rather than model limits.

### Gaps
- No Facebook-group, J2TEAM, voz, Viblo or Vietnamese YouTube-tutorial content was retrieved (search tool is US-only; these communities are poorly indexed). Claims about what Vietnamese YouTubers predominantly use are therefore unverified.
- No r/LocalLLaMA thread specifically about Vietnamese TTS was found.
- No community listening polls or blind A/B results found.

## 3. Text normalization, chunking and reference-audio practice

### Takeaway
Rule-based Vietnamese normalizers handle numbers/units/abbreviations acceptably but all fail on English loanwords and foreign names; the measured best approach is rules plus a transliteration step (small model, dictionary, or an LLM), and LLM transliteration is only modestly accepted by native review (~31%). For F5-style models: lowercase normalized text, a clean ≤10 s reference with an exact transcript, sentence-level chunks, crossfade joins.

### Cited Findings
- [3P, small hand-written set by one person] Held-out normalization test (60 sentences, exact-match): vitts 0.2 + transliteration 70%; vietnormalizer 0.2.3 47%; vitts rules only 38%; soe-vinorm 0.3.2 28%; vinorm 2.0.7 20%. By category: numbers — vitts 100%, soe-vinorm 75%, vinorm 50%, vietnormalizer 25%; units — 100 / 50 / 25 / 0%; abbreviations — vitts, vinorm, soe-vinorm 100%, vietnormalizer 0%; loanwords — vinorm and soe-vinorm 0%, vietnormalizer 61%, vitts+translit 67%; acronyms — vitts+translit 75%, vietnormalizer 50%, soe-vinorm 25%, vinorm 0%. Speed: soe-vinorm 0.4 ms/sentence, vinorm 30 ms, vitts+translit ~296 ms. On an earlier held-out set soe-vinorm scored 76% and vinorm 59%. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- [3P] Loanword transliteration, blind review by one native speaker of ~150 words: gpt-4o-mini few-shot accepted 30.9% (zero-shot 30.2%); the 17.7k-pair vietnormalizer dictionary itself 27.5%; a 5.6M-param character Transformer 24.8%; Qwen2.5-7B-Instruct few-shot 14.8% (keeps English, inserts Chinese characters or invents letters); vietnormalizer rules 4.0%. — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- The hynt F5 and ZipVoice models were trained on lowercase text with default punctuation kept, so inference text should match. — [hynt/F5-TTS-Vietnamese-ViVoice](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice); [hynt/ZipVoice-Vietnamese-2500h](https://huggingface.co/hynt/ZipVoice-Vietnamese-2500h)
- The hynt F5 Space uses vinorm for numbers/punctuation; vinorm breaks on Windows. — [HF discussion #6](https://huggingface.co/hynt/F5-TTS-Vietnamese-100h/discussions/6)
- ViZipVoice's reference pipeline: soe-vinorm → clean spaces around punctuation → split into sentences → 1-word sentences use ≥24 steps and speed 0.6, 2–4-word sentences speed 0.8 → generate per segment → merge with ~180 ms silence, 80 ms crossfade, fade-in/out. — [contextboxai/ViZipvoice](https://huggingface.co/contextboxai/ViZipvoice)
- Viterbox: auto sentence split, `sentence_pause_ms` 500, `crossfade_ms` 50, max ~40 s audio per generation. — [dolly-vn/viterbox](https://huggingface.co/dolly-vn/viterbox)
- VieNeu handles normalization/phonemization internally via sea-g2p (Vietnamese + English) and supports En–Vi code-switching natively. — [VieNeu-TTS-v3-Turbo card](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo)
- ZeroTTS claims to read dates like `31/12/2025` and acronyms from raw text without a normalizer (1.75% WER on its "challenging" subset) [AR]. — [ZeroTTS card](https://huggingface.co/Pragmaticl/ZeroTTS)
- IndexTTS-2 Vietnamese "is not robust to noisy transcripts; clean text is required". — [dinhthuan/index-tts-2-vietnamese](https://huggingface.co/dinhthuan/index-tts-2-vietnamese)
- Reference-audio practice for F5-style cloning: clean, no music/noise/reverb, single speaker, natural pace; tens of seconds of clean audio beat minutes of dirty audio as source material; transcript must match exactly; convert to mono 24 kHz with ffmpeg. — [trancongthang.vn](https://trancongthang.vn/article/voice-clone-vi-2026). Keep the clip under 10 s and uninterrupted. — [nguyenthienhy/F5-TTS-Vietnamese](https://github.com/nguyenthienhy/F5-TTS-Vietnamese). Clips above ~12 s are truncated and desync from the transcript. — [F5-TTS issue #1207](https://github.com/SWivid/F5-TTS/issues/1207). Leaving ref_text empty falls back to whisper-large-v3-turbo, which may mis-transcribe Vietnamese. — [F5-TTS discussion #774](https://github.com/SWivid/F5-TTS/discussions/774)
- The reference clip's recording quality is inherited by the output (phone reference UTMOS 1.82 → outputs ~2.0–2.2). — [ViTTS-Bench RESULTS.md](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- A general audiobook tool defaults to ~40-word segments split at paragraph/sentence/phrase boundaries, with ASR validation and retries keeping the most accurate take, and per-segment loudness levelling. — [tts-audiobook-tool](https://github.com/anethema/tts-audiobook-tool)

### Inferences
- Recommended front-end for a YouTube pipeline: deterministic rules for numbers/dates/units (soe-vinorm or vitts are fast and adequate) plus an LLM pass only for English words/foreign names/acronyms, backed by a hand-maintained pronunciation dictionary for recurring terms — since even gpt-4o-mini is accepted only ~31% of the time in blind review, channel-specific overrides will matter more than the choice of library.
- A local 7B model is a poor transliterator per the one test; if an LLM normalizer is used it should be a strong model with few-shot examples and output validation (Vietnamese syllables only).
- Record/choose the reference clip in studio-like conditions: it sets the ceiling for output fidelity as much as the model does.

### Gaps
- No benchmark of underthesea's text-normalization for TTS, and no evaluation of sea-g2p's normalizer versus the others, was found.
- No published study on optimal chunk length for Vietnamese F5 (characters/seconds per chunk) — only tool defaults.
- The normalization benchmark is small (60 sentences), single-author, and the top system is the benchmark author's own.

## 4. Automatic quality evaluation in a pipeline (Vietnamese and Japanese)

### Takeaway
ASR round-trip WER/CER with PhoWhisper-large (Vietnamese) plus ECAPA-TDNN speaker similarity plus a duration/silence check is the de-facto practice and works for regression gating; UTMOS-style predictors are English-trained, unvalidated for Vietnamese and Japanese, and should only be used as a relative signal within one voice/reference.

### Cited Findings
- PhoWhisper-large round-trip WER is used by ViTTS-Bench and by the MixiSpeech paper (WER/CER after text normalization); the VLSP 2026 baseline uses a Vietnamese Zipformer ASR; the VLSP 2025 task used ChunkFormer; OmniVoice used Whisper-large-v3 for non-English/Chinese sets. — [ViTTS-Bench](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md); [MixiSpeech](https://arxiv.org/pdf/2610.25394); [vinv-tts-baseline](https://github.com/trantranuit/vinv-tts-baseline); [VLSP 2025](https://aclanthology.org/2025.vlsp-1.13.pdf); [OmniVoice](https://arxiv.org/html/2604.00688v2)
- WER blind spots: ASR ignores trailing silence, so a "runaway" check (seconds-per-word > 3× the model's median) or excess-silence measure is needed; tongue twisters are hard for the ASR too; ASR's own error floor on real speech was not measured. — [ViTTS-Bench](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- Speaker similarity: ECAPA-TDNN (speechbrain spkrec-ecapa-voxceleb) cosine worked; `wavlm-base-plus-sv` was dropped because it gave an unrelated female voice 0.94, "mostly separating gender". — [ViTTS-Bench](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md). The Open TTS Leaderboard uses WavLM-large + ECAPA-TDNN (Seed-TTS-Eval setup) and reports UTMOS for English only. — [open-tts-leaderboard](https://github.com/huggingface/open-tts-leaderboard)
- UTMOS22 is English-trained; in ViTTS-Bench it ranked non-cloning MMS (2.74) and Piper (2.37) above every cloning model and scored the reference recording itself 1.82. — [ViTTS-Bench](https://raw.githubusercontent.com/yoonjae26/vietnamese-tts/main/docs/RESULTS.md)
- UTMOS disagreed with humans in the MixiSpeech study: F5 (200h) had the highest UTMOS22-Strong (2.68) but the lowest human naturalness (2.60/5), while XTTS-v2 had UTMOS 2.26 and human naturalness 4.52. — [MixiSpeech](https://arxiv.org/pdf/2610.25394)
- A TTS technical report states UTMOS validity for non-English languages including Japanese "has not been formally established" and treats cross-language scores as approximate proxies. — [T5Gemma-TTS report, arXiv 2604.01760](https://arxiv.org/html/2604.01760v1)
- A low-resource adaptation study found UTMOS predicted the highest MOS for zero-shot audio even when intelligibility was much worse, with Japanese and Vietnamese CER above 40% in that setting. — [arXiv 2406.08911](https://arxiv.org/html/2406.08911v1)
- ASR-validate-and-retry at segment level (keep the take with fewest word errors) is already implemented in an open audiobook tool. — [tts-audiobook-tool](https://github.com/anethema/tts-audiobook-tool)

### Inferences
- Practical gate per chunk: normalize both texts → PhoWhisper-large (VI) or a Japanese-capable Whisper large-v3 (JA, score with CER since Japanese has no word boundaries) → regenerate if error exceeds a threshold; add duration-per-syllable and trailing-silence checks; ECAPA cosine against the reference to detect voice drift across a 10–15 min video.
- Use UTMOS (or UTMOSv2) only to compare takes of the same voice/reference, never to choose between models or languages; final model choice needs a human listening pass by a native speaker.
- Tone errors that produce a different valid Vietnamese word may or may not be caught by ASR (language-model priors can "correct" them), so WER likely under-reports tone/diacritic mistakes.

### Gaps
- No study validating UTMOS, UTMOSv2, DNSMOS or any MOS predictor against human ratings specifically for Vietnamese or Japanese TTS was found.
- No measurement of PhoWhisper's error floor on clean human Vietnamese narration in a TTS-eval context, and no evidence on how well ASR round-trip catches tone errors.
- Japanese-specific evaluation practice (which ASR, kanji/kana normalization before CER) was not researched in depth here.

## 5. OpenAI-compatible multi-backend TTS servers (switch engine per language)

### Takeaway
No single maintained open-source server was found that exposes `/v1/audio/speech` over the Vietnamese-quality engines above; existing servers are either single-engine (VieNeu's own, Chatterbox-TTS-Server) or cover engines without good Vietnamese (Speaches: Piper/Kokoro; openedai-speech: Piper/XTTS). The realistic design is a thin router in front of per-engine servers, or TTS-WebUI's OpenAI extension.

### Cited Findings
- VieNeu-TTS ships its own OpenAI-compatible server (`POST /v1/audio/speech` PCM/WAV, chunked or SSE; `/v1/models`, `/v1/voices`, `/health`; 16 concurrent GPU streams by default). — [VieNeu-TTS README](https://raw.githubusercontent.com/pnnbao97/VieNeu-TTS/main/README.md)
- Speaches: OpenAI-compatible speech server, STT via faster-whisper, TTS via Piper and Kokoro. — [speaches.ai](https://speaches.ai/); [speaches-ai/speaches](https://github.com/speaches-ai/speaches)
- openedai-speech: OpenAI-compatible server routing to Piper or Coqui XTTS-v2 with voice cloning; Docker Compose setup with manual model paths. — [runlocalai.co](https://www.runlocalai.co/apps/openedai-speech); [self-hosted-tts-servers list](https://github.com/charetterat/self-hosted-tts-servers)
- TTS-WebUI (rsxdalv): MIT code; extensions for F5-TTS, Chatterbox, Kokoro, CosyVoice, VibeVoice, OmniVoice, XTTSv2, Piper, GPT-SoVITS, Index-TTS2; an "OpenAI TTS API extension" serves `http://localhost:7778/v1/audio/speech` (used with SillyTavern/OpenWebUI); the page does not state which engines the endpoint covers. 3.3k stars. — [rsxdalv/TTS-WebUI](https://github.com/rsxdalv/TTS-WebUI)
- Chatterbox-TTS-Server (devnen): Web UI + OpenAI-compatible `/v1/audio/speech` and `/v1/audio/voices`, voice cloning, audiobook-scale text processing, for the Chatterbox family only. — [devnen/Chatterbox-TTS-Server](https://github.com/devnen/Chatterbox-TTS-Server)
- open-unified-tts: OpenAI-compatible API unifying multiple backends with smart chunking, but archived by its owner on 2026-08-03. — [loserbcc/open-unified-tts](https://github.com/loserbcc/open-unified-tts)
- AllTalk is listed alongside Speaches, openedai-speech, LocalAI, openai-edge-tts and Chatterbox-TTS-Server as working with a custom OpenAI-compatible URL in a client plugin PR. — [obsidian-voice PR #76](https://github.com/chrisurf/obsidian-voice/pull/76)
- Other single-purpose OpenAI-compatible servers: VibeVoice-Realtime-0.5B server; voicebox (faster-whisper + Piper/Kokoro); jakezp/openai-tts-server (Kokoro, StyleTTS2, Piper). — [vibevoice-realtime-openai-api](https://github.com/marhensa/vibevoice-realtime-openai-api); [agjs/voicebox](https://github.com/agjs/voicebox); [jakezp/openai-tts-server](https://github.com/jakezp/openai-tts-server)
- Non-OpenAI multi-engine tooling with long-form handling: ComfyUI TTS-Audio-Suite (Qwen3-TTS, CosyVoice 3, IndexTTS-2, Chatterbox classic/multilingual incl. a Viterbox community option, F5-TTS, Higgs Audio 2/3, VibeVoice; "unlimited text length", SRT timing) and tts-audiobook-tool (Fish S2-Pro, Higgs V2, IndexTTS2, MOSS-TTS v1.5, OmniVoice, Qwen3-TTS, VibeVoice, Chatterbox; last changelog entry 2026-11-21). — [TTS-Audio-Suite](https://github.com/diodiogod/TTS-Audio-Suite); [tts-audiobook-tool](https://github.com/anethema/tts-audiobook-tool)
- viXTTS's tokenizer covers Japanese among 18 languages, but the authors state non-Vietnamese quality after fine-tuning is untested. — [capleaf/viXTTS](https://huggingface.co/capleaf/viXTTS)

### Inferences
- Simplest abstraction for a Vietnamese + Japanese pipeline: define the pipeline's TTS interface as OpenAI `/v1/audio/speech` and route by the `model` field — VieNeu's native server for Vietnamese presets; a ~50-line FastAPI shim around F5-TTS-Vietnamese / IndexTTS-2-vi / OmniVoice-vi for cloned Vietnamese; and any Japanese-capable OpenAI-compatible server for Japanese. Per-engine processes also isolate conflicting Python dependencies (e.g. VieNeu pins transformers 4.57.6).
- TTS-WebUI is the only existing project found that could plausibly serve F5, OmniVoice and IndexTTS-2 behind one OpenAI endpoint, but whether a custom Vietnamese checkpoint can be selected through that endpoint is unverified.

### Gaps
- GitHub API access was unavailable in this session, so current maintenance status (last commit, archived flag) of Speaches, openedai-speech, AllTalk, TTS-WebUI and Chatterbox-TTS-Server was not confirmed; TTS-WebUI's newest changelog entry reads "May" with no year.
- Not verified: whether TTS-WebUI's OpenAI extension or AllTalk can load Vietnamese fine-tuned checkpoints (hynt F5, IndexTTS-2-vi, OmniVoice-vi), and AllTalk's current engine list.
- Japanese engine quality was out of scope for this note and is not assessed.
