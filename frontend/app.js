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
  form.hidden = toggle.hidden = true;
  notice.textContent = '';
  details.replaceChildren();
  if (!dialog.open) dialog.showModal();
}
$('#close').onclick = () => dialog.close();
dialog.onclose = () => { generation++; resetFields(); form.reset(); details.replaceChildren(); };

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
form.oninput = event => clearError(event.target);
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
    submit.textContent = {login:'Sign in',register:'Create account',demo:'Add to preview'}[mode];
  }
}
function openForm(mode) {
  const demo = mode === 'demo', register = mode === 'register';
  show(demo ? 'New demo application' : register ? 'Create account' : 'Sign in');
  form.hidden = false;
  form.dataset.mode = mode;
  $('#nameLabel').textContent = demo ? 'Application name' : 'Username';
  fields.username.autocomplete = demo ? 'off' : 'username';
  fields.username.minLength = register ? 3 : 1;
  fields.email.disabled = $('#emailBox').hidden = !register;
  fields.password.disabled = $('#passwordBox').hidden = demo;
  fields.password.minLength = register ? 8 : 1;
  fields.password.autocomplete = register ? 'new-password' : 'current-password';
  $('#hint').hidden = !register;
  updateSubmit();
  if (demo) notice.textContent = 'Demo only. Reload the page to reset your preview.';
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
  if (!data.username.trim()) invalid(fields.username, mode === 'demo' ? 'Enter a name.' : 'Enter your username.');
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

async function request(path, data, bearer) {
  let response;
  try {
    response = await fetch(path, {
      method: data ? 'POST' : 'GET',
      headers: bearer ? {Authorization:'Bearer '+bearer} : {'Content-Type':'application/json'},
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
  if (response.status === 422) {
    const body = await response.json();
    const error = Error('Check the highlighted fields.');
    error.fields = body.detail.map(item => item.loc?.[1]);
    throw error;
  }
  if (response.status === 409) throw Error('Username or email already in use. Try signing in.');
  if (response.status === 401) {
    const error = Error('Invalid username or password.');
    error.expired = Boolean(bearer);
    throw error;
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
    const [profile,apps] = await Promise.all([request('/me',null,token), request('/applications',null,token)]);
    if (id !== generation) return;
    $('#intro').textContent = 'Signed in as '+profile.username;
    notice.textContent = apps.length ? apps.length+' applications' : 'No applications yet.';
    apps.forEach(app => details.append(node('p',app.name)));
  } catch(error) {
    if (id !== generation) return;
    if (error.expired) {
      signout();
      openForm('login');
      notice.textContent = 'Session expired. Sign in again.';
    } else notice.textContent = error.message;
  }
}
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
  submit.textContent = mode === 'login' ? 'Signing in…' : 'Creating account…';
  try {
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
    $('#signin').textContent = 'Account';
    document.querySelectorAll('[data-start]').forEach(b => b.firstChild.textContent = 'My apps ');
    account();
  } catch(error) {
    if (id !== generation) return;
    for (const key of error.fields || []) {
      if (['email','username','password'].includes(key)) invalid(fields[key],'Enter a valid '+key+'.');
    }
    form.querySelector('[aria-invalid=true]')?.focus();
    notice.setAttribute('data-error','');
    notice.textContent = error.message;
    updateSubmit();
  }
};
$('#add').onclick = () => openForm('demo');
$('#signin').onclick = () => token ? account() : openForm('login');
document.querySelectorAll('[data-start]').forEach(b => b.onclick = () => token ? account() : openForm('register'));
