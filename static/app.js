const byId = id => document.getElementById(id)
const picker = byId('file')
const sheet = byId('sheet')
const status = byId('status')
let file

async function request(path, params = {}) {
  const response = await fetch(path + '?' + new URLSearchParams(params), {method: 'POST', body: file})
  if (!response.ok) throw Error((await response.json()).detail || 'Unable to process workbook.')
  return response
}

async function inspect(selected = '') {
  status.textContent = 'Reading workbook…'
  try {
    if (!file.name.toLowerCase().endsWith('.xlsx')) throw Error('Choose an .xlsx file.')
    const info = await (await request('/inspect', {sheet: selected})).json()
    sheet.replaceChildren(...info.sheets.map(name => new Option(name, name)))
    sheet.value = info.sheet
    byId('name').textContent = file.name
    byId('summary').textContent = info.rows + ' data rows · ' + info.headers.length + ' columns'
    byId('upload').hidden = true
    byId('details').hidden = false
    status.textContent = ''
  } catch (error) {
    status.textContent = error.message
  }
}

function choose(next) {
  if (!next) return
  file = next
  byId('source').value = file.name.replace(/\.xlsx$/i, '').slice(0, 100)
  inspect()
}
picker.onchange = () => choose(picker.files[0])
sheet.onchange = () => inspect(sheet.value)
byId('replace').onclick = () => {
  picker.value = ''
  byId('details').hidden = true
  byId('upload').hidden = false
  picker.focus()
}
const drop = document.querySelector('.drop')
drop.ondragover = event => {
  event.preventDefault()
  drop.classList.add('drag')
}
drop.ondragleave = () => drop.classList.remove('drag')
drop.ondrop = event => {
  event.preventDefault()
  drop.classList.remove('drag')
  choose(event.dataTransfer.files[0])
}
