/*
This schema is meant to mimick the way an actual PACS structures data,
copying the top three levels of DICOM's hierarchy: 
    Patient->Study->Series->(Instance)

Each level gets a table, each column is a real DICOM attribute, and each
table points to its parent level.
*/

PRAGMA foreign_keys = ON; 

CREATE TABLE patients(
    id TEXT PRIMARY KEY, -- (0010,0020) hospital record number
    name TEXT NOT NULL, -- (0010,0010) DICOM style: "SILVA^JOAO"
    bd TEXT NOT NULL, -- (0010,0030) YYYYMMDD
    sex TEXT NOT NULL CHECK (sex IN ('M', 'F', 'O'))
);

CREATE TABLE studies(
    uid TEXT PRIMARY KEY, -- (0020,000D)
    accession_number TEXT NOT NULL UNIQUE, -- (0008,0050) short exam number, shared with the RIS
    patient_id TEXT NOT NULL REFERENCES patients(id),
    date TEXT NOT NULL, -- (0008,0020) YYYYMMDD
    description TEXT NOT NULL -- (0008,1030) Free text set by the hospital
);

CREATE TABLE series(
    uid TEXT PRIMARY KEY, -- (0020,000E)
    study_uid TEXT NOT NULL REFERENCES studies(uid),
    number INTEGER NOT NULL, -- (0020,0011) The order of acquisition within the exam: 1, 2, 3 …
    description TEXT NOT NULL, -- (0008,103E) The sequence name the scanner writes
    modality TEXT NOT NULL, -- (0008,0060) 'MR'
    type TEXT NOT NULL CHECK (type IN ('ORIGINAL', 'DERIVED')),
    source_uid TEXT REFERENCES series(uid), -- only for derived images
    path TEXT NOT NULL UNIQUE
);