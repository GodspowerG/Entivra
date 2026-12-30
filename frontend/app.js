const $ = s => document.querySelector(s);
const dialog = $('dialog'), form = $('form'), fields = form.elements;
const notice = $('#notice'), details = $('#details'), toggle = $('#switch');
const samples = [
  ['BassCipher', 64, ['Audio upload','Bass isolation','Transcription','Export','History'], '∿'],
  ['PulseWatch', 48, ['Monitoring','Alerts','Reports','Teams'], '▥'],
  ['Task Manager', 16, ['Tasks','Reminders','Sharing'], '✓']
];
let tab = 0, token = '', generation = 0;

function node(tag, text, cls) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function show(title) {
  resetFields();
  generation++;
  $('#title').textContent = title;
  form.reset();
  fields.description.disabled = $('#descriptionBox').hidden = true;
  form.hidden = toggle.hidden = true;
  notice.textContent = '';
  details.replaceChildren();
  if (!dialog.open) dialog.showModal();
}
$('#close').onclick = () => dialog.close();
dialog.onclose = () => { if (dialog.open) return; generation++; resetFields(); form.reset(); details.replaceChildren(); };

function render() {
  if (token) return renderDashboard();
  clearPage();
  const rows = $('#rows');
  const headings = [
    ['Name','Active licenses','Entitlements'],
    ['Name','Features','Licenses'],
    ['Application','Active','Plan'],
    ['Application','Features','Example']
  ];
  const labels = node('div','','row');
  for (const title of [...headings[tab], '']) labels.append(node('span',title));
  rows.replaceChildren(labels);
  $('#listTitle').textContent = ['Applications','Application directory','License summary','Feature access'][tab];
  samples.forEach(([name,count,features,icon]) => {
    const row = node('button','','row');
    const label = node('span',name);
    label.prepend(node('b',icon,'appicon'));
    const values = [[count,features.length],[features.length,count],[count,count?'Standard':'—'],
                    [features.length,features[0] || '—']][tab];
    row.append(label,node('span',values[0]),node('span',values[1]),node('span','›'));
    row.onclick = () => {
      show(name);
      notice.textContent = 'Demo application · ' + count + ' active licenses';
      details.append(node('p',features.length ? 'Entitlements — ' + features.join(', ') : 'No entitlements assigned.'));
    };
    rows.append(row);
  });
  document.querySelectorAll('#directory .metrics strong').forEach((el,i) => {
    el.textContent = [samples.length,128,12][i];
  });
}
document.querySelectorAll('.menu button').forEach((button, i, buttons) => {
  button.onclick = () => {
    if (token && location.hash.startsWith('#applications/')) history.replaceState(null,'',location.pathname);
    tab = i;
    buttons.forEach(b => b.setAttribute('aria-pressed',String(b === button)));
    $('#heading').textContent = button.textContent;
    render();
  };
});
const submit = $('form [type=submit]');
const reveal = $('#reveal');
const retryUntil = {login:0, register:0};
let timer;

function resetFields() {
  clearInterval(timer);
  fields.password.type = 'password';
  reveal.textContent = 'Show';
  $('#intro').textContent = '';
  notice.removeAttribute('data-error');
  for (const input of form.querySelectorAll('input')) clearError(input);
}
function clearError(input) {
  input.removeAttribute('aria-invalid');
  $('#' + input.name + '-error').textContent = '';
}
function invalid(input, message) {
  input.setAttribute('aria-invalid','true');
  $('#' + input.name + '-error').textContent = message;
}
form.oninput = event => {
  if (event.target.matches('input')) clearError(event.target);
};
reveal.onclick = () => {
  const hidden = fields.password.type === 'password';
  fields.password.type = hidden ? 'text' : 'password';
  reveal.textContent = hidden ? 'Hide' : 'Show';
};
function updateSubmit() {
  clearInterval(timer);
  const mode = form.dataset.mode;
  const seconds = Math.ceil(((retryUntil[mode] || 0) - Date.now()) / 1000);
  submit.disabled = seconds > 0;
  if (seconds > 0) {
    submit.textContent = 'Try again in ' + seconds + 's';
    timer = setInterval(updateSubmit, 1000);
  } else {
    submit.textContent = {login:'Sign in',register:'Create account',demo:'Add to preview',application:'Create application'}[mode];
  }
}
function openForm(mode) {
  editing = null;
  const demo = mode === 'demo' || mode === 'application', register = mode === 'register';
  show(mode === 'application' ? 'New application' : demo ? 'New demo application' : register ? 'Create account' : 'Sign in');
  form.hidden = false;
  form.dataset.mode = mode;
  $('#nameLabel').textContent = demo ? 'Application name' : 'Username';
  fields.username.maxLength = demo ? 100 : 50;
  fields.username.autocomplete = demo ? 'off' : 'username';
  fields.username.minLength = register ? 3 : 1;
  fields.email.disabled = $('#emailBox').hidden = !register;
  fields.password.disabled = $('#passwordBox').hidden = demo;
  fields.password.minLength = register ? 8 : 1;
  fields.password.autocomplete = register ? 'new-password' : 'current-password';
  $('#hint').hidden = !register;
  updateSubmit();
  if (mode === 'application') {
    fields.description.disabled = $('#descriptionBox').hidden = false;
    fields.description.oninput();
    $('#intro').textContent = 'Give your application a name.';
  }
  else if (demo) notice.textContent = 'Demo only. Reload the page to reset your preview.';
  else {
    $('#intro').textContent = register ? 'Manage licenses and feature access for your apps.' : 'Access your developer account.';
    toggle.hidden = false;
    toggle.textContent = register ? 'Already registered? Sign in' : 'Create an account';
    toggle.onclick = () => openForm(register ? 'login' : 'register');
  }
  fields.username.focus();
}

