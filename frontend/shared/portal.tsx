"use client"

import { useCallback, useEffect, useState, type FormEvent } from "react"
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Alert, AlertDescription } from "./ui/alert"
import { Badge } from "./ui/badge"
import { Button } from "./ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card"
import { Input } from "./ui/input"
import { Label } from "./ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./ui/table"
import { Textarea } from "./ui/textarea"
import { Viewer } from "./viewer"
import { Icon, PageHeading, PortalShell, ScreenState, SignIn, StatusBadge, type NavItem } from "./shell"

type Patient = { id: string; external_subject_ref: string }
type Exam = { id: string; patient_ref: string; exam_date: string; sequences: { sequence_type: string }[] }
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
type Narrative = { narrative?: string | null; sources?: { chunk_id: string; title: string; reference: string; passage: string; translation?: string; section?: string; language?: string }[] }
type Report = {
  id: string
  analysis_id: string
  status: "DRAFT" | "PUBLISHED"
  narrative?: string | null
  narrative_revision?: string
  sources?: Narrative["sources"]
  deterministic_content: Omit<Result, "classification"> & {
    exam_ref: string
    exam_date: string
    review_status: string
    previous_measurements: Measurement[]
    mixed_model_versions: boolean
  }
}
type Section = "Patients" | "Accueil" | "Examens" | "Import" | "Visualiseur" | "Évolution" | "Rapports"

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
const dateFormat = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeZone: "UTC" })
const displayDate = (date: string) => dateFormat.format(new Date(date))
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

async function latestAnalysis(examId: string) {
  try {
    return await api<Analysis>(`analyses?exam_id=${encodeURIComponent(examId)}`)
  } catch (failure) {
    if (failure instanceof ApiError && failure.status === 404) return null
    throw failure
  }
}

