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
  $('#forgot').hidden = true;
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
  fields.code.disabled = $('#factorBox').hidden = true;
  form.dataset.mode = mode;
  $('#forgot').hidden = mode !== 'login';
  $('#nameLabel').textContent = demo ? 'Application name' : 'Username';
  fields.username.maxLength = demo ? 100 : 50;
  fields.username.autocomplete = demo ? 'off' : 'username';
  fields.username.minLength = register ? 3 : 1;
  fields.invite_code.disabled = $('#inviteBox').hidden = true;
  if (register) {
    const id = generation;
    // The server still enforces access if the status request fails.
    request('/status').then(status => {
      if (generation === id && status.invite_required) showInvite();
    }).catch(() => {});
  }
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

function showInvite() {
  fields.invite_code.disabled = $('#inviteBox').hidden = false;
  $('#intro').textContent = 'Enter the code from your Entivra beta invitation.';
}

function validate(mode, data) {
  if (mode === 'register' && !fields.invite_code.disabled && !data.invite_code?.trim())
    invalid(fields.invite_code, 'Enter your beta invite code.');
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
  if (path.startsWith('/me/email/')) {
    if (response.status === 400) throw Error('Invalid or expired code. Use the latest email.');
    if (response.status === 409) throw Error('Already verified. Reopen Account to refresh.');
    if (response.status === 503) throw Error('Email delivery is unavailable. Try again later.');
  }
  if (path === '/me/password' && [400,403].includes(response.status))
    throw Error(response.status === 403 ? 'Current password is incorrect.' : 'Choose a different password.');
  if (path === '/login' && response.status === 403)
    throw Object.assign(Error('Enter a code to finish signing in.'), {factorRequired:true});
  if (path.startsWith('/me/2fa/') || path === '/me/delete') {
    if (response.status === 403) throw Error('Check your password or use a fresh code.');
    if (response.status === 400) throw Error(path === '/me/delete' ? 'Type the exact confirmation.' : 'Setup expired. Start again.');
    if (response.status === 409) throw Error('Account changed. Reopen Account to refresh.');
    if (response.status === 503) throw Error('This action is temporarily unavailable.');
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
  if (path === '/register' && response.status === 403)
    throw Object.assign(Error('Check the code in your beta invitation.'), {inviteRequired:true});
  if (response.status === 404) throw Error('Application unavailable. Refresh the dashboard.');
  if (response.status === 409 && method === 'DELETE') throw Error('This application still has linked records. Refresh the dashboard.');
  if (path === '/password/request' && response.status === 503)
    throw Error('Email recovery is unavailable. Please try again later.');
  if (path === '/password/reset' && response.status === 400)
    throw Error('Invalid or expired code. Use the latest code or request another.');
  if (response.status === 204 || response.status === 202) return null;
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
$('#logout').onclick = async () => {
  const session = token;
  let failed = false;
  try {
    await request('/me/sessions/current', null, session, 'DELETE');
  } catch (error) {
    failed = !error.expired;
  }
  if (token !== session) return;
  signout();
  if (failed) {
    openForm('login');
    notice.textContent = 'Signed out here. Server sign-out could not be confirmed.';
  }
};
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
    if (mode === 'register' && data.invite_code) data.invite_code = data.invite_code.trim();
    if (mode === 'login' && data.code) data.code = data.code.trim();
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
    if (error.factorRequired || (mode === 'login' && !fields.code.disabled)) {
      fields.code.disabled = $('#factorBox').hidden = false;
      if (!error.factorRequired && error.message === 'Invalid username or password.')
        error.message = 'Check your password and use a fresh code.';
      fields.code.focus();
    }
    if (error.inviteRequired) {
      showInvite();
      invalid(fields.invite_code, 'Enter a valid beta invite code.');
    }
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

// Account settings share the dashboard dialog and its session lifecycle.
$('#account').onclick = async () => {
  if (!token) return;
  show('Account settings');
  const id = generation;
  $('#intro').textContent = 'Loading profile…';
  let profile;
  try {
    profile = await request('/me', null, token);
  } catch (error) {
    if (id !== generation || !dialog.open) return;
    if (error.expired) return expired();
    $('#intro').textContent = error.message;
    return;
  }
  if (id !== generation || !dialog.open) return;
  $('#intro').textContent = '';
  const summary = node('dl');
  summary.id = 'profile';
  for (const [label, value] of [
    ['Username', profile.username], ['Email', profile.email],
    ['Joined', profile.created_at ? new Date(profile.created_at).toLocaleDateString() : 'Unavailable']
  ]) summary.append(node('dt', label), node('dd', value));
  const change = node('form');
  change.id = 'changeForm';
  change.innerHTML = `
    <h3>Change password</h3>
    <input type="text" hidden autocomplete="username" id="profileUser">
    <label for="currentPass">Current password</label>
    <input type="password" id="currentPass" autocomplete="current-password" required maxlength="128">
    <label for="nextPass">New password</label>
    <input type="password" id="nextPass" autocomplete="new-password" required minlength="8" maxlength="128">
    <label for="confirmPass">Confirm new password</label>
    <input type="password" id="confirmPass" autocomplete="new-password" required maxlength="128">
    <small>Use at least 8 characters. Changing your password signs you out on all devices.</small>
    <p class="error" role="alert"></p>
    <button class="primary" type="submit">Change password</button>`;
  const status = node('dd', profile.email_verified ? 'Verified' : 'Unverified');
  status.id = 'emailStatus';
  summary.append(node('dt','Email status'), status);
  details.append(summary);
  if (!profile.email_verified) details.append(emailControls());
  const sessions = node('section');
  sessions.id = 'sessions';
  details.append(factorSettings(profile), change, sessions);
  const remove = node('button','Delete account','danger');
  remove.id = 'deleteAccount';
  remove.onclick = () => accountAction(profile, 'delete');
  details.append(remove);
  sessionPanel(sessions, id);
  $('#profileUser').value = profile.username;
  const current = $('#currentPass'), next = $('#nextPass'), confirm = $('#confirmPass');
  const warning = change.querySelector('.error'), save = change.querySelector('button');
  change.oninput = () => { warning.textContent = ''; };
  change.onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    if (!next.value.trim() || [...next.value].length < 8)
      return warning.textContent = 'Enter at least 8 characters, including a non-space character.';
    if (next.value !== confirm.value)
      return warning.textContent = 'New passwords do not match.';
    if (next.value === current.value)
      return warning.textContent = 'Choose a different password.';
    const session = token;
    save.disabled = true;
    save.textContent = 'Saving…';
    try {
      await request('/me/password', {current_password:current.value, new_password:next.value}, session);
      if (session !== token) return;
      signout();
      openForm('login');
      fields.username.value = profile.username;
      notice.textContent = 'Password changed. Sign in again on each device.';
      fields.password.focus();
    } catch (error) {
      if (session !== token) return;
      if (error.expired) return expired();
      warning.textContent = error.fields ? 'Check your password length and try again.' : error.message;
      save.disabled = false;
      save.textContent = 'Change password';
    }
  };
};

function emailControls() {
  const box = node('form');
  box.id = 'verifyEmail';
  box.innerHTML = `
    <button type="button" class="outline">Send verification code</button>
    <label for="emailCode">Email verification code</label>
    <input id="emailCode" required autocomplete="one-time-code" maxlength="12"
           pattern="[A-Fa-f0-9]{12}" placeholder="12 characters" spellcheck="false">
    <button type="submit" class="outline">Verify email</button>
    <p role="status"></p>`;
  const [send, verify] = box.querySelectorAll('button');
  const note = box.querySelector('p'), input = box.querySelector('input');
  const id = generation;
  async function run(action) {
    if (send.disabled) return;
    send.disabled = verify.disabled = true;
    note.textContent = action === 'request' ? 'Sending…' : 'Checking…';
    try {
      await request('/me/email/'+action, action === 'request' ? {} : {code:input.value}, token);
      if (id !== generation || !dialog.open) return;
      if (action === 'confirm') {
        $('#emailStatus').textContent = 'Verified';
        box.replaceChildren(node('p','Email verified.'));
        return;
      }
      input.value = '';
      send.textContent = 'Resend code';
      note.textContent = 'Check your inbox. The code expires in 15 minutes.';
      input.focus();
    } catch (error) {
      if (id !== generation || !dialog.open) return;
      if (error.expired) return expired();
      note.textContent = error.message;
    } finally {
      send.disabled = verify.disabled = false;
    }
  }
  send.onclick = () => run('request');
  box.onsubmit = event => { event.preventDefault(); run('confirm'); };
  return box;
}

$('#forgot').onclick = () => openRecovery(false);
function openRecovery(confirming, address = '') {
  show(confirming ? 'Reset password' : 'Forgot password?');
  const id = generation;
  $('#intro').textContent = confirming
    ? 'If this email is verified, a code will arrive shortly. Use the latest code within 15 minutes.'
    : 'Enter the verified email address on your account. Use the same capitalization as when you registered.';
  const recovery = node('form');
  recovery.id = 'recovery';
  recovery.innerHTML = `
    <label for="resetEmail">Email</label>
    <input type="email" id="resetEmail" autocomplete="email" required maxlength="255">
    ${confirming ? `
      <label for="resetCode">20-character email code</label>
      <input id="resetCode" autocomplete="one-time-code" required pattern="[a-fA-F0-9]{20}" maxlength="20" spellcheck="false">
      <label for="resetNew">New password (at least 8 characters)</label>
      <input type="password" id="resetNew" autocomplete="new-password" required minlength="8" maxlength="128">
      <label for="resetConfirm">Confirm password</label>
      <input type="password" id="resetConfirm" autocomplete="new-password" required maxlength="128">
      <small>Resetting signs you out on every device.</small>` : ''}
    <p class="error" role="alert"></p>
    <button class="primary" type="submit">${confirming ? 'Reset password' : 'Send reset code'}</button>
    <button type="button">${confirming ? 'Request another code' : 'I already have a code'}</button>`;
  details.append(recovery);
  const email = $('#resetEmail'), save = recovery.querySelector('.primary');
  const warning = recovery.querySelector('.error');
  email.value = address;
  toggle.hidden = false;
  toggle.textContent = 'Back to sign in';
  toggle.onclick = () => openForm('login');
  recovery.querySelector('[type=button]').onclick = () => openRecovery(!confirming, email.value);
  (confirming && address ? $('#resetCode') : email).focus();
  recovery.onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    const data = {email:email.value.trim()};
    if (confirming) {
      data.code = $('#resetCode').value;
      data.new_password = $('#resetNew').value;
      if (!data.new_password.trim() || [...data.new_password].length < 8)
        return warning.textContent = 'Use at least 8 characters including a non-space character.';
      if (data.new_password !== $('#resetConfirm').value)
        return warning.textContent = 'Passwords do not match.';
    }
    save.disabled = true;
    warning.textContent = '';
    try {
      await request(confirming ? '/password/reset' : '/password/request', data);
      if (id !== generation || !dialog.open) return;
      if (!confirming) return openRecovery(true, data.email);
      openForm('login');
      notice.textContent = 'Password reset. Sign in with your new password.';
    } catch (error) {
      if (id !== generation || !dialog.open) return;
      warning.textContent = error.fields ? 'Check your email and the values entered.' : error.message;
      save.disabled = false;
    }
  };
}

