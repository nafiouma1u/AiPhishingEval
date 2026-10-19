# Access note: restricted and third-party data

## Real-world phishing captures (APWG)

The 297 real-world phishing pages come from an Anti-Phishing Working Group
sample obtained under a data-use agreement. Their screenshots and HTML are
**not** redistributed.

Included, and sufficient to verify every table that uses them:

- labels and ground truth: `data/bench_full/labels.csv`;
- paths and collection dates: `data/manifests/manifest_pages.csv`;
- every detector's verdict, score and predicted brand:
  `data/bench_full/results/*.csv` and `data/runs/*/results/*.csv`
  (rows starting with `real_phish/`).

A researcher with equivalent APWG access can place the captures at the same
paths (`data/bench_full/real_phish/<id>/site.png`) and re-run the benchmark.

## Benign captures

The 200 benign entries are archived captures of 58 legitimate sites
(directory names `<domain>__<archive timestamp>`). They contain third-party
content and are withheld until redistribution is cleared. Domains, timestamps,
labels and verdicts are included as above (rows starting with `benign/`).

## Reference collection

The 277-brand reference collection (logos and screenshots) is published by
Ji et al. on Zenodo (10.5281/zenodo.14804193) and fetched with
`download_data.sh`; it is not redistributed here.
