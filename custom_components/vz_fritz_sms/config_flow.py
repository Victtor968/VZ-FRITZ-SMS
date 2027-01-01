"""Guided setup and safe, editable preferences for VZ FRITZ SMS."""
from __future__ import annotations
from datetime import datetime

import base64
import unicodedata
import re
import ssl
import secrets

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_TARGET, CONF_TOKEN, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import BooleanSelector, TextSelector, TextSelectorConfig, TextSelectorType, SelectSelector, SelectSelectorConfig, SelectSelectorMode

from . import create_client, settings, _state
from .budget import QUOTA_PROFILES
from .const import CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_ENABLE_DELETE, CONF_ENABLE_MANUAL_SEND, CONF_FINGERPRINT, CONF_VERIFIED_SEND, DOMAIN, CONF_QUOTA_PROFILE, CONF_POLL_INTERVAL, POLL_INTERVALS
from .router import RouterError, RouterAuthError, SendPreflightError, PREFLIGHT_REASONS, SendUncertain, SendUncertainAuth, JournalCapacityError, validate_host,validate_pin, validate_target, validate_message, deletion_index, deletion_selection, MAX_DELETE_BATCH
import hashlib

class StrictBooleanSelector(BooleanSelector):
    """Keep the native switch, reject coercion of strings and numeric values."""
    def __call__(self,data):
        if type(data) is not bool:
            raise vol.Invalid('Expected boolean')
        return data

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
CERTIFICATE = TextSelector(TextSelectorConfig(multiline=True))
PHONE = TextSelector(TextSelectorConfig(type=TextSelectorType.TEL))


def normalize_certificate(value: str) -> str:
    """Accept only a single public PEM certificate or explicit SHA-256 pin."""
    if not isinstance(value, str) or len(value) > 16000:
        raise RouterError("Certificato non valido")
    value = value.strip()
    if value.startswith("-----BEGIN CERTIFICATE-----"):
        if not re.fullmatch(r"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----", value):
            raise RouterError("Incollare solo un certificato pubblico PEM")
        try:
            der = ssl.PEM_cert_to_DER_cert(value)
            # Validate the actual X.509 structure, not merely base64 framing.
            ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=value)
            return hashlib.sha256(der).hexdigest()
        except (ValueError,TypeError,ssl.SSLError):
            raise RouterError("Certificato pubblico non valido") from None
    return validate_pin(value).hex()


def not_started_key(prefix: str, err: SendPreflightError) -> str:
    """Translation key from a fixed local category, never from exception text."""
    return f"{prefix}_{err.reason}" if isinstance(err.reason, str) and err.reason in PREFLIGHT_REASONS and err.reason != "other" else prefix


def router_schema(host="192.168.178.1", pin=""):
    return vol.Schema({vol.Required(CONF_HOST, default=host): str, vol.Required(CONF_FINGERPRINT, default=pin): CERTIFICATE})


def credentials_schema(username=""):
    return vol.Schema({vol.Required(CONF_USERNAME, default=username): str, vol.Required(CONF_PASSWORD): SECRET, vol.Required(CONF_TOKEN): SECRET})


def features_schema(read=False, send=False):
    return vol.Schema({vol.Required(CONF_ENABLE_READ, default=read): StrictBooleanSelector(), vol.Required(CONF_ENABLE_SEND, default=send): StrictBooleanSelector()})


def recipient_schema(target=""):
    return vol.Schema({vol.Required(CONF_TARGET, default=target): PHONE})


class VZFritzSMSFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _pending: dict

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return VZFritzSMSOptions()

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is None:
            await self.async_set_unique_id("single-router")
        self._pending = {}
        return await self._router_step("user", user_input)

    @staticmethod
    def _entry_snapshot(entry):
        return (entry,entry.data,entry.options,entry.modified_at)

    def _entry_current(self,entry):
        old=getattr(self,'_original_entry',None)
        return old is not None and self.hass.config_entries.async_get_entry(entry.entry_id) is entry and all(a is b for a,b in zip(old[:3],self._entry_snapshot(entry)[:3])) and old[3]==entry.modified_at

    async def async_step_reconfigure(self, user_input=None):
        existing=self._get_reconfigure_entry()
        if user_input is None:self._original_entry=self._entry_snapshot(existing)
        elif not self._entry_current(existing):return self.async_abort(reason="configuration_changed")
        self._pending = {}
        return await self._router_step("reconfigure", user_input)

    async def async_step_reauth(self, entry_data):
        existing=self._get_reauth_entry()
        self._original_entry=self._entry_snapshot(existing)
        self._pending={CONF_HOST:existing.data[CONF_HOST],CONF_FINGERPRINT:existing.data[CONF_FINGERPRINT]}
        return await self.async_step_credentials()

    async def _router_step(self, step_id, user_input):
        errors = {}
        existing = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        host = existing.data[CONF_HOST] if existing else "192.168.178.1"
        pin = existing.data[CONF_FINGERPRINT] if existing else ""
        if user_input is not None:
            host = user_input[CONF_HOST]
            try:
                host = validate_host(host)
            except RouterError:
                errors[CONF_HOST] = "invalid_host"
            try:
                pin = normalize_certificate(user_input[CONF_FINGERPRINT])
            except RouterError:
                # Never echo pasted input, which could contain a private key by mistake.
                pin = ""
                errors[CONF_FINGERPRINT] = "invalid_certificate"
            if existing and host != existing.data[CONF_HOST] and pin != existing.data[CONF_FINGERPRINT]:
                errors[CONF_HOST] = "same_router"
            if not errors:
                if not existing:
                    self._abort_if_unique_id_configured()
                    if self._async_current_entries():
                        return self.async_abort(reason="already_configured")
                self._pending = {CONF_HOST:host,CONF_FINGERPRINT:pin}
                return await self.async_step_credentials()
        return self.async_show_form(step_id=step_id, data_schema=router_schema(host,pin), errors=errors)

    async def async_step_credentials(self, user_input=None):
        errors = {}
        existing = self._get_reconfigure_entry() if self.source == "reconfigure" else (self._get_reauth_entry() if self.source == "reauth" else None)
        if existing and not self._entry_current(existing):return self.async_abort(reason="configuration_changed")
        username = existing.data[CONF_USERNAME] if existing else ""
        if user_input is not None:
            username = user_input[CONF_USERNAME]
            secret = user_input[CONF_TOKEN].replace(" ", "").upper()
            if not username.strip() or not user_input[CONF_PASSWORD]:
                errors["base"] = "missing_credentials"
            try:
                if not re.fullmatch(r"[A-Z2-7]{16,128}", secret):
                    raise ValueError
                base64.b32decode(secret + "=" * ((-len(secret)) % 8))
            except (ValueError,TypeError):
                errors[CONF_TOKEN] = "invalid_token"
            if not errors:
                data = {**self._pending,CONF_USERNAME:username,CONF_PASSWORD:user_input[CONF_PASSWORD],CONF_TOKEN:secret}
                state = _state(self.hass)
                if not existing and state.get("login_confirmation_required") and self._async_current_entries():
                    return self.async_abort(reason="already_configured")
                try:
                    await create_client(self.hass,data).check()  # No SMS request.
                except RouterError:
                    errors["base"] = "cannot_connect"
                else:
                    if existing:
                        if not self._entry_current(existing):return self.async_abort(reason="configuration_changed")
                        _state(self.hass).pop("login_confirmation_required", None)
                        return self.async_update_reload_and_abort(existing,data_updates=data,options={**existing.options,CONF_VERIFIED_SEND:False,CONF_ENABLE_DELETE:False,CONF_ENABLE_MANUAL_SEND:False})
                    if state.get("login_confirmation_required"):
                        if self._async_current_entries():
                            return self.async_abort(reason="already_configured")
                        state.pop("login_confirmation_required", None)
                    self._pending = data
                    return await self.async_step_features()
        # Never suggest password or TOTP secret on retry.
        return self.async_show_form(step_id="credentials",data_schema=credentials_schema(username),errors=errors)

    async def async_step_features(self, user_input=None):
        if user_input is not None:
            self._pending.update({CONF_ENABLE_READ:bool(user_input[CONF_ENABLE_READ]),CONF_ENABLE_SEND:bool(user_input[CONF_ENABLE_SEND])})
            if self._pending[CONF_ENABLE_SEND]:
                return await self.async_step_recipient()
            return self.async_create_entry(title="FRITZ!Box SMS",data={**self._pending,CONF_TARGET:"",CONF_VERIFIED_SEND:False})
        return self.async_show_form(step_id="features",data_schema=features_schema())

    async def async_step_recipient(self,user_input=None):
        errors={}; target=""
        if user_input is not None:
            target=user_input[CONF_TARGET]
            try:
                validate_target(target)
            except RouterError:
                errors[CONF_TARGET]="invalid_recipient"
            else:
                return self.async_create_entry(title="FRITZ!Box SMS",data={**self._pending,CONF_TARGET:target,CONF_VERIFIED_SEND:False})
        return self.async_show_form(step_id="recipient",data_schema=recipient_schema(target),errors=errors)


