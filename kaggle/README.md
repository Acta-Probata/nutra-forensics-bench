# Kaggle kit — Nutra-Forensics-Vision

Ready-to-publish Kaggle package for the public dataset **`actaprobata/nutra-forensics-vision`** (future dedicated
`actaprobata` account; no other account or project name appears here).

## Contents

- `dataset-metadata.json` — Kaggle dataset metadata (id `actaprobata/nutra-forensics-vision`, licence
  `CC-BY-4.0`, description, keywords).
- `notebooks/01_supplement_forensics_quickstart.ipynb` — executable quickstart notebook: stoichiometry
  (magnesium bisglycinate 14.10 % elemental), heavy-metals exposure conversion (`mg/kg × g/day = µg/day`),
  OpenCOA CAS check-digit validation, and reading the sample rows when the dataset is mounted.

## Publish (after a human review and explicit GO)

The Kaggle CLI uploads the folder that contains `dataset-metadata.json`. Stage the large Parquet files, the
card and one preview image next to the metadata, then create the dataset publicly:

```bash
mkdir -p kaggle/staging
cp dataset-metadata.json kaggle/staging/
cp data/vision_v1/train.parquet data/vision_v1/test.parquet kaggle/staging/
cp data/vision_v1/README.md kaggle/staging/README.md
cp data/vision_v1/samples/type1.png kaggle/staging/preview_type1.png
kaggle datasets create -p kaggle/staging -u        # public dataset
# later versions:
kaggle datasets version -p kaggle/staging -m "v1.0.0"
```

The notebook is uploaded separately as a code notebook (`kaggle kernels push -p kaggle/notebooks` once the
notebook folder carries its own `kernel-metadata.json`), or opened directly in a Kaggle notebook after the
dataset is mounted at `/kaggle/input/nutra-forensics-vision`.

## Limits

Synthetic training images only (fictional laboratories, watermark, no real certificate); licence CC BY 4.0 with
the TDM opt-in of the dataset card; documentary layer only, no clinical or wet-lab claim.
