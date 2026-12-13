const selection = document.querySelector('#viewer')
const viewport = document.querySelector('#viewport')
const status = document.querySelector('#status')
const overlay = document.querySelector('#overlay')
const buttons = [...document.querySelectorAll('[data-plane]')]
const engines = { niivue: () => import('./niivue.js'), cornerstone: () => import('./cornerstone.js') }
const requested = new URL(location.href).searchParams.get('viewer')
selection.value = Object.hasOwn(engines, requested) ? requested : 'niivue'
selection.addEventListener('change', () => {
  const url = new URL(location.href)
  url.searchParams.set('viewer', selection.value)
  location.href = url
})

try {
  const start = performance.now()
  const { openViewer } = await engines[selection.value]()
  const viewer = await openViewer(viewport, ['/flair.nii.gz', '/mask.nii.gz'])
  await viewer.setPlane('axial')
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  status.dataset.ready = 'true'
  status.dataset.loadMs = Math.round(performance.now() - start)
  status.textContent = 'MRI and expert mask loaded'
  for (const button of buttons) {
    button.addEventListener('click', async () => {
      await viewer.setPlane(button.dataset.plane)
      buttons.forEach(item => item.setAttribute('aria-pressed', String(item === button)))
    })
  }
  overlay.addEventListener('change', () => viewer.setOverlay(overlay.checked))
  document.querySelector('#previous').addEventListener('click', () => viewer.scroll(-1))
  document.querySelector('#next').addEventListener('click', () => viewer.scroll(1))
} catch (error) {
  status.dataset.error = 'true'
  status.textContent = error instanceof Error ? error.message : String(error)
  console.error(error)
}
