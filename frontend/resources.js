// Resource views share the current in-memory session and the accessible dialog.
const resources = (() => {
  const list = $('#records'), status = $('#resourceStatus'), filter = $('#filterRecords');
  const add = $('#newRecord'), reload = $('#reloadRecords');
  let appId, features, rows = [], version = 0;
  const base = () => '/applications/' + appId;
  const licenses = () => base() + '/licenses';
  const entitlements = () => base() + '/entitlements';
  const button = (text, action, cls = 'outline') => {
    const el = node('button',text,cls);
    el.type = 'button';
    el.onclick = action;
    return el;
  };
  const date = value => new Date(value).toLocaleString([], {
    year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'
  });
  function clear() {
    version++;
    appId = null;
    rows = [];
    filter.value = '';
    list.replaceChildren();
    status.textContent = '';
  }
  function open(id, entering, tab) {
    if (!entering && id === appId) return;
    clear();
    appId = id;
    select(tab === 3);
  }
  function select(showFeatures) {
    features = showFeatures;
    $('#featuresTab').setAttribute('aria-pressed',String(features));
    $('#licensesTab').setAttribute('aria-pressed',String(!features));
    filter.value = '';
    filter.placeholder = features ? 'Search by name or code' : 'Search by ID or status';
    add.textContent = features ? '+ New entitlement' : '+ Generate license';
    add.onclick = features ? () => editFeature() : issue;
    load();
  }
  async function load() {
    const current = ++version;
    rows = [];
    list.replaceChildren();
    status.textContent = 'Loading…';
    reload.disabled = true;
    try {
      const result = await request(features ? entitlements() : licenses(), null, token);
      if (current !== version) return;
      rows = result;
      renderRows();
    } catch (error) {
      if (current !== version) return;
      if (error.expired) return expired();
      status.textContent = error.message;
    } finally {
      if (current === version) reload.disabled = false;
    }
  }
  function state(item) {
    if (item.status === 'revoked') return 'revoked';
    return item.expires_at && Date.parse(item.expires_at) <= Date.now() ? 'expired' : item.status;
  }
  function renderRows() {
    list.replaceChildren();
    const query = filter.value.trim().toLowerCase();
    for (const item of rows) {
      const text = features ? item.name+' '+item.code : '#'+item.id+' '+state(item);
      if (!text.toLowerCase().includes(query)) continue;
      const record = node('article','','record'), info = node('div','');
      const actions = node('div','','recordActions');
      if (features) {
        info.append(node('h3',item.name),node('code',item.code));
        if (item.description) info.append(node('p',item.description));
        actions.append(button('Edit',()=>editFeature(item)),button('Delete',()=>deleteFeature(item),'danger'));
      } else {
        const label = state(item);
        const title = node('h3','License #'+item.id);
        title.append(node('span',label,'badge '+label));
        info.append(title,node('p',item.expires_at ? 'Expires '+date(item.expires_at) : 'No expiration'));
        actions.append(button('Features',()=>assignments(item)));
        if (label === 'active' || label === 'suspended')
          actions.append(button(label === 'active' ? 'Suspend' : 'Restore',
            ()=>changeStatus(item,label === 'active' ? 'suspended' : 'active')));
        if (label !== 'revoked') actions.append(button('Revoke',()=>changeStatus(item,'revoked'),'danger'));
      }
      record.append(info,actions);
      list.append(record);
    }
    status.textContent = list.childElementCount ? '' : rows.length ? 'No matches.' :
      features ? 'No entitlements yet. Define a feature to assign it to a license.' : 'No licenses yet. Generate one to get started.';
  }
  function field(label, type, value = '') {
    const box = node('label',label);
    const input = document.createElement(type === 'textarea' ? 'textarea' : 'input');
    if (type !== 'textarea') input.type = type;
    input.value = value;
    box.append(input);
    details.append(box);
    return input;
  }
  function failure(error) {
    if (error.expired) return expired();
    notice.setAttribute('data-error','');
    notice.textContent = error.message;
  }
  function save(label, fn, destructive = false) {
    const id = generation;
    const go = button(label, async () => {
      if (go.disabled) return;
      notice.textContent = '';
      go.disabled = true;
      $('#close').disabled = true;
      const block = event => event.preventDefault();
      dialog.addEventListener('cancel',block);
      try {
        const result = await fn();
        if (id !== generation || !dialog.open) return;
        if (result?.license_key) displayKey(result);
        else dialog.close();
        if (appId) { load(); loadDashboard(); }
      } catch (error) {
        if (id === generation && dialog.open) failure(error);
      } finally {
        dialog.removeEventListener('cancel',block);
        $('#close').disabled = go.disabled = false;
      }
    },destructive ? 'danger' : 'primary');
    const controls = node('div','','actions');
    const cancel = button('Cancel',()=>{ if (!go.disabled) dialog.close(); });
    controls.append(cancel,go);
    details.append(controls);
    if (destructive) cancel.focus();
  }
  function issue() {
    show('Generate license');
    $('#intro').textContent = 'Leave the date blank for a license that never expires.';
    const time = field('Expiration (local time, optional)','datetime-local');
    save('Generate',()=>{
      const when = time.value ? new Date(time.value) : null;
      if (!time.validity.valid || (when && !(when.getTime() > Date.now())))
        throw Error('Choose a future date and time.');
      return request(licenses(), {expires_at:when ? when.toISOString() : null},token);
    });
  }
  function displayKey(item) {
    show('License #'+item.id);
    $('#intro').textContent = 'Save this key now. You cannot view it again after closing.';
    const key = field('License key','textarea',item.license_key);
    key.readOnly = true;
    key.rows = 3;
    key.spellcheck = false;
    const copy = button('Copy key',async ()=>{
      const id = generation;
      try {
        await navigator.clipboard.writeText(key.value);
        if (id === generation) copy.textContent = 'Copied';
      } catch {
        if (id !== generation) return;
        key.select();
        notice.textContent = 'Copy the selected key manually.';
      }
    },'primary');
    details.append(copy,button('Done',()=>dialog.close(),'done'));
    key.focus();
  }
  function changeStatus(item, next) {
    const verb = {active:'Restore',suspended:'Suspend',revoked:'Revoke'}[next];
    show(verb+' license #'+item.id+'?');
    $('#intro').textContent = {
      active:'Restore access to assigned features until expiration.',
      suspended:'Access stops until you restore this license.',
      revoked:'This permanently disables the license and all its feature access. You cannot undo this.'
    }[next];
    save(verb,()=>request(licenses()+'/'+item.id+'/status',{status:next},token,'PATCH'),next==='revoked');
  }
  function editFeature(item) {
    show(item ? 'Edit entitlement' : 'New entitlement');
    const name = field('Feature name','text',item?.name);
    name.maxLength = 100;
    const code = field('Code','text',item?.code);
    code.maxLength = 100;
    code.readOnly = Boolean(item);
    code.autocapitalize = 'none';
    code.spellcheck = false;
    details.append(node('p',item ? 'The code stays fixed for API clients.' : 'Start with a lowercase letter. Use lowercase letters, numbers and underscores. Example: pdf_export.','hint'));
    const description = field('Description (optional)','textarea',item?.description || '');
    description.maxLength = 2000;
    save(item ? 'Save changes' : 'Create entitlement',()=>{
      if (!name.value.trim()) throw Error('Enter a feature name.');
      if (!/^[a-z][a-z0-9_]*$/.test(code.value.trim())) throw Error('Use a code like pdf_export.');
      const data = {name:name.value.trim(),description:description.value.trim() || null};
      if (!item) data.code = code.value.trim();
      return request(entitlements()+(item ? '/'+item.id : ''),data,token,item ? 'PATCH' : 'POST');
    });
    name.focus();
  }
  function deleteFeature(item) {
    show('Delete entitlement?');
    $('#intro').textContent = 'Delete “'+item.name+'” ('+item.code+') and remove it from every linked license? This cannot be undone.';
    save('Delete permanently',()=>request(entitlements()+'/'+item.id,null,token,'DELETE'),true);
  }
  async function assignments(item) {
    show('License #'+item.id+' features');
    const id = generation;
    const path = licenses()+'/'+item.id+'/entitlements';
    notice.textContent = 'Loading…';
    try {
      const [all, linked] = await Promise.all([request(entitlements(),null,token),request(path,null,token)]);
      if (id !== generation || !dialog.open) return;
      notice.textContent = all.length ? '' : 'Create an entitlement in the Entitlements tab first.';
      $('#intro').textContent = 'Changes save immediately. Only active, unexpired licenses grant access.';
      for (const feature of all) {
        let assigned = linked.some(f=>f.id === feature.id);
        const row = node('div','','record');
        const info = node('div','');
        info.append(node('h3',feature.name),node('code',feature.code));
        const control = button('',async ()=>{
          control.disabled = true;
          try {
            if (assigned) await request(path+'/'+feature.id,null,token,'DELETE');
            else await request(path,{entitlement_id:feature.id},token);
            if (id !== generation) return;
            assigned = !assigned;
            update();
            notice.removeAttribute('data-error');
            notice.textContent = assigned ? 'Feature assigned.' : 'Feature removed.';
          } catch (error) {
            if (id === generation) failure(error);
          } finally {
            if (appId === item.application_id && token) loadDashboard();
          }
        });
        function update() {
          control.textContent = assigned ? 'Remove' : 'Assign';
          control.disabled = !assigned && item.status === 'revoked';
        }
        update();
        row.append(info,control);
        details.append(row);
      }
    } catch (error) {
      if (id === generation) failure(error);
    }
  }
  filter.oninput = renderRows;
  reload.onclick = () => { load(); loadDashboard(); };
  $('#licensesTab').onclick = () => select(false);
  $('#featuresTab').onclick = () => select(true);
  return {open,clear};
})();
