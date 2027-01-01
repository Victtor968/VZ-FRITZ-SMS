"""Offline catalog and install inventory gate (standard library only)."""
from pathlib import Path
from string import Formatter
import json
import re

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/vz_fritz_sms"
FILES = (
    "__init__.py", "brand/icon.png", "brand/icon@2x.png", "budget.py", "config_flow.py",
    "const.py", "diagnostics.py", "frontend/vz-sms-host.js", "frontend/vz-sms-i18n.js",
    "frontend/vz-sms-panel.js", "manifest.json", "notify.py", "panel_api.py",
    "panel_host.py", "polling.py", "router.py", "services.yaml", "strings.json",
    "translations/en.json", "translations/it.json",
)


def flatten(value, prefix=""):
    if isinstance(value, dict):
        return {key: text for name, child in value.items()
                for key, text in flatten(child, f"{prefix}.{name}" if prefix else name).items()}
    assert isinstance(value, str) and value.strip(), prefix
    return {prefix: value}


def parity(en, it):
    assert set(en) == set(it), "Native translation key mismatch"
    for key in en:
        fields = lambda value: sorted(field for _, field, _, _ in Formatter().parse(value)
                                      if field is not None)
        assert fields(en[key]) == fields(it[key]), key
        for catalog in (en, it):
            for reference in re.findall(r"%key:([^%]+)%", catalog[key]):
                prefix = "component::vz_fritz_sms::"
                assert reference.startswith(prefix), (key, reference)
                target = reference.removeprefix(prefix).replace("::", ".")
                assert target in catalog and "%key:" not in catalog[target], (key, reference)
            assert catalog[key].count("%key:") == len(re.findall(r"%key:([^%]+)%", catalog[key])), key


def inventory(root):
    assert all((root / name).is_file() for name in FILES), "Incomplete component inventory"


def main():
    inventory(COMPONENT)
    source = (COMPONENT / "strings.json").read_bytes()
    assert source == (COMPONENT / "translations/en.json").read_bytes()
    en, it = (flatten(json.loads((COMPONENT / "translations" / f"{language}.json").read_text()))
              for language in ("en", "it"))
    parity(en, it)
    for candidate in ({**it, "invalid.key": "Extra"}, {**it, "config.step.user.title": "{invalid}"},
                      {**it, "config.step.user.title": "%key:component::vz_fritz_sms::missing%"}):
        try:
            parity(en, candidate)
        except AssertionError:
            pass
        else:
            raise AssertionError("Native catalog negative control accepted")
    print(f"Native i18n: {len(en)} keys per locale; {len(FILES)} component files; negative controls PASS")


if __name__ == "__main__":
    main()
