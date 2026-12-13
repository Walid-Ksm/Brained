"use client"

import { useState, type FormEventHandler, type ReactNode } from "react"
import { cn } from "./cn"
import { Alert, AlertDescription } from "./ui/alert"
import { Badge } from "./ui/badge"
import { Button } from "./ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card"
import { Input } from "./ui/input"
import { Label } from "./ui/label"

export function Icon({ name, className }: { name: string; className?: string }) {
  return <span aria-hidden="true" className={cn("material-symbols-outlined", className)}>{name}</span>
}

export function Brand({ doctor, inverted }: { doctor: boolean; inverted?: boolean }) {
  return <div className="flex items-center gap-3">
    <span className={cn("grid size-10 place-items-center rounded-lg", inverted ?
      "bg-white/15 text-white" : "bg-primary text-white")}>
      <Icon name="neurology" className="[--icon-size:25px]" />
    </span>
    <div>
      <p className="text-lg leading-5 font-bold tracking-tight">NeuroScan</p>
      <p className={cn("mt-0.5 text-xs", inverted ? "text-blue-100" : "text-muted-foreground")}>
        {doctor ? "Espace praticien" : "Mon espace santé"}
      </p>
    </div>
  </div>
}

export function IntendedUse() {
  return <footer className="flex items-center gap-2 border-t bg-card px-6 py-3 text-xs text-muted-foreground">
    <Icon name="info" className="text-primary [--icon-size:17px]" />
    Prototype pédagogique de recherche. Le modèle de segmentation a été entraîné sur des gliomes. Ne pas utiliser à des fins cliniques.
  </footer>
}

export function PageHeading({ title, description, actions }: {
  title: string; description?: string; actions?: ReactNode
}) {
  return <div className="flex flex-wrap items-start justify-between gap-4">
    <div><h1 className="text-[30px] leading-tight font-bold tracking-tight">{title}</h1>
      {description && <p className="mt-1 text-muted-foreground">{description}</p>}</div>
    {actions}
  </div>
}

export function ScreenState({ children, loading = false, icon = "info" }: {
  children: ReactNode; loading?: boolean; icon?: string
}) {
  return <div role={loading ? "status" : undefined}
    className="flex items-center gap-2 rounded-lg border bg-background px-4 py-3 text-sm text-muted-foreground">
    <Icon name={loading ? "progress_activity" : icon} className={cn("text-primary", loading && "animate-spin")} />
    <span>{children}</span>
  </div>
}

export function StatusBadge({ value, children }: { value: string; children: ReactNode }) {
  const colors: Record<string, string> = {
    QUEUED: "bg-pending-bg text-pending", PROCESSING: "bg-progress-bg text-progress",
    COMPLETED: "bg-progress-bg text-progress", FAILED: "bg-error-bg text-destructive",
    PENDING: "bg-pending-bg text-pending", APPROVED: "bg-success-bg text-success",
    REJECTED: "bg-error-bg text-destructive", DRAFT: "bg-pending-bg text-pending",
    PUBLISHED: "bg-success-bg text-success",
  }
  const color = colors[value] ?? "bg-muted text-muted-foreground"
  return <Badge variant="secondary" className={cn("gap-1.5 font-semibold", color)}>
    <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />{children}
  </Badge>
}

export type NavItem = { id: string; label: string; icon: string; disabled?: boolean }

export function PortalShell({ doctor, current, items, context, navigate, logout, error, children }: {
  doctor: boolean; current: string; items: NavItem[]; context?: string; navigate: (id: string) => void
  logout: () => void; error: string; children: ReactNode
}) {
  const role = doctor ? "Espace praticien" : "Espace patient"
  const selected = items.find((item) => item.id === current)
  return <div className="flex min-h-screen">
    <aside className="sticky top-0 flex h-screen w-sidebar shrink-0 flex-col border-r bg-card">
      <div className="border-b px-5 py-5"><Brand doctor={doctor} /></div>
      <nav aria-label="Navigation" className="flex flex-1 flex-col gap-1 p-3">
        {items.map((item) => <Button key={item.id} type="button" variant="ghost" disabled={item.disabled}
          className={cn("h-11 justify-start gap-3 px-3 text-muted-foreground hover:bg-muted",
            item.id === current && "bg-secondary font-semibold text-primary hover:bg-secondary hover:text-primary")}
          aria-current={item.id === current ? "page" : undefined} onClick={() => navigate(item.id)}>
          <Icon name={item.icon} />{item.label}</Button>)}
      </nav>
      <div className="border-t p-3">
        <Button type="button" variant="ghost" onClick={logout} className="w-full justify-start gap-3 text-muted-foreground">
          <Icon name="logout" />Se déconnecter
        </Button>
      </div>
    </aside>
    <div className="flex min-w-0 flex-1 flex-col">
      <header className="sticky top-0 z-10 flex h-16 items-center justify-between gap-4 border-b bg-card px-6">
        <div className="flex items-center gap-2 text-sm">
          <span className="font-semibold text-primary">{role}</span>
          {selected && <><Icon name="chevron_right" className="text-muted-foreground [--icon-size:17px]" />
            <span>{selected.label}</span></>}
        </div>
        {context && <span className="rounded-md bg-secondary px-3 py-1 font-mono text-xs text-secondary-foreground">{context}</span>}
      </header>
      <main className="mx-auto w-full max-w-page flex-1 space-y-6 p-6">
        {error && <ErrorNotice message={error} />}
        {children}
      </main>
      <IntendedUse />
    </div>
  </div>
}

