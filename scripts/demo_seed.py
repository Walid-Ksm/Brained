"""Seed only an isolated PFA demo project with verified public outputs."""

import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

import httpx
import nibabel as nib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai.brats import REGION_LABELS, brain_surface_distances, load_sequences
from ai.geometry import require_same_grid
from ai.measures import STRUCTURE_MASKS, max_diameter_mm, volume_cm3
from tests.phase4_e2e import credentials

CASES = ("BRATS_173", "BRATS_061", "BRATS_345", "BRATS_024")
TRAINED_SHA = "781da08a431d389000b0369efb5b296a25e2a753dfc193a209a6f3e38339fe89"
DOCTOR = "doctor-pfa"
LUMIERE = "patient-pfa-lumiere"
PATIENTS = [f"patient-pfa-{case[-3:]}" for case in CASES] + [LUMIERE]
DEMO_DATE = "2025-11-01"


def uid(name):
    return str(uuid5(NAMESPACE_URL, "brained-pfa-demo/" + name))


def sql(value):
    return "'" + str(value).replace("'", "''") + "'"


def realm():
    config = json.loads((ROOT / "deploy/keycloak/brained-realm.json").read_text())
    for username, role in [(DOCTOR, "DOCTOR"), *((patient, "PATIENT") for patient in PATIENTS)]:
        config["users"].append({
            "id": uid(username), "username": username, "firstName": "PFA", "lastName": "Demo",
            "email": username + "@example.invalid", "emailVerified": True, "enabled": True,
            "credentials": [{"type": "password", "value": "${DEMO_PASSWORD}", "temporary": False}],
            "realmRoles": [role],
        })
    target = ROOT / "data/demo-realm.json"
    target.write_text(json.dumps(config, indent=2), encoding="utf-8")


def login(username):
    with httpx.Client(trust_env=False) as client:
        response = client.post("http://localhost:8180/realms/brained/protocol/openid-connect/token",
                               data={"grant_type": "password", "client_id": "brained-local",
                                     "username": username, "password": credentials()})
        response.raise_for_status()
        return {"Authorization": "Bearer " + response.json()["access_token"]}


