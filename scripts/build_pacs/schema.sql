/*
This schema is meant to mimick the way an actual PACS structures data,
copying the top three levels of DICOM's hierarchy: 
    Patient->Study->Series->(Instance)

Each level gets a table, each column is a real DICOM attribute, and each
table points to its parent level.
*/

PRAGMA foreign_keys = ON; 

CREATE TABLE patients(
    patient_id TEXT PRIMARY KEY, -- (0010,0020) hospital record number
    patient_name TEXT NOT NULL, -- (0010,0010) DICOM style: "SILVA^JOAO"
    birth_date TEXT NOT NULL, -- (0010,0030) YYYYMMDD
    sex TEXT NOT NULL CHECK (sex IN ('M', 'F', 'O'))
);

CREATE TABLE studies(
    study_instance_uid TEXT PRIMARY KEY, -- (0020,000D)
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    study_date TEXT NOT NULL, -- (0008,0020) YYYYMMDD
    study_description TEXT NOT NULL -- (0008,1030) Free text set by the hospital
    -- accession_number ...
);

CREATE TABLE series(
    series_instance_uid TEXT PRIMARY KEY, -- (0020,000E)
    study_instance_uid TEXT NOT NULL REFERENCES studies(study_instance_uid),
    series_number INTEGER NOT NULL, -- (0020,0011) The order of acquisition within the exam: 1, 2, 3 …
    series_description TEXT NOT NULL, -- (0008,103E) The sequence name the scanner writes
    modality TEXT NOT NULL, -- (0008,0060) 'MR'
    image_type TEXT NOT NULL CHECK (image_type IN ('ORIGINAL', 'DERIVED')),
    source_series_uid TEXT REFERENCES series(series_instance_uid), -- only for derived images
    file_path TEXT NOT NULL UNIQUE
);