function ErrorNotice({ message }: { message: string }) {
  return <Alert variant="destructive" role="alert" className="border-destructive/20 bg-error-bg">
    <Icon name="error" /><AlertDescription>{message}</AlertDescription>
  </Alert>
}

export function SignIn({ doctor, loading, busy, error, onSubmit }: {
  doctor: boolean; loading: boolean; busy: boolean; error: string; onSubmit: FormEventHandler<HTMLFormElement>
}) {
  const [visible, setVisible] = useState(false)
  const doctorLink = process.env.NEXT_PUBLIC_DOCTOR_PORTAL_URL ?? "http://127.0.0.1:3100"
  const patientLink = process.env.NEXT_PUBLIC_PATIENT_PORTAL_URL ?? "http://127.0.0.1:3200"
  return <div className="flex min-h-screen flex-col">
    <main className="grid flex-1 grid-cols-[1fr_1fr]">
      <div className="login-atmosphere flex flex-col justify-between p-12 text-white">
        <Brand doctor={doctor} inverted />
        <div className="max-w-xl space-y-5">
          <Icon name="neurology" className="text-teal-200 [--icon-size:52px]" />
          <h1 className="text-[36px] leading-[1.2] font-bold tracking-tight">Analyse et suivi des IRM cérébrales</h1>
          <p className="max-w-md text-base text-blue-100">Consultez les examens, les mesures et les comptes-rendus dans votre espace.</p>
        </div>
        <div aria-hidden="true" className="h-1 w-14 rounded-full bg-teal-ui" />
      </div>
      <div className="grid place-items-center bg-background p-10">
        <Card className="w-full max-w-md">
          <CardHeader><CardTitle className="text-2xl">Espace de connexion</CardTitle></CardHeader>
          <CardContent className="space-y-5">
            <div aria-label="Choix du portail" className="grid grid-cols-2 gap-2 rounded-lg bg-muted p-1">
              {([{ label: "Praticien", icon: "medical_services", href: doctorLink, active: doctor },
                { label: "Patient", icon: "person", href: patientLink, active: !doctor }]).map((item) =>
                item.active ? <span key={item.label} aria-current="page"
                  className="flex items-center justify-center gap-2 rounded-md bg-card p-2 font-semibold text-primary shadow-sm">
                  <Icon name={item.icon} />{item.label}</span> :
                  <Button asChild variant="ghost" key={item.label}><a href={item.href}>
                    <Icon name={item.icon} />{item.label}</a></Button>)}
            </div>
            {error && <ErrorNotice message={error} />}
            {loading ? <ScreenState loading>Chargement…</ScreenState> :
              <form className="grid gap-3" onSubmit={onSubmit}>
                <Label htmlFor="username">Identifiant</Label>
                <Input id="username" name="username" autoComplete="username" required />
                <Label htmlFor="password">Mot de passe</Label>
                <div className="relative">
                  <Input id="password" name="password" type={visible ? "text" : "password"}
                    className="pr-11" autoComplete="current-password" required />
                  <Button type="button" size="icon-sm" variant="ghost" aria-pressed={visible}
                    aria-label={visible ? "Masquer le mot de passe" : "Afficher le mot de passe"}
                    className="absolute right-1 top-1/2 -translate-y-1/2 text-muted-foreground"
                    onClick={() => setVisible(!visible)}><Icon name={visible ? "visibility_off" : "visibility"} /></Button>
                </div>
                <p className="text-xs text-muted-foreground">Réinitialisation du mot de passe indisponible sur ce portail.</p>
                <Button className="mt-2 h-10" disabled={busy}>Se connecter<Icon name="arrow_forward" /></Button>
              </form>}
          </CardContent>
        </Card>
      </div>
    </main>
    <IntendedUse />
  </div>
}
