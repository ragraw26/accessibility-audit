# Closing the Accessibility Gap in American Entertainment

**Open-source tools for measuring, and eventually fixing, the accessibility gap across U.S. streaming platforms**

**Live site:** https://ragraw26.github.io/accessibility-audit/

Built by [Rajat Agrawal](https://github.com/ragraw26), Analytics Engineer, IMDb (An Amazon company) | 13+ years in data engineering and analytics

---

## The Problem, Briefly

More than 50 million Americans have some degree of hearing loss. Over 8 million have a vision-related disability. Nearly 45 million speak Spanish as their primary home language, and tens of millions more speak Mandarin, Tagalog, Vietnamese, or Arabic at home. For a large share of these people, American streaming entertainment is functionally inaccessible: not because the content doesn't exist, but because accurate captions, audio description, and multilingual accessibility features are inconsistently available, unevenly enforced, and almost never measured at a national, cross-platform level.

Some platforms, Netflix most notably, have made real, voluntary investments in accessibility. That's a good thing, and this project doesn't dispute it. But one platform solving accessibility for its own catalog is not the same as solving the problem for the thousands of titles and dozens of platforms that make up the rest of the American streaming ecosystem. Nobody currently measures the gap across the whole ecosystem. This project is a first step toward building that measurement layer, openly, so that platforms, regulators, researchers, and disability advocacy organizations have a shared, evidence-based starting point.

## What's in This Repository

```
accessibility-audit/
├── README.md                          (this file)
├── index.html                         Live site: dashboard, platform scorecard, gap charts
├── analytics.html                     Original analysis in 4 tabs: caption quality, coverage,
│                                       language gap, named entity fragmentation
├── whisper.html                       Interactive caption demo: pick a show, watch the audit run
├── live.html                          Live audit: query any title's current platform availability
├── report.html                        Static written report version of the scorecard
├── prototype/
│   ├── accessibility_audit.py         Cross-platform accessibility audit engine (v0.1)
│   ├── caption_auditor.py             Caption quality auditor: FCC/WCAG/style-guide timing
│   │                                   and readability checks, plus AD-insertable gap detection
│   ├── wer_comparator.py              WER scorer with separate named-entity error rate:
│   │                                   the before/after benchmark for caption correction
│   ├── ad_pipeline.py                 Audio description pipeline: gap detection, frame
│   │                                   extraction, length-budgeted VLM description, TTS
│   ├── accessibility_scorecard.csv    Sample output, small demo dataset
│   ├── accessibility_scorecard_expanded.json   22 platform-title pairs, 20 titles
│   ├── tokenizer_analysis.json        Whisper tokenizer fragmentation, 39 proper nouns, 5 shows
│   └── whisper_analysis.json          Documented caption error examples with IMDb corrections
├── pipeline/
│   └── dbt/                           Dimensional model: star schema, dbt tests, SCD2
│                                       snapshots, platform-name normalization seed
└── docs/
    ├── architecture.md                System design: target architecture, data model,
    │                                   quality gates, scaling and cost path
    └── literature_review.md           Survey of the academic research, 9 peer-reviewed papers
```

## The Accessibility Audit Engine (Prototype v0.1)

This is the seed of the larger measurement infrastructure the project is working toward. In its current form, it:

- Pulls publicly available title metadata (genre, original language, U.S. streaming platform availability) from [The Movie Database (TMDb)](https://www.themoviedb.org/), a free, community-maintained, public API
- Optionally cross-references audio-description presence against the [Audio Description Project (ADP)](https://adp.acb.org), a real, authoritative, public directory maintained by the American Council of the Blind; see "A Key Finding" below
- Falls back to manually compiled, publicly documented accessibility information (closed captions and audio description) from platform help-center pages where ADP isn't available or doesn't have a confirmed match
- Produces a small-scale accessibility scorecard, the same shape of output a production version would generate continuously across millions of titles

**This deliberately uses only public data.** No proprietary IMDb or Amazon internal systems are touched anywhere in this code. That's not just a legal precaution, it's a design choice, because a measurement tool that only works with access to one company's internal data isn't infrastructure the rest of the industry, independent researchers, or advocacy organizations could ever use. Anyone can run this script with a free TMDb API key.

### A Key Finding: The Audio Description Project Already Exists

While building this prototype, I found that audio-description presence specifically already has a real, authoritative, public data source: the **Audio Description Project (ADP)**, an initiative of the American Council of the Blind, at [adp.acb.org](https://adp.acb.org). ADP maintains a searchable directory of titles with confirmed audio description, filterable by provider, genre, rating, media type, and even language, with thousands of titles catalogued per major platform, as of mid-2026, roughly 7,771 titles for Prime Video, 3,143 for Netflix, 1,389 for Disney+, 674 for Hulu, and 313 for Peacock.

This matters for two reasons. First, it means a production version of this project should integrate with or partner with ADP for audio-description presence data, rather than re-deriving it by hand, that work is already done, by people closer to the affected community than I am. Second, and more importantly, ADP's existence actually sharpens the case for the rest of this project: ADP tracks whether audio description *exists*, but doesn't track caption *accuracy*, doesn't have a comparable directory for caption presence at all, and doesn't structurally track non-English-language caption or audio-description availability per title. The measurement gap this project is built to close isn't "nobody tracks accessibility at all", it's narrower and more specific than that, and ADP's example is genuinely useful evidence for what a well-built, community-trusted accessibility data resource can look like.

The current script (`accessibility_audit.py`) includes a working `adp_lookup()` function that queries ADP's public search directly. Set `USE_ADP=1` to enable it. It requires outbound network access to adp.acb.org and falls back gracefully to the manual dataset if that access isn't available, for example, automated/sandboxed environments often restrict outbound network access to an explicit allowlist that wouldn't include adp.acb.org by default.

### Quick Start

```bash
# 1. Get a free TMDb API key: https://www.themoviedb.org/settings/api
export TMDB_API_KEY="your_key_here"

# 2. (Optional) Enable live Audio Description Project lookups
export USE_ADP=1

# 3. Run the audit
cd prototype
python accessibility_audit.py

# Output: accessibility_scorecard.csv and accessibility_scorecard.json
```

Without an API key, the script runs in offline demo mode using a small set of realistic mock data, so you can see the expected output format and the title/platform/accessibility join logic without needing to sign up for anything first.

### What the Current Sample Shows

Even at a sample size of 10 titles, the prototype's offline demo surfaces the exact pattern this project is built to study at scale: some platform/title pairs have well-documented captions and audio description, some have captions but no audio description (notably true for non-English-language titles in the sample), and several have no public accessibility documentation at all, which is itself a finding, not a gap in the script. Nobody is currently tracking this systematically across platforms and languages together. That absence of data is the core problem.

### Where This Goes Next

The roadmap, roughly in order:

1. **Build a real ADP integration, properly.** The current `adp_lookup()` function does a basic presence check against ADP's public search. A real integration would either parse ADP's full result data (provider, language, genre) per title, or, better, reach out to ADP directly about a structured data-sharing partnership, since they're the authoritative source and a scraping relationship isn't the right long-term foundation.
2. **Scale the public-data version.** Expand from 10 titles to several hundred or a few thousand, with more rigorous caption-presence and caption-language research to complement ADP's audio-description data, to produce a genuinely useful public scorecard rather than a proof of concept.
3. **AI-powered caption quality assessment.** Building on recent published research (see `docs/literature_review.md`), layer a large-language-model-based correction pass on top of automatic speech recognition output, following the approach demonstrated by Fathallah, Bhole & Staab (2024).
4. **Automated audio description generation.** Following published architectures like LLM-AD (Chu, Wang & Abrantes, 2024) and MMAD (Ye et al., 2024), prototype a multimodal pipeline that generates draft audio description for video content lacking it.
5. **Multilingual delivery layer.** Extend the above to address the specific intersection of disability and language access documented in Desai, Alharbi, Hsueh, Ladner & Mankoff (2025); see the literature review for details.

## Research Foundation

This project doesn't start from scratch. A growing body of recent academic research, much of it from 2024 and 2025, has already demonstrated that the core technical building blocks work: LLMs can meaningfully correct AI-generated caption errors, multimodal models can generate usable audio description without retraining, and researchers have begun documenting (through direct interviews) how badly current tools serve people who need both disability and language accommodations at once.

What's been missing is the production-scale measurement and deployment infrastructure that connects that research to the actual content streaming into American homes every night. See [`docs/literature_review.md`](docs/literature_review.md) for a full survey of the relevant papers, written for a general technical audience rather than as an academic literature review.

## The Measurement Suite

Three tools now cover the three axes of caption accessibility, all standard library, all runnable with a `--demo` flag:

- **Coverage**: `accessibility_audit.py` answers which titles on which platforms have which features documented.
- **Form**: `caption_auditor.py` checks any SRT/WebVTT file against published timing and readability thresholds (reading speed, line length, cue duration, sync), and finds every dialogue gap long enough to insert audio description. Thresholds are language profiles, not one global number: Netflix's Spanish style guides cap reading speed at 17 cps versus 20 for English, so the built-in Spanish demo (`--demo-es`) includes a cue at 19.2 cps that passes as English captions and fails as Spanish ones. That single cue is the multilingual accessibility argument in miniature: supporting captions and supporting accessible Spanish captions are different engineering claims.
- **Accuracy**: `wer_comparator.py` scores captions against a reference transcript, reporting overall word error rate and, separately, named-entity error rate. In the built-in demo, raw ASR scores 41.7% WER overall but 80% on entity occurrences, which is the whole argument of this project in two numbers.

## Beyond Streaming: The Same Problem in Healthcare, Education, and Legal Captioning

While building the entertainment analysis, I ran the identical tokenizer method on three other specialized vocabularies. The results were worse than entertainment:

| Domain | Terms tested | Error risk | Worst example |
|---|---|---|---|
| Prescription drug names | 10 | 100% | semaglutide, hydrochlorothiazide (5 tokens each) |
| STEM lecture terminology | 10 | 85% | eigenvalue, stoichiometry (3 tokens) |
| Clinical terms | 5 | 80% | echocardiogram (5 tokens) |
| Legal terms of art | 5 | 80% | habeas corpus, subpoena (4 tokens) |
| Entertainment names | 39 | 47% | Ehrmantraut (6 tokens) |

Every drug name tested fragments into three or more tokens. Captioned telehealth visits, university lectures, and court transcription all run specialized vocabulary through the same ASR pipeline, under the same ADA and Section 508 obligations, and each domain already has a canonical entity source to ground the correction (RxNorm for medications, course catalogs for lectures, case-law databases for courts). Entertainment is the proving ground here because it has the richest public entity source; the architecture transfers. Data: `prototype/cross_domain_tokenizer_analysis.json`.

## Policy Context

The U.S. has had a federal legal framework requiring accessible media since the ADA (1990) and the CVAA (2010). Enforcement and engineering reality haven't kept pace: FCC audio description requirements won't reach full national coverage until 2035, internet-only streaming content has significant gaps in legal coverage, and more than 25,000 digital accessibility lawsuits have been filed in the U.S. since 2018.

## Why This Project Exists

I work in data engineering in the entertainment industry, and I think this is a solvable problem that hasn't been solved because nobody has built the measurement layer that would let anyone, platforms, regulators, researchers, or advocates; see the gap clearly and prioritize fixing it. This repository is an early, honest, public step in that direction: not a finished platform, but a working starting point, built entirely on data anyone can access, that I plan to keep building on in the open.

If you work in accessibility research, disability advocacy, or streaming media engineering and any of this is useful or wrong in ways I should know about, I'd genuinely like to hear from you.

## License

MIT. See [`LICENSE`](LICENSE). Use it, adapt it, build on it; that is the point.

## Citations

Full citations for all academic research referenced above are in [`docs/literature_review.md`](docs/literature_review.md).
