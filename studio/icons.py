"""Clean drawings built from hand made icons, so every scene can show its meaning.

A drawing is written as names joined by ">", with an optional mark at the end:
"qr_sticker>payment_page!warning" is a QR sticker, an arrow, a payment page and
a warning sign. Each icon sits in a box from -100 to 100. ~c is cyan, ~g yellow.
"""
import re

HANDSET = ('<g transform="scale(0.86) translate(0 -14)"><path d="M-70-90q-30 0-34 34q0 160 170 176q34 0 38-34l-54-40l-34 26q-50-24-64-70l28-30z"/>'
           '<path ~c d="M40-80q50 14 58 66M34-40q22 6 26 30"/></g>')
PAGE = '<rect x="-100" y="-78" width="200" height="156" rx="14"/>'
DOTS = '<path stroke-width="13" d="M-80-58h1M-58-58h1M-36-58h1"/><path d="M-100-38h200"/>'
FILE = '<path d="M-62-95h78l46 46v144h-124zM16-95v46h46"/>'
QR = ('<rect x="-98" y="-98" width="196" height="196" rx="14"/>'
      + "".join(f'<rect x="{x}" y="{y}" width="44" height="44" rx="6"/><path stroke-width="17" d="M{x + 22} {y + 22}h1"/>'
                for x, y in ((-78, -78), (34, -78), (-78, 34))))
SHACKLE = "a38 38 0 0 1 76 0"

