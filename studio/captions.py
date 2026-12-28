"""Group words into captions and write the .ass (burned in) and .srt files."""


def group(words, max_words, max_chars):
    groups, current = [], []
    for w in words:
        if current:
            too_long = len(" ".join(x.text for x in current + [w])) > max_chars
            new_line = (w.scene, w.line) != (current[-1].scene, current[-1].line)
            if new_line or too_long or len(current) >= max_words or current[-1].text[-1] in ".?!":
                groups.append(current)
                current = []
        current.append(w)
    if current:
        groups.append(current)
    return groups


def spans(groups, total, hold=0.6):
    """Show each caption until the next one, or briefly after its last word."""
    out = []
    for i, g in enumerate(groups):
        following = groups[i + 1][0].start if i + 1 < len(groups) else total
        out.append((g[0].start, max(g[0].start, min(following, g[-1].end + hold))))
    return out


def srt_time(t):
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def ass_time(t):
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def colour(hex_value):
    r, g, b = hex_value[1:3], hex_value[3:5], hex_value[5:7]
    return f"&H00{b}{g}{r}".upper()


def clean(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def srt(groups, total):
    rows = []
    for n, (g, (a, b)) in enumerate(zip(groups, spans(groups, total)), 1):
        rows.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{' '.join(w.text for w in g)}\n")
    return "\n".join(rows)


def ass(groups, total, headlines, brand, layout):
    """headlines is a list of (start, end, text)."""
    c = {k: colour(v) for k, v in brand["colours"].items()}
    width, height = layout["size"]
    cap, head = layout["caption"], layout["headline"]

    def style(name, size, main, margin):
        return (f"Style: {name},{brand['font']},{size},{main},{main},{c['background']},{c['background']},"
                f"-1,0,0,0,100,100,0,0,1,5,0,5,{margin},{margin},0,1")

    rows = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
            "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
            "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
            "MarginV,Encoding",
            style("Caption", cap["size"], c["line"], cap["margin"]),
            style("Headline", head["size"], c["accent"], head["margin"]),
            "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]

    def event(a, b, name, y, text):
        if ass_time(b) != ass_time(a):
            rows.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},{name},,0,0,0,,{{\\pos({width // 2},{y})}}{text}")

    for a, b, text in headlines:
        if text:
            event(a, b, "Headline", head["y"], clean(text))
    for g, (start, end) in zip(groups, spans(groups, total)):
        for i, w in enumerate(g):
            a = start if i == 0 else w.start
            b = g[i + 1].start if i + 1 < len(g) else end
            text = " ".join(f"{{\\c{c['highlight']}&}}{clean(x.text)}{{\\c{c['line']}&}}" if x is w else clean(x.text)
                            for x in g)
            event(a, b, "Caption", cap["y"], text)
    return "\n".join(rows) + "\n"