function validate(mode, data) {
  const register = mode === 'register';
  if (!data.username.trim()) invalid(fields.username, ['application','demo'].includes(mode) ? 'Enter a name.' : 'Enter your username.');
  else if (register && (data.username.trim() !== data.username || [...data.username].length < 3))
    invalid(fields.username, 'Use at least 3 characters with no spaces at either end.');
  if (register && !fields.email.validity.valid) invalid(fields.email,'Enter a valid email address.');
  if (register && (!data.password.trim() || [...data.password].length < 8))
    invalid(fields.password,'Use at least 8 characters, including a non-space character.');
  if (mode === 'login' && !data.password) invalid(fields.password,'Enter your password.');
  const first = form.querySelector('[aria-invalid=true]');
  first?.focus();
  return !first;
}

async function request(path, data, bearer, method = data ? 'POST' : 'GET') {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: {...(bearer ? {Authorization:'Bearer '+bearer} : {}),
                ...(data ? {'Content-Type':'application/json'} : {})},
      body: data ? JSON.stringify(data) : undefined,
      cache: 'no-store', signal: AbortSignal.timeout(15000)
    });
  } catch {
    throw Error('Could not reach Entivra. Check your connection and try again.');
  }
  if (response.status === 429) {
    const wait = Number(response.headers.get('Retry-After')) || 60;
    retryUntil[path.slice(1)] = Date.now() + wait * 1000;
    throw Error('Too many attempts. Wait before trying again.');
  }
  if (path.startsWith('/applications/') && !response.ok && [404,409,422].includes(response.status)) {
    const body = await response.json();
    if (response.status === 409 && path.endsWith('/entitlements') && !path.includes('/licenses/'))
      throw Error('Could not create this entitlement. Check that its code is unique.');
    if (response.status === 422 && path.endsWith('/licenses')) throw Error('Choose a future expiration date.');
    throw Error(typeof body.detail === 'string' ? body.detail : 'Check the values and try again.');
  }
  if (response.status === 422) {
    const body = await response.json();
    const error = Error('Check the highlighted fields.');
    error.fields = body.detail.map(item => item.loc?.[1]);
    throw error;
  }
  if (response.status === 404) throw Error('Application unavailable. Refresh the dashboard.');
  if (response.status === 409 && method === 'DELETE') throw Error('This application still has linked records. Refresh the dashboard.');
  if (response.status === 204) return null;
  if (response.status === 409) throw Error('Username or email already in use. Try signing in.');
  if (response.status === 401) {
    const error = Error('Invalid username or password.');
    error.expired = Boolean(bearer);
    throw error;
  }
  if (!response.ok) throw Error('Service unavailable. Please try again.');
  return response.json();
}
let dashboard = null, revision = 0;
const live = $('#live');
const refresh = $('#refresh');