# name: (words that point to it, drawing)
ICONS = {
    "phone": ("phone mobile smartphone device screen", '<rect x="-56" y="-100" width="112" height="200" rx="18"/><path d="M-14 80h28"/>'),
    "phone_alert": ("notification buzzes alert ping", '<rect x="-52" y="-100" width="104" height="200" rx="18"/><path d="M-12 80h24"/>'
                    '<rect ~g x="-34" y="-62" width="68" height="62" rx="10"/><path ~g d="M0-48v20M0-14v1"/><g data-move="pulse"><path ~c d="M-74-40q-16 30 0 60M74-40q16 30 0 60"/></g>'),
    "text_message": ("text sms message whatsapp chat dm", '<path d="M-86-76h172q14 0 14 14v88q0 14-14 14h-96l-46 40v-40h-30q-14 0-14-14v-88q0-14 14-14z"/><path ~c d="M-62-38h124M-62-4h80"/>'),
    "phone_call": ("call caller calls calling rang rings", HANDSET),
    "hang_up": ("hang_up hang cancelled cancel_the_call end_the_call stop_the_call", '<g transform="scale(0.8) translate(0 -14)"><path d="M-70-90q-30 0-34 34q0 160 170 176q34 0 38-34l-54-40l-34 26q-50-24-64-70l28-30z"/></g><path ~g d="M-86 88L88-86"/>'),
    "call_back": ("call_back calls_back call_them call_him call_her call_your call_the", '<g transform="scale(0.74) translate(-22 14)"><path d="M-70-90q-30 0-34 34q0 160 170 176q34 0 38-34l-54-40l-34 26q-50-24-64-70l28-30z"/></g><path ~c d="M88 4a62 62 0 0 0-88-74M34-94l-36 23l25 34"/>'),
    "secret_word": ("secret secret_word safe_word code_word family_word", '<path d="M-86-88h172q14 0 14 14v100q0 14-14 14h-96l-46 44v-44h-30q-14 0-14-14v-100q0-14 14-14z"/><rect ~g x="-26" y="-34" width="52" height="42" rx="7"/><path ~g d="M-15-34v-12a15 15 0 0 1 30 0v12"/><path stroke-width="12" d="M-66-14h1M-46-14h1M46-14h1M66-14h1"/>'),
    "voice": ("voice voices sounds sound speech", '<path ~c d="M-88-14v28M-58-40v80M-28-74v148M2-46v92M32-84v168M62-36v72M90-12v24"/>'),
    "voice_copy": ("copy_a_voice copy_her_voice copy_his_voice copy_your_voice copy_the_voice clone_a_voice cloned_voice voice_cloning fake_voice", '<path d="M-92-60v28M-68-82v72M-44-64v36M-20-74v56M4-56v20"/><path ~g d="M-20 38v28M4 16v72M28 34v36M52 24v56M76 42v20"/><path ~c d="M28-46h36v44M46-20l18 20l18-20"/>'),
    "laptop": ("laptop computer pc", '<rect x="-78" y="-76" width="156" height="110" rx="10"/><path d="M-78 58h156l22 24h-200z"/>'),
    "website": ("website site webpage page web online internet", PAGE + DOTS + '<path ~c d="M-62-4h124M-62 26h124M-62 54h70"/>'),
    "web_address": ("address url", PAGE + '<rect ~g x="-80" y="-56" width="160" height="44" rx="22"/><path ~g d="M-52-34h96"/><path d="M-72 20h144M-72 50h90"/>'),
    "payment_page": ("payment pay checkout paying", PAGE + DOTS + '<rect ~g x="-52" y="-18" width="104" height="72" rx="9"/><path ~g stroke-width="15" d="M-50 6h100"/><path ~g d="M-34 34h28"/>'),
    "login_page": ("login sign account accounts log", PAGE + DOTS + '<rect ~c x="-62" y="-20" width="124" height="34" rx="8"/><rect ~c x="-62" y="28" width="124" height="34" rx="8"/><path stroke-width="12" d="M-42 45h1M-20 45h1M2 45h1"/>'),
    "qr_code": ("qr", QR + '<path stroke-width="14" d="M-10-70v14M12-40h1M-12-24h20M-70 0h22M-28 4h1M48-6v18M76 6h1M14 30v16M44 48h20M76 70h1M20 74h16M-12 66h1M12 6h1"/>'),
    "qr_sticker": ("sticker stickers", QR + '<path stroke-width="14" d="M-10-74h1M12-58h1M-76-4h1M-76 16h1M76-4h1M76 18v14M12 76h20M56 76h1M76 56h1"/><g data-move="shake"><path ~g d="M-34-34h78v54l-22 22h-56zM44 20h-22v22"/><path ~c d="M4-18v26M4 24v1"/></g>'),
    "link": ("link links tap click", '<g transform="rotate(-35)" ><rect ~c x="-104" y="-32" width="118" height="64" rx="32"/><rect ~c x="-14" y="-32" width="118" height="64" rx="32"/></g>'),
    "hook": ("phishing trap trick bait lure hooked", '<g data-move="bob"><circle ~g cx="30" cy="-86" r="13"/><path ~g d="M30-72V30a50 50 0 0 1-100 0v-34M-70-4l-24 30M-70-4l24 30"/></g>'),
    "envelope": ("email emails mail inbox letter", '<rect x="-98" y="-66" width="196" height="132" rx="12"/><path ~c d="M-94-56L0 20L94-56"/>'),
    "lock": ("lock locked locks secure security encryption encrypt", f'<rect x="-62" y="-14" width="124" height="98" rx="14"/><path d="M-38-14v-34{SHACKLE}v34"/><circle ~g cx="0" cy="26" r="11"/><path ~g d="M0 37v20"/>'),
    "open_lock": ("unlock unlocked weak exposed", f'<rect x="-62" y="-14" width="124" height="98" rx="14"/><path ~g d="M-38-14v-40{SHACKLE}v10"/><circle cx="0" cy="26" r="11"/><path d="M0 37v20"/>'),
    "key": ("key keys access", '<circle ~g cx="-50" cy="0" r="42"/><circle ~g cx="-62" cy="0" r="10"/><path ~g d="M-8 0H98M62 0v32M92 0v40"/>'),
    "password": ("password passwords passcode pin", '<rect x="-100" y="-38" width="200" height="76" rx="16"/><path ~g stroke-width="19" d="M-62 0h1M-24 0h1M14 0h1"/><path ~c d="M54-20v40"/>'),
    "password_manager": ("manager vault", '<rect x="-90" y="-86" width="180" height="160" rx="16"/><path d="M-60 74v18M60 74v18"/><circle ~c cx="0" cy="-6" r="42"/><path ~c d="M0-48v20M0 16v20M-42-6h20M22-6h20"/><path ~g stroke-width="15" d="M0-6h1"/>'),
    "two_factor": ("factor verification authentication otp", '<rect x="-96" y="-90" width="96" height="180" rx="16"/><path d="M-60 72h24"/><path ~g stroke-width="14" d="M-74-20h1M-56-20h1M-38-20h1M-20-20h1"/><path ~c d="M58-52l44 16v36q0 34-44 54q-44-20-44-54v-36z"/><path ~c d="M40 0l14 14l24-28"/>'),
    "shield": ("protect protected protection antivirus safe safety defend", '<path d="M0-98l84 30v64q0 66-84 100q-84-34-84-100v-64z"/><path ~c d="M-36-2l26 28l48-58"/>'),
    "firewall": ("firewall block blocks blocked", '<rect x="-96" y="-72" width="192" height="144" rx="6"/><path d="M-96-24h192M-96 24h192M-32-72v48M40-72v48M-60-24v48M8-24v48M66-24v48M-32 24v48M40 24v48"/>'),
    "bug": ("malware virus infected infection spyware", '<g data-move="shake"><circle ~g cx="0" cy="6" r="54"/><path ~g d="M0-48v108M-54-4l-42-24M-56 22h-42M-40 46l-34 34M54-4l42-24M56 22h42M40 46l34 34M-22-46l-20-34M22-46l20-34"/></g>'),
    "locked_file": ("ransomware ransom files hostage", FILE + '<rect ~g x="-34" y="4" width="68" height="54" rx="8"/><path ~g d="M-20 4v-14a20 20 0 0 1 40 0v14"/>'),
    "file": ("file document documents pdf attachment", FILE + '<path ~c d="M-36-6h72M-36 26h72M-36 58h44"/>'),
    "leaked_list": ("leaked leak breach breached stolen list data", '<rect x="-74" y="-98" width="148" height="196" rx="12"/><path ~c stroke-width="13" d="M-46-58h1M-46-18h1M-46 22h1M-46 62h1"/><path d="M-20-58h64M-20-18h64M-20 22h64M-20 62h64"/>'),
    "criminal": ("criminal criminals scammer scammers hacker hackers thief attacker attackers fraudster", '<g transform="translate(0 -20) scale(0.6)"><path stroke-width="9.7" d="M-95 60q0-190 95-190q95 0 95 190z"/><path stroke-width="9.7" d="M-62 26q62-62 124 0"/><path ~g stroke-width="22" d="M-26 32h1M26 32h1"/><path stroke-width="9.7" d="M-128 200q0-130 128-130q128 0 128 130z"/></g>'),
    "person": ("person someone anyone user", '<circle cx="0" cy="-48" r="40"/><path d="M-78 94q0-96 78-96q78 0 78 96z"/>'),
    "people": ("people family friends friend sister brother mother father relative everyone others", '<circle cx="-46" cy="-36" r="30"/><path d="M-100 74q0-74 54-74q30 0 44 26"/><circle ~c cx="46" cy="-36" r="30"/><path ~c d="M-10 74q0-74 56-74q54 0 54 74z"/>'),
    "bank": ("bank banks banking", '<path ~c d="M-94-32L0-92L94-32z"/><path d="M-68-32v88M-24-32v88M24-32v88M68-32v88M-98 80h196"/>'),
    "card": ("card cards credit debit", '<rect x="-98" y="-64" width="196" height="128" rx="14"/><path ~c stroke-width="20" d="M-88-24h176"/><path d="M-72 30h54"/>'),
    "money": ("money cash naira dollars savings salary send_money", '<rect x="-98" y="-58" width="196" height="116" rx="10"/><circle ~g cx="0" cy="0" r="32"/><path ~g stroke-width="13" d="M-68 0h1M68 0h1"/>'),
    "empty_wallet": ("empty lose lost loss drained broke", '<path d="M-96-50h168q14 0 14 14v100q0 14-14 14h-154q-14 0-14-14z"/><path d="M-96-50q0-26 26-26h118v26"/><path ~g d="M86-8h-44a22 22 0 0 0 0 44h44"/>'),
    "eye": ("look see watch spot notice eyes twice careful", '<path d="M-98 0q98-112 196 0q-98 112-196 0z"/><circle ~c cx="0" cy="0" r="32"/><path ~c stroke-width="15" d="M0 0h1"/>'),
    "magnifier": ("check inspect search examine read verify", '<g data-move="bob"><circle ~g cx="-20" cy="-20" r="64"/><path ~g stroke-width="20" d="M30 30L84 84"/><path ~g d="M-54-26q8-28 36-32"/></g>'),
    "camera": ("camera photo photos picture video", '<path d="M-96-46h48l18-28h60l18 28h48v118h-192z"/><circle ~c cx="0" cy="10" r="36"/>'),
    "deepfake": ("deepfake deepfakes face faces", '<circle cx="0" cy="-6" r="76"/><path stroke-width="16" d="M-28-24h1M28-24h1"/><path d="M-28 26q28 24 56 0"/><path ~g d="M-98-52v-42h42M98-52v-42h-42M-98 46v42h42M98 46v42h-42"/>'),
    "microphone": ("microphone recording sound audio", '<rect ~c x="-32" y="-98" width="64" height="116" rx="32"/><path d="M-60-10q0 60 60 60q60 0 60-60M0 50v42M-34 92h68"/>'),
    "robot": ("ai robot chatbot artificial intelligence machine", '<rect x="-70" y="-46" width="140" height="118" rx="18"/><path d="M0-46v-28M-70 2h-24v28h24M70 2h24v28h-24M-26 46h52"/><path ~c stroke-width="21" d="M-28 8h1M28 8h1"/><circle ~g cx="0" cy="-86" r="11"/>'),
    "idea": ("idea learn tip remember simple", '<path ~g d="M-26 46q0-24-20-44a62 62 0 1 1 92 0q-20 20-20 44z"/><path d="M-24 68h48M-14 90h28"/>'),
    "wifi": ("wifi network networks connection hotspot", '<path ~c d="M-94-22q94-84 188 0M-60 16q60-52 120 0M-28 52q28-24 56 0"/><path stroke-width="17" d="M0 80h1"/>'),
    "cloud": ("cloud backup backups", '<path d="M-56 56a42 42 0 0 1-6-83a62 62 0 0 1 118-10a47 47 0 0 1 6 93z"/><path ~c d="M0 34v-50M-22 4L0-18L22 4"/>'),
    "server": ("server servers database company companies", "".join(f'<rect x="-84" y="{y}" width="168" height="50" rx="10"/><path ~c stroke-width="13" d="M-56 {y + 25}h1M-34 {y + 25}h1"/><path d="M10 {y + 25}h46"/>' for y in (-88, -25, 38))),
    "globe": ("world global country countries language languages", '<circle cx="0" cy="0" r="92"/><path ~c d="M0-92a44 92 0 0 0 0 184a44 92 0 0 0 0-184M-92 0h184"/>'),
    "app": ("app apps application install installed", '<rect x="-88" y="-88" width="74" height="74" rx="16"/><rect ~c x="14" y="-88" width="74" height="74" rx="16"/><rect ~g x="-88" y="14" width="74" height="74" rx="16"/><rect x="14" y="14" width="74" height="74" rx="16"/>'),
    "download": ("download downloads downloading", '<path ~c d="M0-88V26M-42-14L0 28L42-14"/><path d="M-88 34v46h176v-46"/>'),
    "update": ("update updates updated software new change", '<path ~c d="M74-34a82 82 0 0 0-148 0M-74 34a82 82 0 0 0 148 0M78-84v52h-52M-78 84v-52h52"/>'),
    "bell": ("subscribe reminder warn warns", '<g data-move="shake"><path ~g d="M-74 50q18-20 18-66a56 56 0 0 1 112 0q0 46 18 66zM-20 72q20 22 40 0M0-72v-18"/></g>'),
    "clock": ("time hurry urgent fast quickly minutes", '<circle cx="0" cy="0" r="90"/><path ~g d="M0-54V0L38 26"/>'),
    "social_media": ("social media facebook instagram tiktok post posts profile", '<rect x="-56" y="-100" width="112" height="200" rx="18"/><path ~g d="M0 30q-44-30-28-56q16-18 28 6q12-24 28-6q16 26-28 56z"/><path ~c d="M-30 60h60"/>'),
    "shopping": ("shop shopping buy buying store order", '<path d="M-70-36h140l12 126h-164z"/><path ~c d="M-34-14v-36a34 34 0 0 1 68 0v36"/>'),
    "briefcase": ("job jobs work office career business", '<rect x="-96" y="-48" width="192" height="132" rx="14"/><path d="M-34-48v-28h68v28"/><path ~c d="M-96 10h76M20 10h76M-20-4h40v30h-40z"/>'),
    "book": ("study student school learning lesson course", '<path d="M0-62q-40-26-96-18v134q56-8 96 18q40-26 96-18v-134q-56-8-96 18zM0-62v134"/><path ~c d="M-68-38q24-2 42 6M-68-4q24-2 42 6M68-38q-24-2-42 6M68-4q-24-2-42 6"/>'),
    "chart": ("growth increase results percent statistics", '<path d="M-90-90v180h184"/><path ~c stroke-width="23" d="M-48 66v-30M0 66v-66M48 66v-110"/>'),
    "house": ("home house door", '<path d="M-98-4L0-92L98-4M-70-26v114h140v-114"/><path ~g d="M-22 88v-62h44v62"/>'),
    "trash": ("delete remove trash", '<path d="M-64-56l12 148h104l12-148M-86-56h172M-26-56v-28h52v28"/><path ~c d="M-20-22v80M20-22v80"/>'),
    "location": ("location place where map", '<path ~g d="M0 96q-70-76-70-124a70 70 0 0 1 140 0q0 48-70 124z"/><circle cx="0" cy="-28" r="26"/>'),
    "report": ("report police contact support", '<path d="M-70-96v192M-70-84h150l-34 48l34 48h-150"/><path ~g d="M-14-62v28M-14-14v1"/>'),
}
MARKS = {"warning": '<path ~g d="M0-46L52 42H-52z"/><path ~g d="M0-14v24M0 26v1"/>', "check": '<circle ~c cx="0" cy="0" r="48"/><path ~c d="M-22 2l16 17l30-37"/>',
         "cross": '<circle ~g cx="0" cy="0" r="48"/><path ~g d="M-18-18l36 36M18-18l-36 36"/>'}
