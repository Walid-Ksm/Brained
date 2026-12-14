"use client"

import { useEffect, useRef, useState } from "react"
import type { Niivue } from "@niivue/niivue"
import { Button } from "./ui/button"
import { Icon, ScreenState } from "./shell"

export function Viewer({ exam, analysis, readOnly = false }: { exam: string; analysis: string; readOnly?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const view = useRef<Niivue | null>(null)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [overlay, setOverlay] = useState(true)
  const [opacity, setOpacity] = useState(65)
  const [selected, setSelected] = useState(readOnly ? 0 : 3)
  const planes = ["Axial", "Coronal", "Sagittal"]

  useEffect(() => {
    let active = true
    let instance: Niivue | undefined
    async function open() {
      const { Niivue, SLICE_TYPE, MULTIPLANAR_TYPE, SHOW_RENDER } = await import("@niivue/niivue")
      if (!active || !canvas.current) return
      instance = new Niivue({ isNearestInterpolation: true, multiplanarShowRender: SHOW_RENDER.NEVER,
        multiplanarLayout: MULTIPLANAR_TYPE.ROW, backColor: [0.043, 0.059, 0.098, 1],
        crosshairColor: [0.08, 0.64, 0.64, 0.8] })
      await instance.attachToCanvas(canvas.current)
      if (!active) return
      await instance.loadVolumes([
        { url: `/api/platform/exams/${exam}/flair.nii.gz${readOnly ? `?analysis_id=${encodeURIComponent(analysis)}` : ""}`,
          colormap: "gray" },
        { url: `/api/platform/analyses/${analysis}/mask.nii.gz`, opacity: 0.65 },
      ])
      if (!active) return
      instance.volumes[1].setColormapLabel({
        I: [0, 1, 2, 3], R: [0, 20, 148, 225], G: [0, 163, 210, 29],
        B: [0, 163, 189, 72], A: [0, 255, 255, 255],
      })
      instance.updateGLVolume()
      instance.setSliceType(readOnly ? SLICE_TYPE.AXIAL : SLICE_TYPE.MULTIPLANAR)
      view.current = instance
      setReady(true)
    }
    open().catch(() => { if (active) setFailed(true) })
    return () => {
      active = false
      view.current = null
      instance?.cleanup()
    }
  }, [exam, analysis, readOnly])

  async function setPlane(index: number) {
    const { SLICE_TYPE } = await import("@niivue/niivue")
    view.current?.setSliceType([SLICE_TYPE.AXIAL, SLICE_TYPE.CORONAL, SLICE_TYPE.SAGITTAL, SLICE_TYPE.MULTIPLANAR][index])
    setSelected(index)
  }

  return <section aria-label="Visionneuse IRM" className="min-w-0 overflow-hidden rounded-xl border border-mri-border bg-mri-panel text-slate-200 shadow-sm">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-mri-border p-3">
      {readOnly ? <span className="text-xs">Utilisez la molette pour parcourir les coupes.</span> :
      <div className="flex flex-wrap gap-1">
        {[...planes, "3 plans"].map((plane, index) => <Button key={plane} size="sm" variant="ghost" disabled={!ready}
          className={selected === index ? "bg-mri-border text-teal-200" : "text-slate-200 hover:bg-mri-border hover:text-white"}
          aria-pressed={selected === index} onClick={() => { void setPlane(index) }}>{plane}</Button>)}
      </div>}
      <div className="flex items-center gap-2">
        <Button size="sm" variant="ghost" disabled={!ready} aria-pressed={overlay}
          className="text-teal-200 hover:bg-mri-border hover:text-white" onClick={() => {
            view.current?.setOpacity(1, overlay ? 0 : opacity / 100)
            setOverlay(!overlay)
          }}><Icon name="layers" />Masque tumoral</Button>
        {!readOnly && <label className="flex items-center gap-2 text-xs">
          <span className="sr-only">Opacité du masque</span>
          <input type="range" className="w-16 accent-teal-ui" min={0} max={100} value={opacity}
            disabled={!ready || !overlay} onChange={(event) => {
              const value = Number(event.target.value)
              setOpacity(value)
              view.current?.setOpacity(1, value / 100)
            }} />
          <span aria-hidden="true" className="w-8 font-mono">{opacity}%</span>
        </label>}
      </div>
    </div>
    <div className={`grid border-b border-mri-border bg-mri text-xs font-semibold text-teal-200 ${selected === 3 ? "grid-cols-3 divide-x divide-mri-border" : ""}`}>
      {(selected === 3 ? planes : [planes[selected]]).map((plane) =>
        <span key={plane} className="px-3 py-2">Plan {plane.toLowerCase()} · FLAIR</span>)}
    </div>
    <div className="h-[440px] w-full bg-mri">
      <canvas ref={canvas} aria-label="IRM FLAIR avec masque tumoral" data-ready={ready}
        className="h-full w-full" />
    </div>
    {!ready && <div className="p-3"><ScreenState loading={!failed}>
      {failed ? "Chargement de l’IRM impossible." : "Chargement de l’IRM…"}
    </ScreenState></div>}
    <div className="flex flex-wrap gap-4 border-t border-mri-border px-4 py-3 text-xs">
      <span className="flex items-center gap-2"><i className="size-2 rounded-full bg-teal-ui" />Œdème</span>
      <span className="flex items-center gap-2"><i className="size-2 rounded-full bg-teal-200" />Cœur non rehaussé</span>
      <span className="flex items-center gap-2"><i className="size-2 rounded-full bg-rose-600" />Tumeur rehaussée</span>
    </div>
  </section>
}
