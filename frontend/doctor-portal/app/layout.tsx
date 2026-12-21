import "@fontsource-variable/inter"
import "@fontsource-variable/red-hat-mono"
import "material-symbols/outlined.css"
import "../../shared/globals.css"
import type { ReactNode } from "react"

export const metadata = { title: "NeuroScan — Espace médecin" }
export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="fr" suppressHydrationWarning><body>{children}</body></html>
}
