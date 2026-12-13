import { Enums, RenderingEngine, imageLoader, init, setVolumesForViewports, utilities, volumeLoader } from '@cornerstonejs/core'
import { cornerstoneNiftiImageLoader, createNiftiImageIdsAndCacheMetadata } from '@cornerstonejs/nifti-volume-loader'

export async function openViewer(element, urls) {
  await init()
  imageLoader.registerImageLoader('nifti', cornerstoneNiftiImageLoader)
  const ids = ['cornerstoneStreamingImageVolume:flair', 'cornerstoneStreamingImageVolume:labels']
  const volumes = await Promise.all(urls.map(async (source, index) => {
    const url = new URL(source, location.href).href
    const imageIds = await createNiftiImageIdsAndCacheMetadata({ url })
    return volumeLoader.createAndCacheVolume(ids[index], { imageIds })
  }))
  const engine = new RenderingEngine('demo')
  const plane = Enums.OrientationAxis
  engine.enableElement({
    viewportId: 'slice', element, type: Enums.ViewportType.ORTHOGRAPHIC,
    defaultOptions: { orientation: plane.AXIAL },
  })
  const viewport = engine.getViewport('slice')
  let labels
  await setVolumesForViewports(engine, [
    { volumeId: ids[0], actorUID: 'flair' },
    { volumeId: ids[1], actorUID: 'mask', callback: ({ volumeActor }) => {
      labels = volumeActor
      const property = volumeActor.getProperty()
      const color = property.getRGBTransferFunction(0)
      color.removeAllPoints()
      color.addRGBPoint(0, 0, 0, 0)
      color.addRGBPoint(1, 0.36, 0.72, 1)
      color.addRGBPoint(2, 1, 0.75, 0.3)
      color.addRGBPoint(3, 1, 0.36, 0.58)
      const opacity = property.getScalarOpacity(0)
      opacity.removeAllPoints()
      opacity.addPoint(0, 0)
      opacity.addPoint(1, 0.65)
      opacity.addPoint(3, 0.65)
      property.setInterpolationTypeToNearest()
    } },
  ], ['slice'])
  await Promise.all(volumes.map(volume => new Promise((resolve, reject) => {
    volume.load(result => {
      if (result.success === false) reject(new Error('Could not decode the NIfTI stack.'))
      else resolve()
    })
  })))
  return {
    setPlane(name) {
      viewport.setOrientation(plane[name.toUpperCase()])
      // The validated fixture has an identity RAS affine. Cornerstone uses LPS world coordinates.
      viewport.jumpToWorld([-60, -115, 52])
      viewport.render()
    },
    setOverlay(show) {
      labels.setVisibility(show)
      viewport.render()
    },
    scroll(delta) {
      utilities.scroll(viewport, { delta, volumeId: ids[0] })
      viewport.render()
    },
  }
}