# Native text selectors accept plain text only. Symbols are stable data markers;
# the native step description supplies their legend in the viewer's HA language.
SEND_OUTCOME_SYMBOLS = {"none": "—", "not_started": "×", "uncertain": "⚠", "router_accepted": "✓"}
DELETE_OUTCOME_SYMBOLS = {
    "none": "—", "changed": "↻", "partial": "◐", "unavailable": "×",
    "uncertain": "⚠", "confirmed": "✓",
}


def format_journal(messages: list[dict]) -> str:
    """Plain data with a localized legend in the HA form, independent of server language."""
    if not messages:return "∅"
    directions={"incoming":"↓", "outgoing":"↑", "unknown":"?"}
    def clean(value):
        return "".join(c if c in "\n\t" or unicodedata.category(c) not in {"Cc","Cf","Cs"} else "�" for c in str(value))
    def first(item,keys,single=False):
        val=next((clean(item[k]) for k in keys if item.get(k) is not None and item[k]!=""),"")
        return " ".join(val.split()) if single else val
    parts=[]
    for number,item in enumerate(messages,1):
        direction=directions[item.get("direction","unknown")]
        date=first(item,("date","timestamp"),True);time=first(item,("time",),True);sender=first(item,("sender","from"),True);recipient=first(item,("recipient","receiver","to"),True)
        if 'T' in date:
            try:
                parsed=datetime.fromisoformat(date)
                date=parsed.strftime('%Y-%m-%d %H:%M')
                time=''
            except ValueError:
                pass  # Keep unknown router date format verbatim, not guessed.
        generic=first(item,("number","phoneNumber"),True);text=first(item,("message","text","body","content"))
        lines=[f"{number}. {direction}"+(f" · {date} {time}".rstrip() if date or time else "")]
        if sender:lines.append("← "+sender)
        if recipient:lines.append("→ "+recipient)
        if generic and generic not in (sender,recipient):lines.append("# "+generic)
        lines.append("\n".join("  "+line for line in text.split("\n")) if text else "∅");parts.append("\n".join(lines))
    return "\n\n".join(parts)


