import { Niivue, SLICE_TYPE } from '@niivue/niivue'

export async function openViewer(element, [flair, mask]) {
  const canvas = document.createElement('canvas')
  element.append(canvas)
  const view = new Niivue({ crosshairColor: [0, 0, 0, 0], isNearestInterpolation: true })
  await view.attachToCanvas(canvas)
  await view.loadVolumes([
    { url: flair, colormap: 'gray' },
    { url: mask, colormap: 'red', cal_min: 0.5, cal_max: 3, opacity: 0.65 },
  ])
  const axes = { sagittal: 0, coronal: 1, axial: 2 }
  const slices = { axial: SLICE_TYPE.AXIAL, coronal: SLICE_TYPE.CORONAL, sagittal: SLICE_TYPE.SAGITTAL }
  let current = 'axial'
  view.scene.crosshairPos = [0.25, 0.48, 52 / 154]
  return {
    setPlane(plane) {
      current = plane
      view.setSliceType(slices[plane])
    },
    setOverlay(show) {
      view.setOpacity(1, show ? 0.65 : 0)
    },
    scroll(delta) {
      const axis = axes[current]
      const position = view.scene.crosshairPos
      const dimensions = view.volumes[0].dimsRAS
      position[axis] = Math.min(1, Math.max(0, position[axis] + delta / (dimensions[axis + 1] - 1)))
      view.drawScene()
    },
  }
}
