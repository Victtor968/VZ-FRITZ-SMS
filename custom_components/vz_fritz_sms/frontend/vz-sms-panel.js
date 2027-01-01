/**
 * VZ FRITZ SMS — frontend for HA panel_custom (LAB).
 * No HA services, network, persistence or implicit loads. Inject an adapter
 * via the property "adapter". The adapter/server owns authorization, token
 * lifetime, atomic confirmation and the authoritative register.
 */
const MAX_TEXT = 70;
const MAX_DELETE = 10;
const E164 = /^\+[1-9][0-9]{7,14}$/;
const directions = new Set(['incoming', 'outgoing', 'unknown']);
const goodStatuses = new Set(['none','router_accepted','confirmed']);
const confirmedFor = (kind,status) => status === (kind === 'send' ? 'router_accepted' : 'confirmed');
const failedStatuses = new Set(['failed', 'rejected', 'denied', 'cancelled', 'canceled','not_started']);
const textOf = value => typeof value === 'string' ? value : '';
const countOf = value => Array.isArray(value) ? value.length :
  Number.isSafeInteger(value) && value >= 0 ? value : null;
const statusOf = value => textOf(value).toLowerCase().trim();
const hasToken = value => value !== null && value !== undefined && value !== '';
const numberOK = value => typeof value === 'string' && E164.test(value);
const messageValid = value => Boolean(value && typeof value.key === 'string' &&
  value.key.length && directions.has(value.direction) &&
  ['sender', 'recipient', 'date', 'text'].every(k => typeof value[k] === 'string'));
const snapshot = value => Object.freeze({
  key: value.key, direction: value.direction, sender: value.sender,
  recipient: value.recipient, date: value.date, text: value.text
});
const sameMessage = (a, b) => !!a && !!b &&
  ['key', 'direction', 'sender', 'recipient', 'date', 'text'].every(k => a[k] === b[k]);
const peer = m => m.direction === 'incoming' ? (m.sender || 'Mittente sconosciuto') :
  m.direction === 'outgoing' ? (m.recipient || 'Destinatario sconosciuto') :
  (m.sender || m.recipient || 'Contatto sconosciuto');
const directionLabel = m => ({incoming:'Ricevuto', outgoing:'Inviato', unknown:'Direzione sconosciuta'})[m.direction];
const dateLabel = value => {
  // Only interpret timezone-qualified ISO dates; leave other server dates intact.
  if (/^\d{4}-\d\d-\d\dT\d\d:\d\d.*(?:Z|[+-]\d\d:\d\d)$/.test(value)) {
    const d = new Date(value);
    if (!Number.isNaN(d.getTime())) return new Intl.DateTimeFormat('it-IT', {
      dateStyle: 'medium', timeStyle: 'short'
    }).format(d);
  }
  return value || 'Data non disponibile';
};
// Sort presentation only: never change the adapter's keys, snapshots or preview order.
// ISO offsets denote instants; recognized unqualified dates denote local civil time.
function dateOrder(value) {
  const iso = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,9}))?)?(Z|[+-]\d{2}:\d{2})?)?$/.exec(value);
  const local = /^(\d{2})([./])(\d{2})\2(\d{4}|\d{2})(?:[ ,]+(\d{2}):(\d{2})(?::(\d{2}))?)?$/.exec(value);
  if (!iso && !local) return -Infinity;
  const y = iso ? Number(iso[1]) : Number(local[4]) + (local[4].length === 2 ? 2000 : 0);
  const m = Number(iso ? iso[2] : local[3]), d = Number(iso ? iso[3] : local[1]);
  const h = Number((iso ? iso[4] : local[5]) || 0);
  const min = Number((iso ? iso[5] : local[6]) || 0);
  const sec = Number((iso ? iso[6] : local[7]) || 0);
  const fraction = (iso?.[7] || '').padEnd(9,'0');
  const ms = Number(fraction.slice(0,3));
  // Date is millisecond precision. Compare integer nanoseconds to preserve
  // the complete ISO fractional part even when messages share a millisecond.
  const remainder = BigInt(fraction.slice(3));
  const precise = millis => BigInt(millis)*1000000n + remainder;
  const check = new Date(0);
  check.setUTCFullYear(y,m-1,d); check.setUTCHours(h,min,sec,ms);
  if (check.getUTCFullYear() !== y || check.getUTCMonth() !== m-1 || check.getUTCDate() !== d ||
      check.getUTCHours() !== h || check.getUTCMinutes() !== min || check.getUTCSeconds() !== sec) return -Infinity;
  if (iso?.[8]) {
    if (iso[8] === 'Z') return precise(check.getTime());
    const hours = Number(iso[8].slice(1,3)), minutes = Number(iso[8].slice(4,6));
    if (hours > 23 || minutes > 59) return -Infinity;
    const sign = iso[8][0] === '+' ? 1 : -1;
    return precise(check.getTime() - sign * (hours*60 + minutes)*60000);
  }
  const civil = new Date(0);
  civil.setFullYear(y,m-1,d); civil.setHours(h,min,sec,ms);
  if (civil.getFullYear() !== y || civil.getMonth() !== m-1 || civil.getDate() !== d ||
      civil.getHours() !== h || civil.getMinutes() !== min) return -Infinity;
  return precise(civil.getTime());
}
const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);
const matchesText = n => plural(n,'messaggio trovato','messaggi trovati') + '.';
function selectionLabel(m,index) {
  const body = Array.from(m.text.replace(/\s+/gu,' ').trim());
  const snippet = body.length ? body.slice(0,60).join('') + (body.length > 60 ? '…' : '') : 'Messaggio vuoto';
  return 'Seleziona SMS ' + (index + 1) + ': ' + directionLabel(m) + ', ' + peer(m) + ', ' + dateLabel(m.date) + ', ' + snippet;
}
function el(tag, cls, value) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (value !== undefined) node.textContent = value;
  return node;
}
function append(parent, ...children) { parent.append(...children.filter(Boolean)); return parent; }
function button(label, fn, opts = {}) {
  const b = el('button', opts.kind || 'secondary', label);
  b.type = opts.type || 'button';
  b.disabled = Boolean(opts.disabled);
  if (opts.focus) b.dataset.focus = opts.focus;
  if (fn) b.addEventListener('click', fn);
  return b;
}
function field(label, control, hint) {
  const wrapper = el('div', 'field');
  const lab = el('label', '', label);
  lab.htmlFor = control.id;
  append(wrapper, lab, control);
  const desc = el('div', 'muted small', hint);
  desc.id = control.id + '-hint';
  control.setAttribute('aria-describedby', desc.id);
  wrapper.append(desc);
  return wrapper;
}
function validMessages(values) {
  if (!Array.isArray(values)) throw new Error('Invalid messages');
  const result = new Map();
  for (const value of values) {
    if (!messageValid(value) || result.has(value.key)) throw new Error('Invalid or duplicate key');
    result.set(value.key, snapshot(value));
  }
  return result;
}
function registerSummary(value) {
  if (typeof value === 'string') value = {status:value};
  if (!value || typeof value !== 'object') return null;
  const summary = {
    status: textOf(value.status), confirmed: countOf(value.confirmed),
    uncertain: countOf(value.uncertain), remaining: countOf(value.remaining)
  };
  return summary.status || [summary.confirmed,summary.uncertain,summary.remaining].some(v => v !== null)
    ? Object.freeze(summary) : null;
}
function registerText(value) {
  // Callers pass only a non-null registerSummary, which contains a status or count.
  const parts = [];
  if (value.status) parts.push('Stato: ' + ({none:'nessuna operazione precedente',router_accepted:'accettato dal router (consegna non verificata)',confirmed:'confermato',uncertain:'incerto',partial:'parziale',not_started:'non iniziato',unavailable:'registro non disponibile'}[value.status] || 'da verificare'));
  if (value.confirmed !== null) parts.push('Confermati: ' + value.confirmed);
  if (value.uncertain !== null) parts.push('Incerti: ' + value.uncertain);
  if (value.remaining !== null) parts.push('Rimanenti: ' + value.remaining);
  return parts.join(' · ');
}
function uncertainRegister(value) {
  if (!value) return false;
  const s = statusOf(value.status);
  return value.uncertain > 0 || Boolean(s && !goodStatuses.has(s) && !failedStatuses.has(s));
}