function sessionView(signedIn) {
  document.body.classList.toggle('signed',signedIn);
  document.title = signedIn ? 'Dashboard — Entivra' : 'Entivra — Every identity. Every entitlement.';
  $('.hero').hidden = $('nav').hidden = $('.line small').hidden = signedIn;
  live.hidden = $('#tools').hidden = !signedIn;
  $('#features').setAttribute('aria-label',signedIn ? 'Developer dashboard' : 'Interactive dashboard preview');
  $('.person').replaceChildren(node('b',signedIn ? '…' : 'GG'),signedIn ? '' : 'Godspower');
  $('#owner').textContent = '';
  $('#search').value = '';
  $('#status').textContent = '';
  $('.menu button').click();
  window.scrollTo(0,0);
}
function signout() {
  revision++;
  token = '';
  dashboard = null;
  history.replaceState(null,'',location.pathname);
  clearPage();
  if (dialog.open) dialog.close();
  for (const el of ['#title','#details','#intro','#notice']) $(el).replaceChildren();
  sessionView(false);
  $('#signin').focus();
}
function expired() {
  signout();
  openForm('login');
  notice.textContent = 'Session expired. Sign in again.';
}

function renderDashboard() {
  const apps = dashboard?.applications || [];
  const selected = apps.find(app => location.hash === '#applications/'+app.id);
  if (selected) return showPage(selected);
  clearPage();
  document.title = 'Dashboard — Entivra';
  const sum = field => apps.reduce((total,app) => total + app[field],0);
  const metrics = [apps.length,sum('active'),sum('entitlements')];
  document.querySelectorAll('#directory .metrics strong').forEach((el,i) => {
    el.textContent = dashboard ? metrics[i] : '—';
  });
  const rows = $('#rows');
  rows.replaceChildren();
  $('#listTitle').textContent = ['Applications','Application directory','License summary','Feature access'][tab];
  if (!dashboard) return;
  const query = $('#search').value.trim().toLowerCase();
  const matches = apps.filter(app => app.name.toLowerCase().includes(query));
  if (!matches.length) {
    rows.append(node('p',apps.length ? 'No matching applications. Try a different name.' :
      'No applications yet. Select New application to create your first one.','empty'));
    return;
  }
  const labels = node('div','','row');
  const columns = [['Active licenses','Entitlements'],['App ID','Licenses'],['Active','Total'],['Defined','Assigned']][tab];
  for (const label of ['Name',...columns,'']) labels.append(node('span',label));
  rows.append(labels);
  for (const app of matches) {
    const row = node('button','','row');
    const name = node('span',app.name);
    name.prepend(node('b',Array.from(app.name)[0].toUpperCase(),'appicon'));
    const values = [[app.active,app.entitlements],[app.id,app.licenses],
                    [app.active,app.licenses],[app.entitlements,app.assigned]][tab];
    row.append(name,node('span',values[0]),node('span',values[1]),node('span','›'));
    row.onclick = () => { location.hash = 'applications/'+app.id; };
    rows.append(row);
  }
}
async function loadDashboard() {
  const id = ++revision;
  refresh.disabled = true;
  $('#status').textContent = 'Loading dashboard…';
  try {
    const result = await request('/dashboard',null,token);
    if (revision !== id) return;
    dashboard = result;
    const name = result.username;
    $('#owner').textContent = name;
    $('.person').replaceChildren(node('b',Array.from(name).slice(0,2).join('').toUpperCase()),node('span',name));
    $('#status').textContent = 'Updated '+new Date().toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});
    renderDashboard();
  } catch(error) {
    if (revision !== id) return;
    if (error.expired) expired();
    else $('#status').textContent = 'Could not update data. Select Refresh to retry.';
  } finally {
    if (revision === id) refresh.disabled = false;
  }
}
$('header .brand').onclick = event => {
  if (!token) return;
  event.preventDefault();
  $('#search').value = '';
  $('.menu button').click();
  loadDashboard();
};
$('#logout').onclick = signout;
refresh.onclick = loadDashboard;
$('#search').oninput = renderDashboard;
form.onsubmit = async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const mode = form.dataset.mode, id = generation;
  const data = Object.fromEntries(new FormData(form));
  notice.textContent = '';
  notice.removeAttribute('data-error');
  form.querySelectorAll('input').forEach(clearError);
  if (!validate(mode,data)) return;
  if (mode === 'demo') {
    const name = data.username.trim();
    samples.push([name,0,[],name[0].toUpperCase()]);
    render();
    dialog.close();
    return;
  }
  submit.disabled = true;
  submit.textContent = editing ? 'Saving…' : {login:'Signing in…',register:'Creating account…',application:'Creating application…'}[mode];
  try {
    if (mode === 'application') {
      const payload = {name:data.username.trim(), description:data.description.trim() || null};
      const path = editing ? '/applications/'+editing.id : '/applications';
      const result = await request(path,payload,token,editing ? 'PATCH' : 'POST');
      if (id !== generation) return;
      dialog.close();
      $('#search').value = '';
      if (editing && dashboard) {
        Object.assign(editing,result);
        renderDashboard();
      }
      await loadDashboard();
      return;
    }
    const result = await request('/'+mode,data);
    if (id !== generation || !dialog.open) return;
    if (mode === 'register') {
      openForm('login');
      fields.username.value = data.username;
      notice.textContent = 'Account created. Sign in to continue.';
      fields.password.focus();
      return;
    }
    token = result.access_token;
    dialog.close();
    sessionView(true);
    loadDashboard();
  } catch(error) {
    if (id !== generation) return;
    if (error.expired) { expired(); return; }
    if (mode === 'application' && error.fields) error.message = 'Check the application name and description.';
    for (const key of error.fields || []) {
      if (['email','username','password'].includes(key)) invalid(fields[key],'Enter a valid '+key+'.');
    }
    form.querySelector('[aria-invalid=true]')?.focus();
    notice.setAttribute('data-error','');
    notice.textContent = error.message;
    updateSubmit();
    if (editing) submit.textContent = 'Save changes';
  }
};
$('#add').onclick = () => openForm(token ? 'application' : 'demo');
$('#signin').onclick = () => openForm('login');
document.querySelectorAll('[data-start]').forEach(b => b.onclick = () => openForm('register'));

