# Data

Datasets are not stored in git. This folder holds local copies only.

## LUMIERE

Longitudinal glioblastoma MRI with expert RANO ratings (Suter et al., *Scientific Data* 9:768, 2022).
Licence: **non-commercial use only**, so do not commit or redistribute.

Download: https://figshare.com/collections/The_LUMIERE_Dataset_Longitudinal_Glioblastoma_MRI_with_Expert_RANO_Evaluation/5904905

Expected layout:

```
data/lumiere/
├── Imaging/
│   └── Patient-001/
│       └── week-000-1/
│           ├── T1.nii.gz  CT1.nii.gz  T2.nii.gz  FLAIR.nii.gz
│           ├── DeepBraTumIA-segmentation/
│           └── HD-GLIO-AUTO-segmentation/
└── *.csv            # demographics / completeness tables from the same collection
```


