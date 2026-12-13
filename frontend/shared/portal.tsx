"use client"

import { useCallback, useEffect, useState, type FormEvent } from "react"
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Alert, AlertDescription } from "./ui/alert"
import { Badge } from "./ui/badge"
import { Button } from "./ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card"
import { Input } from "./ui/input"
import { Label } from "./ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./ui/table"
import { Textarea } from "./ui/textarea"
import { Viewer } from "./viewer"

type Patient = { id: string; external_subject_ref: string }
type Exam = { id: string; exam_date: string }
type Result = {
  volume_cm3: number
  max_diameter_mm: number
  region_volumes_cm3: Record<string, number>
  distances_mm: { structure: string; region: string; distance_mm: number | null }[]
  classification: { status: string; tumor_type?: string; score?: number }
  model_info: Record<string, string | null>
}
type Analysis = {
  id: string
  processing_status: string
  review_status: string
  error_code?: string
  result?: Result
}
type Measurement = { date: string; volume_cm3: number; segmentation_model_version: string }
type Evolution = {
  measurements: Measurement[]
  mixed_model_versions: boolean
}
type Report = {
  id: string
  analysis_id: string
  status: "DRAFT" | "PUBLISHED"
  deterministic_content: Omit<Result, "classification"> & {
    exam_ref: string
    exam_date: string
    review_status: string
    previous_measurements: Measurement[]
    mixed_model_versions: boolean
  }
}
type Section = "Patients" | "Examens" | "Évolution" | "Rapports"

const sequences = ["T1", "T1CE", "T2", "FLAIR"]
const states: Record<string, string> = {
  QUEUED: "En attente", PROCESSING: "Analyse en cours", COMPLETED: "Analyse terminée",
  FAILED: "Échec de l’analyse", PENDING: "À examiner", APPROVED: "Approuvée", REJECTED: "Rejetée",
}
const regions: Record<string, string> = {
  whole_tumor: "Tumeur entière", tumor_core: "Cœur tumoral", enhancing_tumor: "Tumeur rehaussée",
}
const tumorTypes: Record<string, string> = {
  meningioma: "Méningiome", glioma: "Gliome", pituitary_tumor: "Tumeur hypophysaire",
}
const provenance: Record<string, string> = {
  segmentation_model: "Modèle de segmentation", segmentation_version: "Version de segmentation",
  weights_sha256: "Empreinte SHA-256", preprocessing_version: "Version du prétraitement",
  classification_model: "Modèle de classification", classification_version: "Version de classification",
}
const errors: Record<string, string> = {
  UNSUPPORTED_FORMAT: "Chaque fichier doit être au format NIfTI.",
  MISSING_SEQUENCE: "Les quatre séquences sont obligatoires.",
  GEOMETRY_MISMATCH: "Les quatre séquences doivent partager la même géométrie.",
  ANALYSIS_ACTIVE: "Une analyse est déjà en cours pour cet examen.",
  INVALID_STATE: "Cette action est indisponible dans l’état actuel.",
}
const format = new Intl.NumberFormat("fr", { maximumFractionDigits: 3 })
const json = (body: object): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
})

