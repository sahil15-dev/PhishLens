const gallery = document.querySelector('.gallery-controls')
const buttons = [...gallery.querySelectorAll('button[data-view]')]
const panels = [...document.querySelectorAll('[data-panel]')]

function showScreenshot(view) {
  for (const button of buttons) {
    button.setAttribute('aria-pressed', String(button.dataset.view === view))
  }
  for (const panel of panels) {
    panel.hidden = panel.dataset.panel !== view
  }
}

for (const button of buttons) {
  button.addEventListener('click', () => showScreenshot(button.dataset.view))
}
showScreenshot('desktop')
gallery.hidden = false

const toggle = document.querySelector('#demo-toggle')
const media = document.querySelector('#demo-media')
const poster = { src: media.getAttribute('src'), alt: media.alt }
let playing = false

toggle.addEventListener('click', () => {
  playing = !playing
  media.src = playing ? './assets/prism-demo.gif' : poster.src
  media.alt = playing
    ? 'Recording of a local URL scan, its risk score and explanations, and Model Lab.'
    : poster.alt
  toggle.textContent = playing ? 'Stop demo' : 'Play demo'
})
toggle.hidden = false