async function sessionPanel(container, id) {
  const session = token;
  const current = () => dialog.open && id === generation && session === token;
  const status = node('p', 'Loading sessions…');
  status.setAttribute('role','status');
  container.append(node('h3','Active sessions'), status);
  try {
    const sessions = await request('/me/sessions', null, session);
    if (!current()) return;
    status.textContent = '';
    for (const item of sessions) {
      const row = node('div', '', 'sessionRow');
      const info = node('div');
      info.append(node('strong', item.device), node('small', 'Signed in '+new Date(item.created_at).toLocaleString()));
      row.append(info);
      if (item.current) row.append(node('span','This session'));
      else {
        const end = node('button', 'Sign out', 'outline');
        end.onclick = async () => {
          end.disabled = true;
          try {
            await request('/me/sessions/'+encodeURIComponent(item.id), null, session, 'DELETE');
            if (!current()) return;
            row.remove();
            status.textContent = 'Session ended.';
          } catch (error) {
            if (!current()) return;
            if (error.expired) return expired();
            status.textContent = error.message;
            end.disabled = false;
          }
        };
        row.append(end);
      }
      container.append(row);
    }
  } catch (error) {
    if (!current()) return;
    if (error.expired) return expired();
    status.textContent = 'Could not load sessions. Reopen Account to retry.';
  }
}