class VZFritzSMSOptions(config_entries.OptionsFlow):
    """Change only capabilities and fixed destination; credentials stay untouched."""
    @staticmethod
    def _same_snapshot(old,new):
        return old is not None and all(a is b for a,b in zip(old[:3],new[:3])) and old[3]==new[3]

    async def async_step_init(self, user_input=None):
        # The Core options HTTP endpoint verifies administrator authorization.
        # No script or automation action can invoke these operations.
        return self.async_show_menu(step_id="init",menu_options=["settings","journal","management","verify"])

    async def async_step_journal(self,user_input=None):
        if user_input is not None:
            return self.async_abort(reason="journal_closed")
        runtime=getattr(self.config_entry,'runtime_data',None)
        try:
            if runtime is None:
                raise RouterError("Router non disponibile")
            messages=await runtime.read_journal()
            runtime.guard("read")
        except RouterAuthError:
            if runtime is not None:runtime.invalidate_auth(self.hass)
            return self.async_abort(reason="journal_unavailable")
        except JournalCapacityError:
            return self.async_abort(reason="journal_capacity_exceeded")
        except (RouterError,AttributeError):
            return self.async_abort(reason="journal_unavailable")
        # Render as plain textarea text, never as Markdown/HTML and never save it.
        text=format_journal(messages)
        return self.async_show_form(step_id="journal",data_schema=vol.Schema({
            vol.Optional("journal",default=text):TextSelector(TextSelectorConfig(multiline=True))
        }),last_step=False)

    async def async_step_management(self,user_input=None):
        return self.async_show_menu(step_id="management",menu_options=["received","sent","other","compose","reply_select","delete_select","delete_status"])

    async def _filtered_journal(self,step_id,direction,user_input):
        if user_input is not None:
            return self.async_abort(reason="journal_closed")
        runtime=getattr(self.config_entry,'runtime_data',None)
        try:
            if runtime is None:
                raise RouterError("Router non disponibile")
            messages=await runtime.read_journal()
            runtime.guard("read")
        except RouterAuthError:
            if runtime is not None: runtime.invalidate_auth(self.hass)
            return self.async_abort(reason="journal_unavailable")
        except JournalCapacityError:
            return self.async_abort(reason="journal_capacity_exceeded")
        except (RouterError,AttributeError):
            return self.async_abort(reason="journal_unavailable")
        text=format_journal([m for m in messages if m.get("direction")==direction])
        return self.async_show_form(step_id=step_id,data_schema=vol.Schema({
            vol.Optional("journal",default=text):TextSelector(TextSelectorConfig(multiline=True))
        }),last_step=False)

    async def async_step_received(self,user_input=None):
        return await self._filtered_journal("received","incoming",user_input)

    async def async_step_sent(self,user_input=None):
        return await self._filtered_journal("sent","outgoing",user_input)

    async def async_step_other(self,user_input=None):
        return await self._filtered_journal("other","unknown",user_input)

    async def async_step_delete_status(self,user_input=None):
        # Admin-only OptionsFlow, accessible without router or enabled delete.
        try:status=await _state(self.hass)["delete_ledger"].status()
        except RouterError:return self.async_abort(reason="delete_status_store_error")
        return self.async_abort(reason="delete_status_"+status["status"],description_placeholders={k:str(status[k]) for k in ("confirmed","uncertain","remaining")})

    def _delete_config_snapshot(self):
        return (getattr(self.config_entry,'runtime_data',None),self.config_entry.data,self.config_entry.options,self.config_entry.modified_at)

    async def async_step_delete_select(self,user_input=None):
        runtime=getattr(self.config_entry,'runtime_data',None)
        if user_input is None:
            try:
                if runtime is None:
                    raise RouterError("Router non disponibile")
                runtime.guard("delete")
                previous=await runtime.deletion_status()
                messages=await runtime.read_journal(full_snapshot=True)
                self._delete_previous=await runtime.deletion_status()
                if previous!=self._delete_previous:return self.async_abort(reason="configuration_changed")
                runtime.guard("delete")
                deletion_index(messages)
            except JournalCapacityError:
                return self.async_abort(reason="journal_capacity_exceeded")
            except RouterError:
                return self.async_abort(reason="delete_unavailable")
            # Full journal stays in this ephemeral flow. Selector values are random
            # opaque tokens, never untrusted message text nor raw router IDs.
            self._delete_snapshot=self._delete_config_snapshot()
            self._delete_messages=messages
            self._delete_choices={}
            self._delete_consumed=False
            self._delete_selected=[]
            for index,item in enumerate(messages,1):
                if item.get("direction") not in ("incoming","outgoing"):
                    continue
                token=secrets.token_urlsafe(24)
                label=" ".join(format_journal([item]).split())
                self._delete_choices[token]=(item["uid"],f"{index}. "+label.partition(". ")[2][:180])
        elif not self._same_snapshot(getattr(self,"_delete_snapshot",None),self._delete_config_snapshot()) or getattr(self,"_delete_consumed",True):
            return self.async_abort(reason="configuration_changed")
        if not self._delete_choices:
            return self.async_abort(reason="nothing_to_delete")
        errors={}
        if user_input is not None:
            try:
                selected=user_input.get("selection")
                if not isinstance(selected,list) or not 1<=len(selected)<=MAX_DELETE_BATCH or any(type(x) is not str or x not in self._delete_choices for x in selected) or len(set(selected))!=len(selected):
                    raise RouterError("Selezione non valida")
                self._delete_selected=[self._delete_choices[x][0] for x in selected]
                deletion_selection(self._delete_messages,self._delete_selected)
                return await self.async_step_delete_confirm()
            except RouterError:
                errors["selection"]="invalid_selection"
        options=[{"value":key,"label":label} for key,(_,label) in self._delete_choices.items()]
        schema=vol.Schema({vol.Required("selection"):SelectSelector(SelectSelectorConfig(options=options,multiple=True,mode=SelectSelectorMode.LIST))})
        return self.async_show_form(step_id="delete_select",data_schema=schema,errors=errors,last_step=False)

    async def async_step_delete_confirm_uncertain(self,user_input=None):
        return await self.async_step_delete_confirm(user_input)

    async def async_step_delete_confirm(self,user_input=None):
        if not self._same_snapshot(getattr(self,"_delete_snapshot",None),self._delete_config_snapshot()) or getattr(self,"_delete_consumed",True) or not getattr(self,"_delete_selected",[]):
            return self.async_abort(reason="configuration_changed")
        runtime=getattr(self.config_entry,'runtime_data',None)
        selected=set(self._delete_selected)
        text=format_journal([m for m in self._delete_messages if m["uid"] in selected])
        errors={}
        if user_input is not None:
            if user_input.get("review") != text:
                errors["review"]="preview_changed"
            elif user_input.get("confirm") is not True:
                errors["confirm"]="delete_confirmation_required"
            else:
                self._delete_consumed=True
                try:
                    runtime.guard("delete")
                    outcome=await runtime.delete_selected(self._delete_messages,self._delete_selected,self._delete_previous)
                except (RouterError,AttributeError):
                    return self.async_abort(reason="delete_unavailable")
                finally:
                    self._delete_messages=[]
                    self._delete_choices={}
                    self._delete_selected=[]
                return self.async_abort(reason="delete_result_"+outcome["status"],description_placeholders={k:str(outcome[k]) for k in ("confirmed","uncertain","remaining")})
        schema=vol.Schema({vol.Required("review",description={"suggested_value":text}):TextSelector(TextSelectorConfig(multiline=True)),vol.Required("confirm",default=False):StrictBooleanSelector()})
        previous=self._delete_previous
        prior = DELETE_OUTCOME_SYMBOLS[previous["status"]]
        return self.async_show_form(step_id="delete_confirm_uncertain" if previous["status"] == "uncertain" else "delete_confirm",data_schema=schema,errors=errors,description_placeholders={
            "count":str(len(selected)), "previous":prior,
            **{key:str(previous[key]) for key in ("confirmed","uncertain","remaining")},
        },last_step=False)

    async def _prepare_manual(self,runtime):
        runtime.guard("manual")
        previous=await runtime.budget.status()
        runtime.guard("manual")
        self._manual_snapshot=self._delete_config_snapshot()
        self._manual_previous=(previous["attempt_id"],previous["review_outcome"])
        self._manual_consumed=False
        self._manual_reply=None
        self._manual_target=""
        self._manual_message=""

    async def async_step_compose(self,user_input=None):
        runtime=getattr(self.config_entry,'runtime_data',None)
        if user_input is None:
            try: await self._prepare_manual(runtime)
            except (RouterError,AttributeError):return self.async_abort(reason="manual_unavailable")
        return await self._manual_form("compose",user_input)

    async def async_step_reply_select(self,user_input=None):
        runtime=getattr(self.config_entry,'runtime_data',None)
        if user_input is None:
            try:
                await self._prepare_manual(runtime)
                messages=await runtime.read_journal(full_snapshot=True)
                runtime.guard("manual")
                index=deletion_index(messages)
            except JournalCapacityError:return self.async_abort(reason="journal_capacity_exceeded")
            except (RouterError,AttributeError):return self.async_abort(reason="manual_unavailable")
            self._reply_choices={}
            for n,m in enumerate(messages,1):
                if m.get("direction")!="incoming":continue
                try:number=validate_target(m.get("sender"))
                except RouterError:continue # no guessing or short-code sends
                key=secrets.token_urlsafe(24)
                label=" ".join(format_journal([m]).split()).partition(". ")[2][:160]
                self._reply_choices[key]=(number,(m["uid"],index[m["uid"]]),f"{n}. {label}")
        elif not self._same_snapshot(getattr(self,"_manual_snapshot",None),self._delete_config_snapshot()) or getattr(self,"_manual_consumed",True):
            return self.async_abort(reason="configuration_changed")
        if not getattr(self,"_reply_choices",None):return self.async_abort(reason="nothing_to_reply")
        errors={}
        if user_input is not None:
            choice=user_input.get("reply")
            if type(choice) is str and choice in self._reply_choices:
                self._manual_target,self._manual_reply,_=self._reply_choices[choice]
                self._reply_choices={}
                return await self.async_step_reply_compose()
            errors["reply"]="invalid_selection"
        options=[{"value":key,"label":x[2]} for key,x in self._reply_choices.items()]
        return self.async_show_form(step_id="reply_select",data_schema=vol.Schema({vol.Required("reply"):SelectSelector(SelectSelectorConfig(options=options,mode=SelectSelectorMode.LIST))}),errors=errors,last_step=False)

    async def async_step_reply_compose(self,user_input=None):
        if not getattr(self,"_manual_reply",None):return self.async_abort(reason="configuration_changed")
        return await self._manual_form("reply_compose",user_input)

    async def _manual_form(self,step_id,user_input):
        if not self._same_snapshot(getattr(self,"_manual_snapshot",None),self._delete_config_snapshot()) or getattr(self,"_manual_consumed",True):
            return self.async_abort(reason="configuration_changed")
        errors={}
        if user_input is not None:
            try:
                target=self._manual_target if self._manual_reply else validate_target(user_input.get("recipient"))
                message=user_input.get("message")
                validate_message(message)
                self._manual_target=target;self._manual_message=message
                return await self.async_step_manual_confirm()
            except RouterError:
                errors["base"]="manual_invalid"
        schema={vol.Required("message",default=user_input.get("message","") if user_input else ""):TextSelector(TextSelectorConfig(multiline=True))}
        if not self._manual_reply:schema={vol.Required("recipient",default=user_input.get("recipient","") if user_input else ""):PHONE,**schema}
        return self.async_show_form(step_id=step_id,data_schema=vol.Schema(schema),errors=errors,description_placeholders={"recipient":self._manual_target},last_step=False)

    async def async_step_manual_confirm_uncertain(self,user_input=None):
        return await self.async_step_manual_confirm(user_input)

    async def async_step_manual_confirm(self,user_input=None):
        if not self._same_snapshot(getattr(self,"_manual_snapshot",None),self._delete_config_snapshot()) or getattr(self,"_manual_consumed",True) or not getattr(self,"_manual_message",""):
            return self.async_abort(reason="configuration_changed")
        errors={}
        if user_input is not None:
            if user_input.get("review") != self._manual_message:
                errors["review"]="preview_changed"
            elif user_input.get("confirm") is not True:errors["confirm"]="manual_confirmation_required"
            else:
                self._manual_consumed=True
                runtime=getattr(self.config_entry,"runtime_data",None)
                try:
                    runtime.guard("manual")
                    await runtime.send_manual(self._manual_target,self._manual_message,self._manual_previous,self._manual_reply)
                except SendUncertain:
                    return self.async_abort(reason="manual_uncertain")
                except RouterAuthError:
                    return self.async_abort(reason="manual_not_started_auth")
                except SendPreflightError as err:
                    reason=not_started_key("manual_not_started",err)
                    if err.reason == "quota":
                        return self.async_abort(reason=reason,description_placeholders={"wait_seconds":str(err.wait_seconds) if err.wait_seconds is not None else "—"})
                    return self.async_abort(reason=reason)
                except (RouterError,AttributeError):
                    return self.async_abort(reason="manual_not_started")
                finally:
                    self._manual_target="";self._manual_message="";self._manual_reply=None
                return self.async_abort(reason="manual_accepted")
        prior=self._manual_previous[1]
        schema=vol.Schema({vol.Required("review",description={"suggested_value":self._manual_message}):TextSelector(TextSelectorConfig(multiline=True)),vol.Required("confirm",default=False):StrictBooleanSelector()})
        return self.async_show_form(step_id="manual_confirm_uncertain" if prior == "uncertain" else "manual_confirm",data_schema=schema,errors=errors,description_placeholders={"recipient":self._manual_target,"previous":SEND_OUTCOME_SYMBOLS.get(prior,"⚠")},last_step=False)

    def _verify_wait_menu(self, hold: int):
        """A planned safety wait is not a failed send or consent opportunity."""
        self._verify_consumed = True
        return self.async_show_menu(step_id="verify_wait", menu_options=["init"],
                                    description_placeholders={"wait_minutes": str(max(1, (hold + 59) // 60))})

    async def async_step_verify_wait(self, user_input=None):
        return await self.async_step_verify()

    async def async_step_verify_uncertain(self,user_input=None):
        return await self.async_step_verify(user_input)

    async def async_step_verify(self,user_input=None):
        runtime=getattr(self.config_entry,'runtime_data',None)
        snapshot=(runtime,self.config_entry.data,self.config_entry.options,self.config_entry.modified_at)
        old=settings(self.config_entry)
        if not old.get(CONF_ENABLE_SEND):return self.async_abort(reason="sending_disabled")
        if old.get(CONF_VERIFIED_SEND):return self.async_abort(reason="already_verified")
        if runtime is None:
            return self.async_abort(reason="quota_unavailable" if user_input is None else "configuration_changed")
        if user_input is None:
            try:
                runtime.guard('test')
                previous=await runtime.budget.status()
                hold=await runtime.clock_hold_seconds()
                runtime.guard('test')
            except RouterError:
                return self.async_abort(reason='quota_unavailable')
            self._verify_snapshot=snapshot
            if hold:
                return self._verify_wait_menu(hold)
            self._verify_previous=(previous['attempt_id'],previous['review_outcome'])
            self._verify_consumed=False
        elif not self._same_snapshot(getattr(self,"_verify_snapshot",None),snapshot):
            return self.async_abort(reason="configuration_changed")
        elif getattr(self,'_verify_consumed',True):
            return self.async_abort(reason='test_reopen')
        outcome=self._verify_previous[1]
        # The localized step explains each durable outcome symbol before consent.
        hints={'recipient':old.get(CONF_TARGET,''),'previous':SEND_OUTCOME_SYMBOLS.get(outcome,"⚠")}
        errors={}
        if user_input is not None:
            if user_input.get("confirm") is not True:errors["confirm"]="confirmation_required"
            else:
                # Consume the form synchronously before any await. The durable
                # reservation also compares the exact previous outcome inside
                # its transaction, rejecting other stale/concurrent forms.
                self._verify_consumed=True
                try:
                    await runtime.send_sms("VZ FRITZ SMS: test autorizzato",test=True,expected_previous=self._verify_previous)
                    runtime.guard("test")
                except SendUncertain as err:
                    if isinstance(err,SendUncertainAuth):
                        runtime.invalidate_auth(self.hass)
                    errors["base"]="test_incomplete"
                except RouterAuthError:
                    # Only raised before the first send POST; later it is SendUncertainAuth.
                    runtime.invalidate_auth(self.hass)
                    errors["base"]="test_not_started_auth"
                except SendPreflightError as err:
                    if err.reason == "clock_hold":
                        try:
                            runtime.guard("test")
                            hold=await runtime.clock_hold_seconds()
                            runtime.guard("test")
                        except RouterError:
                            return self.async_abort(reason="quota_unavailable")
                        return self._verify_wait_menu(hold)
                    errors["base"]=not_started_key("test_not_started",err)
                    if err.reason == "quota":
                        hints["wait_seconds"] = str(err.wait_seconds) if err.wait_seconds is not None else "—"
                except (RouterError,AttributeError):
                    # Unproven, including revocation after acceptance: stay conservative.
                    errors["base"]="test_incomplete"
                else:
                    return self.async_create_entry(title="",data={**self.config_entry.options,CONF_VERIFIED_SEND:True})
        return self.async_show_form(step_id="verify_uncertain" if outcome == "uncertain" else "verify",data_schema=vol.Schema({vol.Required("confirm",default=False):StrictBooleanSelector()}),errors=errors,description_placeholders=hints)

    async def async_step_settings(self,user_input=None):
        snapshot=(getattr(self.config_entry,"runtime_data",None),self.config_entry.data,self.config_entry.options,self.config_entry.modified_at)
        if user_input is None:self._settings_snapshot=snapshot
        elif not self._same_snapshot(getattr(self,"_settings_snapshot",None),snapshot):return self.async_abort(reason="configuration_changed")
        old=settings(self.config_entry)
        errors={}
        profile=old.get(CONF_QUOTA_PROFILE,"prudente")
        interval=old.get(CONF_POLL_INTERVAL,"off")
        read=old.get(CONF_ENABLE_READ,False); send=old.get(CONF_ENABLE_SEND,False); delete=old.get(CONF_ENABLE_DELETE,False); manual=old.get(CONF_ENABLE_MANUAL_SEND,False); target=old.get(CONF_TARGET,"")
        if user_input is not None:
            read=bool(user_input[CONF_ENABLE_READ]); send=bool(user_input[CONF_ENABLE_SEND]); delete=user_input.get(CONF_ENABLE_DELETE,False) is True and read; manual=user_input.get(CONF_ENABLE_MANUAL_SEND,False) is True and send; target=user_input.get(CONF_TARGET,old.get(CONF_TARGET,""))
            profile=user_input.get(CONF_QUOTA_PROFILE,profile)
            interval=user_input.get(CONF_POLL_INTERVAL,interval if read else "off")
            if interval not in POLL_INTERVALS or (interval!="off" and not read):
                errors[CONF_POLL_INTERVAL]="invalid_poll_interval"
            if not isinstance(profile,str) or profile not in QUOTA_PROFILES:
                errors[CONF_QUOTA_PROFILE]="invalid_quota_profile"
            try:
                if send or target:
                    validate_target(target)
            except RouterError:
                errors[CONF_TARGET]="invalid_recipient"
            if not errors:
                return self.async_create_entry(title="",data={CONF_QUOTA_PROFILE:profile,CONF_POLL_INTERVAL:interval,CONF_ENABLE_READ:read,CONF_ENABLE_SEND:send,CONF_ENABLE_DELETE:delete,CONF_ENABLE_MANUAL_SEND:manual,CONF_TARGET:target,CONF_VERIFIED_SEND:bool(send and old.get(CONF_ENABLE_SEND) and old.get(CONF_VERIFIED_SEND) and target==old.get(CONF_TARGET))})
        schema=vol.Schema({vol.Optional(CONF_POLL_INTERVAL,default=interval if interval in POLL_INTERVALS else "off"):SelectSelector(SelectSelectorConfig(options=list(POLL_INTERVALS),translation_key="poll_interval",mode=SelectSelectorMode.LIST)),vol.Required(CONF_ENABLE_READ,default=read):StrictBooleanSelector(),vol.Required(CONF_ENABLE_SEND,default=send):StrictBooleanSelector(),vol.Optional(CONF_ENABLE_DELETE,default=delete):StrictBooleanSelector(),vol.Optional(CONF_ENABLE_MANUAL_SEND,default=manual):StrictBooleanSelector(),vol.Optional(CONF_TARGET,default=target):PHONE,vol.Optional(CONF_QUOTA_PROFILE,default=profile if isinstance(profile,str) and profile in QUOTA_PROFILES else "prudente"):SelectSelector(SelectSelectorConfig(options=list(QUOTA_PROFILES),translation_key="quota_profile",mode=SelectSelectorMode.LIST))})
        return self.async_show_form(step_id="settings",data_schema=schema,errors=errors)