export function Portal({ role }: { role: "DOCTOR" | "PATIENT" }) {
  const doctor = role === "DOCTOR"
  const [session, setSession] = useState<"loading" | "signed-out" | "signed-in">("loading")
  const [patients, setPatients] = useState<Patient[]>([])
  const [patient, setPatient] = useState<Patient | null>(null)
  const [section, setSection] = useState<Section>(doctor ? "Patients" : "Accueil")
  const [exams, setExams] = useState<Exam[]>([])
  const [exam, setExam] = useState<Exam | null>(null)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [evolution, setEvolution] = useState<Evolution | null>(null)
  const [patientReports, setPatientReports] = useState<Report[] | null>(null)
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

  useEffect(() => {
    if (session !== "signed-in") return
    let active = true
    let request = 0
    async function restore() {
      const current = ++request
      const segments = window.location.hash.replace(/^#\/?/, "").split("/")
      if (segments[0] === "exams" && segments[1]) {
        try {
          setAnalysis(null)
          setLoadingAnalysis(true)
          const view = await api<Exam>(`exams/${encodeURIComponent(segments[1])}`)
          if (!active || current !== request) return
          const owner = patients.find((entry) => entry.id === view.patient_ref)
          if (!owner) return
          setPatient(owner)
          setExam(view)
          setSection("Visualiseur")
          return
        } catch (failure) {
          if (active && current === request) showError(failure)
          return
        }
      }
      if (!doctor) {
        const patientRoutes: Record<string, Section> = { home: "Accueil", exams: "Examens", evolution: "Évolution", reports: "Rapports" }
        setSection(patientRoutes[segments[0]] ?? "Accueil")
        if (!segments[0]) window.history.replaceState(null, "", "#/home")
        return
      }
      const owner = patients.find((entry) => encodeURIComponent(entry.id) === segments[1])
      if (segments[0] === "patients" && owner) {
        const routes: Record<string, Section> = { import: "Import", evolution: "Évolution", reports: "Rapports" }
        setPatient(owner)
        setSection(routes[segments[2]] ?? "Examens")
      } else {
        setSection("Patients")
        if (!segments[0]) window.history.replaceState(null, "", "#/patients")
      }
    }
    void restore()
    window.addEventListener("hashchange", restore)
    return () => { active = false; window.removeEventListener("hashchange", restore) }
  }, [doctor, patients, session, showError])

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
    if (!patientId || (section !== "Évolution" && section !== "Accueil")) return
    let active = true
    setEvolution(null)
    api<Evolution>(`patients/${patientId}/evolution`)
      .then((series) => { if (active) setEvolution(series) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [patientId, section, showError])

  useEffect(() => {
    if (doctor || !patientId || session !== "signed-in") return
    let active = true
    setPatientReports(null)
    api<Report[]>(`analyses/reports?patient_ref=${encodeURIComponent(patientId)}`)
      .then((reports) => { if (active) setPatientReports(reports) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [doctor, patientId, session, showError])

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
  }, [exam, examId, doctor, session, showError])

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

  function go(next: Section, destination = patient, selected = exam) {
    setError("")
    setSection(next)
    const base = destination ? `/patients/${encodeURIComponent(destination.id)}` : "/patients"
    const routes: Record<Section, string> = { Patients: "/patients", Accueil: "/home", Examens: doctor ? base : "/exams",
      Import: `${base}/import`, Visualiseur: selected ? `/exams/${encodeURIComponent(selected.id)}` : base,
      Évolution: doctor ? `${base}/evolution` : "/evolution", Rapports: doctor ? `${base}/reports` : "/reports" }
    if (window.location.hash !== `#${routes[next]}`) {
      window.history.pushState(null, "", `#${routes[next]}`)
      window.scrollTo({ top: 0 })
    }
  }

  function selectExam(selected: Exam) {
    setError("")
    if (exam?.id !== selected.id) {
      setAnalysis(null)
      setLoadingAnalysis(true)
    }
    setExam(selected)
    go("Visualiseur", patient, selected)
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

  function upload(fields: FormData) {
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

  const tabs: Section[] = doctor ? ["Patients", "Examens", "Import", "Visualiseur", "Évolution", "Rapports"] :
    ["Accueil", "Examens", "Rapports", "Évolution"]
  const icons: Record<Section, string> = { Patients: "group", Accueil: "home", Examens: "radiology", Import: "upload_file", Visualiseur: "view_in_ar",
    Évolution: "timeline", Rapports: "description" }
  const labels: Partial<Record<Section, string>> = doctor ? { Import: "Importer une IRM" } :
    { Examens: "Mes examens", Rapports: "Mes comptes-rendus", Évolution: "Mon évolution" }
  const items: NavItem[] = tabs.map((tab) => ({ id: tab, label: labels[tab] ?? tab,
    icon: icons[tab], disabled: (tab !== "Patients" && tab !== "Accueil" && !patient) || (tab === "Visualiseur" && !exam) }))

  if (session !== "signed-in") {
    return <SignIn doctor={doctor} loading={session === "loading"} busy={busy} error={error} onSubmit={login} />
  }

  return <PortalShell doctor={doctor} current={!doctor && section === "Visualiseur" ? "Examens" : section}
    items={items} context={patient?.id} error={error}
    navigate={(newSection) => go(newSection as Section)}
    logout={() => void action(async () => {
        await fetch("/api/session", { method: "DELETE" })
        setSession("signed-out")
        setPatients([])
        setPatient(null)
        setExams([])
        setExam(null)
        setAnalysis(null)
        setEvolution(null)
        setPatientReports(null)
        setSection(doctor ? "Patients" : "Accueil")
        window.history.replaceState(null, "", window.location.pathname)
      })}>
      {section === "Patients" && <PatientRegistry patients={patients} showError={showError} onOpen={(record) => {
            if (patient?.id !== record.id) {
              setExams([])
              setExam(null)
              setAnalysis(null)
            }
            setPatient(record)
            go("Examens", record)
          }} />}
      {doctor && patient && section === "Examens" && <DoctorDossier patient={patient} exams={exams}
        loading={loadingExams} open={selectExam} navigate={go} showError={showError} />}
      {!doctor && section === "Accueil" && <PatientHome exams={exams} reports={patientReports}
        series={evolution} loading={loadingExams} navigate={go} openExam={selectExam} />}
      {!doctor && patient && section === "Examens" && <PatientExamList exams={exams} loading={loadingExams}
        reports={patientReports} open={selectExam} />}
      {!doctor && exam && section === "Visualiseur" && <PatientExamDetail exam={exam}
        report={patientReports?.find((entry) => entry.deterministic_content.exam_ref === exam.id)}
        loading={patientReports === null} back={() => go("Examens")} openReports={() => go("Rapports")} />}
      {doctor && patient && section === "Import" && <UploadPanel key={patient.id} patient={patient}
        busy={busy} onUpload={upload} back={() => go("Examens")} />}
      {doctor && exam && section === "Visualiseur" && <>
        <PageHeading title="Visualiseur IRM" description={`Examen du ${exam.exam_date} · Séquence FLAIR`} actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => go("Examens")}><Icon name="arrow_back" />Examens</Button>
            {analysis?.result && <Button onClick={() => go("Rapports")}>
              <Icon name="edit_note" />Ouvrir le rapport
            </Button>}
          </div>} />
        {loadingAnalysis && <ScreenState loading>Chargement de l’analyse…</ScreenState>}
        {!loadingAnalysis && !analysis && <Card><CardContent className="space-y-3">
          <ScreenState icon="radiology">Cet examen n’a pas encore d’analyse.</ScreenState>
          <Button disabled={busy} onClick={() => void changeAnalysis("analyses", { exam_id: exam.id })}>
            Lancer l’analyse
          </Button>
        </CardContent></Card>}
        {analysis && <>
          <div className="flex flex-wrap items-center gap-4 rounded-xl border bg-card px-4 py-3" role="status">
            <span className="flex items-center gap-2">Traitement
              <StatusBadge value={analysis.processing_status}>{states[analysis.processing_status]}</StatusBadge>
            </span>
            <span className="flex items-center gap-2">Relecture
              <StatusBadge value={analysis.review_status}>{states[analysis.review_status]}</StatusBadge>
            </span>
            {analysis.error_code && <span className="font-mono text-xs text-destructive">{analysis.error_code}</span>}
            {analysis.processing_status === "FAILED" && <Button disabled={busy} variant="outline"
              onClick={() => void changeAnalysis(`analyses/${analysis.id}/retry`, {})}>Relancer</Button>}
            {(analysis.processing_status === "QUEUED" || analysis.processing_status === "PROCESSING") &&
              <span className="text-sm text-muted-foreground">Sur processeur (CPU), l’analyse peut prendre plusieurs minutes.</span>}
          </div>
          {analysis.result && <div className="grid grid-cols-[minmax(0,1fr)_var(--container-metrics)] items-start gap-5">
            <Viewer key={analysis.id} exam={exam.id} analysis={analysis.id} />
            <div className="space-y-4">
              <ResultPanel result={analysis.result} />
              {analysis.review_status === "PENDING" && <Card className="gap-3 py-4">
                <CardHeader className="px-4"><CardTitle>Relecture du praticien</CardTitle></CardHeader>
                <CardContent className="px-4"><form className="grid gap-3" onSubmit={(event) => {
                  event.preventDefault()
                  const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
                  const { comment } = Object.fromEntries(new FormData(event.currentTarget))
                  void changeAnalysis(`analyses/${analysis.id}/review`, { decision: button.value, comment })
                }}>
                  <Label htmlFor="comment">Commentaire de relecture</Label>
                  <Textarea id="comment" name="comment" />
                  <div className="grid grid-cols-2 gap-2">
                    <Button value="APPROVED" disabled={busy}><Icon name="check_circle" />Approuver</Button>
                    <Button value="REJECTED" variant="outline" disabled={busy}>Rejeter</Button>
                  </div>
                </form></CardContent>
              </Card>}
            </div>
          </div>}
        </>}
      </>}
      {section === "Évolution" && (doctor ?
        <DoctorEvolution series={evolution} lumiere={patient?.id === "patient-lumiere-demo" || patient?.id === "patient-pfa-lumiere"}
          openReports={() => go("Rapports")} /> : <PatientEvolution series={evolution} />)}
      {patient && section === "Rapports" && (doctor ? <DoctorReports key={patient.id} patient={patient.id}
        exams={exams} initialExam={exam?.id} showError={showError} /> :
        <PatientReports reports={patientReports} initialExam={exam?.id} />)}
  </PortalShell>
}

function PatientHome({ exams, reports, series, loading, navigate, openExam }: {
  exams: Exam[]; reports: Report[] | null; series: Evolution | null; loading: boolean
  navigate: (section: Section) => void; openExam: (exam: Exam) => void
}) {
  const latestExam = exams[0]
  const latestReport = reports?.[0]
  const latestVolume = series?.measurements.at(-1)?.volume_cm3
  const cards = [
    { label: "Dernier examen", icon: "calendar_today", value: latestExam ? displayDate(latestExam.exam_date) : loading ? "Chargement…" : "Aucun examen" },
    { label: "Examens enregistrés", icon: "radiology", value: loading ? "Chargement…" : String(exams.length) },
    { label: "Comptes-rendus", icon: "description", value: reports === null ? "Chargement…" : latestReport ? "Disponible" : "Aucun rapport" },
    { label: "Dernier volume mesuré", icon: "timeline", value: latestVolume === undefined ? "Indisponible" : `${format.format(latestVolume)} cm³` },
  ]
  return <>
    <div className="overflow-hidden rounded-xl border bg-gradient-to-r from-secondary to-accent p-7">
      <div className="flex items-center gap-4">
        <span className="grid size-14 place-items-center rounded-full bg-card text-primary shadow-sm"><Icon name="person" className="[--icon-size:30px]" /></span>
        <PageHeading title="Bienvenue dans votre espace" description="Retrouvez vos examens d’IRM et les comptes-rendus partagés avec vous." />
      </div>
    </div>
    <Alert className="border-success/20 bg-success-bg text-success">
      <Icon name="verified" /><AlertDescription className="text-success">Votre médecin approuve l’analyse avant la publication du compte-rendu.</AlertDescription>
    </Alert>
    {series?.measurements.some(point => point.segmentation_model_version.startsWith("LUMIERE-")) &&
      <Alert><Icon name="info" /><AlertDescription>Démonstration LUMIERE · Volumes issus de segmentations automatiques, dates illustratives.</AlertDescription></Alert>}
    {series?.mixed_model_versions && <ModelVersionWarning />}
    <div className="grid grid-cols-4 gap-4">
      {cards.map((card) => <Card key={card.label} className="gap-2 py-4">
        <CardHeader className="px-4"><CardTitle className="flex items-center justify-between gap-1 text-sm text-muted-foreground">
          {card.label}<Icon name={card.icon} className="text-primary" />
        </CardTitle></CardHeader>
        <CardContent className="px-4 text-lg font-semibold tracking-tight text-primary">{card.value}</CardContent>
      </Card>)}
    </div>
    <div className="grid grid-cols-2 gap-5">
      <Card className="gap-3">
        <CardHeader><CardTitle className="flex items-center gap-2"><Icon name="radiology" className="text-primary" />Dernière imagerie</CardTitle></CardHeader>
        <CardContent className="space-y-3">{latestExam ?
          <><p>IRM cérébrale du {displayDate(latestExam.exam_date)}</p><Button variant="outline"
            onClick={() => openExam(latestExam)}>Consulter l’examen<Icon name="arrow_forward" /></Button></> :
          <ScreenState loading={loading}>{loading ? "Chargement des examens…" : "Aucun examen disponible."}</ScreenState>}</CardContent>
      </Card>
      <Card className="gap-3">
        <CardHeader><CardTitle className="flex items-center gap-2"><Icon name="description" className="text-primary" />Compte-rendu médical</CardTitle></CardHeader>
        <CardContent className="space-y-3">{latestReport ?
          <><p>Compte-rendu du {displayDate(latestReport.deterministic_content.exam_date)}</p><Button
            onClick={() => navigate("Rapports")}>Lire le compte-rendu<Icon name="arrow_forward" /></Button></> :
          <ScreenState loading={reports === null}>{reports === null ? "Chargement des rapports…" : "Aucun rapport publié."}</ScreenState>}</CardContent>
      </Card>
    </div>
  </>
}

function PatientExamList({ exams, reports, loading, open }: {
  exams: Exam[]; reports: Report[] | null; loading: boolean; open: (exam: Exam) => void
}) {
  return <>
    <PageHeading title="Historique de vos examens" description="Vos examens d’IRM cérébrale" />
    {loading && <ScreenState loading>Chargement des examens…</ScreenState>}
    {!loading && exams.length === 0 && <ScreenState icon="radiology">Aucun examen disponible.</ScreenState>}
    <div className="space-y-3">
      {exams.map((record, index) => {
        const report = reports?.find((entry) => entry.deterministic_content.exam_ref === record.id)
        return <Card key={record.id} className="py-4">
          <CardContent className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-secondary text-primary"><Icon name="radiology" /></span>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold">IRM du {displayDate(record.exam_date)}</h2>
                  {index === 0 && <Badge variant="secondary">Dernier examen</Badge>}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">NIfTI · Lieu de l’examen non renseigné</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              {report ? <StatusBadge value="PUBLISHED">Compte-rendu publié</StatusBadge> :
                <span className="text-xs text-muted-foreground">{reports === null ? "Chargement des rapports…" : "Aucun compte-rendu publié"}</span>}
              <Button variant="outline" data-exam-id={record.id} onClick={() => open(record)}>
                Consulter l’examen<Icon name="arrow_forward" /></Button>
            </div>
          </CardContent>
        </Card>
      })}
    </div>
  </>
}

function PatientExamDetail({ exam, report, loading, back, openReports }: {
  exam: Exam; report?: Report; loading: boolean; back: () => void; openReports: () => void
}) {
  const content = report?.deterministic_content
  return <>
    <PageHeading title={`Examen IRM du ${displayDate(exam.exam_date)}`} description="Détails de votre examen"
      actions={<div className="flex gap-2">
        <Button variant="outline" onClick={back}><Icon name="arrow_back" />Retour aux examens</Button>
        {report && <Button onClick={openReports}><Icon name="description" />Voir le compte-rendu associé</Button>}
      </div>} />
    {content?.model_info.demo_source === "precomputed_public_msd" &&
      <Alert><Icon name="info" /><AlertDescription>Résultat pré-calculé de démonstration · {content.model_info.demo_case} (MSD public).</AlertDescription></Alert>}
    <div className="grid grid-cols-[minmax(0,1.65fr)_minmax(260px,1fr)] items-start gap-5">
      <Card className="gap-0 overflow-hidden py-0">
        <CardHeader className="border-b p-4"><CardTitle className="flex items-center gap-2">
          <Icon name="radiology" className="text-primary" />Images de l’examen</CardTitle></CardHeader>
        {report ? <Viewer key={report.analysis_id} exam={exam.id} analysis={report.analysis_id} readOnly /> :
        <div className="grid min-h-[350px] place-content-center justify-items-center gap-3 bg-mri-panel p-6 text-center text-slate-200">
          <Icon name="lock" className="text-teal-200 [--icon-size:36px]" />
          <h2 className="text-base font-semibold">{loading ? "Chargement du compte-rendu…" : "Images disponibles après publication"}</h2>
          <p className="max-w-xs text-sm text-slate-300">Le visualiseur s’ouvre après la publication du compte-rendu de cet examen.</p>
        </div>}
      </Card>
      <Card className="gap-4">
        <CardHeader><CardTitle className="flex items-center gap-2">
          <Icon name="insights" className="text-primary" />L’essentiel en chiffres</CardTitle></CardHeader>
        <CardContent className="space-y-3">{content ? <>
          <StatusBadge value="PUBLISHED">Compte-rendu publié</StatusBadge>
          <div className="rounded-lg border bg-secondary p-4">
            <p className="text-sm text-muted-foreground">Volume mesuré</p>
            <p className="mt-2 font-mono text-2xl font-bold text-primary">{format.format(content.volume_cm3)} cm³</p></div>
          <div className="rounded-lg border bg-accent p-4">
            <p className="text-sm text-muted-foreground">Plus grande dimension en 3D</p>
            <p className="mt-2 font-mono text-2xl font-bold text-accent-foreground">{format.format(content.max_diameter_mm)} mm</p></div>
        </> : <ScreenState loading={loading}>{loading ? "Chargement du compte-rendu…" :
          "Aucune mesure publiée pour cet examen."}</ScreenState>}</CardContent>
      </Card>
    </div>
  </>
}

function PatientRegistry({ patients, onOpen, showError }: {
  patients: Patient[]; onOpen: (patient: Patient) => void; showError: (error: unknown) => void
}) {
  const [query, setQuery] = useState("")
  const [filter, setFilter] = useState("")
  const [rows, setRows] = useState<Record<string, { exam?: Exam; analysis: Analysis | null }> | null>(null)
  useEffect(() => {
    let active = true
    Promise.all(patients.map(async (patient) => {
      const [exam] = await api<Exam[]>(`exams?patient_ref=${encodeURIComponent(patient.id)}`)
      return [patient.id, { exam, analysis: exam ? await latestAnalysis(exam.id) : null }] as const
    })).then((items) => { if (active) setRows(Object.fromEntries(items)) })
      .catch((failure) => { if (active) { setRows({}); showError(failure) } })
    return () => { active = false }
  }, [patients, showError])

  const visible = patients.filter(({ id }) => id.toLowerCase().includes(query.trim().toLowerCase()) &&
    (!filter || rows?.[id]?.analysis?.review_status === filter || rows?.[id]?.analysis?.processing_status === filter))
  return <>
    <PageHeading title="Registre des patients" description={`${patients.length} dossier${patients.length === 1 ? "" : "s"} accessible${patients.length === 1 ? "" : "s"}`} />
    <Card className="gap-0 py-0">
      <div className="flex items-center gap-3 border-b p-4">
        <label className="flex w-72 items-center gap-2 rounded-md border border-input bg-background px-3 text-muted-foreground">
          <Icon name="search" /><span className="sr-only">Rechercher un patient</span>
          <Input type="search" placeholder="Rechercher par référence" value={query}
            className="border-0 px-0 shadow-none focus-visible:ring-0" onChange={(event) => setQuery(event.target.value)} />
        </label>
        <select aria-label="Filtrer les dossiers par statut" value={filter} onChange={(event) => setFilter(event.target.value)}
          className="h-9 rounded-md border border-input bg-background px-3">
          <option value="">Tous les statuts</option>
          <option value="PROCESSING">Analyse en cours</option>
          <option value="PENDING">À examiner</option>
          <option value="APPROVED">Approuvée</option>
          <option value="FAILED">Échec de l’analyse</option>
        </select>
      </div>
      <Table>
        <TableHeader><TableRow>{["Patient", "Âge / sexe", "Dernier examen", "Volume tumoral",
          "Classification", "Traitement et relecture", "Action"].map((title) => <TableHead key={title}>{title}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{visible.map((patient) => {
          const recent = rows?.[patient.id]
          const analysis = recent?.analysis
          const result = analysis?.result
          const classification = result?.classification
          return <TableRow key={patient.id}>
            <TableCell><div className="flex items-center gap-3">
              <span className="grid size-9 place-items-center rounded-full bg-secondary text-primary"><Icon name="person" /></span>
              <span className="font-mono font-semibold">{patient.id}</span>
            </div></TableCell>
            <TableCell className="text-muted-foreground">Non renseignés</TableCell>
            <TableCell>{recent?.exam ? displayDate(recent.exam.exam_date) : rows ? "Aucun examen" : "…"}</TableCell>
            <TableCell className="font-mono">{result ? `${format.format(result.volume_cm3)} cm³` : "—"}</TableCell>
            <TableCell>{classification?.status === "AVAILABLE" ?
              <><span>{tumorTypes[classification.tumor_type ?? ""] ?? "Type inconnu"}</span>
                {typeof classification.score === "number" && <p className="text-xs text-muted-foreground">
                  Score {format.format(classification.score)}</p>}
                <p className="text-xs text-muted-foreground">Classification expérimentale, hors domaine d’entraînement.</p></> : "Indisponible"}</TableCell>
            <TableCell>{analysis ? <div className="flex flex-wrap gap-1">
              <StatusBadge value={analysis.processing_status}>{states[analysis.processing_status]}</StatusBadge>
              <StatusBadge value={analysis.review_status}>{states[analysis.review_status]}</StatusBadge>
            </div> : <span className="text-xs text-muted-foreground">{rows ? "Aucune analyse" : "Chargement…"}</span>}</TableCell>
            <TableCell><Button variant="outline" size="sm" aria-label={`Dossier ${patient.id}`} onClick={() => onOpen(patient)}>
              Dossier<Icon name="arrow_forward" /></Button></TableCell>
          </TableRow>
        })}</TableBody>
      </Table>
      {visible.length === 0 && <div className="p-4"><ScreenState icon="group_off">Aucun dossier correspondant.</ScreenState></div>}
    </Card>
  </>
}

function DoctorDossier({ patient, exams, loading, open, navigate, showError }: {
  patient: Patient; exams: Exam[]; loading: boolean; open: (exam: Exam) => void
  navigate: (section: Section) => void; showError: (error: unknown) => void
}) {
  const [records, setRecords] = useState<Record<string, Analysis | null>>({})
  useEffect(() => {
    let active = true
    setRecords({})
    Promise.all(exams.map(async (exam) => [exam.id, await latestAnalysis(exam.id)] as const))
      .then((analyses) => { if (active) setRecords(Object.fromEntries(analyses)) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [exams, showError])
  const mostRecent = exams.map((exam) => records[exam.id]?.result).find((result) => result !== undefined)

  return <>
    <PageHeading title="Dossier patient" description="Historique des examens d’imagerie"
      actions={<Button onClick={() => navigate("Import")}><Icon name="upload_file" />Nouvel examen IRM</Button>} />
    <Card className="py-5"><CardContent className="flex items-center justify-between gap-6">
      <div className="flex items-center gap-4">
        <span className="grid size-14 place-items-center rounded-xl bg-secondary text-primary">
          <Icon name="folder_shared" className="[--icon-size:28px]" /></span>
        <div><p className="text-lg font-semibold">{patient.id}</p>
          <p className="mt-1 text-sm text-muted-foreground">Âge, sexe et médecin référent non renseignés</p></div>
      </div>
      <div className="border-l pl-6 text-right">
        <p className="text-xs text-muted-foreground">Dernier volume tumoral mesuré</p>
        <p className="font-mono text-2xl font-bold text-primary">{mostRecent ?
          `${format.format(mostRecent.volume_cm3)} cm³` : "—"}</p>
      </div>
    </CardContent></Card>
    <div className="flex gap-3 border-b">
      <Button variant="ghost" className="rounded-b-none border-b-2 border-primary text-primary">
        <Icon name="radiology" />Examens IRM ({exams.length})</Button>
      <Button variant="ghost" onClick={() => navigate("Évolution")}><Icon name="timeline" />Évolution volumique</Button>
      <Button variant="ghost" onClick={() => navigate("Rapports")}><Icon name="description" />Comptes-rendus</Button>
    </div>
    <Card className="gap-0 py-0">
      <CardHeader className="border-b p-5"><CardTitle>Historique des examens</CardTitle></CardHeader>
      {loading ? <div className="p-4"><ScreenState loading>Chargement des examens…</ScreenState></div> :
        exams.length === 0 ? <div className="p-4"><ScreenState icon="radiology">Aucun examen.</ScreenState></div> :
          <Table>
            <TableHeader><TableRow>{["Date de l’examen", "Format et séquences", "Volume (cm³)",
              "Traitement", "Relecture", "Actions"].map((title) => <TableHead key={title}>{title}</TableHead>)}</TableRow></TableHeader>
            <TableBody>{exams.map((exam) => {
              const analysis = records[exam.id]
              return <TableRow key={exam.id}>
                <TableCell className="font-semibold">{displayDate(exam.exam_date)}</TableCell>
                <TableCell><Badge variant="secondary">NIfTI</Badge>
                  <p className="mt-1 font-mono text-xs text-muted-foreground">{exam.sequences.map((sequence) => sequence.sequence_type).join(" · ")}</p></TableCell>
                <TableCell className="font-mono">{analysis?.result ? format.format(analysis.result.volume_cm3) : "—"}</TableCell>
                <TableCell>{analysis ? <StatusBadge value={analysis.processing_status}>{states[analysis.processing_status]}</StatusBadge> :
                  <span className="text-xs text-muted-foreground">{analysis === null ? "Aucune analyse" : "Chargement…"}</span>}</TableCell>
                <TableCell>{analysis ? <StatusBadge value={analysis.review_status}>{states[analysis.review_status]}</StatusBadge> : "—"}</TableCell>
                <TableCell><Button size="sm" variant={analysis?.result ? "default" : "outline"} data-exam-id={exam.id}
                  onClick={() => open(exam)}><Icon name="view_in_ar" />{analysis?.result ? "Ouvrir le visualiseur" : "Voir l’examen"}</Button></TableCell>
              </TableRow>
            })}</TableBody>
          </Table>}
    </Card>
  </>
}

function UploadPanel({ patient, busy, onUpload, back }: {
  patient: Patient; busy: boolean; onUpload: (fields: FormData) => void; back: () => void
}) {
  const [files, setFiles] = useState<Record<string, File>>({})
  const [problem, setProblem] = useState("")
  const selectFile = (sequence: string, file?: File) => {
    if (!file) return
    if (!/\.nii(\.gz)?$/i.test(file.name)) {
      setProblem(`${sequence} · Sélectionnez un fichier .nii ou .nii.gz.`)
      return
    }
    setFiles((previous) => ({ ...previous, [sequence]: file }))
    setProblem("")
  }
  return <>
    <PageHeading title="Importation d’un examen IRM" description={`Dossier ${patient.id}`}
      actions={<Button variant="outline" onClick={back}><Icon name="arrow_back" />Retour au dossier</Button>} />
    <Card>
      <CardContent>
        <form className="space-y-5" onSubmit={(event) => {
          event.preventDefault()
          if (!sequences.every((sequence) => files[sequence])) {
            setProblem("Sélectionnez les quatre séquences avant de poursuivre.")
            return
          }
          const fields = new FormData(event.currentTarget)
          for (const sequence of sequences) fields.set(sequence, files[sequence])
          onUpload(fields)
        }}>
          <div className="grid justify-items-center gap-2 rounded-xl border border-dashed border-primary/40 bg-secondary p-6 text-center">
            <span className="grid size-12 place-items-center rounded-xl bg-card text-primary">
              <Icon name="cloud_upload" className="[--icon-size:28px]" /></span>
            <h2 className="text-lg font-semibold">Déposez les quatre volumes NIfTI</h2>
            <p className="text-sm text-muted-foreground">Ajoutez un fichier .nii ou .nii.gz dans l’emplacement de chaque séquence.</p>
          </div>
          <div className="flex items-center justify-between border-b pb-3">
            <h2 className="font-semibold">Séquences d’imagerie</h2>
            <Badge variant="secondary" className="font-mono">{Object.keys(files).length} / 4 sélectionnées</Badge>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {sequences.map((sequence) => <div key={sequence}
              className="flex items-center justify-between gap-3 rounded-lg border p-3 has-focus-visible:ring-2 has-focus-visible:ring-ring"
              onDragOver={(event) => event.preventDefault()} onDrop={(event) => {
                event.preventDefault()
                if (!busy) selectFile(sequence, event.dataTransfer.files[0])
              }}>
              <div className="flex min-w-0 items-center gap-3">
                <Icon name={files[sequence] ? "check_circle" : "layers"} className={files[sequence] ? "text-success" : "text-primary"} />
                <div className="min-w-0">
                  <h3 className="font-semibold">{sequence}</h3>
                  <p className="truncate text-xs text-muted-foreground" title={files[sequence]?.name}>
                    {files[sequence]?.name ?? "Aucun fichier sélectionné"}
                  </p>
                </div>
              </div>
              <input id={sequence} aria-label={sequence} type="file" accept=".nii,.nii.gz" className="sr-only"
                disabled={busy} onChange={(event) => selectFile(sequence, event.currentTarget.files?.[0])} />
              <Label htmlFor={sequence} className="shrink-0 cursor-pointer rounded-md border bg-background px-3 py-2 text-xs text-primary">
                {files[sequence] ? "Remplacer" : "Choisir"}
              </Label>
            </div>)}
          </div>
          {problem && <Alert role="alert" variant="destructive"><AlertDescription>{problem}</AlertDescription></Alert>}
          <div className="flex items-end justify-between gap-4 border-t pt-4">
            <div className="grid gap-2">
              <Label htmlFor="exam-date">Date de l’examen</Label>
              <Input id="exam-date" name="exam_date" type="date" required disabled={busy} />
            </div>
            <Button disabled={busy}><Icon name={busy ? "progress_activity" : "upload_file"} />
              {busy ? "Téléversement en cours…" : "Importer les séquences"}</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  </>
}

function DoctorReports({ patient, exams, initialExam, showError }: {
  patient: string; exams: Exam[]; initialExam?: string; showError: (error: unknown) => void
}) {
  const [selected, setSelected] = useState(initialExam)
  const [report, setReport] = useState<Report | null>(null)
  const [published, setPublished] = useState<Report[] | null>(null)
  const [missing, setMissing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [reviewedNarrative, setReviewedNarrative] = useState<string>()
  const [narrativeUnavailable, setNarrativeUnavailable] = useState(false)
  const [topic, setTopic] = useState<"VOLUME" | "LONGITUDINAL">("VOLUME")
  const [preview, setPreview] = useState<Narrative | null>(null)

  useEffect(() => { setPreview(null); setNarrativeUnavailable(false) }, [patient, selected, topic])

  useEffect(() => {
    let active = true
    api<Report[]>(`analyses/reports?patient_ref=${encodeURIComponent(patient)}`)
      .then((reports) => { if (active) setPublished(reports) })
      .catch((failure) => { if (active) showError(failure) })
    return () => { active = false }
  }, [patient, showError])

  useEffect(() => {
    if (!selected) return
    let active = true
    setMissing(false)
    setReport(null)
    setNarrativeUnavailable(false)
    api<Analysis>(`analyses?exam_id=${encodeURIComponent(selected)}`)
      .then((analysis) => api<Report>(`analyses/${analysis.id}/report`))
      .then((draft) => { if (active) setReport(draft) })
      .catch((failure) => {
        if (!active) return
        if (failure instanceof ApiError && failure.status === 404) setMissing(true)
        else showError(failure)
      })
    return () => { active = false }
  }, [selected, showError])

  async function publish(draft: Report) {
    setBusy(true)
    try {
      const revision = draft.narrative_revision === reviewedNarrative ? reviewedNarrative : undefined
      const saved = await api<Report>(`analyses/${draft.analysis_id}/report`, json({ narrative_revision: revision }))
      setReport(saved)
      setPublished((current) => [saved, ...(current ?? []).filter((entry) => entry.id !== saved.id)])
    } catch (failure) {
      showError(failure)
    } finally {
      setBusy(false)
    }
  }

  async function generate() {
    setBusy(true)
    setReviewedNarrative(undefined)
    setNarrativeUnavailable(false)
    try {
      if (report?.status === "DRAFT") {
        const generated = await api<Report>(`analyses/${report.analysis_id}/report/narrative`, json({ topic }))
        setReport(generated)
        setNarrativeUnavailable(!generated.narrative)
      } else {
        const generated = await api<Narrative>(`analyses/reports/narrative-preview?patient_ref=${encodeURIComponent(patient)}`, json({ topic }))
        setPreview(generated)
        setNarrativeUnavailable(!generated.narrative)
      }
    } catch (failure) {
      showError(failure)
    } finally {
      setBusy(false)
    }
  }

  return <>
    <PageHeading title="Compte-rendu d’IRM cérébrale" description="Consulter le rapport de l’examen et le publier après relecture" actions={
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">Sujet de l’explication
          <select value={topic} disabled={busy} onChange={(event) => setTopic(event.target.value as typeof topic)} className="ml-2 h-9 rounded-md border border-input bg-background px-2">
            <option value="VOLUME">Mesure du volume</option>
            <option value="LONGITUDINAL">Suivi longitudinal</option>
          </select>
        </label>
        <Button variant="outline" disabled={busy} onClick={() => void generate()}>
          <Icon name="auto_awesome" />Préparer l’explication (RAG)
        </Button>
        {report?.status === "DRAFT" && <Button disabled={busy || report.deterministic_content.review_status !== "APPROVED"}
          onClick={() => void publish(report)}><Icon name="send" />Publier le rapport</Button>}
      </div>} />
    <Card className="gap-0 py-0">
      <CardContent className="flex items-center justify-between gap-4 p-4">
        <label className="flex items-center gap-3">
          <span className="font-semibold">Examen</span>
          <select value={selected ?? ""} disabled={busy} onChange={(event) => {
            setSelected(event.target.value || undefined)
            setReport(null)
          }} className="h-9 rounded-md border border-input bg-background px-3">
            <option value="">Sélectionner un examen</option>
            {exams.map((record) => <option key={record.id} value={record.id}>{displayDate(record.exam_date)}</option>)}
          </select>
        </label>
        {report && <StatusBadge value={report.status}>{report.status === "PUBLISHED" ? "Publié" : "Brouillon"}</StatusBadge>}
      </CardContent>
    </Card>
    <div className="grid grid-cols-[minmax(0,1fr)_270px] items-start gap-5">
      <div className="space-y-4">
        {preview?.narrative && <Card><CardContent><p className="text-sm text-muted-foreground">Explication documentaire de consultation. Elle ne modifie pas les rapports publiés.</p><NarrativeContent narrative={preview} title="Explication documentaire" /></CardContent></Card>}
        {narrativeUnavailable && <p className="text-sm text-muted-foreground" role="status">Explication indisponible. Le rapport structuré reste disponible.</p>}
        {selected && missing && <ScreenState>Aucun rapport pour cet examen.</ScreenState>}
        {selected && !missing && !report && <ScreenState loading>Chargement du rapport…</ScreenState>}
        {!selected && !report && <ScreenState icon="description">Sélectionnez un examen pour ouvrir son compte-rendu.</ScreenState>}
        {report && <Card className="gap-0 py-0 shadow-sm">
          <div className="flex items-center gap-3 border-b bg-secondary p-5">
            <Icon name="clinical_notes" className="text-primary [--icon-size:28px]" />
            <div><p className="font-semibold text-primary">Compte-rendu structuré</p>
              <p className="mt-1 font-mono text-xs text-muted-foreground">{report.id}</p></div>
          </div>
          <CardContent className="p-5">
            {report.status === "DRAFT" && report.deterministic_content.review_status !== "APPROVED" &&
              <div className="mb-4"><ScreenState>Le rapport pourra être publié après approbation de l’analyse.</ScreenState></div>}
            <ReportContent report={report} />
            {report.status === "DRAFT" && report.narrative_revision && (report.sources?.length ?? 0) > 0 &&
              <label className="mt-4 flex gap-2 text-sm">
                <input type="checkbox" disabled={busy} checked={reviewedNarrative === report.narrative_revision}
                  onChange={(event) => setReviewedNarrative(event.target.checked ? report.narrative_revision : undefined)} />
                J’ai relu cette explication et je souhaite la publier.
              </label>}
          </CardContent>
        </Card>}
      </div>
      <Card className="gap-3 py-4">
        <CardHeader className="px-4"><CardTitle>Rapports publiés</CardTitle></CardHeader>
        <CardContent className="grid gap-2 px-4">
          {published === null && <ScreenState loading>Chargement…</ScreenState>}
          {published?.length === 0 && <ScreenState>Aucun rapport publié.</ScreenState>}
          {published?.map((entry) => <Button key={entry.id} variant="outline" onClick={() => {
            setSelected(undefined)
            setMissing(false)
            setReport(entry)
          }} className="justify-start"><Icon name="description" />{displayDate(entry.deterministic_content.exam_date)}</Button>)}
        </CardContent>
      </Card>
    </div>
  </>

}

function PatientReports({ reports, initialExam }: { reports: Report[] | null; initialExam?: string }) {
  const [selected, setSelected] = useState<string>()
  const active = reports?.find((entry) => selected ? entry.id === selected :
    entry.deterministic_content.exam_ref === initialExam) ?? reports?.[0]
  return <>
    <PageHeading title="Vos comptes-rendus médicaux" description="Consultez les comptes-rendus publiés dans votre espace." />
    <Alert className="border-success/20 bg-success-bg">
      <Icon name="verified_user" className="text-success" /><AlertDescription className="text-success">
        Les comptes-rendus sont publiés après approbation par votre médecin.
      </AlertDescription>
    </Alert>
    {reports === null && <ScreenState loading>Chargement des rapports publiés…</ScreenState>}
    {reports?.length === 0 && <ScreenState icon="description">Aucun rapport publié.</ScreenState>}
    {active && <div className="grid grid-cols-[270px_minmax(0,1fr)] items-start gap-5">
      <div className="space-y-3">
        {reports?.map((entry) => <Button variant="outline" key={entry.id} aria-pressed={entry.id === active.id}
          onClick={() => setSelected(entry.id)}
          className={`h-auto w-full justify-start gap-3 px-3 py-4 text-left ${entry.id === active.id ? "border-primary/35 bg-secondary text-primary" : ""}`}>
          <Icon name="description" />
          <span><span className="block font-semibold">Compte-rendu d’IRM</span>
            <span className="mt-1 block text-xs text-muted-foreground">{displayDate(entry.deterministic_content.exam_date)}</span></span>
        </Button>)}
      </div>
      <Card className="gap-0 overflow-hidden py-0">
        <CardHeader className="gap-2 border-b bg-secondary p-5">
          <CardTitle className="text-xl text-primary">Compte-rendu d’imagerie</CardTitle>
          <p className="text-sm text-muted-foreground">Examen du {displayDate(active.deterministic_content.exam_date)}</p>
        </CardHeader>
        <CardContent className="p-5"><ReportContent report={active} /></CardContent>
      </Card>
    </div>}
  </>
}

function ReportContent({ report }: { report: Report }) {
  const content = report.deterministic_content
  return <article className="space-y-3 rounded-md border p-4" aria-label={`Rapport du ${content.exam_date}`}
    data-report-exam={content.exam_ref}>
    <div className="flex flex-wrap items-center gap-2">
      <h2 className="font-semibold">Rapport du {content.exam_date}</h2>
      <Badge>{report.status === "PUBLISHED" ? "Publié" : "Brouillon"}</Badge>
    </div>
    <p className="break-all">Référence de l’examen · {content.exam_ref}</p>
    {content.model_info.demo_source === "precomputed_public_msd" &&
      <p className="text-sm text-muted-foreground">Résultat pré-calculé de démonstration · {content.model_info.demo_case} (MSD public).</p>}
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
    {report.narrative && <NarrativeContent narrative={report} title={report.status === "DRAFT" ? "Explication proposée" : "Explication"} />}
  </article>
}

function NarrativeContent({ narrative, title }: { narrative: Narrative; title: string }) {
  return <section className="space-y-2 border-t pt-3" aria-label="Explication et sources">
      <h3 className="font-medium">{title}</h3>
      <p>{narrative.narrative}</p>
      {narrative.sources?.map((source, index) => <details key={source.chunk_id} open>
        <summary className="cursor-pointer text-sm text-primary">[{index + 1}] {source.title}</summary>
        {source.section && <p className="text-sm">Section : {source.section}</p>}
        <p className="text-sm font-medium">{source.translation ? "Extrait original (anglais)" : "Résumé historique (non vérifié comme extrait)"}</p>
        <p className="text-sm">{source.passage}</p>
        {source.translation && <><p className="text-sm font-medium">Traduction française</p><p className="text-sm">{source.translation}</p></>}
        <a href={source.reference} className="text-sm text-primary underline"
          target="_blank" rel="noreferrer">Consulter la source</a>
      </details>)}
    </section>
}

function ModelVersionWarning() {
  return <Alert><AlertDescription>
    Plusieurs versions de segmentation ont été utilisées. Une variation de volume peut être liée au changement de modèle.
  </AlertDescription></Alert>
}

function VolumeChart({ series }: { series: Evolution }) {
  return <div className="h-[310px] w-full" aria-label="Évolution du volume tumoral en cm³">
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={series.measurements} margin={{ top: 16, right: 20, bottom: 4, left: 0 }}>
        <defs><linearGradient id="volume-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#14a3a3" stopOpacity={0.22} />
          <stop offset="100%" stopColor="#14a3a3" stopOpacity={0.02} />
        </linearGradient></defs>
        <CartesianGrid vertical={false} stroke="#e2e8f0" strokeDasharray="4 4" />
        <XAxis dataKey="date" tickLine={false} tick={{ fill: "#475569", fontSize: 12 }}
          tickFormatter={displayDate} minTickGap={24} />
        <YAxis unit=" cm³" width={75} tickLine={false} axisLine={false} tick={{ fill: "#475569", fontSize: 12 }} />
        <Tooltip labelFormatter={(label) => displayDate(String(label))} />
        <Area type="linear" dataKey="volume_cm3" fill="url(#volume-fill)" stroke="none"
          legendType="none" tooltipType="none" isAnimationActive={false} />
        <Line type="linear" dataKey="volume_cm3" name="Volume (cm³)" stroke="#1e5aa8" strokeWidth={2.5}
          dot={{ r: 4, stroke: "#1e5aa8", fill: "#ffffff", strokeWidth: 2 }} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  </div>
}

function DoctorEvolution({ series, lumiere, openReports }: {
  series: Evolution | null; lumiere: boolean; openReports: () => void
}) {
  const measurements = series?.measurements ?? []
  const latest = measurements.at(-1)
  return <>
    <PageHeading title="Évolution volumique observée" description="Suivi longitudinal des volumes mesurés"
      actions={lumiere ? undefined :
        <Button variant="outline" onClick={openReports}><Icon name="description" />Comptes-rendus</Button>} />
    {lumiere && <Alert><Icon name="info" /><AlertDescription>
      Démonstration LUMIERE. Les volumes proviennent des segmentations automatiques DeepBraTumIA.
      Les dates représentent les semaines de suivi à partir d’une origine de démonstration.
    </AlertDescription></Alert>}
    {series?.mixed_model_versions && <ModelVersionWarning />}
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div><CardTitle className="text-lg">Courbe d’évolution du volume tumoral</CardTitle>
            <p className="mt-2 text-sm text-muted-foreground">Mesures observées en cm³</p></div>
          {latest && <div className="rounded-lg border bg-secondary px-4 py-2">
            <p className="text-xs text-muted-foreground">Dernier volume</p>
            <p className="font-mono text-xl font-bold text-primary">{format.format(latest.volume_cm3)} cm³</p>
          </div>}
        </div>
      </CardHeader>
      <CardContent>{!series ? <ScreenState loading>Chargement de l’évolution…</ScreenState> :
        measurements.length ? <VolumeChart series={series} /> : <ScreenState>Aucune mesure.</ScreenState>}</CardContent>
    </Card>
    <Card className="gap-0 py-0">
      <CardHeader className="border-b p-5"><CardTitle>Tableau des variations volumiques</CardTitle></CardHeader>
      <Table><TableHeader><TableRow>{["Date de l’examen", "Volume (cm³)", "Variation (cm³)",
        "Variation relative", "Version de segmentation"].map((key) => <TableHead key={key}>{key}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{measurements.map((point, index) => {
          const previous = measurements[index - 1]
          const comparable = previous && previous.date !== point.date &&
            previous.segmentation_model_version === point.segmentation_model_version
          const delta = comparable ? point.volume_cm3 - previous.volume_cm3 : null
          const relative = delta !== null && previous.volume_cm3 > 0 ? 100 * delta / previous.volume_cm3 : null
          return <TableRow key={index}>
            <TableCell className="font-semibold">{displayDate(point.date)}</TableCell>
            <TableCell className="font-mono">{format.format(point.volume_cm3)}</TableCell>
            <TableCell className="font-mono">{delta === null ? "—" : format.format(delta)}</TableCell>
            <TableCell className="font-mono">{relative === null ? "—" : `${format.format(relative)} %`}</TableCell>
            <TableCell className="font-mono text-xs">{point.segmentation_model_version}</TableCell>
          </TableRow>
        })}</TableBody>
      </Table>
      {!measurements.length && <div className="p-4"><ScreenState>{series ? "Aucune variation calculable." : "Chargement des mesures…"}</ScreenState></div>}
    </Card>
    <ScreenState icon="compare">Comparaison anatomique synchronisée indisponible.</ScreenState>
  </>
}

function ResultPanel({ result }: { result: Result }) {
  const classification = result.classification
  return <section className="space-y-4" aria-label="Résultats de l’analyse">
    {result.model_info.demo_source === "precomputed_public_msd" &&
      <Alert><Icon name="info" /><AlertDescription>Résultat pré-calculé de démonstration · {result.model_info.demo_case} (MSD public).</AlertDescription></Alert>}
    <Card className="gap-3 border-primary/15 bg-secondary py-4">
      <CardHeader className="px-4">
        <CardTitle className="flex items-center gap-2 text-primary"><Icon name="psychology" />Classification du modèle</CardTitle>
      </CardHeader>
      <CardContent className="px-4">
        {classification.status === "AVAILABLE" && typeof classification.score === "number" ? <>
          <p className="text-base font-semibold">{tumorTypes[classification.tumor_type ?? ""] ?? "Type inconnu"}</p>
          <p className="mt-1 text-sm text-muted-foreground">Score du modèle
            <strong className="ml-2 font-mono text-primary">{format.format(classification.score)}</strong></p>
          <p className="mt-2 text-xs text-muted-foreground">Modèle entraîné sur un autre jeu de données. Performance limitée sur les IRM complètes.</p>
        </> : <ScreenState>Classification indisponible.</ScreenState>}
      </CardContent>
    </Card>
    <Card className="gap-3 py-4">
      <CardHeader className="px-4"><CardTitle className="flex items-center gap-2"><Icon name="straighten" />Biométrie et mesures 3D</CardTitle></CardHeader>
      <CardContent className="space-y-4 px-4">
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-lg border bg-background p-3"><p className="text-xs text-muted-foreground">Volume tumoral</p>
            <p className="mt-1 font-mono text-lg font-bold">{format.format(result.volume_cm3)} <small>cm³</small></p></div>
          <div className="rounded-lg border bg-background p-3"><p className="text-xs text-muted-foreground">Diamètre max. 3D</p>
            <p className="mt-1 font-mono text-lg font-bold">{format.format(result.max_diameter_mm)} <small>mm</small></p></div>
        </div>
        <p className="text-xs font-semibold">Distance à la surface du cerveau</p>
        <dl className="divide-y text-xs">{result.distances_mm.map((entry) => <div key={entry.region}
          className="grid grid-cols-[1fr_auto_auto] items-center gap-3 py-2">
          <dt>{regions[entry.region]}</dt>
          <dd className="font-mono text-muted-foreground">{format.format(result.region_volumes_cm3[entry.region])} cm³</dd>
          <dd className="font-mono font-semibold">{entry.distance_mm === null ? "—" : `${format.format(entry.distance_mm)} mm`}</dd>
        </div>)}</dl>
        <details className="border-t pt-3 text-xs"><summary className="cursor-pointer font-semibold text-primary">Provenance des modèles</summary>
          <dl className="mt-2 grid gap-2">
            {Object.entries(result.model_info).filter(([key, value]) => provenance[key] && value)
              .map(([key, value]) => <div key={key}><dt className="font-medium">{provenance[key]}</dt>
                <dd className="break-all font-mono text-muted-foreground">{value}</dd></div>)}
          </dl>
        </details>
      </CardContent>
    </Card>
  </section>
}

function PatientEvolution({ series }: { series: Evolution | null }) {
  const latest = series?.measurements.at(-1)
  return <>
    <PageHeading title="Évolution de la taille au fil du temps"
      description="Les volumes mesurés lors de vos examens d’IRM." />
    <Alert className="border-primary/20 bg-secondary">
      <Icon name="medical_information" className="text-primary" />
      <AlertDescription><strong className="text-primary">Comprendre vos mesures.</strong>
        Votre médecin peut vous expliquer ce que les variations signifient pour votre suivi.
      </AlertDescription>
    </Alert>
    {series?.measurements.some(point => point.segmentation_model_version.startsWith("LUMIERE-")) &&
      <Alert><Icon name="info" /><AlertDescription>Démonstration LUMIERE · Volumes issus de segmentations automatiques, dates illustratives.</AlertDescription></Alert>}
    {series?.mixed_model_versions && <ModelVersionWarning />}
    <div className="grid grid-cols-[minmax(0,1fr)_280px] items-start gap-5">
      <Card>
        <CardHeader><CardTitle className="text-lg">Graphique de votre volume tumoral</CardTitle>
          <p className="text-sm text-muted-foreground">Volume en centimètres cubes (cm³)</p></CardHeader>
        <CardContent>{!series ? <ScreenState loading>Chargement de l’évolution…</ScreenState> :
          series.measurements.length ? <VolumeChart series={series} /> : <ScreenState>Aucune mesure disponible.</ScreenState>}</CardContent>
      </Card>
      <div className="space-y-4">
        <Card className="gap-3 border-primary/15 bg-secondary">
          <CardHeader><CardTitle>Dernier volume mesuré</CardTitle></CardHeader>
          <CardContent>{latest ? <>
            <p className="font-mono text-2xl font-bold text-primary">{format.format(latest.volume_cm3)} cm³</p>
            <p className="mt-1 text-sm text-muted-foreground">{displayDate(latest.date)}</p>
          </> : <p className="text-muted-foreground">{series ? "Aucune mesure" : "Chargement…"}</p>}</CardContent>
        </Card>
        <Card className="gap-3"><CardHeader><CardTitle>Lire la courbe</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>Chaque point indique le volume mesuré à la date de l’examen.</p>
            <p>Survolez un point pour lire sa valeur.</p>
          </CardContent>
        </Card>
      </div>
    </div>
  </>
}