BAD = ("fake scam scammer scammers criminal criminals hacker hackers steal steals stolen trick danger dangerous malware ransomware phishing breach "
       "breached leaked risk locked empty lose lost fast urgent wrong hands crying not_be_safe not_be_real send_money").split()


class IconError(Exception):
    pass


def read(spec):
    """Split "a>b!mark" and refuse anything that is not known."""
    names, _, mark = spec.partition("!")
    names = names.split(">")
    if not 1 <= len(names) <= 3 or any(n not in ICONS for n in names) or (mark and mark not in MARKS):
        raise IconError("That drawing is not possible.")
    return names, mark


def write(names, mark=""):
    return ">".join(names) + (f"!{mark}" if mark and mark != "none" else "")


def file_name(spec):
    names, mark = read(spec)
    return "drawing_" + "_to_".join(names) + (f"_{mark}" if mark else "") + ".svg"


def placed(drawing, x, y, scale, line=11):
    """One icon or sign at a place and size, with lines of the same thickness at every size."""
    thin = line / scale
    drawing = drawing.replace("~c", 'stroke="#27D3F5"').replace("~g", 'stroke="#FFD93B"')
    # Widths are written for a line of 5, and stay in proportion at every size.
    drawing = re.sub(r'stroke-width="([\d.]+)"', lambda m: f'stroke-width="{float(m.group(1)) * (0.72 if scale > 2.5 else 1):.1f}"', drawing)
    return f'<g transform="translate({x:.0f} {y:.0f}) scale({scale})" stroke-width="{thin:.2f}">{drawing}</g>'


