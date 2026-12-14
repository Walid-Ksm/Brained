INSERT INTO patient (id, external_subject_ref, owner_doctor_ref)
SELECT 'patient-lumiere-demo', 'lumiere-longitudinal-demo', owner_doctor_ref
FROM patient
WHERE id = 'patient-demo-a'
ON CONFLICT (id) DO NOTHING;
