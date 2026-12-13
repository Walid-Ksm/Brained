import "../../shared/globals.css"
import type { ReactNode } from "react"

export const metadata = { title: "Brained — Espace médecin" }
export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="fr"><body>{children}</body></html>
}
