const byId = id => document.getElementById(id)
const picker = byId('file')
const sheet = byId('sheet')
const status = byId('status')
let file
const remote = location.hostname.endsWith('.vercel.app')
const api = remote ? 'https://recalldesk-api.duckdns.org/cleaner' : ''
let authorization

async function send(path, options = {}) {
  const headers = new Headers(options.headers)
  if (remote) headers.set('Authorization', authorization)
  const response = await fetch(api + path, {...options, headers, redirect: 'error'})
  if (response.status === 401) throw Error('Check your private access code.')
  return response
}

if (remote) {
  const access = byId('access')
  access.hidden = false
  byId('upload').hidden = true
  access.onsubmit = async event => {
    event.preventDefault()
    try {
      authorization = 'Basic ' + btoa('owner:' + byId('code').value.trim())
      const response = await send('/')
      if (!response.ok) throw Error('Unable to reach the cleaner.')
      byId('code').value = ''
      access.hidden = true
      byId('upload').hidden = false
      picker.focus()
    } catch (error) {
      byId('access-status').textContent = error.message
    }
  }
}

async function request(path, params = {}) {
  const response = await send(path + '?' + new URLSearchParams(params), {method: 'POST', body: file})
  if (!response.ok) throw Error((await response.json()).detail || 'Unable to process workbook.')
  return response
}

async function inspect(selected = '') {
  byId('changes').hidden = true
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
    byId('details').hidden = true
    byId('upload').hidden = false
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
  byId('changes').hidden = true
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

let suggestions = []
let edits = []
const rows = byId('rows')
const filter = byId('filter')
const source = byId('source')
source.oninput = () => { byId('changes').hidden = true }

function update() {
  byId('retry').hidden = true
  byId('result').textContent = ''
  let count = 0
  edits.forEach((edit, index) => {
    const row = rows.children[index]
    const selected = edit.selected
    count += Number(selected)
    row.hidden = filter.value !== 'all' && selected !== (filter.value === 'selected')
    row.cells[4].textContent = selected ? edit.value : edit.before
    row.cells[4].classList.toggle('changed', selected)
  })
  byId('count').textContent = count + ' of ' + edits.length + ' selected'
  byId('download').disabled = !count
}

function render() {
  rows.replaceChildren()
  edits = suggestions.map(item => ({
    ...item, selected: item.kind === 'text', value: item.kind === 'date' ? '' : item.after
  }))
  for (const edit of edits) {
    const row = rows.insertRow()
    const label = edit.column + ' · Row ' + edit.row
    const check = document.createElement('input')
    check.type = 'checkbox'
    check.checked = edit.selected
    check.disabled = edit.kind === 'date'
    check.setAttribute('aria-label', 'Apply ' + label)
    check.onchange = () => {
      edit.selected = check.checked
      update()
    }
    row.insertCell().append(check)
    row.insertCell().textContent = label
    row.insertCell().textContent = edit.before
    const proposed = row.insertCell()
    if (edit.kind === 'duplicate') {
      proposed.textContent = edit.value
    } else {
      const control = document.createElement(edit.kind === 'date' ? 'select' : 'input')
      control.setAttribute('aria-label', 'Proposed ' + label)
      if (edit.kind === 'date') {
        control.add(new Option('Choose a date', ''))
        for (const value of edit.after) control.add(new Option(value, value))
      }
      control.value = edit.value
      control.oninput = () => {
        edit.value = control.value
        check.disabled = !edit.value
        check.checked = edit.selected = Boolean(edit.value)
        update()
      }
      proposed.append(control)
    }
    row.insertCell()
    row.insertCell().textContent = edit.reason
    if (edit.kind === 'text' && edit.before.length <= 500) {
      const label = document.createElement('label')
      const remember = document.createElement('input')
      remember.type = 'checkbox'
      remember.onchange = () => { edit.remember = remember.checked }
      label.append(remember, ' Remember rule')
      row.cells[5].append(document.createElement('br'), label)
    }
  }
  filter.value = 'all'
  update()
}
filter.onchange = update
byId('undo').onclick = render
byId('review').onclick = async () => {
  if (!source.value.trim()) return source.focus()
  status.textContent = 'Checking rows…'
  try {
    suggestions = await (await request('/review', {sheet: sheet.value, source: source.value})).json()
    render()
    byId('changes').hidden = false
    status.textContent = suggestions.length ? '' : 'No changes suggested.'
    byId('changes').scrollIntoView({block: 'start'})
  } catch (error) {
    status.textContent = error.message
  }
}

byId('download').onclick = async () => {
  const button = byId('download')
  const result = byId('result')
  button.disabled = true
  result.textContent = 'Preparing your copy…'
  try {
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result.split(',')[1])
      reader.onerror = () => reject(reader.error)
      reader.readAsDataURL(file)
    })
    const body = JSON.stringify({file: data, sheet: sheet.value, source: source.value, edits: edits.filter(item => item.selected)})
    const response = await send('/export', {method: 'POST', headers: {'Content-Type': 'application/json'}, body})
    if (!response.ok) throw Error((await response.json()).detail)
    const link = document.createElement('a')
    link.href = URL.createObjectURL(await response.blob())
    link.download = file.name.replace(/\.xlsx$/i, '-clean.xlsx')
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    const sync = response.headers.get('X-Rule-Status')
    result.textContent = 'Clean copy ready. ' + (sync === 'No rules selected' ? '' : sync)
    byId('retry').hidden = !sync.startsWith('Local only')
  } catch (error) {
    result.textContent = error.message
  } finally {
    button.disabled = false
  }
}

byId('retry').onclick = async () => {
  const button = byId('retry')
  button.disabled = true
  try {
    const response = await request('/retry', {source: source.value, sheet: sheet.value})
    const data = await response.json()
    byId('result').textContent = data.status
    button.hidden = data.status === 'Synced'
  } catch (error) {
    byId('result').textContent = error.message
  } finally {
    button.disabled = false
  }
}