let editing = null;
const appPage = $('#applicationPage');
const directory = $('#directory');
const description = fields.description;
description.oninput = () => {
  $('#length').textContent = description.value.length + ' / 2000';
};

function clearPage() {
  if (!appPage.hidden) resources.clear();
  appPage.hidden = true;
  directory.hidden = false;
  for (const key of ['appTitle','appId','summary','assigned','policy']) $('#'+key).textContent = '';
  appPage.querySelectorAll('strong').forEach(el => el.textContent = '');
  $('#edit').onclick = $('#remove').onclick = null;
  editing = null;
}

function showPage(app) {
  const entering = appPage.hidden;
  appPage.hidden = false;
  directory.hidden = true;
  document.title = app.name+' — Entivra';
  $('#appTitle').textContent = app.name;
  $('#appId').textContent = 'Application ID · '+app.id;
  $('#summary').textContent = app.description || 'No description yet.';
  appPage.querySelectorAll('strong').forEach((el,i) => {
    el.textContent = [app.licenses,app.active,app.entitlements][i];
  });
  $('#assigned').textContent = app.assigned+' of '+app.entitlements+' entitlements assigned to at least one license.';
  const linked = app.licenses > 0 || app.entitlements > 0;
  $('#remove').disabled = linked;
  $('#policy').textContent = linked
    ? 'Applications with licenses or entitlements cannot be deleted.'
    : 'Permanently remove this application from your account.';
  $('#remove').onclick = () => confirmRemoval(app);
  $('#edit').onclick = () => {
    openForm('application');
    editing = app;
    $('#title').textContent = 'Edit application';
    $('#intro').textContent = 'Application ID · '+app.id;
    fields.username.value = app.name;
    description.value = app.description || '';
    description.oninput();
    submit.textContent = 'Save changes';
  };
  resources.open(app.id, entering, tab);
  if (entering) $('#appTitle').focus({preventScroll:true});
}

function confirmRemoval(app) {
  show('Delete application?');
  $('#intro').textContent = 'Delete “'+app.name+'” (ID '+app.id+') permanently? This cannot be undone.';
  const cancel = node('button','Cancel','outline');
  const remove = node('button','Delete permanently','danger');
  const buttons = node('div','','actions');
  buttons.append(cancel,remove);
  details.append(buttons);
  cancel.onclick = () => dialog.close();
  cancel.focus();
  remove.onclick = async () => {
    const id = generation;
    remove.disabled = cancel.disabled = true;
    try {
      await request('/applications/'+app.id,null,token,'DELETE');
      if (generation !== id) return;
      dialog.close();
      dashboard.applications = dashboard.applications.filter(item => item.id !== app.id);
      backToList();
      await loadDashboard();
    } catch(error) {
      if (generation !== id) return;
      if (error.expired) return expired();
      cancel.disabled = false;
      notice.textContent = error.message;
      notice.setAttribute('data-error','');
      await loadDashboard();
    }
  };
}
function backToList() {
  history.replaceState(null,'',location.pathname);
  render();
  $('#search').focus({preventScroll:true});
}
$('#back').onclick = backToList;
window.addEventListener('hashchange', () => {
  if (!token) return;
  if (dialog.open) dialog.close();
  renderDashboard();
});
render();