const CSS = `
:host {
  display:block; min-width:0;
  font-family:var(--paper-font-body1_-_font-family,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif);
  font-size:15px; line-height:1.45;
}
.shell {
  color-scheme:dark;
  --vz-bg:#101820; --vz-surface:#17232e; --vz-text:#e6edf5; --vz-muted:#b8c5d1;
  --vz-border:#718598; --vz-accent:#80c4ed; --vz-focus:#9cdaff;
  --vz-positive:#a5d6b3; --vz-warning:#f0c276; --vz-danger:#f09b9b;
  --vz-active:#253748; --vz-disabled:#293745;
  color:var(--vz-text);
}
.shell[data-theme="light"] {
  color-scheme:light;
  --vz-bg:#f4f6f8; --vz-surface:#ffffff; --vz-text:#18232e; --vz-muted:#425363;
  --vz-border:#718092; --vz-accent:#005b83; --vz-focus:#005078;
  --vz-positive:#175f36; --vz-warning:#774600; --vz-danger:#a22130;
  --vz-active:#e4edf3; --vz-disabled:#e5e9ed;
}
@media (prefers-color-scheme:light) {
  .shell:not([data-theme]) {
    color-scheme:light;
    --vz-bg:#f4f6f8; --vz-surface:#ffffff; --vz-text:#18232e; --vz-muted:#425363;
    --vz-border:#718092; --vz-accent:#005b83; --vz-focus:#005078;
    --vz-positive:#175f36; --vz-warning:#774600; --vz-danger:#a22130;
    --vz-active:#e4edf3; --vz-disabled:#e5e9ed;
  }
}
*, *::before, *::after {box-sizing:border-box}
.shell {container: vz / inline-size; background:var(--vz-bg); min-width:0; min-height:100vh; min-height:100dvh;
  padding:clamp(10px,1.3vw,20px)}
.workspace {max-width:1400px; margin:auto; min-width:0}
header {display:flex; align-items:center; justify-content:space-between; gap:6px; flex-wrap:wrap;
  margin-bottom:6px}
h1,h2,h3,p {margin:0; overflow-wrap:anywhere}
h1 {font-size:clamp(24px,3vw,30px); line-height:1.2; font-weight:690; letter-spacing:-.025em}
h2 {font-size:19px; line-height:1.35; font-weight:650}
h3 {font-size:15px; font-weight:650}
.muted {color:var(--vz-muted)} .small {font-size:13px}
.filters {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:0}.filters.four {grid-template-columns:repeat(4,minmax(0,1fr))}.filters button{padding:7px 3px;font-size:13px;font-weight:600;min-width:44px}.filters button[aria-pressed=true]{border-color:var(--vz-accent);background:color-mix(in srgb,var(--vz-accent) 15%,var(--vz-surface))}.title-group{display:flex;align-items:center;gap:8px;min-width:0}
.actions {display:flex; align-items:center; gap:8px; flex-wrap:wrap; min-width:0}
button,input,textarea {font:inherit; color:var(--vz-text)}
button {min-height:44px; min-width:44px; border:1px solid var(--vz-border); border-radius:8px;
  padding:9px 14px; cursor:pointer; font-weight:600; background:var(--vz-surface);
  overflow-wrap:anywhere; line-height:1.3}
button:disabled {opacity:1; cursor:not-allowed; color:var(--vz-muted); background:var(--vz-disabled); border-color:var(--vz-border)}
button.primary:disabled,button.danger:disabled,button.ghost:disabled {color:var(--vz-muted); background:var(--vz-disabled); border-color:var(--vz-border)}
button.primary {background:var(--vz-surface); color:var(--vz-text); border:2px solid var(--vz-accent);
  background:color-mix(in srgb,var(--vz-accent) 15%,var(--vz-surface))}
button.danger {border-color:var(--vz-danger); color:var(--vz-danger); background:var(--vz-surface)}
button.ghost {border-color:transparent; color:var(--vz-accent); background:transparent}
button:hover:not(:disabled) {box-shadow:inset 0 0 0 1px currentColor}
:focus-visible {outline:3px solid var(--vz-focus); outline-offset:2px}
input:not([type=checkbox]),textarea {display:block; width:100%; min-width:0; min-height:44px;
  border:1px solid var(--vz-border); border-radius:8px; padding:10px 12px;
  background:var(--vz-bg); font-size:16px; line-height:1.4; color:var(--vz-text); }
input[type=checkbox] {width:20px; height:20px; flex:0 0 20px; margin:0; accent-color:var(--vz-accent)}
textarea {resize:vertical; min-height:128px}
input::placeholder,textarea::placeholder {color:var(--vz-muted); opacity:1}
input[type=search]::-webkit-search-cancel-button {display:none}
input[aria-invalid=true],textarea[aria-invalid=true] {border-color:var(--vz-danger)}
.field-error {color:var(--vz-danger); font-size:13px; overflow-wrap:anywhere}
.aux {margin:0; min-width:0; flex:0 1 auto}
.aux[open] {flex-basis:100%}
.aux summary {display:flex; align-items:center; gap:8px; min-height:44px; min-width:44px;
  padding:6px 10px; cursor:pointer; font-size:13px; font-weight:600; color:var(--vz-muted)}
.aux summary::before {content:'›'; font-size:18px}
.aux[open] summary::before {transform:rotate(90deg)}
.aux-content {display:grid; gap:6px; padding:4px 0 6px}
.aux-content .notice {margin:0}
slot[name=menu]::slotted(button),slot[name=menu]::slotted([role=button]) {
  min-width:44px!important; min-height:44px!important;
}
/* The dedicated demo slot is not an operational consent control. */
slot[name=demo]::slotted(button),slot[name=demo]::slotted([role=button]) {
  background:#005c7a!important; color:#fff!important; min-width:44px!important; min-height:44px!important;
}
slot[name=demo]::slotted(button:focus-visible),slot[name=demo]::slotted([role=button]:focus-visible) {
  outline:3px solid #fff!important; outline-offset:2px!important; box-shadow:0 0 0 7px #005078!important;
}
.notice {border:1px solid var(--vz-border); border-radius:7px;
  background:var(--vz-surface); padding:12px 14px; margin:0 0 12px; overflow-wrap:anywhere}
.notice.success {border-color:var(--vz-positive)}
.notice.warning {border-color:var(--vz-warning)}
.notice .small {margin-top:5px}
.notice-title {font-weight:650}
.notice.success .notice-title {color:var(--vz-positive)}
.notice.warning .notice-title {color:var(--vz-warning)}
.notice p + p {margin-top:5px}
.notice .actions {margin-top:8px}
/* Only a known, non-mutating cancellation may be dismissed. Warnings stay visible. */
.notice.cancel-feedback {display:flex;align-items:center;justify-content:space-between;gap:6px;padding:2px 6px 2px 10px;margin-bottom:6px}
.cancel-feedback .cancel-copy {min-width:0;flex:1;font-size:13px;line-height:1.35}
.cancel-feedback .cancel-copy .small {margin:0}
.cancel-feedback button {padding:5px 8px;font-size:13px;flex-shrink:0}
.layout {display:grid; grid-template-columns:minmax(0, .85fr) minmax(0, 1.15fr);
  gap:14px; align-items:start; min-width:0}
.pane {background:var(--vz-surface); border:1px solid var(--vz-border); border-radius:12px;
  min-width:0; overflow:hidden}
.pane-head {padding:6px 10px; border-bottom:1px solid var(--vz-border); display:grid; gap:6px}
.pane-top {display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap}
.search {display:grid; grid-template-columns:minmax(0,1fr) auto auto; align-items:stretch; gap:6px}
.search input {padding:8px}
.search button {padding:8px; font-size:13px}
.list {min-width:0}
.message-row {display:flex; min-width:0; align-items:stretch; border-bottom:1px solid var(--vz-border)}
.message-row:last-child {border-bottom:0}
.message-row.active {background:var(--vz-active)}
.message-row .open-message {flex:1; min-width:0; padding:13px 15px; border:0; border-radius:0;
  background:transparent; text-align:left; font-weight:400; display:grid; gap:5px; }
.message-row.active .open-message {box-shadow:inset 3px 0 var(--vz-accent)}
.message-row .open-message:focus-visible {outline-offset:-3px}
.message-line {display:flex; align-items:baseline; gap:8px; justify-content:space-between; min-width:0; flex-wrap:wrap}
.message-line .peer {font-size:15px; font-weight:670; overflow-wrap:anywhere; min-width:0}
.message-line .date {font-size:13px; color:var(--vz-muted); overflow-wrap:anywhere}
.snippet {color:var(--vz-muted); font-size:14px; overflow:hidden; display:-webkit-box; -webkit-line-clamp:2;
  -webkit-box-orient:vertical; overflow-wrap:anywhere; white-space:pre-wrap}
.direction {font-size:13px; color:var(--vz-muted); font-weight:550}
.check-target {display:flex; align-items:center; justify-content:center; min-width:44px; min-height:44px;
  padding:10px; cursor:pointer}
.check-target:focus-within {outline:3px solid var(--vz-focus); outline-offset:-3px}
.empty {padding:24px 16px; color:var(--vz-muted); display:grid; gap:6px; min-height:120px; align-content:center}
.detail {padding:20px; min-height:350px; display:grid; gap:16px; align-content:start; min-width:0}
.detail .empty {min-height:280px; padding:0}
.detail-head {display:grid; gap:8px}
.metadata {display:grid; grid-template-columns:max-content minmax(0,1fr); gap:5px 12px;
  margin:0; font-size:14px; overflow-wrap:anywhere}
.metadata dt {color:var(--vz-muted)}
.metadata dd {margin:0; min-width:0; white-space:pre-wrap; unicode-bidi:plaintext}
.message-body {padding:16px; background:var(--vz-bg); border:1px solid var(--vz-border);
  border-radius:8px; white-space:pre-wrap; overflow-wrap:anywhere; unicode-bidi:plaintext; min-width:0}
.form {display:grid; gap:16px}
.field {display:grid; gap:6px; min-width:0}
.field label {font-weight:600}
.count {justify-self:end; color:var(--vz-muted); font-size:13px}
.selection {border-top:1px solid var(--vz-border);padding:5px 10px;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:6px}
.selection button {padding:6px 8px;font-size:13px;max-width:100%}
.selection .small {overflow-wrap:anywhere}
.message-row:has(.check-target) .open-message {padding-block:9px}
.back {display:inline-flex; align-items:center; justify-self:start}
dialog {width:min(560px,calc(100% - 24px)); max-width:100%; max-height:calc(100% - 24px);
  overflow:hidden; border:1px solid var(--vz-border); border-radius:12px; background:var(--vz-surface);
  color:var(--vz-text); padding:clamp(10px,3vw,20px); box-shadow:0 10px 30px #0004}
dialog::backdrop {background:#0b1119b8}
dialog[open] {display:flex; flex-direction:column; gap:8px}
dialog h2 {font-size:21px; flex:none}
#confirm-description {flex:none}
.dialog-content {min-height:0; flex:1 1 auto; overflow:auto; overscroll-behavior:contain;
  display:grid; gap:8px; align-content:start; padding:4px}
.dialog-content:focus-visible {outline-offset:-3px}
.preview-list {display:grid; gap:8px; padding:2px}
dialog > .consent, .dialog-actions, .confirm-status {flex:none}
dialog .notice {margin:0}
.preview-item {border:1px solid var(--vz-border); border-radius:8px; padding:12px; display:grid; gap:6px;
  min-width:0}
.preview-item .message-body {padding:9px}
.consent {display:flex; gap:10px; align-items:center; min-height:44px;
  cursor:pointer; padding:9px 0; overflow-wrap:anywhere}
.dialog-actions {display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.5fr); gap:8px}
.dialog-actions button {min-width:44px; padding:8px}
.sr-only {position:absolute; width:1px; height:1px; margin:-1px; padding:0; overflow:hidden;
  clip:rect(0,0,0,0); white-space:nowrap; border:0}
[hidden] {display:none!important}
@media (max-width:720px) {
  .layout {display:block}
  .layout[data-view="list"] .detail-pane {display:none}
  .layout:not([data-view="list"]) .list-pane {display:none}
  .back {display:inline-flex; align-items:center}
  .list {max-height:none; overflow:visible}
  .detail {padding:16px; min-height:240px}
  .shell {padding:10px}
  header {align-items:flex-start}
}
@container vz (max-width:720px) {
  .layout {display:block}
  .layout[data-view="list"] .detail-pane {display:none}
  .layout:not([data-view="list"]) .list-pane {display:none}
  .back {display:inline-flex; align-items:center}
  .list {max-height:none; overflow:visible}
  .detail {padding:16px; min-height:240px}
  header {align-items:flex-start}
}
@media (max-width:480px) {
  header .actions {width:100%}
  header .actions button {flex:1; padding:8px}
  /* Preserve room for the selection count and full filter labels across system fonts. */
  .selection {grid-template-columns:minmax(0,1fr) minmax(44px,45%)}
  .filters {display:flex;flex-wrap:wrap}
  .filters button {flex:1 1 auto;max-width:100%;overflow-wrap:break-word}
}
@container vz (max-width:480px) {
  header .actions {width:100%}
  header .actions button {flex:1; padding:8px}
  /* Preserve room for the selection count and full filter labels across system fonts. */
  .selection {grid-template-columns:minmax(0,1fr) minmax(44px,45%)}
  .filters {display:flex;flex-wrap:wrap}
  .filters button {flex:1 1 auto;max-width:100%;overflow-wrap:break-word}
}
@media (prefers-reduced-motion:reduce) {
  *,*::before,*::after {animation:none!important;transition:none!important;scroll-behavior:auto!important}
}
`;

