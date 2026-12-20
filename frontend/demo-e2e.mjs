import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { readFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { resolve } from "node:path"
import { setTimeout as delay } from "node:timers/promises"
import { chromium } from "playwright"

const next = createRequire(import.meta.url).resolve("next/dist/bin/next")
const project = (await readFile("../data/demo-project.txt", "utf8")).trim()
const manifest = JSON.parse(await readFile(`../data/${project}-manifest.json`, "utf8"))
const password = (await readFile("../.env", "utf8")).match(/^DEMO_PASSWORD=(.+)$/m)?.[1]?.trim()
assert.ok(password)
const doctorUrl = "http://127.0.0.1:3110"
const patientUrl = "http://127.0.0.1:3210"

function start(portal, port) {
  return spawn(process.execPath, [next, "start", "--hostname", "127.0.0.1", "--port", port], {
    cwd: resolve(`${portal}-portal`), stdio: ["ignore", "ignore", "inherit"],
  })
}

async function ready(url, process) {
  for (let attempt = 0; attempt < 60; attempt++) {
    assert.equal(process.exitCode, null)
    if (await fetch(url).then(r => r.ok).catch(() => false)) return
    await delay(500)
  }
  throw new Error(`Portal unavailable: ${url}`)
}

async function login(page, url, username) {
  await page.goto(url)
  await page.getByLabel("Identifiant", { exact: true }).fill(username)
  await page.getByLabel("Mot de passe", { exact: true }).fill(password)
  const listed = page.waitForResponse(r => r.url() === `${url}/api/platform/patients`)
  await page.getByRole("button", { name: "Se connecter" }).click()
  assert.equal((await listed).status(), 200)
}

const doctorServer = start("doctor", "3110")
const patientServer = start("patient", "3210")
let browser
try {
  await Promise.all([ready(doctorUrl, doctorServer), ready(patientUrl, patientServer)])
  browser = await chromium.launch({ channel: "msedge", args: [
    "--enable-webgl", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
  ]})
  const doctor = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await login(doctor, doctorUrl, "doctor-pfa")
  const first = manifest.find(entry => entry.case === "BRATS_173")
  await doctor.goto(`${doctorUrl}/#/exams/${first.exam}`)
  await doctor.getByText("Résultat pré-calculé de démonstration", { exact: false }).waitFor()
  await doctor.locator("canvas[data-ready=true]").waitFor({ timeout: 90_000 })
  await doctor.getByRole("button", { name: "Masque tumoral" }).click()
  assert.equal(await doctor.getByRole("button", { name: "Masque tumoral" }).getAttribute("aria-pressed"), "false")
  await doctor.goto(`${doctorUrl}/#/patients/patient-pfa-lumiere/evolution`)
  await doctor.getByText("Démonstration LUMIERE.", { exact: false }).waitFor()
  await doctor.locator(".recharts-line").first().waitFor()
  await doctor.getByRole("cell", { name: "73,501", exact: true }).waitFor()
  await doctor.getByRole("cell", { name: "5,994", exact: true }).waitFor()
  const patient = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await login(patient, patientUrl, "patient-pfa-061")
  const own = manifest.find(entry => entry.case === "BRATS_061")
  await patient.goto(`${patientUrl}/#/exams/${own.exam}`)
  await patient.locator("canvas[data-ready=true]").waitFor({ timeout: 90_000 })
  await patient.getByText("Résultat pré-calculé de démonstration", { exact: false }).waitFor()
  assert.equal(await patient.getByRole("button", { name: "3 plans" }).count(), 0)
  assert.equal((await patient.request.get(`${patientUrl}/api/platform/analyses/${first.analysis}/mask.nii.gz`)).status(), 403)
  await patient.getByRole("button", { name: "Voir le compte-rendu associé" }).click()
  await patient.getByText("Publié", { exact: true }).first().waitFor()
  const longitudinalPatient = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await login(longitudinalPatient, patientUrl, "patient-pfa-lumiere")
  await longitudinalPatient.goto(`${patientUrl}/#/evolution`)
  await longitudinalPatient.getByText("Démonstration LUMIERE", { exact: false }).waitFor()
  await longitudinalPatient.locator(".recharts-line").first().waitFor()
  console.log("Isolated demo doctor viewer, LUMIERE chart, patient viewer, report and access isolation verified.")
} finally {
  await browser?.close()
  doctorServer.kill()
  patientServer.kill()
}
