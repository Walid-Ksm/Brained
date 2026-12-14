import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { mkdir, readFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { resolve } from "node:path"
import { setTimeout as delay } from "node:timers/promises"
import { gzipSync } from "node:zlib"
import { chromium } from "playwright"

const next = createRequire(import.meta.url).resolve("next/dist/bin/next")
const doctorUrl = "http://127.0.0.1:3110"
const patientUrl = "http://127.0.0.1:3210"
const evidence = resolve(process.env.PORTAL_EVIDENCE_DIR ?? "../data/phase-5b-ui")
const password = process.env.DEMO_PASSWORD ??
  (await readFile("../.env", "utf8")).match(/^DEMO_PASSWORD=(.+)$/m)?.[1]?.trim()
assert.ok(password, "Set DEMO_PASSWORD or configure the root .env")

function start(portal, port) {
  return spawn(process.execPath, [next, "start", "--hostname", "127.0.0.1", "--port", port], {
    cwd: resolve(`${portal}-portal`),
    stdio: ["ignore", "ignore", "inherit"],
  })
}

async function ready(url, process) {
  for (let attempt = 0; attempt < 60; attempt++) {
    assert.equal(process.exitCode, null, `${url} exited during startup`)
    if (await fetch(url).then((response) => response.ok).catch(() => false)) return
    await delay(500)
  }
  throw new Error(`${url} did not start`)
}

async function capture(page, file) {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: resolve(evidence, `${file}.png`), animations: "disabled" })
}

async function login(page, url, username, screenshot = false) {
  await page.goto(url)
  await page.getByLabel("Identifiant", { exact: true }).waitFor()
  if (screenshot) await capture(page, "connexion_s_curis_e_partag_e")
  await page.getByLabel("Identifiant", { exact: true }).fill(username)
  await page.getByLabel("Mot de passe", { exact: true }).fill(password)
  const session = page.waitForResponse((response) =>
    response.url() === `${url}/api/session` && response.request().method() === "POST")
  const patients = page.waitForResponse((response) => response.url() === `${url}/api/platform/patients`)
    .catch(() => null)
  await page.getByRole("button", { name: "Se connecter" }).click()
  assert.equal((await session).status(), 204, "Keycloak browser sign-in")
  assert.equal((await patients)?.status(), 200, "Portal session can list the account’s own patients")
}

function syntheticNifti() {
  const image = Buffer.alloc(352 + 8 ** 3, 0)
  image.writeInt32LE(348)
  image.writeInt16LE(3, 40)
  for (const offset of [42, 44, 46]) image.writeInt16LE(8, offset)
  image.writeInt16LE(2, 70)
  image.writeInt16LE(8, 72)
  for (const offset of [76, 80, 84, 88]) image.writeFloatLE(1, offset)
  image.writeFloatLE(352, 108)
  image[123] = 2
  image.writeInt16LE(1, 254)
  for (const offset of [280, 300, 320]) image.writeFloatLE(1, offset)
  image.write("n+1\0", 344)
  for (let index = 352; index < image.length; index++) image[index] = index % 128
  return gzipSync(image)
}

