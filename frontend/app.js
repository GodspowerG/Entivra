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
  generation++;
  $('#title').textContent = title;
  form.reset();
  form.hidden = toggle.hidden = true;
  notice.textContent = '';
  details.replaceChildren();
  if (!dialog.open) dialog.showModal();
}
$('#close').onclick = () => dialog.close();
dialog.onclose = () => { generation++; form.reset(); details.replaceChildren(); };

function render() {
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
  $('.metrics strong').textContent = samples.length;
}
document.querySelectorAll('.menu button').forEach((button, i, buttons) => {
  button.onclick = () => {
    tab = i;
    buttons.forEach(b => b.setAttribute('aria-pressed',String(b === button)));
    $('#heading').textContent = button.textContent;
    render();
  };
});
render();

function openForm(mode) {
  const demo = mode === 'demo', register = mode === 'register';
  show(demo ? 'New demo application' : register ? 'Create account' : 'Sign in');
  form.hidden = false;
  form.dataset.mode = mode;
  $('#nameLabel span').textContent = demo ? 'Application name' : 'Username';
  fields.username.autocomplete = demo ? 'off' : 'username';
  fields.username.minLength = register ? 3 : 1;
  fields.email.disabled = fields.email.parentElement.hidden = !register;
  fields.password.disabled = fields.password.parentElement.hidden = demo;
  fields.password.minLength = register ? 8 : 1;
  fields.password.autocomplete = register ? 'new-password' : 'current-password';
  const submit = $('form button');
  submit.disabled = false;
  submit.textContent = demo ? 'Add to preview' : register ? 'Create account' : 'Sign in';
  if (demo) notice.textContent = 'Demo only. Reload the page to reset your preview.';
  else {
    toggle.hidden = false;
    toggle.textContent = register ? 'Already registered? Sign in' : 'Create an account';
    toggle.onclick = () => openForm(register ? 'login' : 'register');
  }
  fields.username.focus();
}

async function request(path, data, bearer) {
  const response = await fetch(path, {
    method: data ? 'POST' : 'GET',
    headers: bearer ? {Authorization:'Bearer '+bearer} : {'Content-Type':'application/json'},
    body: data ? JSON.stringify(data) : undefined,
    cache: 'no-store'
  });
  if (response.status === 429) throw Error('Try again in '+response.headers.get('Retry-After')+' seconds.');
  if (response.status === 422) throw Error('Check the fields and try again.');
  if (response.status === 409) throw Error('Username or email already in use.');
  if (response.status === 401) {
    if (bearer) { signout(); throw Error('Session expired. Sign in again.'); }
    throw Error('Invalid username or password.');
  }
  if (!response.ok) throw Error('Service unavailable. Please try again.');
  return response.json();
}
function signout() {
  token = '';
  $('#signin').textContent = 'Sign in';
  document.querySelectorAll('[data-start]').forEach(b => b.firstChild.textContent = 'Get started ');
}
async function account() {
  show('Your applications');
  const id = generation;
  toggle.hidden = false;
  toggle.textContent = 'Sign out';
  toggle.onclick = () => { signout(); dialog.close(); };
  notice.textContent = 'Loading…';
  try {
    const apps = await request('/applications',null,token);
    if (id !== generation) return;
    notice.textContent = apps.length ? 'Signed in · '+apps.length+' applications' : 'You are signed in. No applications yet.';
    apps.forEach(app => details.append(node('p',app.name)));
  } catch(error) {
    if (id === generation) notice.textContent = error.message;
  }
}
form.onsubmit = async event => {
  event.preventDefault();
  const mode = form.dataset.mode, id = generation;
  const data = Object.fromEntries(new FormData(form));
  if (mode === 'demo') {
    const name = data.username.trim();
    if (!name) { notice.textContent = 'Enter a name.'; return; }
    samples.push([name,0,[],name[0].toUpperCase()]);
    render();
    dialog.close();
    return;
  }
  $('form button').disabled = true;
  notice.textContent = 'Please wait…';
  try {
    const result = await request('/'+mode,data);
    if (id !== generation) return;
    if (mode === 'register') {
      openForm('login');
      fields.username.value = data.username;
      notice.textContent = 'Account created. Sign in to continue.';
      fields.password.focus();
      return;
    }
    token = result.access_token;
    $('#signin').textContent = 'Account';
    document.querySelectorAll('[data-start]').forEach(b => b.firstChild.textContent = 'My apps ');
    account();
  } catch(error) {
    if (id === generation) {
      notice.textContent = error.message;
      $('form button').disabled = false;
    }
  }
};
$('#add').onclick = () => openForm('demo');
$('#signin').onclick = () => token ? account() : openForm('login');
document.querySelectorAll('[data-start]').forEach(b => b.onclick = () => token ? account() : openForm('register'));