def build(spec):
    """The .svg text of one drawing."""
    names, mark = read(spec)
    size, gap = {1: (2.7, 0), 2: (1.9, 560), 3: (1.22, 350)}[len(names)]
    line = 11 if len(names) < 3 else 10

    def put(drawing, x, y, scale):
        return placed(drawing, x, y, scale, line)

    middle = 485 if mark and len(names) == 1 else 430 if mark else 400
    left = 500 - gap * (len(names) - 1) / 2
    parts = []
    for n, name in enumerate(names):
        if n:
            x, half = left + gap * (n - 0.5), 48 if len(names) == 2 else 26
            parts.append(f'<path data-move="pulse" stroke="#FFD93B" stroke-width="{line}" d="M{x - half} {middle}h{2 * half}M{x + half - 26} {middle - 26}l26 26l-26 26"/>')
        parts.append(put(ICONS[name][1], left + gap * n, middle, size))
    if mark:
        x = left + gap * (len(names) - 1)
        parts.append(f'<g data-move="pulse">{put(MARKS[mark], x, middle - 100 * size - 85, 1.35)}</g>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 800"><g fill="none" stroke="#FFFFFF" stroke-linecap="round" '
            f'stroke-linejoin="round">{"".join(parts)}</g></svg>')


def heard(text, hints):
    """Where each hint appears in the text. A hint with "_" is a phrase."""
    text = " " + " ".join(re.findall(r"[a-z]+", text.lower())) + " "
    return [text.index(f" {h.replace('_', ' ')} ") for h in hints if f" {h.replace('_', ' ')} " in text]


