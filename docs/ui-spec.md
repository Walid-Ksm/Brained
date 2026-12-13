# Portal redesign

Mockups are relative to `docs/mockups/`. Routes are local to each portal. Gateway paths below start at `/api/v1`.

| Mockup file | Portal route | Data shown | Existing endpoints |
| --- | --- | --- | --- |
| `connexion_s_curis_e_partag_e/code.html` | Both `/` (signed out) | Role, credentials, session result | `POST /api/session` (Keycloak), `GET /patients` |
| `m_decin_liste_des_patients_d1/code.html` | Doctor `#/patients` | Owned dossiers, latest exam and analysis | `GET /patients`, `/exams?patient_ref`, `/analyses?exam_id` |
| `m_decin_dossier_patient_d2/code.html` | Doctor `#/patients/{id}` | Reference, exam history, separate states, latest measured volume | `GET /patients/{id}`, `/exams?patient_ref`, `/analyses?exam_id` |
| `m_decin_import_analyse_irm_d3/code.html` | Doctor `#/patients/{id}/import` | Four files, exam date, upload and processing states | `POST /exams`, `POST /analyses`, `GET /analyses/{id}`, `POST /analyses/{id}/retry` |
| `m_decin_visualiseur_irm_3_plans_d4/code.html` | Doctor `#/exams/{id}` | FLAIR, overlay, measurements, raw score, provenance and review | `GET /exams/{id}`, `/exams/{id}/flair.nii.gz`, `/analyses?exam_id`, `/analyses/{id}/mask.nii.gz`, `POST /analyses/{id}/review` |
| `m_decin_volution_suivi_d5/code.html` | Doctor `#/patients/{id}/evolution` | Observed volumes, version, computed deltas | `GET /patients/{id}/evolution` |
| `m_decin_dition_compte_rendu_d6/code.html` | Doctor `#/patients/{id}/reports` | Draft and published snapshots, review, measurements, model versions | `GET /analyses?exam_id`, `/analyses/reports?patient_ref`, `GET/POST /analyses/{id}/report` |
| `patient_accueil_r_sum_p1/code.html` | Patient `#/home` | Latest exam, counts, report availability, latest volume | `GET /patients`, `/exams?patient_ref`, `/analyses/reports?patient_ref`, `/patients/{id}/evolution` |
| `patient_mes_examens_irm_p2/code.html` | Patient `#/exams` | Own exam dates and published report indicators | `GET /exams?patient_ref`, `/analyses/reports?patient_ref` |
| `patient_d_tail_examen_visualiseur_simplifi_p3/code.html` | Patient `#/exams/{id}` | Exam details and measurements from a published report | `GET /exams/{id}`, `/analyses/reports?patient_ref` |
| `patient_mes_comptes_rendus_p4/code.html` | Patient `#/reports` | Published snapshots and earlier measurements | `GET /analyses/reports?patient_ref` |
| `patient_mon_volution_explications_p5/code.html` | Patient `#/evolution` | Observed volumes and plain-language chart guidance | `GET /patients/{id}/evolution` |

**Tokens.** Inter 12–36 px, 400–700; Red Hat Mono 500/700 for data; Material Symbols Outlined at 18–24 px. Use blue `#1E5AA8` / `#EBF3FC`, teal `#14A3A3` / `#E0F7F7`, white / slate `#F8FAFC`, ink `#0F172A` / `#475569`, border `#E2E8F0`, MRI `#0B0F19` / `#111827`. Status foreground/background: green `#15803D/#DCFCE7`, amber `#B45309/#FEF3C7`, red `#B91C1C/#FEE2E2`, blue `#1D4ED8/#DBEAFE`. Grid 4 px; page and panel gutters 24 px; controls 8 px, cards 12 px, badges pill; shadow `0 1px 3px rgba(15,23,42,.06), 0 1px 2px rgba(15,23,42,.04)`. Sidebar 256 px (HTML), header 64 px, content max 1280 px, metrics rail 340 px.

**Contract adaptations.**

- DICOM, ZIP, auto-detection and progress percentages → four named NIfTI inputs, actual job states, and an explicit analysis action.
- Validated badges and percentages → separate processing and review badges, a raw score, and published-only report claims.
- Named diagnoses, RANO/OMS assessments, axial diameters, other anatomy and MRI acquisition details → API measurements, 3D diameter, `brain_surface` by region, observed trends, and the mixed-version warning.
- Names, demographics, provider identity, facility, contact and creation controls → authorized references and explicit availability states. Patient MRI assets remain restricted to the doctor.
- Narrative editing, signed PDFs and clinical/security claims → deterministic report and authorized publication, existing session login, and the intended-use notice on both portals.