// Shadow ::slotted rules cover directly assigned buttons. The companion style
// is scoped to the named demo slot of this component and covers native buttons
// inside a light-DOM wrapper; it neither enters other components' shadow roots
// nor changes the demo handler or any operational action.
const DEMO_CSS = `
vz-sms-panel > [slot="demo"]:is(button,[role="button"]),
vz-sms-panel > [slot="demo"] :is(button,[role="button"]) {
  background:#005c7a!important; color:#fff!important;
  min-width:44px!important; min-height:44px!important;
}
vz-sms-panel > [slot="demo"]:is(button,[role="button"]):focus-visible,
vz-sms-panel > [slot="demo"] :is(button,[role="button"]):focus-visible {
  outline:3px solid #fff!important; outline-offset:2px!important;
  box-shadow:0 0 0 7px #005078!important;
}
`;

export class VzSmsPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this._adapter = null;
    this._hass = null;
    this._panel = null;
    this._principal = null;
    this._epoch = 0; // asynchronous request/intent generation, NOT the TTL generation
    this._sessionGeneration = 0;
    this._deadline = null;
    this._expiryTimer = null;
    this._messages = new Map();
    this._flags = {readEnabled:false, manualEnabled:false, deleteEnabled:false};
    this._loaded = false;
    this._stale = false;
    this._phase = '';
    this._view = 'list';
    this._activeKey = null;
    this._selected = new Set();
    this._selecting = false;
    this._direction = 'all'; this._query = '';
    this._queryDraft = '';
    this._draft = null;
    this._pending = null;
    this._previousDelete = null;
    this._review = null;
    this._notice = null;
    this._auxOpen = false;
    this._selectionInputs = new Map();
    this._messageButtons = new Map();
    this._connected = false;
    this._checkLeaseOnResume = () => this._expireIfDue();
    const style = el('style', '', CSS);
    this._demoStyle = el('style','',DEMO_CSS);
    this._shell = el('div', 'shell');
    this._workspace = el('main', 'workspace');
    this._live = el('div', 'sr-only');
    this._live.setAttribute('role','status');
    this._live.setAttribute('aria-live','polite');
    this._live.setAttribute('aria-atomic','true');
    this._dialog = el('dialog');
    this._dialog.setAttribute('aria-labelledby','confirm-heading');
    this._dialog.setAttribute('aria-describedby','confirm-description');
    this._dialog.addEventListener('cancel', event => {
      event.preventDefault();
      if (this._phase !== 'confirm') this._cancelDialog();
    });
    this._dialog.addEventListener('close', () => {
      // Also handle a native/programmatic close outside our own buttons.
      if (this._pending && !this._dialog.open && this._phase !== 'confirm') this._cancelDialog();
    });
    this._dialog.addEventListener('keydown', event => {
      if (event.key !== 'Tab' || !this._dialog.open) return;
      const focusable = [...this._dialog.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')];
      if (!focusable.length) {event.preventDefault(); return;}
      const first = focusable[0], last = focusable[focusable.length - 1];
      const active = this.shadowRoot.activeElement;
      if (event.shiftKey && (active === first || !focusable.includes(active))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && (active === last || !focusable.includes(active))) {
        event.preventDefault(); first.focus();
      }
    });
    append(this._shell, this._workspace, this._live, this._dialog);
    append(this.shadowRoot, style, this._shell);
  }
  connectedCallback() {
    this._connected = true;
    this.append(this._demoStyle);
    document.addEventListener('visibilitychange',this._checkLeaseOnResume);
    window.addEventListener('pageshow',this._checkLeaseOnResume);
    window.addEventListener('focus',this._checkLeaseOnResume);
    // Support properties assigned before custom-element upgrade.
    for (const key of ['hass','panel','adapter']) {
      if (Object.prototype.hasOwnProperty.call(this,key)) {
        const value = this[key]; delete this[key]; this[key] = value;
      }
    }
    this._render();
  }
  disconnectedCallback() {
    this._connected = false;
    document.removeEventListener('visibilitychange',this._checkLeaseOnResume);
    window.removeEventListener('pageshow',this._checkLeaseOnResume);
    window.removeEventListener('focus',this._checkLeaseOnResume);
    this._demoStyle.remove();
    this._invalidateContext();
  }
  set adapter(value) {
    if (this._adapter === value) return;
    this._invalidateContext();
    this._adapter = value;
    this._render();
  }
  get adapter() {return this._adapter;}
  set hass(value) {
    const user = value?.user;
    // Ignore ordinary HA entity/state updates; invalidate on identity/role changes.
    const principal = value == null ? null :
      JSON.stringify([user?.id ?? null, user?.is_admin === true]);
    if (principal !== this._principal) {
      this._invalidateContext();
      this._principal = principal;
    }
    this._hass = value;
    const dark = value?.themes?.darkMode;
    if (typeof dark === 'boolean') this._shell.dataset.theme = dark ? 'dark' : 'light';
    else delete this._shell.dataset.theme;
    if (!this._expireIfDue()) this._renderIfNeededPrincipal(principal);
  }
  get hass() {return this._hass;}
  _renderIfNeededPrincipal(principal) {
    if (this._renderedPrincipal !== principal) this._render();
  }
  set panel(value) {
    if (this._panel === value) return;
    this._invalidateContext();
    this._panel = value;
    this._render();
  }
  get panel() {return this._panel;}
  _allowed() {
    // Fail closed for absent/non-admin HA users.
    // The host and adapter still own actual authorization.
    return this._hass?.user?.is_admin === true;
  }
  _adapterReady() {
    const a = this._adapter;
    return !!a && ['load','prepareSend','confirmSend','prepareDelete','confirmDelete']
      .every(name => typeof a[name] === 'function');
  }
  _busy() {return Boolean(this._phase || this._pending);}
  _canSend() {
    return this._connected && this._allowed() && this._adapterReady() && this._loaded &&
      this._remaining() > 0 && !this._stale && !this._review && this._flags.manualEnabled && !this._busy();
  }
  _canDelete() {
    return this._connected && this._allowed() && this._adapterReady() && this._loaded &&
      this._remaining() > 0 && !this._stale && !this._review && !this._draft && this._flags.readEnabled && this._flags.deleteEnabled && !this._busy();
  }
  _safeCancel(adapter, token) {
    if (!hasToken(token) || typeof adapter?.cancel !== 'function') return;
    // Best-effort invalidation only; never retry and never log secrets.
    try {Promise.resolve(adapter.cancel({token})).catch(() => {});} catch (_) {}
  }
  _clock() {return {wall:Date.now(),mono:performance.now()};}
  _remaining() {
    if (!this._deadline) return 0;
    const now = this._clock();
    return Math.min(this._deadline.wall - now.wall,this._deadline.mono - now.mono);
  }
  _clearExpiry() {
    ++this._sessionGeneration;
    this._deadline = null;
    if (this._expiryTimer !== null) clearTimeout(this._expiryTimer);
    this._expiryTimer = null;
  }
  _startExpiry(start, seconds) {
    this._clearExpiry();
    this._deadline = {wall:start.wall + seconds*1000,mono:start.mono + seconds*1000};
    if (this._expireIfDue()) return false;
    this._scheduleExpiry(this._sessionGeneration);
    return true;
  }
  _scheduleExpiry(generation) {
    this._expiryTimer = setTimeout(() => {
      if (generation !== this._sessionGeneration || !this._deadline) return;
      this._expiryTimer = null;
      if (!this._expireIfDue()) this._scheduleExpiry(generation);
    },Math.max(1,Math.ceil(this._remaining())));
  }
  _expireIfDue() {
    if (!this._deadline || this._remaining() > 0) return false;
    const inFlight = this._phase === 'confirm';
    this._invalidateContext();
    this._tell(inFlight ? 'Sessione scaduta · esito incerto' : 'Sessione scaduta',
      inFlight ? 'La conferma potrebbe essere stata eseguita. Non ripeterla: ricarica e verifica il registro autorevole.' :
        'Dati e bozze rimossi. Ricarica il registro per proseguire.','warning');
    this._render();
    this._focus('load');
    return true;
  }
  _requireSession() {
    return !this._expireIfDue() && this._connected && this._allowed() && this._loaded;
  }
  _clearDraft() {
    if (this._draft) {
      this._draft.recipient = ''; this._draft.text = ''; this._draft.replyKey = null;
    }
    this._draft = null;
  }
  _clearPending(p) {
    if (!p) return;
    p.preview = null; p.intent = null; p.previous = null; p.token = null; p.consumed = true;
  }
  _invalidateContext() {
    this._clearExpiry();
    const inFlight = this._phase === 'confirm';
    const old = this._pending;
    ++this._epoch;
    this._pending = null;
    this._phase = '';
    if (old && !inFlight) this._safeCancel(old.adapter, old.token);
    this._clearPending(old);
    if (this._dialog?.open) this._dialog.close();
    for (const control of this._dialog.querySelectorAll('input')) control.checked = false;
    this._dialog.replaceChildren();
    this._messages.clear();
    this._flags = {readEnabled:false,manualEnabled:false,deleteEnabled:false};
    this._loaded = false;
    this._stale = false;
    this._view = 'list';
    this._activeKey = null;
    this._selected.clear();
    this._selecting = false;
    this._direction = 'all'; this._query = '';
    this._queryDraft = '';
    this._clearDraft();
    this._previousDelete = null;
    this._notice = null;
    this._live.textContent = '';
    this._auxOpen = false;
    // Remove rendered content even on disconnectedCallback (which cannot render).
    for (const control of this._workspace.querySelectorAll('input,textarea')) {
      if (control.type === 'checkbox') control.checked = false;
      else control.value = '';
    }
    this._workspace.replaceChildren();
    this._selectionInputs.clear();
    this._messageButtons.clear();
    // Do not retain SMS content or identifiers across changes. A possible
    // mutation already in flight cannot be recalled; keep only a generic lock.
    if (inFlight || this._review) {
      this._review = {refreshed:false};
    }
    this._focusReturn = null;
  }
  _context() {return {adapter:this._adapter, epoch:this._epoch};}
  _current(ctx) {
    return !this._expireIfDue() && this._connected && this._allowed() && ctx.epoch === this._epoch &&
      ctx.adapter === this._adapter;
  }
  _tell(title, detail = '', tone = '') {
    this._notice = {title, detail, tone};
    this._live.textContent = title + (detail ? '. ' + detail : '');
  }
  _announce(value) {this._live.textContent = value;}
  _startReview() {this._review = {refreshed:false};}
  _focus(name, fallback) {
    if (!this._connected) return;
    // Only internally authored focus names are used as selectors.
    for (const node of this._workspace.querySelectorAll('[data-focus]')) {
      if (node.dataset.focus === name && !node.disabled && node.getClientRects().length) {
        node.focus(); return;
      }
    }
    if (fallback) this._focus(fallback);
  }
  async _load() {
    if (!this._connected || !this._allowed() || !this._adapterReady() || this._busy() || this._draft) return;
    if (this._expireIfDue()) return;
    // A reload starts a fresh request and lease; an old timer/result cannot affect it.
    ++this._epoch;
    const ctx = this._context();
    const started = this._clock();
    this._clearExpiry();
    this._phase = 'load';
    this._loaded = false;
    this._stale = false;
    this._messages.clear();
    this._flags = {readEnabled:false,manualEnabled:false,deleteEnabled:false};
    this._selected.clear(); this._selecting = false; this._activeKey = null;
    this._direction = 'all'; this._query = ''; this._queryDraft = ''; this._draft = null; this._view = 'list';
    this._previousDelete = null;
    if (this._review) this._review.refreshed = false;
    this._tell('Caricamento in corso');
    this._render();
    try {
      if (!this._current(ctx)) return;
      const result = await ctx.adapter.load();
      if (!this._current(ctx)) return;
      if (!result || ['readEnabled','manualEnabled','deleteEnabled'].some(k => typeof result[k] !== 'boolean') ||
          !Array.isArray(result.messages) || !Number.isInteger(result.expiresIn) || result.expiresIn<1 || result.expiresIn>300) throw new Error('Invalid load');
      const items = result.readEnabled ? validMessages(result.messages) : new Map();
      // Count from request start, conservatively including transport latency.
      if (!this._startExpiry(started,result.expiresIn)) return;
      this._flags = {readEnabled:result.readEnabled,manualEnabled:result.manualEnabled,deleteEnabled:result.deleteEnabled};
      this._messages = items;
      this._previousDelete = registerSummary(result.previousDelete);
      this._loaded = true;
      if (result.previousDelete !== null && (!this._previousDelete ||
          this._previousDelete.uncertain === null || uncertainRegister(this._previousDelete))) this._startReview();
      if (this._review) this._review.refreshed = true;
      const count = result.readEnabled ? plural(items.size,'messaggio disponibile','messaggi disponibili') + '.' : 'La lettura non è consentita dall’adapter.';
      const wait = Number.isSafeInteger(result.clockHoldSeconds) && result.clockHoldSeconds>0
        ? ' Invio sospeso: attesa prudenziale ' + Math.ceil(result.clockHoldSeconds/60) + ' min. Ricarica dopo l’attesa.' : '';
      const quota = result.quotaUnavailable === true ? ' Quota invio non verificabile: invio bloccato.' : '';
      const capacity = result.journalWarning === 'full'
        ? ' Registro pieno (100 SMS). Invio bloccato. Verifica quali SMS puoi eliminare.'
        : result.journalWarning === 'near' ? ' Registro vicino alla soglia di 100 SMS (almeno 90). Valuta di liberare spazio.' : '';
      // Keep advisory text with the snapshot. Only the adapter grants send access.
      this._flags.warning = (capacity + wait + quota).trim();
      if (this._flags.warning) {
        this._notice = null;
        this._announce('Attenzione · registro SMS. ' + count + ' ' + this._flags.warning);
      } else {
        this._tell(result.readEnabled ? 'Registro caricato' : 'Lettura non abilitata',count);
      }
    } catch (error) {
      if (!this._current(ctx)) return;
      this._invalidateContext();
      const detail = error?.code === 'sms_capacity_exceeded'
        ? 'Il registro supera i 100 SMS. Libera spazio nell’interfaccia nativa del FRITZ!Box, poi ricarica il registro.'
        : 'Nessun dato aggiornato. Puoi richiedere un nuovo caricamento.';
      this._tell('Caricamento non riuscito',detail,'warning');
      this._render(); this._focus('load');
    } finally {
      if (this._current(ctx)) {
        this._phase = '';
        this._render();
        this._focus('load');
      }
    }
  }
  _applySearch() {
    if (!this._requireSession() || this._busy() || this._stale || this._draft || !this._flags.readEnabled) return;
    this._query = this._queryDraft.trim().toLocaleLowerCase('it-IT');
    this._render();
    if (!this._requireSession()) return;
    this._announce(matchesText(this._filtered().length));
    this._focus('search');
  }
  _filtered() {
    const q = this._query;
    return [...this._messages.values()].filter(m => (this._direction === 'all' || m.direction === this._direction) && (!q ||
      [m.sender,m.recipient,m.date,m.text,directionLabel(m)].some(v => v.toLocaleLowerCase('it-IT').includes(q))))
      .map(m => ({m,time:dateOrder(m.date)}))
      .sort((a,b) => a.time === b.time ? 0 : a.time > b.time ? -1 : 1)
      .map(entry => entry.m);
  }
  _open(key) {
    if (!this._requireSession() || this._busy() || this._draft || !this._messages.has(key)) return;
    this._draft = null; this._activeKey = key; this._view = 'detail';
    this._render(); this._focus('detail-title','back');
  }
  _back() {
    if (!this._requireSession() || this._busy()) return;
    if (this._view === 'compose' && this._draft?.replyKey !== null && this._activeKey && this._messages.has(this._activeKey)) {
      this._clearDraft(); this._view = 'detail';
      this._render(); this._focus('detail-title','back'); return;
    }
    const key = this._activeKey;
    this._clearDraft(); this._view = 'list'; this._activeKey = null;
    this._render();
    const row = this._messageButtons.get(key);
    if (row && !row.disabled && row.getClientRects().length) row.focus();
    else this._focus('search','load');
  }
  _compose(replyKey = null) {
    if (!this._requireSession() || !this._canSend() || this._draft) return;
    let recipient = '';
    if (replyKey !== null) {
      const m = this._messages.get(replyKey);
      if (!m || m.direction !== 'incoming' || !numberOK(m.sender)) return;
      recipient = m.sender;
    }
    this._draft = {recipient,text:'',replyKey};
    this._view = 'compose';
    this._render(); this._focus(replyKey === null ? 'recipient' : 'body');
  }
  _draftErrors() {
    const d = this._draft;
    if (!d) return {recipient:'Destinatario mancante.',body:'Messaggio mancante.'};
    let recipient = '', body = '';
    if (!d.recipient) recipient = 'Inserisci il numero del destinatario.';
    else if (!numberOK(d.recipient)) recipient = 'Usa + seguito da 8–15 cifre, senza spazi; la prima cifra non può essere zero.';
    else if (d.replyKey !== null) {
      const m = this._messages.get(d.replyKey);
      if (!m || m.direction !== 'incoming' || !numberOK(m.sender) || m.sender !== d.recipient)
        recipient = 'Il mittente non corrisponde più al messaggio ricevuto.';
    }
    if (!d.text.trim()) body = 'Inserisci un messaggio non vuoto.';
    else if (d.text.length > MAX_TEXT) body = 'Superi il limite di '+ MAX_TEXT + ' caratteri di ' + (d.text.length - MAX_TEXT) + '.';
    else if (Array.from(d.text).some(c => c.codePointAt(0)>0xffff || /[\p{Cs}\p{So}\p{Cf}\uFE0E\uFE0F]/u.test(c) || (/\p{Cc}/u.test(c) && c !== '\n' && c !== '\r')))
      body = 'Rimuovi emoji, simboli o caratteri di controllo non supportati.';
    return {recipient,body};
  }
  _draftOK() {
    const errors = this._draftErrors();
    return !errors.recipient && !errors.body;
  }
  _toggleSelection() {
    if (!this._requireSession() || !this._canDelete()) return;
    this._selecting = !this._selecting;
    this._selected.clear();
    this._render(); this._focus('select');
    if (!this._requireSession()) return;
    this._announce(this._selecting ? 'Modalità selezione attiva. Nessun messaggio selezionato.' : matchesText(this._filtered().length));
  }
  _setSelected(key, checked) {
    if (!this._requireSession() || !this._canDelete() || !this._selecting || this._messages.get(key)?.direction === 'unknown' || !this._messages.has(key)) return;
    if (checked && this._selected.size < MAX_DELETE) this._selected.add(key);
    else if (!checked) this._selected.delete(key);
    this._render();
    if (!this._requireSession()) return;
    const target = this._selectionInputs.get(key);
    if (target && !target.disabled) target.focus();
    this._announce(plural(this._selected.size,'messaggio selezionato','messaggi selezionati') + ' su un massimo di ' + MAX_DELETE + '.');
  }
  async _prepareSend() {
    if (!this._requireSession() || !this._canSend() || !this._draftOK()) return;
    const intent = Object.freeze({...this._draft});
    await this._prepare('send', intent);
  }
  async _prepareDelete(keys, origin = 'delete-selected') {
    if (!this._requireSession() || !this._canDelete() || !Array.isArray(keys) || !keys.length ||
        keys.length > MAX_DELETE || new Set(keys).size !== keys.length ||
        !keys.every(key => this._messages.has(key) && this._messages.get(key).direction !== 'unknown')) return;
    const intent = Object.freeze({keys:Object.freeze([...keys])});
    await this._prepare('delete', intent, origin);
  }
  async _prepare(kind, intent, origin) {
    if (!this._requireSession()) return;
    ++this._epoch;
    const ctx = this._context();
    const returnFocus = kind === 'send' ? 'prepare-send' : origin;
    this._phase = 'prepare';
    this._tell('Preparazione della conferma','Nessuna operazione è stata ancora eseguita.');
    this._render();
    let result, handedOff = false;
    try {
      if (!this._current(ctx)) return;
      result = kind === 'send'
        ? await ctx.adapter.prepareSend({recipient:intent.recipient,text:intent.text,replyKey:intent.replyKey})
        : await ctx.adapter.prepareDelete({keys:[...intent.keys]});
      if (!this._current(ctx)) {
        this._safeCancel(ctx.adapter,result?.token); return;
      }
      if (!result || !hasToken(result.token)) throw new Error('Missing token');
      let preview;
      if (kind === 'send') {
        // Never allow the server preview to silently change recipient/body.
        if (!this._draftOK() || this._draft.recipient !== intent.recipient ||
            this._draft.text !== intent.text || this._draft.replyKey !== intent.replyKey ||
            result.recipient !== intent.recipient || result.text !== intent.text) throw new Error('Preview mismatch');
        preview = Object.freeze({recipient:result.recipient,text:result.text});
      } else {
        const returned = validMessages(result.messages);
        if (returned.size !== intent.keys.length || !intent.keys.every(k =>
          returned.has(k) && sameMessage(this._messages.get(k), returned.get(k)))) throw new Error('Preview mismatch');
        preview = Object.freeze([...returned.values()]);
      }
      this._pending = {kind,token:result.token,adapter:ctx.adapter,epoch:ctx.epoch,
        preview,previous:registerSummary(result.previous),intent,consumed:false};
      handedOff = true;
      this._phase = '';
      this._notice = null;
      this._focusReturn = returnFocus;
      this._render();
      this._showConfirmation();
    } catch (_) {
      if (!this._current(ctx)) {
        if (!handedOff) this._safeCancel(ctx.adapter,result?.token);
        return;
      }
      const pending = this._pending;
      this._pending = null;
      if (!handedOff || pending) this._safeCancel(ctx.adapter,result?.token);
      this._clearPending(pending);
      this._phase = '';
      this._tell('Conferma non disponibile','Anteprima mancante, incoerente o non valida. Nessuna conferma inviata. Ricarica se necessario.','warning');
      this._render(); this._focus(returnFocus,'load');
    }
  }
  _showConfirmation() {
    const p = this._pending;
    if (!p || !this._current(p) || p.consumed || !this._requireSession()) return;
    try {
      this._dialog.replaceChildren();
      const title = el('h2','',p.kind === 'send' ? 'Conferma invio' : 'Conferma eliminazione');
      title.id = 'confirm-heading';
      const desc = el('p','muted',p.kind === 'send'
        ? 'Controlla destinatario e testo restituiti dal server prima di inviare.'
        : 'Scorri l’anteprima e verifica ogni SMS prima di confermare. L’eliminazione è irreversibile.');
      desc.id = 'confirm-description';
      const content = el('div','dialog-content');
      content.tabIndex = 0;
      content.setAttribute('role','region');
      content.setAttribute('aria-label','Anteprima e informazioni da verificare');
      append(this._dialog,title,desc,content);
      if (p.kind === 'send') {
        append(content, this._meta([['Destinatario',p.preview.recipient],['Lunghezza',p.preview.text.length + ' / ' + MAX_TEXT]]),
          el('div','message-body',p.preview.text));
      } else {
        const list = el('div','preview-list');
        list.setAttribute('aria-label','Messaggi da eliminare');
        for (const m of p.preview) {
          const item = el('article','preview-item');
          append(item, el('h3','',directionLabel(m)),
            this._meta([['Da',m.sender || '—'],['A',m.recipient || '—'],['Data',dateLabel(m.date)]]),
            el('div','message-body',m.text || '(Messaggio vuoto)'));
          list.append(item);
        }
        append(content,el('h3','',p.preview.length === 1 ? '1 messaggio da eliminare' : p.preview.length + ' messaggi da eliminare'),list);
      }
      if (p.previous) append(content,el('p','muted small',(p.kind === 'send' ? 'Registro tentativi · ' : 'Registro precedente · ') + registerText(p.previous)));
      let consent = null;
      let priorCheck = null;
      const priorUncertain = uncertainRegister(p.previous);
      if (priorUncertain) {
        priorCheck = el('input'); priorCheck.type = 'checkbox'; priorCheck.checked = false;
        const prior = append(el('div','notice warning'),el('p','notice-title',p.kind === 'send' ? 'Almeno un tentativo conservato ha esito incerto' : 'Esito precedente incerto'),
          el('p','small','Controlla il registro autorevole. Non ripetere una precedente operazione di cui non conosci l’esito.'),
          append(el('label','consent'),priorCheck,el('span','','Ho verificato il registro autorevole prima di questa nuova operazione.')));
        content.append(prior);
      }
      const cancel = button('Annulla',() => this._cancelDialog(),{focus:'dialog-cancel'});
      const confirm = button(p.kind === 'send' ? 'Invia SMS' : 'Elimina definitivamente',
        () => this._confirm(p, consent, priorCheck),{kind:p.kind === 'send' ? 'primary' : 'danger',disabled:true});
      const updateConfirm = () => {
        if (!this._requireSession() || this._pending !== p || p.consumed) {confirm.disabled = true; return;}
        confirm.disabled = !consent?.checked || (priorUncertain && !priorCheck?.checked);
      };
      if (priorCheck) priorCheck.addEventListener('change',updateConfirm);
      {
        consent = el('input'); consent.type = 'checkbox'; consent.checked = false;
        const label = el('label','consent');
        append(label,consent,el('span','',p.kind === "send" ? "Ho verificato destinatario e testo e autorizzo l’invio di un solo SMS." : "Confermo l’eliminazione definitiva dei soli messaggi mostrati."));
        consent.addEventListener('change',updateConfirm);
        this._dialog.append(label);
      }
      append(this._dialog,append(el('div','dialog-actions'),cancel,confirm));
      this._dialog.showModal();
      cancel.focus();
    } catch (_) {
      this._cancelDialog('Conferma non disponibile','Impossibile aprire la finestra di conferma.');
    }
  }
  _cancelPreparation() {
    if (!this._requireSession() || this._phase !== 'prepare') return;
    ++this._epoch;
    this._phase = '';
    this._tell('Preparazione annullata','Nessuna conferma inviata.');
    this._render(); this._focus(this._draft ? 'prepare-send' : this._selecting ? 'delete-selected' : 'delete-one','load');
  }
  _cancelDialog(title = 'Operazione annullata', detail = 'Nessuna conferma inviata.') {
    if (this._expireIfDue() || this._phase === 'confirm') return;
    const p = this._pending;
    if (!p) return;
    this._pending = null;
    this._safeCancel(p.adapter,p.token);
    this._clearPending(p);
    if (this._dialog.open) this._dialog.close();
    this._dialog.replaceChildren();
    const target = this._focusReturn;
    this._focusReturn = null;
    // A review gate prevents preparing any pending intent; starting a review
    // during confirmation cannot reach this cancellation path.
    this._tell(title,detail);
    this._render(); this._focus(target,'load');
  }
  async _confirm(p, consent, priorCheck) {
    if (!this._requireSession() || this._pending !== p || p.consumed || this._phase || !this._dialog.open ||
        !this._current(p) || this._review || this._stale || !consent?.checked ||
        (uncertainRegister(p.previous) && !priorCheck?.checked) ||
        (p.kind === 'delete' && (!this._flags.readEnabled || !this._flags.deleteEnabled)) ||
        (p.kind === 'send' && (!this._flags.manualEnabled || !this._draftOK() ||
          this._draft.recipient !== p.intent.recipient || this._draft.text !== p.intent.text ||
          this._draft.replyKey !== p.intent.replyKey))) return;
    if (p.kind === 'delete' && !p.preview.every(m => sameMessage(this._messages.get(m.key),m))) {
      this._cancelDialog('Conferma scaduta','I messaggi sono cambiati.'); return;
    }
    // Consume synchronously before any await. The exact server token is used once.
    p.consumed = true;
    this._phase = 'confirm';
    for (const control of this._dialog.querySelectorAll('button,input')) control.disabled = true;
    const pendingLabel = el('p','muted confirm-status','Conferma in corso…');
    pendingLabel.setAttribute('role','status');
    pendingLabel.tabIndex = -1;
    this._dialog.append(pendingLabel); pendingLabel.focus();
    this._announce('Conferma in corso. Non chiudere la plancia.');
    try {
      if (!this._current(p)) return;
      const result = p.kind === 'send'
        ? await p.adapter.confirmSend({token:p.token,confirm:true})
        : await p.adapter.confirmDelete({token:p.token,confirm:true});
      if (!this._current(p)) return;
      const status = statusOf(result?.status);
      const report = p.kind === 'delete' ? registerSummary(result) : null;
      if (report) this._previousDelete = report;
      const details = report ? registerText(report) : '';
      const confirmedStatus = confirmedFor(p.kind,status);
      const uncertain = !result || (!confirmedStatus && !failedStatuses.has(status)) ||
        (p.kind === 'delete' && (report?.uncertain !== 0 ||
          report?.confirmed == null || report?.remaining == null ||
          (confirmedStatus && report?.confirmed !== p.preview.length)));
      if (uncertain) {
        this._startReview();
        this._tell('Esito incerto — controlla il registro','Non ripetere l’operazione.' + (details ? ' ' + details : ''),'warning');
      } else if (confirmedStatus) {
        this._tell(p.kind === 'send' ? 'Accettato dal router · consegna non verificata' : 'Eliminazione confermata dal server',details,'success');
      } else {
        this._tell('Operazione non riuscita',details || textOf(result?.message).slice(0,300) || 'Il server ha restituito un esito negativo.','warning');
      }
    } catch (_) {
      if (!this._current(p)) return;
      this._startReview();
      this._tell('Esito incerto — controlla il registro','La conferma non ha restituito un esito verificabile. Non ripetere l’operazione.','warning');
    } finally {
      if (this._current(p)) {
        // Keep the original lease running: even results/summary must expire.
        this._pending = null;
        this._clearPending(p);
        this._phase = '';
        this._stale = true;
        this._flags.warning = '';
        this._clearDraft();
        this._activeKey = null;
        this._selected.clear(); this._selecting = false; this._view = 'list';
        // Never infer which stored messages changed from counts or status.
        this._messages.clear();
        this._direction = 'all'; this._query = ''; this._queryDraft = '';
        if (this._dialog.open) this._dialog.close();
        this._dialog.replaceChildren();
        this._focusReturn = null;
        this._render(); this._focus('load');
      }
    }
  }
  _meta(entries) {
    const dl = el('dl','metadata');
    for (const [label,value] of entries) append(dl,el('dt','',label),el('dd','',value));
    return dl;
  }
  _render() {
    if (!this._connected || this._expireIfDue()) return;
    this._renderedPrincipal = this._principal;
    const w = this._workspace;
    const oldAux = w.querySelector('details.aux');
    if (oldAux) this._auxOpen = oldAux.open;
    w.replaceChildren();
    this._selectionInputs.clear(); this._messageButtons.clear();
    const header = el('header');
    const heading = el('h1','','Messaggi SMS');
    const available = this._allowed() && this._adapterReady();
    const load = button(this._phase === 'load' ? 'Caricamento…' : this._loaded ? 'Ricarica' : 'Carica messaggi',
      () => this._load(),{disabled:!available || this._busy() || !!this._draft,focus:'load'});
    const compose = button('Nuovo SMS',() => this._compose(),{kind:'primary',disabled:!this._canSend() || !!this._draft,focus:'new'});
    const menu=el('slot');menu.name='menu';append(header,append(el('div','title-group'),menu,heading),append(el('div','actions'),load,compose)); w.append(header);
    if (!this._allowed()) {
      w.append(append(el('div','notice warning'),el('p','notice-title','Accesso non disponibile'),
        el('p','small','Questa plancia è riservata agli amministratori.')));
      return;
    }
    if (!this._adapterReady()) {
      w.append(append(el('div','notice'),el('p','notice-title','Adapter non collegato'),
        el('p','muted small','Il coordinatore deve fornire l’adapter. Nessuna richiesta è stata inviata.')));
      return;
    }
    if (this._flags.warning) {
      const warning = append(el('div','notice warning'),el('p','notice-title','Attenzione · registro SMS'),
        el('p','small',this._flags.warning));
      warning.id = 'register-warning';
      compose.setAttribute('aria-describedby',warning.id);
      w.append(warning);
    }
    if (this._notice && this._notice.title !== 'Registro caricato') {
      const n = this._notice;
      const notice = el('div','notice ' + n.tone);
      if (['Operazione annullata','Preparazione annullata'].includes(n.title)) {
        notice.classList.add('cancel-feedback');
        const dismiss = button('Chiudi',() => {
          if (!notice.isConnected || this._notice !== n || !this._requireSession()) return;
          this._notice = null;
          this._render(); this._focus('back','select');
        },{kind:'ghost'});
        dismiss.setAttribute('aria-label','Chiudi notifica di annullamento');
        append(notice,append(el('div','cancel-copy'),el('p','notice-title',n.title),el('p','small',n.detail)),dismiss);
      } else {
        notice.append(el('p','notice-title',n.title));
        if (n.detail) notice.append(el('p','small',n.detail));
      }
      if (this._phase === 'prepare') notice.append(append(el('div','actions'),button('Annulla preparazione',() => this._cancelPreparation())));
      w.append(notice);
    }
    if (this._review) {
      const note = append(el('section','notice warning'),el('p','notice-title','Controllo del registro necessario'),
        el('p','small','Invio ed eliminazione sospesi. Non ripetere l’operazione incerta. Ricarica i dati, poi verifica manualmente il registro autorevole prima di riabilitare le azioni. La plancia non può certificare questo controllo.'));
      const check = el('input'); check.type = 'checkbox';
      check.disabled = !this._review.refreshed || !this._loaded || this._busy();
      const ack = button('Riabilita dopo verifica',() => {
        if (!this._requireSession() || !check.isConnected || !check.checked || !this._review?.refreshed || this._busy()) return;
        this._review = null; this._tell('Controllo dichiarato dall’utente','La verifica esterna non è certificata dalla plancia.');
        this._render(); this._focus('load');
      },{disabled:true});
      check.addEventListener('change',() => {ack.disabled = !this._requireSession() || !check.checked || !this._review?.refreshed || this._busy();});
      append(note,append(el('label','consent'),check,el('span','','Ho verificato il registro autorevole e compreso l’esito.')),ack);
      w.append(note);
    }
    const aux = el('details','aux');
    aux.open = this._auxOpen;
    aux.addEventListener('toggle',() => {
      if (aux.isConnected) this._auxOpen = aux.open;
    });
    const extra = el('div','aux-content');
    append(aux,el('summary','',this._view === 'list' ? 'Info e demo' : 'Informazioni'),extra);
    if (this._previousDelete && this._previousDelete.status !== 'none') {
      extra.append(append(el('div','notice'),el('p','notice-title','Ultima eliminazione registrata'),
        el('p','small muted',registerText(this._previousDelete))));
    }
    if (this._loaded && !this._stale && (!this._flags.manualEnabled || !this._flags.deleteEnabled || !this._flags.readEnabled)) {
      const disabled = [];
      if (!this._flags.readEnabled) disabled.push('Lettura');
      if (!this._flags.manualEnabled) disabled.push('Invio');
      if (!this._flags.deleteEnabled) disabled.push('Eliminazione');
      extra.append(append(el('div','notice'),el('p','small muted','Funzioni non abilitate: ' + disabled.join(', ') + '.')));
    }
    if (this._view === 'list') {
      const demo = el('slot'); demo.name = 'demo'; extra.append(demo);
    }
    // The summary shares the header when space permits; expanded content
    // uses its own row. Notices and review gates remain fully visible.
    if (extra.childElementCount) header.insertBefore(aux,header.lastElementChild);
    if (this._stale) w.append(append(el('div','notice'),el('p','small','I dati precedenti sono stati invalidati. Ricarica il registro per proseguire.')));
    const layout = el('div','layout'); layout.dataset.view = this._view;
    layout.setAttribute('aria-busy',this._phase ? 'true' : 'false');
    append(layout,this._renderList(),this._renderDetail());
    w.append(layout);
  }
  _renderList() {
    const pane = el('section','pane list-pane'); pane.setAttribute('aria-label','Elenco SMS, più recenti prima');
    const head = el('div','pane-head');
    const title = el('h2','','Registro');
    const select = button(this._selecting ? 'Fine selezione' : 'Seleziona',
      () => this._toggleSelection(),{kind:'ghost',disabled:!this._canDelete(),focus:'select'});
    select.setAttribute('aria-pressed',String(this._selecting));
    append(head,append(el('div','pane-top'),title,select));
    const search = el('input'); search.type = 'search'; search.placeholder = 'Cerca SMS';
    search.value = this._queryDraft; search.dataset.focus = 'search';
    search.setAttribute('aria-label','Cerca nei messaggi caricati');
    search.disabled = !this._loaded || this._stale || !this._flags.readEnabled || this._busy() || !!this._draft;
    const clear = button('Azzera',() => {
      if (!this._requireSession() || !search.isConnected || search.disabled) return;
      this._queryDraft = ''; this._applySearch();
    },{disabled:search.disabled || (!this._query && !this._queryDraft)});
    search.addEventListener('input',() => {
      if (!this._requireSession() || !search.isConnected || search.disabled) return;
      this._queryDraft = search.value;
      clear.disabled = !this._query && !this._queryDraft;
    });
    const form = el('form','search'); form.setAttribute('role','search');
    form.addEventListener('submit',e => {e.preventDefault(); if (form.isConnected) this._applySearch();});
    append(form,search,button('Cerca',null,{type:'submit',disabled:search.disabled}),
      clear);
    head.append(form);
    const filters = el('div','filters');
    filters.setAttribute('role','group');
    filters.setAttribute('aria-label','Direzione messaggi');
    const directions = [['all','Tutti'],['incoming','Ricevuti'],['outgoing','Inviati']];
    if ([...this._messages.values()].some(m => m.direction === 'unknown')) {
      directions.push(['unknown','Ignote']); filters.classList.add('four');
    }
    for (const [key,label] of directions) {
      const b = button(label,() => {
        if (!this._requireSession() || !search.isConnected || search.disabled) return;
        this._direction = key;
        this._render();
        if (!this._requireSession()) return;
        this._announce(matchesText(this._filtered().length));
        this._focus('filter-'+key);
      },{focus:'filter-'+key,disabled:search.disabled});
      b.setAttribute('aria-pressed',String(this._direction===key));
      if (key === 'unknown') b.setAttribute('aria-label','Ignote · direzione sconosciuta');
      filters.append(b);
    }
    head.append(filters);
    const messages = this._filtered();
    if (this._loaded && !this._stale && this._flags.readEnabled) {
      head.append(el('p','muted small',(this._query || this._direction!=='all') ? plural(messages.length,'risultato','risultati') + ' su ' + this._messages.size :
        plural(this._messages.size,'messaggio','messaggi')));
    }
    pane.append(head);
    this._selectionInputs = new Map();
    if (this._selecting) {
      const hidden = [...this._selected].filter(k => !messages.some(m => m.key === k)).length;
      const controls = append(el('div','selection'),el('p','small',plural(this._selected.size,'SMS selezionato','SMS selezionati') + ' / ' + MAX_DELETE +
        (hidden ? ' · ' + hidden + ' fuori dai risultati' : '')));
      controls.append(button('Rivedi eliminazione',() => this._prepareDelete([...this._selected]),
        {disabled:!this._canDelete() || !this._selected.size,focus:'delete-selected'}));
      pane.append(controls);
    }
    const list = el('div','list');
    if (!messages.length) {
      let empty = 'Carica i messaggi per consultare il registro.';
      if (this._phase === 'load') empty = 'Caricamento dei messaggi…';
      else if (this._stale) empty = 'Registro da ricaricare.';
      else if (this._loaded && !this._flags.readEnabled) empty = 'Lettura non abilitata.';
      else if (this._loaded) empty = (this._query || this._direction!=='all') ? 'Nessun messaggio corrispondente.' : 'Nessun messaggio nel registro.';
      list.append(el('p','empty',empty));
    }
    for (const [index,m] of messages.entries()) {
      const row = el('div','message-row' + (this._activeKey === m.key ? ' active' : ''));
      if (this._selecting) {
        const checkbox = el('input'); checkbox.type = 'checkbox'; checkbox.checked = this._selected.has(m.key);
        checkbox.disabled = m.direction === 'unknown' || !this._canDelete() || (!checkbox.checked && this._selected.size >= MAX_DELETE);
        checkbox.setAttribute('aria-label',selectionLabel(m,index));
        checkbox.addEventListener('change',() => this._setSelected(m.key,checkbox.checked));
        this._selectionInputs.set(m.key,checkbox);
        row.append(append(el('label','check-target'),checkbox));
      }
      const open = button('',() => this._open(m.key),{kind:'open-message',disabled:this._busy() || !!this._draft});
      this._messageButtons.set(m.key,open);
      if (this._activeKey === m.key) open.setAttribute('aria-current','true');
      append(open,append(el('div','message-line'),el('span','peer',peer(m)),el('span','date',dateLabel(m.date))),
        el('span','direction',directionLabel(m)),el('span','snippet',m.text || '(Messaggio vuoto)'));
      row.append(open); list.append(row);
    }
    pane.append(list);
    return pane;
  }
  _renderDetail() {
    const section = el('section','pane detail-pane'); section.setAttribute('aria-label','Dettaglio SMS');
    const detail = el('div','detail');
    if (this._view !== 'list') detail.append(button('‹ Indietro',() => this._back(),
      {kind:'ghost back',disabled:this._busy(),focus:'back'}));
    if (this._view === 'compose' && this._draft) {
      const d = this._draft;
      const title = el('h2','',d.replyKey === null ? 'Nuovo SMS' : 'Rispondi');
      detail.append(title);
      const form = el('form','form');
      form.addEventListener('submit',e => {e.preventDefault(); if (form.isConnected && this._draft === d) this._prepareSend();});
      const recipient = el('input'); recipient.id = 'vz-recipient'; recipient.type = 'tel';
      recipient.inputMode = 'tel'; recipient.autocomplete = 'off'; recipient.spellcheck = false;
      recipient.value = d.recipient; recipient.required = true;
      recipient.readOnly = d.replyKey !== null; recipient.disabled = this._busy(); recipient.dataset.focus = 'recipient';
      recipient.placeholder = '+39…'; recipient.pattern = '\\+[1-9][0-9]{7,14}';
      const body = el('textarea'); body.id = 'vz-body'; body.value = d.text;
      body.required = true; body.disabled = this._busy(); body.dataset.focus = 'body'; body.rows = 5;
      const count = el('p','count',d.text.length + ' / ' + MAX_TEXT + ' caratteri');
      count.id = 'vz-count';
      const send = button('Rivedi SMS',null,{kind:'primary',type:'submit',
        disabled:!this._canSend() || !this._draftOK(),focus:'prepare-send'});
      const recipientError = el('p','field-error'); recipientError.id = 'vz-recipient-error';
      const bodyError = el('p','field-error'); bodyError.id = 'vz-body-error';
      for (const error of [recipientError,bodyError]) error.setAttribute('aria-live','polite');
      const showError = (control,node,error) => {
        control.setAttribute('aria-invalid',String(Boolean(error)));
        if (node.textContent !== error) node.textContent = error;
      };
      const validate = () => {
        const errors = this._draftErrors();
        showError(recipient,recipientError,errors.recipient);
        showError(body,bodyError,errors.body);
        count.textContent = d.text.length + ' / ' + MAX_TEXT + ' caratteri';
        send.disabled = !this._canSend() || !!errors.recipient || !!errors.body;
      };
      const update = () => {
        if (!this._requireSession() || this._busy() || this._draft !== d) return;
        d.recipient = recipient.value; d.text = body.value;
        validate();
      };
      recipient.addEventListener('input',update); body.addEventListener('input',update);
      const recipientField = field('Destinatario',recipient,d.replyKey !== null ?
        'Numero del mittente verificato nel messaggio ricevuto.' : 'Numero completo con prefisso internazionale, ad esempio +39.');
      const bodyField = field('Messaggio',body,'Massimo 70 caratteri. Emoji e simboli non supportati dal router non sono ammessi.');
      recipient.setAttribute('aria-describedby','vz-recipient-hint vz-recipient-error');
      body.setAttribute('aria-describedby','vz-body-hint vz-count vz-body-error');
      append(form,append(recipientField,recipientError),append(bodyField,count,bodyError),append(el('div','actions'),
          button('Annulla',() => this._back(),{disabled:this._busy()}),send));
      validate();
      detail.append(form);
    } else {
      const m = this._view === 'detail' ? this._messages.get(this._activeKey) : null;
      if (!m) {
        append(detail,append(el('div','empty'),el('h2','','Dettaglio messaggio'),
          el('p','small',this._loaded && !this._stale ? 'Seleziona un messaggio dal registro.' : 'Carica il registro per iniziare.')));
      } else {
        const title = el('h2','',peer(m)); title.tabIndex = -1; title.dataset.focus = 'detail-title';
        append(detail,append(el('div','detail-head'),title,el('p','muted small',directionLabel(m) + ' · ' + dateLabel(m.date))),
          this._meta([['Da',m.sender || '—'],['A',m.recipient || '—']]),el('div','message-body',m.text || '(Messaggio vuoto)'));
        const actions = el('div','actions');
        const replyOK = m.direction === 'incoming' && numberOK(m.sender);
        append(actions,button('Rispondi',() => this._compose(m.key),{kind:'primary',disabled:!this._canSend() || !replyOK}),
          button('Rivedi eliminazione',() => this._prepareDelete([m.key],'delete-one'),{disabled:m.direction === 'unknown' || !this._canDelete(),focus:'delete-one'}));
        detail.append(actions);
        if (!replyOK) detail.append(el('p','muted small','Risposta disponibile solo per SMS ricevuti da un numero internazionale (es. +39…).'));
        if (m.direction === 'unknown') detail.append(el('p','muted small','Eliminazione non disponibile: la direzione del messaggio è sconosciuta.'));
      }
    }
    section.append(detail); return section;
  }
}
if (!customElements.get('vz-sms-panel')) customElements.define('vz-sms-panel', VzSmsPanel);