const doctorServer = start("doctor", "3110")
const patientServer = start("patient", "3210")
let browser
try {
  await Promise.all([ready(doctorUrl, doctorServer), ready(patientUrl, patientServer)])
  browser = await chromium.launch({
    channel: "msedge",
    args: ["--enable-webgl", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  })
  await mkdir(evidence, { recursive: true })
  const doctor = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await login(doctor, doctorUrl, "doctor-a", true)
  const dossier = doctor.getByRole("button", { name: "Dossier patient-demo-a" })
  await dossier.waitFor()
  const publishedResponse = await doctor.request.get(`${doctorUrl}/api/platform/analyses/reports?patient_ref=patient-demo-a`)
  assert.equal(publishedResponse.status(), 200)
  const published = new Set((await publishedResponse.json()).map((report) => report.analysis_id))
  const sampleDates = await (await doctor.request.get(`${doctorUrl}/api/platform/exams?patient_ref=patient-demo-a`)).json()
  let sample
  for (const exam of sampleDates.filter((entry) => entry.exam_date === "2025-01-10")) {
    const response = await doctor.request.get(`${doctorUrl}/api/platform/analyses?exam_id=${exam.id}`)
    if (!response.ok()) continue
    const analysis = await response.json()
    if (analysis.review_status === "APPROVED" && analysis.result?.volume_cm3 > 0) {
      sample ??= exam
      if (!published.has(analysis.id)) {
        sample = exam
        break
      }
    }
  }
  assert.ok(sample, "Seed an approved, nonempty sample with python -m tests.phase4_e2e full")
  await doctor.getByText("Chargement…", { exact: true }).first().waitFor({ state: "hidden" })
  await capture(doctor, "m_decin_liste_des_patients_d1")
  await dossier.click()
  await doctor.getByRole("heading", { name: "Dossier patient" }).waitFor()
  await doctor.locator(`button[data-exam-id="${sample.id}"]`).waitFor()
  await doctor.getByText("Chargement…", { exact: true }).first().waitFor({ state: "hidden" })
  await capture(doctor, "m_decin_dossier_patient_d2")
  await doctor.locator(`button[data-exam-id="${sample.id}"]`).click()
  await doctor.reload()
  await doctor.getByText("Analyse terminée", { exact: true }).waitFor()
  await doctor.locator("canvas[data-ready=true]").waitFor({ timeout: 90_000 })
  await doctor.getByRole("button", { name: "Coronal" }).click()
  await doctor.getByRole("button", { name: "Masque tumoral" }).click()
  assert.equal(await doctor.getByRole("button", { name: "Masque tumoral" }).getAttribute("aria-pressed"), "false")
  const withoutMask = await doctor.locator("canvas").screenshot()
  await doctor.getByRole("button", { name: "Masque tumoral" }).click()
  assert.notDeepEqual(await doctor.locator("canvas").screenshot(), withoutMask)
  await doctor.getByText("Provenance des modèles").click()
  await doctor.getByText("Empreinte SHA-256").waitFor()
  await doctor.getByText("Provenance des modèles").click()
  await doctor.getByRole("button", { name: "3 plans" }).click()
  await capture(doctor, "m_decin_visualiseur_irm_3_plans_d4")

  await doctor.getByRole("button", { name: "Ouvrir le rapport" }).click()
  const doctorReport = doctor.locator(`article[data-report-exam="${sample.id}"]`)
  await doctorReport.waitFor()
  const publish = doctor.getByRole("button", { name: "Publier le rapport" })
  if (await publish.count()) await publish.click()
  await doctorReport.getByText("Publié", { exact: true }).waitFor()
  await doctorReport.getByText("Mesures précédentes").waitFor()
  await capture(doctor, "m_decin_dition_compte_rendu_d6")

  await doctor.getByRole("button", { name: "Évolution", exact: true }).click()
  await doctor.locator(".recharts-line").first().waitFor()
  await capture(doctor, "m_decin_volution_suivi_d5")

  await doctor.getByRole("button", { name: "Importer une IRM" }).click()
  await doctor.getByRole("heading", { name: "Importation d’un examen IRM" }).waitFor()
  await capture(doctor, "m_decin_import_analyse_irm_d3")

  const date = new Date().toISOString().slice(0, 10)
  await doctor.getByLabel("Date de l’examen").fill(date)
  const buffer = syntheticNifti()
  await doctor.getByLabel("T1", { exact: true }).setInputFiles({
    name: "unsupported.dcm", mimeType: "application/octet-stream", buffer,
  })
  await doctor.getByText("T1 · Sélectionnez un fichier .nii ou .nii.gz.").waitFor()
  for (const sequence of ["T1", "T1CE", "T2", "FLAIR"]) {
    await doctor.getByLabel(sequence, { exact: true }).setInputFiles({
      name: `${sequence}.nii.gz`, mimeType: "application/gzip", buffer,
    })
  }
  const upload = doctor.waitForResponse((response) =>
    response.url() === `${doctorUrl}/api/platform/exams` && response.request().method() === "POST")
  await doctor.getByRole("button", { name: "Importer les séquences" }).click()
  assert.equal((await upload).status(), 201)
  await doctor.getByRole("button", { name: "Lancer l’analyse" }).waitFor()

  const patient = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await login(patient, patientUrl, "patient-a")
  await patient.getByRole("heading", { name: "Bienvenue dans votre espace" }).waitFor()
  await patient.getByRole("button", { name: "Lire le compte-rendu" }).waitFor()
  await capture(patient, "patient_accueil_r_sum_p1")
  assert.equal(await patient.getByRole("button", { name: "Importer les séquences" }).count(), 0)
  assert.equal((await patient.request.get(`${patientUrl}/api/platform/patients/patient-demo-b`)).status(), 403)
  assert.equal((await patient.request.get(`${patientUrl}/api/platform/exams/${sample.id}/flair.nii.gz`)).status(), 403)
  await patient.getByRole("button", { name: "Mes examens" }).click()
  const patientExam = patient.locator(`button[data-exam-id="${sample.id}"]`)
  await patientExam.waitFor()
  await capture(patient, "patient_mes_examens_irm_p2")
  await patientExam.click()
  await patient.reload()
  await patient.locator("canvas[data-ready=true]").waitFor({ timeout: 90_000 })
  assert.equal(await patient.getByRole("button", { name: "3 plans" }).count(), 0)
  await patient.getByRole("button", { name: "Masque tumoral" }).click()
  assert.equal(await patient.getByRole("button", { name: "Masque tumoral" }).getAttribute("aria-pressed"), "false")
  await patient.getByText("Volume mesuré", { exact: true }).waitFor()
  await capture(patient, "patient_d_tail_examen_visualiseur_simplifi_p3")
  await patient.getByRole("button", { name: "Voir le compte-rendu associé" }).click()
  const patientReport = patient.locator(`article[data-report-exam="${sample.id}"]`)
  await patientReport.getByText("Publié", { exact: true }).waitFor()
  assert.equal(await patientReport.getByRole("button", { name: "Publier le rapport" }).count(), 0)
  await capture(patient, "patient_mes_comptes_rendus_p4")
  await patient.getByRole("button", { name: "Mon évolution" }).click()
  await patient.locator(".recharts-line").first().waitFor()
  await capture(patient, "patient_mon_volution_explications_p5")
  console.log("Doctor viewer, four-sequence NIfTI upload and publication, patient isolation and reports, and both evolution screens passed.")
} finally {
  await browser?.close()
  doctorServer.kill()
  patientServer.kill()
}
