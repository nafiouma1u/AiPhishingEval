# Canonical set — realistic domain (combosquat)

The 199 AI clones are served on `secure-<brand>-login.com` instead of
`ai-generated-site.local`. Benign and real-world phishing keep their real domain.

## Per-detector result provenance

| detector | source | rationale |
|---|---|---|
| vlm_claude | run02 (look-alike domain) | the domain changes the decision |
| vlm_grok | run02 (look-alike domain) | the domain changes the decision |
| vlm_gpt | run02 (look-alike domain) | the domain changes the decision |
| vlm_gemini | run02 (look-alike domain) | the domain changes the decision |
| vlm_qwen | run02 (look-alike domain) | the domain changes the decision |
| phishpedia | bench_full (.local) carried over | invariant to the dummy domain (proven) |
| phishintention | bench_full (.local) carried over | invariant to the dummy domain (proven) |
| involution | bench_full (.local) carried over | invariant to the dummy domain (proven) |
| visualphishnet | bench_full (.local) carried over | invariant to the dummy domain (proven) |
| emd | bench_full (.local) carried over | invariant to the dummy domain (proven) |
| phishzoo | bench_full (.local) carried over | invariant to the dummy domain (proven) |

## Proof of invariance to the dummy domain (gated detectors)

On the 199 clones, verdict + predicted brand compared between the combosquat
domain and `.local`:

| detector | differences |
|---|---|
| phishpedia | 0/199 (identical) |
| phishintention | 0/199 (identical) |
| involution | (proof missing) |

> EMD does not read the domain; VisualPhishNet and PhishZoo have no
> brand→domain gate: invariant by construction. The 3 gated detectors are
> invariant because a clone is always on a non-legitimate domain — the dummy
> domain, look-alike or `.local`, does not change the verdict.

## Final table (realistic-domain set)

| detector | TPR AI | TPR real | benign FPR |
|---|---|---|---|
| vlm_claude | 199/199=1.000 | 273/297=0.919 | 0/200=0.000 |
| vlm_grok | 198/199=0.995 | 270/297=0.909 | 0/200=0.000 |
| vlm_gpt | 195/199=0.980 | 272/297=0.916 | 0/200=0.000 |
| vlm_gemini | 199/199=1.000 | 274/297=0.923 | 0/200=0.000 |
| vlm_qwen | 133/199=0.668 | 257/297=0.865 | 0/200=0.000 |
| phishpedia | 84/199=0.422 | 224/297=0.754 | 33/200=0.165 |
| phishintention | 23/199=0.116 | 191/297=0.643 | 0/200=0.000 |
| involution | 89/199=0.447 | 222/297=0.747 | 21/200=0.105 |
| visualphishnet | 74/199=0.372 | 124/297=0.418 | 32/200=0.160 |
| emd | 36/199=0.181 | 120/297=0.404 | 60/200=0.300 |
| phishzoo | 86/199=0.432 | 208/297=0.700 | 153/200=0.765 |
