"""Small shared web presentation and input helpers."""
from html import escape

def h(value):
    return escape(str(value), quote=True)

def options(rows, key, label):
    return "".join(f'<option value="{h(r[key])}">{h(label(r))}</option>' for r in rows)

def token_input(token):
    return f'<input type="hidden" name="token" value="{h(token)}">'

def panel(subtitle, heading, content):
    return f'<section class="panel"><p class="label">{h(subtitle)}</p><h2>{h(heading)}</h2>{content}</section>'

def city_label(r):
    return f"{r['city']}, {r['country']}"

def clean(data, key, length):
    value = data.get(key,"").strip()
    if not value or len(value) > length or any(ord(c)<32 for c in value):
        raise ValueError(f"Enter a valid {key.replace('_',' ')}.")
    return value
