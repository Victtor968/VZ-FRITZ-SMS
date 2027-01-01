import './vz-sms-panel.js';
import {resolveLocale,translate} from './vz-sms-i18n.js';

// Adapter intentionally exposes only the predeclared admin WS contract.
class VzSmsHost extends HTMLElement {
  constructor() {
    super(); this.attachShadow({mode:'open'}); this.client = null; this.connection = null; this.principal = null;
    this.view = null; this._hass = null; this._panel = null; this.demo=null; this.demoBusy=false; this._narrow=false;this._openingPending=true;this._onVisible=()=>this._loadOnOpen();
  }
  set hass(value) {
    this._hass=value; this.lang=resolveLocale(value);
    if (!value?.user?.is_admin || typeof value.user.id!=='string' || !value.user.id || typeof value.callWS!=='function') {
      this.shadowRoot.replaceChildren(); this.view=null; this.demo=null; this.connection=null; this.principal=null; this.client=null; return;
    }
    if (!this.view || this.connection!==value.connection || this.principal!==value.user.id) {
      this.view?.remove(); this.connection=value.connection; this.principal=value.user.id;
      const connection=value.connection, principal=value.user.id;
      const call=(name,data={})=>{
        const h=this._hass;
        if(!h?.user?.is_admin || h.user.id!==principal || h.connection!==connection || this.client!==client) return Promise.reject(new Error('session_unavailable'));
        return h.callWS({type:'vz_fritz_sms/panel_'+name,...data});
      };
      const client=Object.freeze({
        load:()=>call('load'),
        prepareSend:({recipient,text,replyKey})=>call('prepare_send',{recipient,text,replyKey:replyKey??null}),
        confirmSend:({token,confirm})=>call('confirm_send',{token,confirm}),
        prepareDelete:({keys})=>call('prepare_delete',{keys}),
        confirmDelete:({token,confirm})=>call('confirm_delete',{token,confirm}),
        cancel:({token})=>call('cancel',{token}),
      });
      this.client=client;
      const element=document.createElement('vz-sms-panel');element.adapter=client;
      this.shadowRoot.replaceChildren(element);this.view=element;this.demo=null;
    }
    this.view.hass=value;this.view.panel=this._panel;this.updateMenu();this.updateDemo();this._loadOnOpen();
  }
  set panel(value){
    // HA may forward an equivalent JSON panel descriptor after the panel list
    // is hydrated. Identity alone must not abort the current in-flight read.
    if(this._panel===value)return;
    if(this._panel && value){
      try{if(JSON.stringify(this._panel)===JSON.stringify(value))return;}
      catch{} // Non-JSON descriptors cannot prove equality: invalidate.
    }
    this._panel=value;if(this.view)this.view.panel=value;this._loadOnOpen();
  }
  connectedCallback(){document.addEventListener("visibilitychange",this._onVisible);queueMicrotask(this._onVisible);}
  _loadOnOpen(){
    // One foreground read on opening this admin workspace. Never refresh on
    // an ordinary HA update, failed read, token expiry, role change or retry.
    if(!this._openingPending || !this.isConnected || !this.view?.isConnected || !this._panel || document.visibilityState!=="visible")return;
    this._openingPending=false;
    void this.view._load();
  }
  set narrow(value){this._narrow=Boolean(value);this.updateMenu();}
  updateMenu(){if(!this.view)return;let menu=this.view.querySelector('ha-menu-button');if(!menu){menu=document.createElement('ha-menu-button');menu.slot='menu';this.view.append(menu);}menu.hass=this._hass;menu.narrow=this._narrow;menu.hidden=!this._narrow;}
  _t(key){return translate(this.lang,key);}
  updateDemo(){
    const h=this._hass, entity=h?.states?.['input_boolean.vz_sms_demo_alarm'];
    if(!this.view || !entity){this.demo?.remove();this.demo=null;return;}
    if(!this.demo){
      const wrap=document.createElement('section');wrap.className='demo';wrap.slot='demo';
      // Fixed markup only, never SMS content. The demo entity is deliberately fake.
      wrap.innerHTML=`<style>
      .demo-card{box-sizing:border-box;display:grid;grid-template-columns:52px minmax(0,1fr) auto;gap:14px;align-items:center;margin:0 0 14px;padding:12px 14px;width:100%;border:1px solid var(--divider-color,#46525d);border-radius:14px;background:var(--card-background-color,#1b242c);color:var(--primary-text-color,#e8eef5);font:inherit;}
      .siren{width:48px;height:48px;border-radius:12px;display:grid;place-items:center;background:var(--secondary-background-color,#27343f);color:var(--primary-color,#9ac9f4)}.siren.active{color:var(--warning-color,#e8b477);}
      .demo-card b{display:block;font-size:1rem;margin-bottom:4px}.demo-copy{font-size:.875rem;line-height:1.4;color:var(--secondary-text-color,#adbac5);overflow-wrap:anywhere;}.demo-button{box-sizing:border-box;min-height:44px;padding:8px 14px;border:1px solid var(--divider-color,#46525d);border-radius:9px;background:var(--primary-color,#9ac9f4);color:var(--text-primary-color,#0c1820);font:inherit;font-weight:600;cursor:pointer;}.demo-button[aria-checked=true]{background:var(--secondary-background-color,#27343f);color:var(--primary-text-color,#e8eef5)}.demo-button:disabled{opacity:.55;cursor:not-allowed}.demo-button:focus-visible{outline:2px solid var(--primary-color,#9ac9f4);outline-offset:3px}
      .demo-status:empty{display:none}.demo-status{grid-column:2/-1;font-size:.85rem;line-height:1.35;color:var(--secondary-text-color,#adbac5);min-height:1.15em;}
      @media(max-width:550px){.demo-card{grid-template-columns:48px minmax(0,1fr);margin:0 0 14px;width:100%;gap:10px;padding:12px}.demo-button,.demo-status{grid-column:1/-1}.demo-button{width:100%}.demo-status{margin:0}}
      </style><div class="demo-card"><div class="siren" aria-hidden="true"><svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M5 18h14v3H5zM7 18v-6a5 5 0 0 1 10 0v6M12 2v3M3 8l2 2M21 8l-2 2M12 9a3 3 0 0 0-3 3"/></svg></div><div><b></b><div class="demo-copy"></div></div><button class="demo-button" type="button" role="switch" aria-checked="false"></button><div class="demo-status" role="status" aria-live="polite"></div></div>`;
      this.demo=wrap;this.view.append(wrap);wrap.querySelector('button').addEventListener('click',()=>{if(wrap===this.demo && wrap.isConnected)this.toggleDemo();});
    }
    const t=key=>this._t(key);
    this.demo.lang=this.lang;
    this.demo.setAttribute('aria-label',t('demo_label'));
    this.demo.querySelector('b').textContent=t('demo_title');
    this.demo.querySelector('.demo-copy').textContent=t('demo_copy');
    const status=this.demo.querySelector('.demo-status');
    if(status.dataset.code){
      const text=t(status.dataset.code);
      if(status.textContent!==text)status.textContent=text;
    }
    const on=entity.state==='on',button=this.demo.querySelector('button');this.demo.querySelector('.siren').classList.toggle('active',on);button.setAttribute('aria-checked',String(on));button.textContent=on?t('demo_off'):t('demo_on');button.disabled=this.demoBusy||!['on','off'].includes(entity.state);
  }
  async toggleDemo(){
    const h=this._hass,entity=h?.states?.['input_boolean.vz_sms_demo_alarm'];if(this.demoBusy||!h?.user?.is_admin||!['on','off'].includes(entity?.state))return;
    const status=this.demo.querySelector('.demo-status'),next=entity.state==='off';this.demoBusy=true;this.updateDemo();status.dataset.code='demo_busy';status.textContent=this._t(status.dataset.code);
    try{await h.callService('input_boolean',next?'turn_on':'turn_off',{}, {entity_id:'input_boolean.vz_sms_demo_alarm'});status.dataset.code=next?'demo_on_done':'demo_off_done';}
    catch{status.dataset.code='demo_failed';}finally{this.demoBusy=false;this.updateDemo();}
  }
  disconnectedCallback(){document.removeEventListener("visibilitychange",this._onVisible);this._openingPending=true;this.shadowRoot.replaceChildren();this.view=null;this.demo=null;this.client=null;this.connection=null;this.principal=null;this._hass=null;}
}
if(!customElements.get('vz-sms-host')) customElements.define('vz-sms-host',VzSmsHost);
