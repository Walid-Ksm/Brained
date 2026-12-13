import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { mkdir, readFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { resolve } from "node:path"
import { setTimeout as delay } from "node:timers/promises"
import { gzipSync } from "node:zlib"
import { chromium } from "playwright"

const next = createRequire(import.meta.url).resolve("next/dist/bin/next")
const doctorUrl = "http://127.0.0.1:3100"
const patientUrl = "http://127.0.0.1:3200"
const evidence = resolve(process.env.PORTAL_EVIDENCE_DIR ?? "../data/phase-5")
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

async function login(page, url, username) {
  await page.goto(url)
  await page.getByLabel("Identifiant").fill(username)
  await page.getByLabel("Mot de passe").fill(password)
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

const doctorServer = start("doctor", "3100")
const patientServer = start("patient", "3200")
let browser
try {
  await Promise.all([ready(doctorUrl, doctorServer), ready(patientUrl, patientServer)])
  browser = await chromium.launch({
    channel: "msedge",
    args: ["--enable-webgl", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  })
  const doctor = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await login(doctor, doctorUrl, "doctor-a")
  await doctor.getByRole("button", { name: "patient-demo-a" }).click()
  const sampleDates = await (await doctor.request.get(`${doctorUrl}/api/platform/exams?patient_ref=patient-demo-a`)).json()
  let sample
  for (const exam of sampleDates.filter((entry) => entry.exam_date === "2025-01-10")) {
    const response = await doctor.request.get(`${doctorUrl}/api/platform/analyses?exam_id=${exam.id}`)
    if (!response.ok()) continue
    const analysis = await response.json()
    if (analysis.review_status === "APPROVED" && analysis.result?.volume_cm3 > 0) {
      sample = exam
      break
    }
  }
  assert.ok(sample, "Seed an approved, nonempty sample with python -m tests.phase4_e2e full")
  await doctor.locator(`button[data-exam-id="${sample.id}"]`).click()
  await doctor.getByText("Analyse terminée", { exact: true }).waitFor()
  await doctor.locator("canvas[data-ready=true]").waitFor({ timeout: 90_000 })
  await doctor.getByRole("button", { name: "Coronal" }).click()
  await doctor.getByRole("button", { name: "Masque tumoral" }).click()
  assert.equal(await doctor.getByRole("button", { name: "Masque tumoral" }).getAttribute("aria-pressed"), "false")
  await doctor.getByRole("button", { name: "Masque tumoral" }).click()
  await doctor.getByText("Provenance des modèles").click()
  await doctor.getByText("Empreinte SHA-256").waitFor()
  await mkdir("../data/phase-5", { recursive: true })
  await doctor.screenshot({ path: "../data/phase-5/doctor-viewer.png", fullPage: true })

  await doctor.getByRole("button", { name: "Ouvrir le rapport" }).click()
  const doctorReport = doctor.locator(`article[data-report-exam="${sample.id}"]`)
  await doctorReport.waitFor()
  const publish = doctorReport.getByRole("button", { name: "Publier le rapport" })
  if (await publish.count()) await publish.click()
  await doctorReport.getByText("Publié", { exact: true }).waitFor()
  await doctorReport.getByText("Mesures précédentes").waitFor()
  await doctor.getByRole("button", { name: "Examens", exact: true }).click()

  const date = new Date().toISOString().slice(0, 10)
  await doctor.getByLabel("Date de l’examen").fill(date)
  const buffer = syntheticNifti()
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
  await mkdir(evidence, { recursive: true })
  await doctor.screenshot({ path: resolve(evidence, "doctor-upload.png"), fullPage: true })

  const patient = await browser.newPage({ viewport: { width: 1280, height: 900 } })
  await login(patient, patientUrl, "patient-a")
  await patient.getByText("Examens de patient-demo-a").waitFor()
  await patient.getByText("2025-01-10", { exact: true }).first().waitFor()
  assert.equal(await patient.getByRole("button", { name: "Importer les séquences" }).count(), 0)
  assert.equal((await patient.request.get(`${patientUrl}/api/platform/patients/patient-demo-b`)).status(), 403)
  await patient.getByRole("button", { name: "Rapports" }).click()
  const patientReport = patient.locator(`article[data-report-exam="${sample.id}"]`)
  await patientReport.getByText("Publié", { exact: true }).waitFor()
  assert.equal(await patientReport.getByRole("button", { name: "Publier le rapport" }).count(), 0)
  await patient.getByRole("button", { name: "Évolution" }).click()
  await patient.locator(".recharts-line").first().waitFor()
  await patient.screenshot({ path: resolve(evidence, "patient-evolution.png"), fullPage: true })
  console.log("Doctor viewer, upload and publication, patient report access and evolution passed.")
} finally {
  await browser?.close()
  doctorServer.kill()
  patientServer.kill()
}
