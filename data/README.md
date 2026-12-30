# Data

Input data for the project: the LUMIERE scans used to build the synthetic PACS, and the request templates for the benchmark.

| Path | What it is | In git? | Where it comes from |
|---|---|---|---|
| `lumiere/` | Brain MRI scans and patient demographics | No | Downloaded by hand (look below) |
| `placeholder/` | One empty image, used for the non-brain exams in the conditioned PACS | No | Created by `build_conditioned_pacs.py` when needed |
| `requests/` | Request templates | Yes | Written by hand |

Everything else in this folder is ignored by git.

## LUMIERE

Longitudinal glioblastoma MRI with expert RANO ratings: 91 patients and 638 studies, of which 599 have all four sequences (T1, contrast-enhanced T1, T2 and FLAIR).

> **Non-commercial use only.** Do not commit or redistribute the data. This includes the built PACS, which contains copies of the scans.

### Setup

1. Download the imaging archive and the CSV files from [Figshare](https://doi.org/10.6084/m9.figshare.c.5904905.v1).
2. Extract them into `data/lumiere/`, to match the layout below.
3. From the root of the repo, install the dependencies and try a small build first:

   ```bash
   uv sync
   make pacs-clean NUM=5
   ```

4. Then build both PACS with all 91 patients, and print a summary:

   ```bash
   make pacs-clean pacs-conditioned
   make check
   ```

Each build replaces the previous version of that PACS. It copies the scans it uses to `environment/pacs/`, so leave enough disk space for both PACS as well as the original data.

### Expected layout

```
data/lumiere/
├── LUMIERE-Demographics_Pathology.csv
├── *.csv                                  # other tables, not used by the build
└── Imaging/
    └── Patient-001/
        └── week-000-1/
            ├── T1.nii.gz
            ├── CT1.nii.gz                 # contrast-enhanced T1
            ├── T2.nii.gz
            ├── FLAIR.nii.gz
            ├── DeepBraTumIA-segmentation/ # not used by the build
            └── HD-GLIO-AUTO-segmentation/ # not used by the build
```

Study folders are named `week-<week>` or `week-<week>-<n>`. The week is counted from the patient's pre-operative scan, and `<n>` separates studies from the same week.

### What the build uses

- **Scans:** the four images in the main folder of each study, which are the original scans without the skull. They are not aligned with each other.
- **Demographics:** the `Patient`, `Sex` and `Age at surgery (years)` columns. Names, IDs and dates in the PACS are synthetic.
- **Skipped studies:** any study missing one of the four sequences is left out, with a warning.

### Citation

Suter, Y. et al. *The LUMIERE dataset: Longitudinal Glioblastoma MRI with expert RANO evaluation.* Scientific Data 9, 768 (2022). https://doi.org/10.1038/s41597-022-01881-7

## Requests

> **Work in progress.** The templates and their format may still change.

Benchmark requests, written in Portuguese, with placeholders such as `<patient-id>` in place of real values.

| File | Contents |
|---|---|
| `single_turn_templates.csv` | Requests made in a single message |
| `multi_turn_templates.csv` | Requests made over several messages (still empty) |

Columns of `single_turn_templates.csv`:

| Column | Meaning | Example |
|---|---|---|
| `id` | Group number + request number, three digits each | `001003` |
| `group` | Type of request | `list_studies` |
| `request` | The template text | `Que RMs temos <do> <patient-name>?` |
| `request-set` | Request set the template belongs to | `clean` |
| `tool-calls` | Expected tools, in order, separated by `>` | `search_patients > search_studies` |
| `batch-sizes` | Numbers of patients to test, for multi-patient requests; otherwise empty | `2 3 4 5` |

Keep `id` as text when opening the file: spreadsheet apps and pandas drop the leading zeros by default.