def seed(project, cpu):
    if not re.fullmatch(r"brained-pfa-demo-[a-f0-9]{8}", project):
        raise ValueError("The seed is restricted to an isolated demo Compose project.")
    compose = ["docker", "compose", "-p", project, "-f", "docker-compose.yml",
               "-f", "docker-compose.demo.yml", "--profile", "phase4"]
    if not cpu:
        compose += ["-f", "docker-compose.gpu.yml", "--profile", "gpu"]

    def db(service, statement):
        subprocess.run([*compose, "exec", "-T", service + "-db", "psql", "-U", service,
                        "-d", service, "-v", "ON_ERROR_STOP=1"], input=statement, text=True,
                       check=True, stdout=subprocess.DEVNULL)

    def upload_mask(mask, key):
        code = """
import os, sys, boto3
boto3.client('s3',endpoint_url=os.environ['SEG_S3_ENDPOINT']).put_object(
    Bucket=os.environ['SEG_S3_BUCKET'],Key=sys.argv[1],Body=sys.stdin.buffer.read())
"""
        subprocess.run([*compose, "exec", "-T", "segmentation", "python", "-c", code, key],
                       input=mask.read_bytes(), check=True)

    for patient in PATIENTS:
        db("patient", f"""INSERT INTO patient(id,external_subject_ref,owner_doctor_ref)
            VALUES ({sql(patient)},{sql(uid(patient))},{sql(uid(DOCTOR))})
            ON CONFLICT (id) DO NOTHING;""")
    doctor = login(DOCTOR)
    dataset = ROOT / "data/Task01_BrainTumour"
    metadata = json.loads((dataset / "dataset.json").read_text())
    cache = ROOT / "data/nnunet-comparison" / f"3d_fullres-{TRAINED_SHA}"
    classification = {row["case"]: row for row in csv.DictReader(
        (ROOT / "docs/evidence/block-j-msd.csv").open(encoding="utf-8")) if row["method"] == "central_slice"}
    manifest = []
    with httpx.Client(base_url="http://127.0.0.1:8080/api/v1/", timeout=60, trust_env=False) as gateway:
        for case, patient in zip(CASES, PATIENTS):
            response = gateway.get(f"patients/{patient}", headers=doctor)
            response.raise_for_status()
            assert response.json()["external_subject_ref"] == uid(patient)
            details = json.loads((cache / f"{case}.json").read_text())
            assert details["weights_sha256"] == TRAINED_SHA
            mask_path = cache / f"{case}.nii.gz"
            _, sequences = load_sequences(nib.load(dataset / "imagesTr" / f"{case}.nii.gz"), metadata)
            if case == CASES[0]:
                upload_directory = ROOT / "data/demo-upload" / case
                upload_directory.mkdir(parents=True, exist_ok=True)
                for name, image in sequences.items():
                    target = upload_directory / f"{name}.nii.gz"
                    if not target.is_file():
                        nib.save(image, target)
                    else:
                        existing_image = nib.load(target)
                        require_same_grid(image, existing_image, "Demo upload")
                        if not np.array_equal(np.asarray(image.dataobj), np.asarray(existing_image.dataobj)):
                            raise ValueError(f"Existing demo upload differs from the dataset: {target}")
            mask = nib.load(mask_path)
            require_same_grid(sequences["T1CE"], mask, "Demo prediction")
            label_map = np.asarray(mask.dataobj)
            assert np.isin(label_map, [0, 1, 2, 3]).all()
            records = gateway.get("exams", headers=doctor, params={"patient_ref": patient})
            records.raise_for_status()
            existing = [record for record in records.json() if record["exam_date"] == DEMO_DATE]
            assert len(existing) <= 1
            if existing:
                exam = existing[0]
            else:
                with TemporaryDirectory() as scratch:
                    files = {}
                    for name, image in sequences.items():
                        path = Path(scratch) / f"{name}.nii.gz"
                        nib.save(image, path)
                        files[name] = (path.name, path.read_bytes())
                    uploaded = gateway.post("exams", headers=doctor, files=files,
                                            data={"patient_ref": patient, "exam_date": DEMO_DATE})
                    uploaded.raise_for_status()
                    exam = uploaded.json()
            analysis = uid(exam["id"] + TRAINED_SHA)
            route = f"analyses/{analysis}"
            prior = gateway.get(route, headers=doctor)
            if prior.status_code == 404:
                key = f"demo-precomputed/{analysis}.nii.gz"
                upload_mask(mask_path, key)
                regions = {name: np.isin(label_map, ids) for name, ids in REGION_LABELS.items()}
                surface = STRUCTURE_MASKS["brain_surface"](image.dataobj for image in sequences.values())
                prediction = classification[case]
                result = {
                    "volume_cm3": volume_cm3(regions["whole_tumor"], mask.affine),
                    "max_diameter_mm": max_diameter_mm(regions["whole_tumor"], mask.affine),
                    "region_volumes_cm3": {name: volume_cm3(region, mask.affine) for name, region in regions.items()},
                    "distances_mm": brain_surface_distances(label_map, surface, mask.affine),
                    "classification": {"status": "AVAILABLE", "tumor_type": prediction["prediction"],
                                       "score": float(prediction["score"])},
                    "model_info": {"segmentation_model": "nnunetv2", "segmentation_version": details["version"],
                                   "weights_sha256": TRAINED_SHA, "preprocessing_version": details["preprocessing_version"],
                                   "classification_model": "cheng-t1ce-cnn", "classification_version": "1.0.0",
                                   "demo_source": "precomputed_public_msd", "demo_case": case},
                }
                db("analysis", f"""
                    BEGIN;
                    INSERT INTO analysis(id,exam_ref,patient_ref,exam_date,owner_ref,processing_status,
                      started_at,completed_at,segmentation_model_version,preprocessing_version,
                      result,sequences,correlation_id,mask_key)
                    VALUES ({sql(analysis)},{sql(exam['id'])},{sql(patient)},{sql(DEMO_DATE)},
                      {sql(uid(DOCTOR))},'COMPLETED',now(),now(),{sql(details['version'])},
                      {sql(details['preprocessing_version'])},{sql(json.dumps(result))}::jsonb,
                      {sql(json.dumps(exam['sequences']))}::jsonb,{sql(uid(analysis))},{sql(key)});
                    INSERT INTO audit_event(actor,action,resource_type,resource_id,outcome,correlation_id)
                    VALUES ('demo-seed','DEMO_PRECOMPUTED_ANALYSIS','analysis',{sql(analysis)},'SUCCESS',{sql(uid(analysis))});
                    COMMIT;""")
            row = gateway.get(route, headers=doctor)
            row.raise_for_status()
            assert row.json()["result"]["model_info"]["demo_case"] == case
            gateway.get(route + "/mask.nii.gz", headers=doctor).raise_for_status()
            if case in ("BRATS_061", "BRATS_345"):
                if row.json()["review_status"] == "PENDING":
                    gateway.post(route + "/review", headers=doctor, json={"decision": "APPROVED"}).raise_for_status()
                gateway.post(route + "/report", headers=doctor).raise_for_status()
                owner = login(patient)
                assert gateway.get(route + "/report", headers=owner).json()["status"] == "PUBLISHED"
                gateway.get(route + "/mask.nii.gz", headers=owner).raise_for_status()
            manifest.append({"case": case, "patient": patient, "exam": exam["id"], "analysis": analysis})
            print(f"Seeded {case} for {patient}", flush=True)
        for week, volume in ((0, 73.501), (44, 37.4), (56, 5.994)):
            measurement = uid(f"lumiere-{week}")
            day = date(2000, 1, 1) + timedelta(weeks=week)
            db("dashboard", f"""INSERT INTO measurement(analysis_ref,patient_ref,exam_ref,exam_date,volume_cm3,model_version)
                VALUES ({sql(measurement)},{sql(LUMIERE)},{sql(uid('exam-'+measurement))},{sql(day)},
                        {volume},'LUMIERE-v202211-DeepBraTumIA-automated')
                ON CONFLICT (analysis_ref) DO NOTHING;""")
        evolution = gateway.get(f"patients/{LUMIERE}/evolution", headers=doctor)
        evolution.raise_for_status()
        assert [row["volume_cm3"] for row in evolution.json()["measurements"]] == [73.501, 37.4, 5.994]
    (ROOT / "data" / f"{project}-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["realm", "seed"])
    parser.add_argument("--project")
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    if args.action == "realm":
        realm()
    else:
        seed(args.project or "", args.cpu)