function factorSettings(profile) {
  const panel = node('section');
  panel.id = 'factorSettings';
  const button = node('button', profile.two_factor ? 'Turn off' : 'Set up', 'outline');
  button.onclick = () => accountAction(profile, profile.two_factor ? 'disable' : 'setup');
  panel.append(node('h3','Two-factor authentication'),
    node('p',profile.two_factor ? 'On · Authenticator app' : 'Off · Add a code to each sign-in.'), button);
  return panel;
}

function accountAction(profile, action, enrollment = null) {
  const deleting = action === 'delete';
  const confirming = action === 'enable';
  const labels = {
    setup: ['Set up two-factor sign-in','Continue'],
    enable: ['Connect authenticator','Enable two-factor sign-in'],
    disable: ['Turn off two-factor sign-in','Turn off and sign out'],
    delete: ['Delete account','Permanently delete my account']
  };
  show(labels[action][0]);
  const id = generation, session = token;
  const box = node('form');
  box.id = 'accountAction';
  const add = (name, label, type, autocomplete) => {
    const title = node('label', label);
    title.htmlFor = 'proof-'+name;
    const input = node('input');
    Object.assign(input,{name, type, autocomplete, required:true, id:title.htmlFor,
      maxLength:name === 'password' ? 128 : name === 'code' ? 32 : 60});
    input.spellcheck = false;
    box.append(title, input);
  };
  if (confirming) {
    const qr = node('img');
    qr.alt = 'Scan in your authenticator app';
    qr.src = 'data:image/svg+xml;base64,'+enrollment.qr;
    const key = node('code',enrollment.secret);
    key.id = 'manualSeed';
    box.append(node('p','Scan this QR code or enter the private key in your authenticator app within 10 minutes.'),qr,key);
    add('code','Six-digit app code','text','one-time-code');
    box.elements.code.pattern = '[0-9]{6}';
    box.elements.code.inputMode = 'numeric';
    box.append(node('p','Enabling signs out all sessions. Save the backup codes on the next screen.'));
  } else {
    if (deleting) {
      box.append(node('p','This permanently removes your account, applications, licenses, features and sessions. Customers will lose access. This cannot be undone.'));
      add('confirmation','Type DELETE '+profile.username,'text','off');
    } else if (action === 'disable') {
      box.append(node('p','This invalidates your backup codes and signs you out everywhere.'));
    }
    add('password','Current password','password','current-password');
    if (profile.two_factor) add('code','Fresh authenticator or backup code','text','one-time-code');
  }
  const message = node('p','','error');
  message.setAttribute('role','alert');
  const save = node('button',labels[action][1],deleting ? 'danger' : 'primary');
  save.type = 'submit';
  box.append(message, save);
  details.append(box);
  toggle.hidden = false;
  toggle.textContent = 'Back to Account';
  toggle.onclick = () => $('#account').click();
  dialog.scrollTop = 0;
  box.querySelector('input').focus({preventScroll:true});
  box.onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    const data = Object.fromEntries(new FormData(box));
    if (confirming) data.setup = enrollment.setup;
    if (data.code) data.code = data.code.trim();
    if (deleting && data.confirmation !== 'DELETE '+profile.username) {
      message.textContent = 'Type the exact confirmation.';
      return;
    }
    save.disabled = true;
    toggle.disabled = $('#close').disabled = true;
    dialog.oncancel = event => event.preventDefault();
    const unlock = () => {
      save.disabled = toggle.disabled = $('#close').disabled = false;
      dialog.oncancel = null;
    };
    try {
      const result = await request(deleting ? '/me/delete' : '/me/2fa/'+action, data, session);
      unlock();
      if (session !== token || id !== generation) return;
      if (action === 'setup') return accountAction(profile, 'enable', result);
      signout();
      if (confirming) {
        show('Save backup codes');
        const codes = node('pre',result.backup_codes.join('\n'));
        codes.id = 'backupCodes';
        const done = node('button','I saved my codes · Sign in','primary');
        done.onclick = () => openForm('login');
        details.append(node('p','Two-factor sign-in is on. Store these single-use codes privately. They appear only once. Wait for a new authenticator code before signing in.'),codes,done);
      } else {
        openForm('login');
        notice.textContent = deleting ? 'Account deleted.' : 'Two-factor sign-in turned off. Sign in again.';
      }
    } catch (error) {
      unlock();
      if (session !== token || id !== generation) return;
      if (error.expired) return expired();
      message.textContent = error.fields ? 'Check the details and try again.' : error.message;
    }
  };
}
