"use client"

import { useEffect, useRef, useState } from "react"
import type { Niivue } from "@niivue/niivue"
import { Button } from "./ui/button"

export function Viewer({ exam, analysis }: { exam: string; analysis: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const view = useRef<Niivue | null>(null)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [overlay, setOverlay] = useState(true)
  const planes = ["Axial", "Coronal", "Sagittal"]

  useEffect(() => {
    let active = true
    let instance: Niivue | undefined
    async function open() {
      const { Niivue, SLICE_TYPE } = await import("@niivue/niivue")
      if (!active || !canvas.current) return
      instance = new Niivue({ isNearestInterpolation: true })
      await instance.attachToCanvas(canvas.current)
      if (!active) return
      await instance.loadVolumes([
        { url: `/api/platform/exams/${exam}/flair.nii.gz`, colormap: "gray" },
        { url: `/api/platform/analyses/${analysis}/mask.nii.gz`, colormap: "red",
          cal_min: 0.5, cal_max: 3, opacity: 0.65 },
      ])
      if (!active) return
      instance.setSliceType(SLICE_TYPE.MULTIPLANAR)
      view.current = instance
      setReady(true)
    }
    open().catch(() => { if (active) setFailed(true) })
    return () => {
      active = false
      view.current = null
      instance?.cleanup()
    }
  }, [exam, analysis])

  async function setPlane(index: number) {
    const { SLICE_TYPE } = await import("@niivue/niivue")
    view.current?.setSliceType([SLICE_TYPE.AXIAL, SLICE_TYPE.CORONAL, SLICE_TYPE.SAGITTAL][index])
  }

  return <section aria-label="Visionneuse IRM" className="space-y-3">
    <div className="flex flex-wrap gap-2">
      {planes.map((plane, index) => <Button key={plane} variant="outline" disabled={!ready}
        onClick={() => { void setPlane(index) }}>{plane}</Button>)}
      <Button variant="outline" disabled={!ready} aria-pressed={overlay} onClick={() => {
        view.current?.setOpacity(1, overlay ? 0 : 0.65)
        setOverlay(!overlay)
      }}>Masque tumoral</Button>
    </div>
    <div className="h-96 w-full bg-black">
      <canvas ref={canvas} aria-label="IRM FLAIR avec masque tumoral" data-ready={ready}
        className="h-full w-full" />
    </div>
    {!ready && <p role="status">{failed ? "Chargement de l’IRM impossible." : "Chargement de l’IRM…"}</p>}
  </section>
}