def mentioned(text):
    """Icons whose words are in the text, in the order they appear. Special ones win over general ones."""
    # What people should not do is left out when the text also says what to do.
    parts = re.split(r"(?<=[.?!])\s+", text)
    wanted = [p for p in parts if not re.match(r"(so,? |and |but |then |please |you should )*(do not|don't|never)\b", p.lower())]
    found = {}
    for name, (hints, _) in ICONS.items():
        places = heard(" ".join(wanted or parts), hints.split())
        if places:
            found[name] = min(places)
    for special, general in (("qr_sticker", "qr_code"), ("web_address", "website"), ("payment_page", "website"), ("login_page", "website"),
                             ("password_manager", "password"), ("locked_file", "file"), ("phone_alert", "phone"), ("social_media", "phone"),
                             ("hang_up", "phone_call"), ("call_back", "phone_call"), ("voice_copy", "voice"), ("phone_call", "phone"),
                             ("hang_up", "phone"), ("call_back", "phone")):
        if special in found:
            found.pop(general, None)
    if len(found) > 1:
        found.pop("person", None)
    return sorted(found, key=found.get)


def mark_for(text, role=""):
    """A tick for advice, a warning for danger, and otherwise nothing."""
    if role in ("solution", "takeaway"):
        return "check"
    return "warning" if heard(text, BAD) else ""


def suit(spec, text, role):
    """Correct a sign that says the opposite of the scene, such as a tick on a danger."""
    names, mark = read(spec)
    right = mark_for(text, role)
    if mark == "cross" and role in ("solution", "takeaway", ""):
        right = mark
    return write(names, right if mark else "")


def suggest(text, role="", most=3):
    """Drawings chosen only by the words in the text, for when there is no writing helper."""
    found, mark = mentioned(text) or ["idea"], mark_for(text, role)
    options = [write(found[:2], mark), write(found[:1], mark)]
    if len(found) > 2:
        options.insert(1, write(found[1:3], mark))
        options.append(write(found[:3], mark))
    return list(dict.fromkeys(options))[:most]