class ApiError extends Error {
  constructor(public status: number, code?: string) {
    super(status === 401 ? "Votre session a expiré. Reconnectez-vous." :
      status === 403 ? "Accès refusé." : errors[code ?? ""] ?? "Action impossible. Réessayez.")
  }
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/platform/${path}`, options)
  if (!response.ok) {
    const details = await response.json().catch(() => ({}))
    throw new ApiError(response.status, details.error)
  }
  return response.json()
}

export function Portal({ role }: { role: "DOCTOR" | "PATIENT" }) {
  const doctor = role === "DOCTOR"
  const [session, setSession] = useState<"loading" | "signed-out" | "signed-in">("loading")
  const [patients, setPatients] = useState<Patient[]>([])
  const [patient, setPatient] = useState<Patient | null>(null)
  const [section, setSection] = useState<Section>(doctor ? "Patients" : "Examens")
  const [exams, setExams] = useState<Exam[]>([])
  const [exam, setExam] = useState<Exam | null>(null)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [evolution, setEvolution] = useState<Evolution | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [loadingAnalysis, setLoadingAnalysis] = useState(false)
  const [loadingExams, setLoadingExams] = useState(false)

  const showError = useCallback((failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 401) setSession("signed-out")
    setError(failure instanceof ApiError ? failure.message : "Connexion au service impossible.")
  }, [])

  const openSession = useCallback(async () => {
    try {
      const records = await api<Patient[]>("patients")
      setPatients(records)
      setPatient(doctor ? null : records[0] ?? null)
      setSession("signed-in")
    } catch (failure) {
      setSession("signed-out")
      if (!(failure instanceof ApiError && failure.status === 401)) showError(failure)
    }
  }, [doctor, showError])

  useEffect(() => { void openSession() }, [openSession])

  const patientId = patient?.id
  useEffect(() => {
    if (!patientId || session !== "signed-in") return
    let active = true
    setLoadingExams(true)
    api<Exam[]>(`exams?patient_ref=${encodeURIComponent(patientId)}`)
      .then((records) => { if (active) setExams(records) })
      .catch((failure) => { if (active) showError(failure) })
      .finally(() => { if (active) setLoadingExams(false) })
    return () => { active = false }
  }, [patientId, session, showError])

  useEffect(() => {
    if (!patientId || section !== "Évolution") return
    let active = true
    setEvolution(null)
    api<Evolution>(`patients/${patientId}/evolution`)
      .then((series) => { if (active) setEvolution(series) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [patientId, section, showError])

  const examId = exam?.id
  useEffect(() => {
    if (!examId || !doctor || session !== "signed-in") return
    let active = true
    setLoadingAnalysis(true)
    api<Analysis>(`analyses?exam_id=${encodeURIComponent(examId)}`)
      .then((next) => { if (active) setAnalysis(next) })
      .catch((failure) => {
        if (active && !(failure instanceof ApiError && failure.status === 404)) showError(failure)
      })
      .finally(() => { if (active) setLoadingAnalysis(false) })
    return () => { active = false }
  }, [examId, doctor, session, showError])

  const processing = analysis?.processing_status
  const analysisId = analysis?.id
  useEffect(() => {
    if (!analysisId || (processing !== "QUEUED" && processing !== "PROCESSING")) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const data = await api<Analysis>(`analyses/${analysisId}`)
        if (!active) return
        setAnalysis(data)
        if (data.processing_status === "QUEUED" || data.processing_status === "PROCESSING") {
          timer = setTimeout(poll, 1500)
        }
      } catch (failure) {
        if (active) showError(failure)
      }
    }
    timer = setTimeout(poll, 1500)
    return () => { active = false; clearTimeout(timer) }
  }, [analysisId, processing, showError])

  async function action(task: () => Promise<void>) {
    setError("")
    setBusy(true)
    try { await task() } catch (failure) { showError(failure) } finally { setBusy(false) }
  }

  function selectExam(selected: Exam) {
    setError("")
    if (exam?.id !== selected.id) {
      setAnalysis(null)
      setLoadingAnalysis(true)
    }
    setExam(selected)
  }

  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    void action(async () => {
      const response = await fetch("/api/session", json(fields))
      if (response.status === 401 || response.status === 403) {
        setError("Identifiants incorrects ou compte non autorisé sur ce portail.")
        return
      }
      if (!response.ok) throw new Error()
      await openSession()
    })
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    fields.set("patient_ref", patientId ?? "")
    void action(async () => {
      const created = await api<Exam>("exams", { method: "POST", body: fields })
      setExams((current) => [created, ...current])
      selectExam(created)
    })
  }

  async function changeAnalysis(path: string, body: object) {
    await action(async () => {
      const updated = await api<Analysis>(path, json(body))
      setAnalysis(updated)
    })
  }

  const title = doctor ? "Portail médecin" : "Portail patient"
  const tabs: Section[] = doctor ? ["Patients", "Examens", "Évolution", "Rapports"] :
    ["Examens", "Évolution", "Rapports"]
  return <main className="mx-auto max-w-6xl space-y-5 px-4 py-6 md:px-8">
    <header className="flex flex-wrap items-center justify-between gap-4">
      <h1 className="text-2xl font-semibold">Brained · {title}</h1>
      {session === "signed-in" && <Button variant="outline" onClick={() => void action(async () => {
        await fetch("/api/session", { method: "DELETE" })
        setSession("signed-out")
        setPatients([])
        setPatient(null)
        setExams([])
        setExam(null)
        setAnalysis(null)
        setEvolution(null)
        setSection(doctor ? "Patients" : "Examens")
      })}>Se déconnecter</Button>}
    </header>
    <Alert><AlertDescription>Prototype de recherche entraîné sur des gliomes. Ne pas utiliser à des fins cliniques.</AlertDescription></Alert>
    {error && <Alert variant="destructive" role="alert"><AlertDescription>{error}</AlertDescription></Alert>}
    {session === "loading" && <p role="status">Chargement…</p>}
    {session === "signed-out" && <Card className="max-w-sm">
      <CardHeader><CardTitle>Connexion</CardTitle></CardHeader>
      <CardContent><form className="grid gap-4" onSubmit={login}>
        <Label htmlFor="username">Identifiant</Label>
        <Input id="username" name="username" autoComplete="username" required />
        <Label htmlFor="password">Mot de passe</Label>
        <Input id="password" name="password" type="password" autoComplete="current-password" required />
        <Button disabled={busy}>Se connecter</Button>
      </form></CardContent>
    </Card>}
    {session === "signed-in" && <>
      <nav aria-label="Navigation" className="flex flex-wrap gap-2">{tabs.map((tab) =>
        <Button key={tab} variant={section === tab ? "default" : "outline"}
          aria-current={section === tab ? "page" : undefined} disabled={tab !== "Patients" && !patient}
          onClick={() => { setError(""); setSection(tab) }}>{tab}</Button>)}</nav>
      {section === "Patients" && <Card>
        <CardHeader><CardTitle>Patients</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {patients.map((record) => <Button key={record.id} variant="outline" onClick={() => {
            if (patient?.id !== record.id) {
              setExams([])
              setExam(null)
              setAnalysis(null)
            }
            setPatient(record)
            setSection("Examens")
          }}>{record.id}</Button>)}
          {!patients.length && <p>Aucun patient.</p>}
        </CardContent>
      </Card>}
      {patient && section === "Examens" && <div className="grid gap-5">
        <Card>
          <CardHeader><CardTitle>Examens de {patient.id}</CardTitle></CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {loadingExams && <p role="status">Chargement des examens…</p>}
            {!loadingExams && exams.length === 0 && <p>Aucun examen.</p>}
            {exams.map((record) => doctor ?
              <Button key={record.id} data-exam-id={record.id} variant={exam?.id === record.id ? "default" : "outline"}
                onClick={() => selectExam(record)}>{record.exam_date}</Button> :
              <Badge key={record.id} variant="secondary">{record.exam_date}</Badge>)}
          </CardContent>
        </Card>
        {doctor && <Card>
          <CardHeader><CardTitle>Importer un examen</CardTitle></CardHeader>
          <CardContent><form onSubmit={upload} className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-2">
              <Label htmlFor="exam-date">Date de l’examen</Label>
              <Input id="exam-date" name="exam_date" type="date" required />
            </div>
            {sequences.map((sequence) => <div className="grid gap-2" key={sequence}>
              <Label htmlFor={sequence}>{sequence}</Label>
              <Input id={sequence} name={sequence} type="file" accept=".nii,.nii.gz" required />
            </div>)}
            <Button className="self-end" disabled={busy}>Importer les séquences</Button>
          </form></CardContent>
        </Card>}
        {doctor && exam && <Card>
          <CardHeader><CardTitle>Analyse du {exam.exam_date}</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {loadingAnalysis && <p role="status">Chargement de l’analyse…</p>}
            {!loadingAnalysis && !analysis && <Button disabled={busy}
              onClick={() => void changeAnalysis("analyses", { exam_id: exam.id })}>Lancer l’analyse</Button>}
            {analysis && <>
              <div className="flex flex-wrap items-center gap-2" role="status">
                <Badge>{states[analysis.processing_status]}</Badge>
                <Badge variant="secondary">{states[analysis.review_status]}</Badge>
                {analysis.error_code && <span>{analysis.error_code}</span>}
              </div>
              {analysis.processing_status === "FAILED" && <Button disabled={busy}
                onClick={() => void changeAnalysis(`analyses/${analysis.id}/retry`, {})}>Relancer</Button>}
              {analysis.result && <>
                <Viewer key={analysis.id} exam={exam.id} analysis={analysis.id} />
                <ResultPanel result={analysis.result} />
                <Button variant="outline" onClick={() => setSection("Rapports")}>Ouvrir le rapport</Button>
                {analysis.review_status === "PENDING" && <form className="grid gap-3"
                  onSubmit={(event) => {
                    event.preventDefault()
                    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
                    const { comment } = Object.fromEntries(new FormData(event.currentTarget))
                    void changeAnalysis(`analyses/${analysis.id}/review`, { decision: button.value, comment })
                  }}>
                  <Label htmlFor="comment">Commentaire de relecture</Label>
                  <Textarea id="comment" name="comment" />
                  <div className="flex gap-2">
                    <Button value="APPROVED" disabled={busy}>Approuver</Button>
                    <Button value="REJECTED" variant="outline" disabled={busy}>Rejeter</Button>
                  </div>
                </form>}
              </>}
            </>}
          </CardContent>
        </Card>}
      </div>}
      {section === "Évolution" && <EvolutionPanel series={evolution} />}
      {patient && section === "Rapports" && <ReportsPanel doctor={doctor} patient={patient.id}
        exams={exams} initialExam={exam?.id} showError={showError} />}
    </>}
  </main>
}

function ReportsPanel({ doctor, patient, exams, initialExam, showError }: {
  doctor: boolean; patient: string; exams: Exam[]; initialExam?: string; showError: (error: unknown) => void
}) {
  const [selected, setSelected] = useState(initialExam)
  const [report, setReport] = useState<Report | null>(null)
  const [published, setPublished] = useState<Report[] | null>(null)
  const [missing, setMissing] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    api<Report[]>(`analyses/reports?patient_ref=${encodeURIComponent(patient)}`)
      .then((reports) => { if (active) setPublished(reports) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [patient, showError])

  useEffect(() => {
    if (!doctor || !selected) return
    let active = true
    setMissing(false)
    setReport(null)
    api<Analysis>(`analyses?exam_id=${encodeURIComponent(selected)}`)
      .then((analysis) => api<Report>(`analyses/${analysis.id}/report`))
      .then((draft) => { if (active) setReport(draft) })
      .catch((failure) => {
        if (!active) return
        if (failure instanceof ApiError && failure.status === 404) setMissing(true)
        else showError(failure)
      })
    return () => { active = false }
  }, [doctor, selected, showError])

  async function publish(draft: Report) {
    setBusy(true)
    try {
      const saved = await api<Report>(`analyses/${draft.analysis_id}/report`, json({}))
      setReport(saved)
      setPublished((current) => [saved, ...(current ?? []).filter((entry) => entry.id !== saved.id)])
    } catch (failure) {
      showError(failure)
    } finally {
      setBusy(false)
    }
  }

  return <Card>
    <CardHeader><CardTitle>Rapports</CardTitle></CardHeader>
    <CardContent className="space-y-4">
      {doctor && <div className="flex flex-wrap gap-2">
        {exams.map((record) => <Button key={record.id} disabled={busy}
          variant={selected === record.id ? "default" : "outline"} onClick={() => setSelected(record.id)}>
          {record.exam_date}</Button>)}
      </div>}
      {doctor && selected && missing && <p>Aucun rapport pour cet examen.</p>}
      {doctor && selected && !missing && !report && <p role="status">Chargement du rapport…</p>}
      {doctor && report && <ReportContent report={report} publish={() => void publish(report)} busy={busy} />}
      {published === null && <p role="status">Chargement des rapports publiés…</p>}
      {published?.length === 0 && <p>Aucun rapport publié.</p>}
      {published?.filter((entry) => !doctor || entry.id !== report?.id)
        .map((entry) => <ReportContent key={entry.id} report={entry} />)}
    </CardContent>
  </Card>
}

function ReportContent({ report, publish, busy }: { report: Report; publish?: () => void; busy?: boolean }) {
  const content = report.deterministic_content
  return <article className="space-y-3 rounded-md border p-4" aria-label={`Rapport du ${content.exam_date}`}
    data-report-exam={content.exam_ref}>
    <div className="flex flex-wrap items-center gap-2">
      <h2 className="font-semibold">Rapport du {content.exam_date}</h2>
      <Badge>{report.status === "PUBLISHED" ? "Publié" : "Brouillon"}</Badge>
    </div>
    <p className="break-all">Référence de l’examen · {content.exam_ref}</p>
    <p>Relecture · {states[content.review_status]}</p>
    <p>Volume tumoral total · {format.format(content.volume_cm3)} cm³</p>
    <p>Diamètre maximal en 3D · {format.format(content.max_diameter_mm)} mm</p>
    <Table>
      <TableHeader><TableRow><TableHead>Région</TableHead><TableHead>Volume (cm³)</TableHead>
        <TableHead>Distance à la surface du cerveau (mm)</TableHead></TableRow></TableHeader>
      <TableBody>{content.distances_mm.map((distance) => <TableRow key={distance.region}>
        <TableCell>{regions[distance.region]}</TableCell>
        <TableCell>{format.format(content.region_volumes_cm3[distance.region])}</TableCell>
        <TableCell>{distance.distance_mm === null ? "Indisponible" : format.format(distance.distance_mm)}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <dl className="grid gap-2">{Object.entries(content.model_info)
      .filter(([key, value]) => provenance[key] && value).map(([key, value]) =>
        <div key={key}><dt className="font-medium">{provenance[key]}</dt><dd className="break-all">{value}</dd></div>)}</dl>
    <h3 className="font-medium">Mesures précédentes</h3>
    {content.mixed_model_versions && <ModelVersionWarning />}
    {content.previous_measurements.length ? <Table>
      <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Volume (cm³)</TableHead>
        <TableHead>Version de segmentation</TableHead></TableRow></TableHeader>
      <TableBody>{content.previous_measurements.map((measurement, index) => <TableRow key={index}>
        <TableCell>{measurement.date}</TableCell>
        <TableCell>{format.format(measurement.volume_cm3)}</TableCell>
        <TableCell>{measurement.segmentation_model_version}</TableCell>
      </TableRow>)}</TableBody>
    </Table> : <p>Aucune mesure précédente.</p>}
    {publish && report.status === "DRAFT" && <Button disabled={busy || content.review_status !== "APPROVED"}
      onClick={publish}>Publier le rapport</Button>}
  </article>
}

function ModelVersionWarning() {
  return <Alert><AlertDescription>
    Plusieurs versions de segmentation ont été utilisées. Une variation de volume peut être liée au changement de modèle.
  </AlertDescription></Alert>
}

function ResultPanel({ result }: { result: Result }) {
  return <section className="space-y-4" aria-label="Résultats de l’analyse">
    <div className="grid gap-2 md:grid-cols-2">
      <p>Volume tumoral total · {format.format(result.volume_cm3)} cm³</p>
      <p>Diamètre maximal en 3D · {format.format(result.max_diameter_mm)} mm</p>
    </div>
    <Table>
      <TableHeader><TableRow><TableHead>Région</TableHead><TableHead>Volume (cm³)</TableHead>
        <TableHead>Distance à la surface du cerveau (mm)</TableHead></TableRow></TableHeader>
      <TableBody>{result.distances_mm.map((entry) => <TableRow key={entry.region}>
        <TableCell>{regions[entry.region]}</TableCell>
        <TableCell>{format.format(result.region_volumes_cm3[entry.region])}</TableCell>
        <TableCell>{entry.distance_mm === null ? "Indisponible" : format.format(entry.distance_mm)}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <p>Classification · {result.classification.status === "AVAILABLE" && typeof result.classification.score === "number" ?
      `${tumorTypes[result.classification.tumor_type ?? ""] ?? "Type inconnu"} · Score du modèle ${format.format(result.classification.score)}` :
      "Indisponible"}</p>
    <details><summary>Provenance des modèles</summary>
      <dl className="mt-2 grid gap-2">
        {Object.entries(result.model_info).filter(([key, value]) => provenance[key] && value)
          .map(([key, value]) => <div key={key}><dt className="font-medium">{provenance[key]}</dt>
            <dd className="break-all">{value}</dd></div>)}
      </dl>
    </details>
  </section>
}

function EvolutionPanel({ series }: { series: Evolution | null }) {
  return <Card>
    <CardHeader><CardTitle>Évolution du volume tumoral</CardTitle></CardHeader>
    <CardContent className="space-y-4">
      {series?.mixed_model_versions && <ModelVersionWarning />}
      {!series && <p role="status">Chargement de l’évolution…</p>}
      {series && (series.measurements.length === 0 ? <p>Aucune mesure.</p> :
        <div className="h-64 w-full" aria-label="Évolution du volume tumoral en cm³">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series.measurements}>
              <XAxis dataKey="date" />
              <YAxis unit=" cm³" width={85} />
              <Tooltip />
              <Line dataKey="volume_cm3" name="Volume (cm³)" stroke="currentColor" />
            </LineChart>
          </ResponsiveContainer>
        </div>)}
    </CardContent>
  </Card>
}
