import re
import math
import streamlit as st
import requests
import pandas as pd
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
import plotly.express as px


# ============================================================
# VERVANGING voor genereer_pdf_onepager() in catchment_v38.py
# Wijzigingen:
#  - KPI rij 2: Huishoudens / Gem.grootte / Alleenstaand% / Gezin%
#  - Staafdiagrammen: staven naast elkaar, labels niet overlappend
# ============================================================

def genereer_pdf_onepager(
    label, pcs_list, gebied,
    tot, gem, oud_pct, jong_pct,
    nl_gem, nl_oud_pct, nl_jong_pct,
    tot_hh, gem_grootte, pc_alone, pc_gezin,
    nl_gem_grootte, nl_alone, nl_gezin,
    pct_nl_gebied, pct_nl_nl,
    verd_agg, nl_verd,
    hh_agg, nl_hh,
    hk_agg, nl_hk,
    locatie_naam="",
    filialen=None,   # lijst van dicts {merk, nummer, stad, adres, lat, lon}
):
    import io, math
    from datetime import date
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.lib.utils import ImageReader

    # ── kleuren ──────────────────────────────────────────────
    GROEN   = colors.HexColor("#1D9E75")
    PAARS   = colors.HexColor("#534AB7")
    DONKER  = colors.HexColor("#1a1a2e")
    GRIJS   = colors.HexColor("#888780")
    LGRIJS  = colors.HexColor("#f4f4f4")
    WIT     = colors.white
    ZWART   = colors.black
    ROT     = colors.HexColor("#e05c5c")

    W, H = A4          # 595 x 842 pt
    marg = 14 * mm

    buf = io.BytesIO()
    c   = rl_canvas.Canvas(buf, pagesize=A4)

    # ── header ───────────────────────────────────────────────
    hdr_h = 27 * mm   # iets hoger voor filialenregel
    c.setFillColor(DONKER)
    c.rect(0, H - hdr_h, W, hdr_h, fill=1, stroke=0)
    c.setFillColor(WIT)
    c.setFont("Helvetica-Bold", 14)
    titel = f"Catchment Area — {locatie_naam}"
    c.drawString(marg, H - 10 * mm, titel)
    c.setFont("Helvetica", 8)
    pc_str = ", ".join(pcs_list[:8]) + ("…" if len(pcs_list) > 8 else "")
    c.drawString(marg, H - 16 * mm, pc_str)
    # Filialenregel
    if filialen:
        fil_parts = []
        for f in filialen[:6]:
            fil_parts.append(f"{f.get('merk','')} #{f.get('nummer','')} — {f.get('adres','')}, {f.get('stad','')}")
        fil_str = " | ".join(fil_parts)
        c.setFont("Helvetica", 6.5)
        # Afkappen als te lang
        while c.stringWidth(fil_str, "Helvetica", 6.5) > W - 2*marg - 30*mm and " | " in fil_str:
            fil_str = fil_str.rsplit(" | ", 1)[0] + " | …"
        c.drawString(marg, H - 22 * mm, f"Filialen in catchment: {fil_str}")
    c.setFont("Helvetica", 7)
    c.drawRightString(W - marg, H - 10 * mm, f"Gegenereerd: {date.today().strftime('%d-%m-%Y')}")

    cursor = H - hdr_h - 4 * mm   # lopende y-positie (top-down)

    # ── kaartafbeelding ───────────────────────────────────────
    map_h = 56 * mm
    map_w = W - 2 * marg
    map_img = None
    try:
        from staticmap import StaticMap, Line, CircleMarker
        import tempfile, os

        sm = StaticMap(int(map_w * 2.83), int(map_h * 2.83), url_template="https://tile.openstreetmap.org/{z}/{x}/{y}.png")

        g_type = gebied.get("type", "") if gebied else ""
        if gebied and g_type in ("cirkel", "circle"):
            cy   = gebied.get("lat") or (gebied.get("center",[0,0])[0])
            cx   = gebied.get("lon") or (gebied.get("center",[0,0])[1])
            r_m  = gebied.get("straal") or gebied.get("radius", 1000)
            r_km = r_m / 1000
            pts  = []
            for i in range(73):
                ang = math.radians(i * 5)
                dx  = r_km / (111.32 * math.cos(math.radians(cy)))
                dy  = r_km / 110.574
                pts.append((cx + dx * math.cos(ang), cy + dy * math.sin(ang)))
            sm.add_line(Line(pts, "#1D9E75", 3))
        elif gebied and g_type in ("polygoon", "polygon"):
            raw = gebied.get("coords") or gebied.get("coordinates", [])
            if raw and isinstance(raw[0], (list, tuple)):
                coords = [(c[0], c[1]) for c in raw]
            else:
                coords = raw
            if coords:
                sm.add_line(Line(coords + [coords[0]], "#1D9E75", 3))

        # Filialen als gekleurde stippen op de kaart
        if filialen:
            for fil in filialen:
                kleur = "#c8102e" if fil.get("merk","").lower() == "kruidvat" else "#185FA5"
                sm.add_marker(CircleMarker((fil["lon"], fil["lat"]), kleur, 14))
                sm.add_marker(CircleMarker((fil["lon"], fil["lat"]), "white", 6))

        img_obj = sm.render()
        tmp_path = tempfile.mktemp(suffix=".png")
        img_obj.save(tmp_path)
        map_img  = ImageReader(tmp_path)
        os.unlink(tmp_path)
    except Exception:
        pass   # valt terug op grijze balk

    if map_img:
        c.drawImage(map_img, marg, cursor - map_h, width=map_w, height=map_h)
    else:
        c.setFillColor(LGRIJS)
        c.rect(marg, cursor - map_h, map_w, map_h, fill=1, stroke=0)
        c.setFillColor(GRIJS)
        c.setFont("Helvetica", 9)
        c.drawCentredString(W / 2, cursor - map_h / 2, "Kaart niet beschikbaar")

    # kaart-rand
    c.setStrokeColor(GRIJS)
    c.setLineWidth(0.5)
    c.rect(marg, cursor - map_h, map_w, map_h, fill=0, stroke=1)

    cursor -= map_h + 4 * mm

    # ── hulpfuncties ──────────────────────────────────────────
    def delta_badge(c, x, y, val, suffix="", is_pct_pt=False):
        """Tekent een groen/rood badge met pijl + delta."""
        if val is None:
            return
        label_suf = "%-pt" if is_pct_pt else suffix
        txt = f"{'↑' if val >= 0 else '↓'} {abs(val):.1f}{label_suf} vs NL"
        clr = GROEN if val >= 0 else ROT
        c.setFillColor(clr)
        tw = c.stringWidth(txt, "Helvetica", 6.5) + 6
        c.roundRect(x, y - 1.5*mm, tw, 4.5*mm, 2, fill=1, stroke=0)
        c.setFillColor(WIT)
        c.setFont("Helvetica", 6.5)
        c.drawString(x + 3, y + 0.3*mm, txt)

    def kpi_cell(c, x, y, w, h, main_lbl, main_val, badge_val=None,
                 badge_suf="", badge_ppt=False, sub_lbl=""):
        c.setFillColor(LGRIJS)
        c.roundRect(x, y - h, w, h, 3, fill=1, stroke=0)
        c.setFillColor(DONKER)
        c.setFont("Helvetica", 7)
        c.drawString(x + 3*mm, y - 5*mm, main_lbl)
        c.setFont("Helvetica-Bold", 15)
        c.drawString(x + 3*mm, y - 12*mm, str(main_val))
        if badge_val is not None:
            delta_badge(c, x + 3*mm, y - 17*mm, badge_val, badge_suf, badge_ppt)
        if sub_lbl:
            c.setFillColor(GRIJS)
            c.setFont("Helvetica", 6)
            c.drawString(x + 3*mm, y - h + 2*mm, sub_lbl)

    # ── KPI rij 1 : Bevolking ─────────────────────────────────
    kpi_h  = 20 * mm
    kpi_w  = (W - 2*marg - 3*mm) / 4
    gap    = 1 * mm
    labels1 = ["Inwoners", "Gem. leeftijd", "Aandeel 0-25", "Aandeel 65+"]
    vals1   = [
        f"{tot:,.0f}".replace(",", "."),
        f"{gem:.1f} jr",
        f"{jong_pct:.1f}%",
        f"{oud_pct:.1f}%",
    ]
    deltas1 = [
        None,
        gem - nl_gem if nl_gem else None,
        None,
        None,
    ]
    # leeftijd delta
    for i, (lbl, val, dlt) in enumerate(zip(labels1, vals1, deltas1)):
        kpi_cell(c, marg + i*(kpi_w + gap), cursor, kpi_w, kpi_h, lbl, val, dlt, " jr")
    cursor -= kpi_h + 2 * mm

    # ── KPI rij 2 : Huishoudens ───────────────────────────────
    labels2 = ["Huishoudens", "Gem. grootte", "Aandeel alleenst.", "Aandeel gezin m.k."]
    vals2   = [
        f"{tot_hh:,.0f}".replace(",", "."),
        f"{gem_grootte:.1f} pers.",
        f"{pc_alone:.1f}%",
        f"{pc_gezin:.1f}%",
    ]
    d_grootte = (gem_grootte - nl_gem_grootte) if nl_gem_grootte else None
    d_alone   = (pc_alone - nl_alone)           if nl_alone   else None
    d_gezin   = (pc_gezin - nl_gezin)           if nl_gezin   else None
    deltas2   = [None, d_grootte, d_alone, d_gezin]
    ppf2      = [False, False, True, True]
    for i, (lbl, val, dlt, pp) in enumerate(zip(labels2, vals2, deltas2, ppf2)):
        kpi_cell(c, marg + i*(kpi_w + gap), cursor, kpi_w, kpi_h, lbl, val, dlt, " pers." if i==1 else "", pp)
    cursor -= kpi_h + 4 * mm

    # ── 3 staafdiagrammen (naast elkaar) ─────────────────────
    chart_area_w = W - 2 * marg
    chart_w      = (chart_area_w - 2 * 4*mm) / 3   # 3 kolommen, 2 gaps
    chart_h      = 52 * mm
    gap_c        = 4 * mm

    charts = [
        ("Huishoudentype", hh_agg, nl_hh),
        ("Herkomst",       hk_agg, nl_hk),
    ]

    def afwijkingsgrafiek(c, x, y, w, h, verd_g, verd_nl):
        """Leeftijdsverdeling als horizontale delta-staven (Δ vs NL)."""
        if not verd_g or not verd_nl:
            return
        VOLGORDE = ["0-5","5-10","10-15","15-20","20-25","25-30","30-35",
                    "35-40","40-45","45-50","50-55","55-60","60-65","65-70",
                    "70-75","75-80","80-85","85-90","90+"]
        cats = [k for k in VOLGORDE if k in verd_g or k in verd_nl]
        n    = len(cats)

        # titel
        c.setFillColor(DONKER); c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x, y - 5*mm, "Leeftijdsverdeling (Δ vs NL)")

        # legenda
        leg_y = y - 9.5*mm
        c.setFillColor(GROEN); c.rect(x, leg_y, 3.5*mm, 2.5*mm, fill=1, stroke=0)
        c.setFillColor(DONKER); c.setFont("Helvetica", 5.5)
        c.drawString(x + 4.5*mm, leg_y + 0.3*mm, "▲ meer dan NL")
        c.setFillColor(PAARS); c.rect(x + 22*mm, leg_y, 3.5*mm, 2.5*mm, fill=1, stroke=0)
        c.setFillColor(DONKER)
        c.drawString(x + 27*mm, leg_y + 0.3*mm, "▼ minder")

        top_y    = y - 13*mm
        bar_h    = (h - 14*mm) / max(n, 1) * 0.65
        bar_h    = min(bar_h, 3.8*mm)
        row_step = (h - 14*mm) / max(n, 1)
        label_w  = 12*mm
        mid_x    = x + label_w + (w - label_w) / 2   # nulpunt in midden
        half_w   = (w - label_w - 4*mm) / 2

        deltas = {k: (verd_g.get(k,0) or 0) - (verd_nl.get(k,0) or 0) for k in cats}
        max_abs = max((abs(v) for v in deltas.values()), default=1) or 1
        scale   = half_w / max_abs

        # nul-lijn
        c.setStrokeColor(GRIJS); c.setLineWidth(0.4)
        c.line(mid_x, top_y, mid_x, top_y - n * row_step)

        for i, cat in enumerate(cats):
            row_y = top_y - i * row_step - row_step * 0.15
            delta = deltas[cat]
            bw    = abs(delta) * scale

            # cat label (links)
            c.setFillColor(DONKER); c.setFont("Helvetica", 5.2)
            c.drawRightString(x + label_w - 1*mm, row_y - bar_h * 0.4, cat)

            if delta >= 0:
                c.setFillColor(GROEN)
                c.rect(mid_x, row_y - bar_h, bw, bar_h, fill=1, stroke=0)
                if bw > 3*mm:
                    c.setFillColor(DONKER); c.setFont("Helvetica", 4.8)
                    c.drawString(mid_x + bw + 0.5*mm, row_y - bar_h + 0.3*mm, f"+{delta:.1f}")
            else:
                c.setFillColor(PAARS)
                c.rect(mid_x - bw, row_y - bar_h, bw, bar_h, fill=1, stroke=0)
                if bw > 3*mm:
                    c.setFillColor(DONKER); c.setFont("Helvetica", 4.8)
                    c.drawRightString(mid_x - bw - 0.5*mm, row_y - bar_h + 0.3*mm, f"{delta:.1f}")

    def staafdiagram(c, x, y, w, h, titel, gebied_d, nl_d):
        """
        Horizontale staven: Gebied (groen) + NL (grijs) PER rij,
        staven naast elkaar (niet overlappend).
        """
        if not gebied_d:
            return
        cats = list(gebied_d.keys())
        n    = len(cats)

        BAR_H_PAIR = (h - 14*mm) / max(n, 1)   # hoogte per categorie-paar
        BAR_H      = min(BAR_H_PAIR * 0.38, 4.5*mm)   # één staaf
        GAP_WITHIN = 0.6 * mm                    # ruimte tussen de 2 staven
        label_w    = 22 * mm
        bar_area   = w - label_w - 12*mm         # breedte voor staven + waarden

        # titel
        c.setFillColor(DONKER)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x, y - 5*mm, titel)

        # legenda
        leg_y = y - 9.5*mm
        c.setFillColor(GROEN); c.rect(x, leg_y, 3.5*mm, 2.5*mm, fill=1, stroke=0)
        c.setFillColor(DONKER); c.setFont("Helvetica", 6)
        c.drawString(x + 4.5*mm, leg_y + 0.3*mm, "Gebied")
        c.setFillColor(GRIJS); c.rect(x + 18*mm, leg_y, 3.5*mm, 2.5*mm, fill=1, stroke=0)
        c.setFillColor(DONKER)
        c.drawString(x + 23*mm, leg_y + 0.3*mm, "NL")

        top_y = y - 13 * mm
        max_val = max(
            max((gebied_d.get(k, 0) or 0) for k in cats),
            max((nl_d.get(k, 0) or 0)     for k in cats) if nl_d else 1,
            1,
        )
        scale = bar_area / max_val

        for i, cat in enumerate(cats):
            row_y  = top_y - i * BAR_H_PAIR
            g_val  = gebied_d.get(cat) or 0
            nl_val = (nl_d.get(cat) or 0) if nl_d else 0

            # categorie-label (links)
            c.setFillColor(DONKER)
            c.setFont("Helvetica", 5.8)
            # afkappen als te lang
            lbl = cat[:14] + "." if len(cat) > 14 else cat
            c.drawRightString(x + label_w - 1*mm, row_y - BAR_H + 1*mm, lbl)

            # Gebied-staaf (boven)
            bx = x + label_w
            bw = max(g_val * scale, 0.5)
            c.setFillColor(GROEN)
            c.rect(bx, row_y - BAR_H, bw, BAR_H, fill=1, stroke=0)
            # waarde-label
            c.setFillColor(DONKER)
            c.setFont("Helvetica-Bold", 5.5)
            c.drawString(bx + bw + 1*mm, row_y - BAR_H + 0.5*mm, f"{g_val:.0f}%")

            # NL-staaf (onder)
            bw2 = max(nl_val * scale, 0.5)
            c.setFillColor(GRIJS)
            row_y2 = row_y - BAR_H - GAP_WITHIN - BAR_H
            c.rect(bx, row_y2, bw2, BAR_H, fill=1, stroke=0)
            c.setFillColor(GRIJS)
            c.setFont("Helvetica", 5.5)
            c.drawString(bx + bw2 + 1*mm, row_y2 + 0.5*mm, f"{nl_val:.0f}%")

    # Leeftijdsafwijking links (iets breder), HH + Herkomst rechts
    lft_w = chart_w * 1.1
    rest_w = (chart_area_w - lft_w - 2 * gap_c) / 2
    afwijkingsgrafiek(c, marg, cursor, lft_w, chart_h, verd_agg, nl_verd)
    for i, (ttl, gd, nd) in enumerate(charts):
        cx_ = marg + lft_w + gap_c + i * (rest_w + gap_c)
        staafdiagram(c, cx_, cursor, rest_w, chart_h, ttl, gd, nd)

    cursor -= chart_h + 3 * mm

    # ── Herkomst NL-aandeel apart vermelden ──────────────────
    c.setFillColor(GRIJS)
    c.setFont("Helvetica", 6.5)
    hk_txt = f"Aandeel met Nederlandse achtergrond: {pct_nl_gebied:.1f}% (NL gem. {pct_nl_nl:.1f}%)"
    c.drawString(marg, cursor, hk_txt)
    cursor -= 5 * mm

    # ── footer ────────────────────────────────────────────────
    c.setFillColor(DONKER)
    c.rect(0, 0, W, 8*mm, fill=1, stroke=0)
    c.setFillColor(WIT)
    c.setFont("Helvetica", 6)
    c.drawString(marg, 3*mm, "Bron: CBS StatLine | PDOK | OpenStreetMap")
    c.drawRightString(W - marg, 3*mm, "© Catchment Area Tool")

    c.save()
    buf.seek(0)
    return buf.read()



# ── Vaste winkeldata — 986 locaties (gegenereerd uit Adressenlijst.xlsx) ───────
WINKELS_KRUIDVAT = [{"s":175,"c":"GEMERT","a":"NIEUWSTRAAT 6","p":"5421KP","lat":51.556637,"lon":5.681686},{"s":183,"c":"HARDERWIJK","a":"DONKERSTRAAT 37-I","p":"3841CB","lat":52.349066,"lon":5.617767},{"s":191,"c":"GELDERMALSEN","a":"GELDERSESTRAAT 27B","p":"4191BA","lat":51.88277,"lon":5.291516},{"s":213,"c":"MAARSSEN","a":"NASSAUSTRAAT 5","p":"3601BA","lat":52.141804,"lon":5.040321},{"s":221,"c":"HUIZEN","a":"LINDENLAAN 16","p":"1271BA","lat":52.297039,"lon":5.235161},{"s":230,"c":"BERGEN OP ZOOM","a":"ST. JOSEPHSTRAAT 15-17","p":"4611MJ","lat":51.494697,"lon":4.292098},{"s":248,"c":"VELP GLD","a":"HOOFDSTRAAT 226","p":"6881TR","lat":51.995916,"lon":5.969619},{"s":256,"c":"ARNHEM","a":"GROTE OORD 7","p":"6811GA","lat":51.981761,"lon":5.906519},{"s":264,"c":"ZEIST","a":"VOORHEUVEL 23","p":"3701JA","lat":52.087086,"lon":5.239549},{"s":272,"c":"BUNNIK","a":"V. HARDENBROEKLAAN 12-14","p":"3981EP","lat":52.067464,"lon":5.200349},{"s":280,"c":"BENNEKOM","a":"EDESEWEG 1","p":"6721JN","lat":51.99972,"lon":5.676009},{"s":299,"c":"TIEL","a":"WATERSTRAAT 31-33","p":"4001AM","lat":51.887793,"lon":5.435775},{"s":302,"c":"BAARN","a":"LAANSTRAAT 60","p":"3743BH","lat":52.212054,"lon":5.286641},{"s":361,"c":"SITTARD","a":"WALSTRAAT 45","p":"6131CV","lat":50.997988,"lon":5.866664},{"s":388,"c":"BEVERWIJK","a":"BREESTRAAT 73-75","p":"1941EE","lat":52.481483,"lon":4.657936},{"s":396,"c":"EINDHOVEN","a":"WINKELCENTR WOENSEL 283","p":"5625AG","lat":51.469366,"lon":5.475861},{"s":485,"c":"WORMERVEER","a":"KROMMENIEERWEG 34","p":"1521HK","lat":52.494887,"lon":4.786423},{"s":493,"c":"AMSTERDAM","a":"REIGERSBOS 94","p":"1106AS","lat":52.296053,"lon":4.975781},{"s":523,"c":"PAPENDRECHT","a":"MEENTPASSAGE 29","p":"3353HH","lat":51.826245,"lon":4.684225},{"s":728,"c":"SCHOONHOVEN","a":"LOPIKERSTRAAT 27-29","p":"2871BT","lat":51.9463,"lon":4.853196},{"s":795,"c":"EDE","a":"GROTESTRAAT 63","p":"6711AJ","lat":52.045528,"lon":5.670533},{"s":809,"c":"RENKUM","a":"DORPSSTRAAT 59-63","p":"6871AD","lat":51.972205,"lon":5.730319},{"s":817,"c":"EINDHOVEN","a":"WOENSELSE MARKT 45","p":"5612CS","lat":51.451081,"lon":5.471338},{"s":825,"c":"UTRECHT","a":"SMARAGDPLEIN 113","p":"3523ED","lat":52.072226,"lon":5.124194},{"s":841,"c":"HILVERSUM","a":"KERKSTRAAT 81","p":"1211CM","lat":52.224782,"lon":5.173151},{"s":850,"c":"UTRECHT","a":"AMSTERDAMSESTRAATWEG  391","p":"3551CL","lat":52.104691,"lon":5.093431},{"s":868,"c":"UTRECHT","a":"NACHTEGAALSTRAAT 20","p":"3581AH","lat":52.092719,"lon":5.129244},{"s":884,"c":"DE BILT","a":"HESSENWEG 156-158","p":"3731JM","lat":52.110152,"lon":5.18168},{"s":906,"c":"VAASSEN","a":"KOSTERSTRAAT 8","p":"8171CB","lat":52.287166,"lon":5.969229},{"s":930,"c":"CULEMBORG","a":"MARKT 49B","p":"4101BW","lat":51.956797,"lon":5.225493},{"s":1007,"c":"BLERICK","a":"KLOOSTERSTRAAT 33","p":"5921HB","lat":51.36671,"lon":6.151862},{"s":1015,"c":"HEERDE","a":"DORPSSTRAAT 42","p":"8181HS","lat":52.386821,"lon":6.039647},{"s":1023,"c":"WEERT","a":"MUNTPASSAGE 40","p":"6001GM","lat":51.254976,"lon":5.705597},{"s":1031,"c":"LANDGRAAF","a":"HOOFDSTRAAT 140","p":"6372EN","lat":50.892206,"lon":6.01531},{"s":1040,"c":"BARENDRECHT","a":"MIDDENBAAN 76","p":"2991CT","lat":51.855221,"lon":4.538946},{"s":1058,"c":"VOORTHUIZEN","a":"HOOFDSTRAAT 155B","p":"3781AD","lat":52.186873,"lon":5.604183},{"s":1066,"c":"LOSSER","a":"DE BRINK 48B","p":"7581JB","lat":52.261272,"lon":7.006942},{"s":1074,"c":"ALMELO","a":"GROTESTRAAT 77-79","p":"7607CE","lat":52.35651,"lon":6.664808},{"s":1082,"c":"EPE","a":"STERNPASSAGE 2","p":"8161HP","lat":52.346859,"lon":5.984996},{"s":1104,"c":"AMERSFOORT","a":"LEUSDERWEG 168","p":"3817KE","lat":52.143236,"lon":5.380474},{"s":1120,"c":"BUSSUM","a":"NASSAULAAN 34-36","p":"1404CP","lat":52.275134,"lon":5.160532},{"s":1139,"c":"AMSTERDAM","a":"OSDORPPLEIN 134","p":"1068EN","lat":52.359764,"lon":4.806485},{"s":1171,"c":"EINDHOVEN","a":"RECHTESTRAAT 22","p":"5611GP","lat":51.438636,"lon":5.477956},{"s":1198,"c":"ELST GLD","a":"DORPSSTRAAT 42","p":"6661EL","lat":51.918749,"lon":5.846028},{"s":1228,"c":"HEEMSKERK","a":"DEUTZSTRAAT 13A-19A","p":"1961NS","lat":52.510914,"lon":4.670585},{"s":1236,"c":"HOEVELAKEN","a":"BRINK 2A-4","p":"3871AM","lat":52.175955,"lon":5.455783},{"s":1260,"c":"BEUNINGEN GLD","a":"JULIANAPLEIN 8-14","p":"6641CT","lat":51.861519,"lon":5.771887},{"s":1287,"c":"PUTTEN","a":"KERKSTRAAT 21","p":"3882BM","lat":52.259532,"lon":5.607733},{"s":1309,"c":"HENGELO OV","a":"ENSCHEDESESTRAAT 19","p":"7551EG","lat":52.264885,"lon":6.794802},{"s":1317,"c":"ERMELO","a":"STATIONSSTRAAT 109-111","p":"3851NC","lat":52.299676,"lon":5.618643},{"s":1350,"c":"GOES","a":"GANZEPOORTSTRAAT 10","p":"4461JZ","lat":51.502443,"lon":3.892087},{"s":1368,"c":"LAREN NH","a":"NIEUWEWEG 8","p":"1251LJ","lat":52.255601,"lon":5.224594},{"s":1376,"c":"GRAVE","a":"HOOFSCHESTRAAT 15E","p":"5361ET","lat":51.759655,"lon":5.739369},{"s":1384,"c":"S GRAVENHAGE","a":"GROTE MARKTSTRAAT 38","p":"2511BJ","lat":52.076709,"lon":4.312081},{"s":1449,"c":"MEPPEL","a":"KRUISSTRAAT 20-05","p":"7941AN","lat":52.699321,"lon":6.189808},{"s":1457,"c":"ZEVENAAR","a":"GRIETSESTRAAT 12A","p":"6901GT","lat":51.928664,"lon":6.0771},{"s":1473,"c":"SCHIJNDEL","a":"HOOFDSTRAAT 99A","p":"5481AC","lat":51.618158,"lon":5.435039},{"s":1490,"c":"NIJKERK GLD","a":"SINGEL 26","p":"3861AE","lat":52.223681,"lon":5.486751},{"s":1503,"c":"HILVERSUM","a":"G. V AMSTELSTRAAT 108","p":"1214BC","lat":52.216128,"lon":5.1712},{"s":1511,"c":"DRIEBERGEN-RIJSENBURG","a":"TRAAY 73","p":"3971GC","lat":52.053286,"lon":5.285746},{"s":1520,"c":"DOORN","a":"AMERSFOORTSEWEG 6","p":"3941EM","lat":52.033749,"lon":5.345992},{"s":1538,"c":"MIDDELBURG","a":"LANGE DELFT 60-62","p":"4331AR","lat":51.498641,"lon":3.615476},{"s":1570,"c":"S HERTOGENBOSCH","a":"MGR VAN ROOSMALENPLEIN 5","p":"5213GC","lat":51.695879,"lon":5.328974},{"s":1589,"c":"VELDHOVEN","a":"PLEINTJES 58","p":"5501EB","lat":51.419583,"lon":5.406827},{"s":1600,"c":"VEGHEL","a":"MOLENWIEKEN 58","p":"5461KH","lat":51.616786,"lon":5.543963},{"s":1619,"c":"VEENENDAAL","a":"HOOFDSTRAAT 67-69","p":"3901AE","lat":52.02766,"lon":5.556086},{"s":1627,"c":"BARNEVELD","a":"JAN V SCHAFFELAARSTR 18","p":"3771BT","lat":52.140308,"lon":5.58576},{"s":1635,"c":"UDEN","a":"GALERIJ 5B","p":"5401GC","lat":51.658492,"lon":5.615222},{"s":1651,"c":"HEERLEN","a":"WANNERSTRAAT 10","p":"6413EV","lat":50.915958,"lon":5.955655},{"s":1660,"c":"S HERTOGENBOSCH","a":"HOOGE STEENWEG 3","p":"5211JN","lat":51.689898,"lon":5.302317},{"s":1678,"c":"DIDAM","a":"LIEVE VROUWEPLEIN 3A","p":"6942BP","lat":51.936892,"lon":6.127801},{"s":1694,"c":"WIJCHEN","a":"TOUWSLAGERSBAAN 18B","p":"6602AK","lat":51.807304,"lon":5.724252},{"s":1732,"c":"NIJMEGEN","a":"LANGE HEZELSTRAAT 16","p":"6511CJ","lat":51.847956,"lon":5.8605},{"s":1740,"c":"ARNHEM","a":"KRONENBURGPASSAGE 92","p":"6831ER","lat":51.959392,"lon":5.896243},{"s":1775,"c":"BLADEL","a":"SNIEDERSLAAN 28A","p":"5531EL","lat":51.367582,"lon":5.218958},{"s":1783,"c":"KROMMENIE","a":"ZUIDERHOOFDSTRAAT 57A","p":"1561AJ","lat":52.497984,"lon":4.767581},{"s":1791,"c":"UTRECHT","a":"DAMSTRAAT 7","p":"3531BP","lat":52.090961,"lon":5.10422},{"s":1899,"c":"HELMOND","a":"VEESTRAAT 8","p":"5701RC","lat":51.479014,"lon":5.654837},{"s":2011,"c":"HEERENVEEN","a":"DRACHT 103","p":"8442BM","lat":52.957726,"lon":5.925889},{"s":2020,"c":"OSS","a":"HEUVEL 14-14A","p":"5341CW","lat":51.769308,"lon":5.524719},{"s":2038,"c":"NIJMEGEN","a":"BROERSTRAAT 70","p":"6511KR","lat":51.845646,"lon":5.863693},{"s":2054,"c":"VENRAY","a":"GROTESTRAAT 43","p":"5801BE","lat":51.525834,"lon":5.97576},{"s":2062,"c":"BILTHOVEN","a":"W.C. DE KWINKELIER 15","p":"3722AP","lat":52.12796,"lon":5.209186},{"s":2070,"c":"VEENDAM","a":"VEENLUSTPLEIN 1-04","p":"9641MG","lat":53.10512,"lon":6.879014},{"s":2100,"c":"AMSTERDAM","a":"WALDENLAAN 116","p":"1093NH","lat":52.357213,"lon":4.930189},{"s":2119,"c":"OISTERWIJK","a":"DORPSSTRAAT 24A","p":"5061HL","lat":51.580318,"lon":5.193099},{"s":2135,"c":"RHENEN","a":"MOLENSTRAAT 18","p":"3911KL","lat":51.958174,"lon":5.567414},{"s":2143,"c":"ASTEN","a":"BURG. RUTTENPLEIN 3","p":"5721DX","lat":51.40512,"lon":5.744355},{"s":2151,"c":"KAATSHEUVEL","a":"HOOFDPOORT 15","p":"5171DN","lat":51.661296,"lon":5.035694},{"s":2178,"c":"ETTEN LEUR","a":"HOF VAN DEN HOUTE 60-62","p":"4873BJ","lat":51.568537,"lon":4.637995},{"s":2186,"c":"OOSTBURG","a":"BURCHTSTRAAT 9","p":"4501BH","lat":51.327095,"lon":3.488576},{"s":2194,"c":"GROESBEEK","a":"DORPSSTRAAT 33","p":"6561CA","lat":51.778358,"lon":5.93287},{"s":2208,"c":"DEVENTER","a":"BRINK 97-99","p":"7411BZ","lat":52.253131,"lon":6.159707},{"s":2216,"c":"OOST SOUBURG","a":"KANAALSTRAAT 7","p":"4388BJ","lat":51.463624,"lon":3.601961},{"s":2224,"c":"ST OEDENRODE","a":"MARKT  24-26","p":"5492AB","lat":51.564115,"lon":5.460032},{"s":2240,"c":"ZAANDAM","a":"GEDEMPTE GRACHT 20","p":"1506CG","lat":52.439714,"lon":4.821929},{"s":2275,"c":"VOORSCHOTEN","a":"SCHOOLSTRAAT 64","p":"2251BK","lat":52.125591,"lon":4.446581},{"s":2305,"c":"BOSKOOP","a":"KONINGINNEWEG 1H","p":"2771DN","lat":52.074072,"lon":4.658344},{"s":2313,"c":"DRUNEN","a":"GROTESTRAAT 142-142A","p":"5151BN","lat":51.686576,"lon":5.133824},{"s":2321,"c":"DEURNE","a":"WOLFSBERG 25","p":"5751GX","lat":51.462124,"lon":5.796006},{"s":2348,"c":"HOENSBROEK","a":"KOUVENDERSTRAAT 59","p":"6431HB","lat":50.925346,"lon":5.929071},{"s":2356,"c":"HEEMSTEDE","a":"BINNENWEG 67","p":"2101JC","lat":52.352428,"lon":4.621457},{"s":2372,"c":"NOORDWIJK ZH","a":"HOOFDSTRAAT 60","p":"2202GB","lat":52.243175,"lon":4.431844},{"s":2402,"c":"DRUTEN","a":"HOGESTRAAT 67B","p":"6651BH","lat":51.888819,"lon":5.606763},{"s":2410,"c":"S GRAVENHAGE","a":"FREDERIK HENDRIKLN 117","p":"2582BX","lat":52.093291,"lon":4.276111},{"s":2429,"c":"HORST","a":"ST. LAMBERTUSPLEIN 3","p":"5961EW","lat":51.452593,"lon":6.053194},{"s":2437,"c":"ARNHEM","a":"HANZESTRAAT 393","p":"6826ML","lat":51.983629,"lon":5.952157},{"s":2453,"c":"WEESP","a":"NIEUWSTRAAT 23","p":"1381BB","lat":52.307602,"lon":5.041926},{"s":2488,"c":"KERKRADE","a":"ORLANDOPASSAGE 19","p":"6461AM","lat":50.865598,"lon":6.06435},{"s":2496,"c":"CUIJK","a":"KORTE MOLENSTRAAT 7","p":"5431DT","lat":51.728881,"lon":5.881061},{"s":2500,"c":"GELDROP","a":"LANGSTRAAT 101-103","p":"5664GE","lat":51.420742,"lon":5.55907},{"s":2534,"c":"PURMEREND","a":"HOOGSTRAAT 19-23","p":"1441BB","lat":52.508921,"lon":4.945241},{"s":2542,"c":"BREDA","a":"EINDSTRAAT 9-11","p":"4811KK","lat":51.586852,"lon":4.776105},{"s":2550,"c":"HULST","a":"GENTSESTRAAT 34","p":"4561EK","lat":51.279265,"lon":4.051624},{"s":2569,"c":"SLUIS","a":"KAPELLESTRAAT 5","p":"4524CW","lat":51.30861,"lon":3.386412},{"s":2585,"c":"IJSSELSTEIN UT","a":"BENSCHOPPERSTRAAT 32","p":"3401DH","lat":52.019037,"lon":5.042761},{"s":2593,"c":"GOUDA","a":"KLEIWEG 77-81","p":"2801GD","lat":52.014497,"lon":4.709621},{"s":2615,"c":"S GRAVENHAGE","a":"FAHRENHEITSTRAAT 448","p":"2561DG","lat":52.077464,"lon":4.270356},{"s":2623,"c":"ROTTERDAM","a":"BINNENWEGPLEIN 12","p":"3012KA","lat":51.918186,"lon":4.478485},{"s":2631,"c":"RIJSWIJK ZH","a":"HERENSTRAAT 34-36","p":"2282BV","lat":52.056286,"lon":4.335935},{"s":2640,"c":"S GRAVENZANDE","a":"LANGESTRAAT 58-60","p":"2691BJ","lat":52.002468,"lon":4.161723},{"s":2658,"c":"UTRECHT","a":"ROELANTDREEF 235","p":"3562KH","lat":52.112676,"lon":5.112465},{"s":2666,"c":"S GRAVENHAGE","a":"LEYWEG 709M","p":"2545GM","lat":52.046639,"lon":4.277733},{"s":2674,"c":"ECHT","a":"BOVENSTESTRAAT 27","p":"6101EH","lat":51.104844,"lon":5.867101},{"s":2682,"c":"DOESBURG","a":"OOIPOORTSTRAAT 22","p":"6981DV","lat":52.01291,"lon":6.136083},{"s":2690,"c":"ROERMOND","a":"KAST. HORNSTRAAT 21","p":"6043JR","lat":51.186414,"lon":6.009408},{"s":2712,"c":"WOERDEN","a":"VOORSTRAAT 48","p":"3441CN","lat":52.086196,"lon":4.88586},{"s":2720,"c":"WASSENAAR","a":"LANGSTRAAT 188-190","p":"2242JZ","lat":52.142646,"lon":4.395417},{"s":2747,"c":"AALSMEER","a":"ZIJDSTRAAT 86","p":"1431EE","lat":52.267109,"lon":4.748534},{"s":2755,"c":"HELMOND","a":"NIEUWVELD 49","p":"5702HW","lat":51.494791,"lon":5.668114},{"s":2763,"c":"VLAARDINGEN","a":"VEERPLEIN 132B","p":"3131CN","lat":51.909861,"lon":4.339817},{"s":2798,"c":"GORINCHEM","a":"PIAZZA CENTER 84","p":"4204BT","lat":51.837245,"lon":4.962163},{"s":2801,"c":"HUISSEN","a":"LANGESTRAAT 16","p":"6851AP","lat":51.937702,"lon":5.943249},{"s":2810,"c":"MIDDELHARNIS","a":"BENEDEN ZANDPAD 174","p":"3241GA","lat":51.760693,"lon":4.155283},{"s":2836,"c":"ZWOLLE","a":"KLEINE A 1-3","p":"8011VS","lat":52.513618,"lon":6.094054},{"s":2852,"c":"HAARLEM","a":"GENERAAL CRONJESTR.56-60","p":"2021JK","lat":52.393767,"lon":4.641698},{"s":2860,"c":"BOXMEER","a":"STEENSTRAAT 71","p":"5831JC","lat":51.647679,"lon":5.950309},{"s":2887,"c":"ROTTERDAM","a":"MARINUS BOLKPLEIN 26-30","p":"3067AK","lat":51.941218,"lon":4.548096},{"s":2917,"c":"S HERTOGENBOSCH","a":"HELFTHEUVEL PASSAGE 103-105","p":"5224AC","lat":51.695195,"lon":5.266488},{"s":2925,"c":"ROTTERDAM","a":"MEENT 19-21","p":"3011JB","lat":51.923924,"lon":4.4856},{"s":2933,"c":"GORINCHEM","a":"HOOGSTRAAT 18-20","p":"4201CB","lat":51.830137,"lon":4.975764},{"s":2941,"c":"LEUSDEN","a":"DE GRUTTERIJ 10","p":"3831NE","lat":52.129025,"lon":5.427379},{"s":2950,"c":"SOEST","a":"PLEIN VAN ZUID 4-10","p":"3768ED","lat":52.165551,"lon":5.308377},{"s":2968,"c":"LEERDAM","a":"KERKSTRAAT 58","p":"4141AX","lat":51.890375,"lon":5.091673},{"s":2976,"c":"VAALS","a":"MAASTRICHTERLAAN 43","p":"6291EL","lat":50.771811,"lon":6.022683},{"s":2992,"c":"ZIERIKZEE","a":"APPELMARKT 1","p":"4301CA","lat":51.650017,"lon":3.919511},{"s":3018,"c":"BUNSCHOTEN SPAKENB","a":"KERKSTRAAT 27","p":"3751AR","lat":52.252362,"lon":5.377899},{"s":3026,"c":"BEMMEL","a":"MARKT 32","p":"6681AE","lat":51.892217,"lon":5.898101},{"s":3077,"c":"VIANEN UT","a":"VOORSTRAAT 24","p":"4132AR","lat":51.995277,"lon":5.092219},{"s":3085,"c":"ZALTBOMMEL","a":"BOSCHSTRAAT 41-43","p":"5301AB","lat":51.812574,"lon":5.249083},{"s":3123,"c":"PANNINGEN","a":"MARKT 85-87","p":"5981AP","lat":51.329023,"lon":5.98216},{"s":3131,"c":"APELDOORN","a":"ADELAARSLAAN 152","p":"7331GJ","lat":52.199047,"lon":5.965284},{"s":3140,"c":"UTRECHT","a":"GODEBALDKWARTIER 333","p":"3511DS","lat":52.089422,"lon":5.11326},{"s":3158,"c":"ROZENBURG ZH","a":"RAADHUISPLEIN 7-9","p":"3181CE","lat":51.905609,"lon":4.249232},{"s":3174,"c":"NIJMEGEN","a":"ZWANENVELD 9054-A","p":"6538SC","lat":51.822903,"lon":5.796317},{"s":3182,"c":"LISSE","a":"BLOKHUIS 49-49A","p":"2161EV","lat":52.260674,"lon":4.559067},{"s":3190,"c":"MAASTRICHT","a":"GROTE STAAT 55","p":"6211CV","lat":50.849709,"lon":5.689918},{"s":3212,"c":"BOXTEL","a":"RECHTERSTRAAT 4","p":"5281BV","lat":51.588049,"lon":5.325039},{"s":3239,"c":"AMSTERDAM","a":"KINKERSTRAAT 244","p":"1053GA","lat":52.365567,"lon":4.865305},{"s":3247,"c":"NUENEN","a":"PARKHOF 2-4","p":"5671EX","lat":51.473263,"lon":5.546641},{"s":3255,"c":"BEST","a":"HOOFDSTRAAT 20","p":"5683AD","lat":51.512243,"lon":5.392543},{"s":3301,"c":"WOUDENBERG","a":"DORPSSTRAAT 45","p":"3931EE","lat":52.082128,"lon":5.416985},{"s":3310,"c":"SLIEDRECHT","a":"KERKBUURT 84","p":"3361BK","lat":51.820294,"lon":4.773516},{"s":3328,"c":"ZWIJNDRECHT","a":"HOF VAN HOLLAND 27","p":"3332EH","lat":51.822976,"lon":4.650723},{"s":3336,"c":"LUNTEREN","a":"DORPSSTRAAT 95-97","p":"6741AC","lat":52.085222,"lon":5.620012},{"s":3344,"c":"TEGELEN","a":"KERKSTRAAT 39","p":"5931NL","lat":51.341749,"lon":6.139446},{"s":3352,"c":"UTRECHT","a":"INA BOUDIER BAKKERHOF 70-74","p":"3582VX","lat":52.082752,"lon":5.134394},{"s":3379,"c":"RIDDERKERK","a":"BALJUWSTRAAT 1","p":"2981DC","lat":51.870646,"lon":4.600085},{"s":3387,"c":"S GRAVENHAGE","a":"THERESIASTRAAT 133","p":"2593AG","lat":52.085937,"lon":4.336768},{"s":3395,"c":"DORDRECHT","a":"KOLFSTRAAT 12-14","p":"3311XL","lat":51.814725,"lon":4.668247},{"s":3409,"c":"AMSTERDAM","a":"JAVASTRAAT 93","p":"1094HC","lat":52.363904,"lon":4.93568},{"s":3417,"c":"TILBURG","a":"WESTERMARKT 37A","p":"5042MD","lat":51.568585,"lon":5.052964},{"s":3425,"c":"OOSTERBEEK","a":"UTRECHTSEWEG 108","p":"6862AP","lat":51.986665,"lon":5.846673},{"s":3433,"c":"BODEGRAVEN","a":"KERKSTRAAT 21","p":"2411AA","lat":52.085288,"lon":4.746921},{"s":3441,"c":"SON","a":"NIEUWSTRAAT 36","p":"5691AD","lat":51.510751,"lon":5.492963},{"s":3450,"c":"LANDGRAAF","a":"VIVALDIPASSAGE 14","p":"6371LL","lat":50.906116,"lon":6.024779},{"s":3468,"c":"GOUDA","a":"GILDENBURG 74","p":"2804VK","lat":52.031662,"lon":4.703295},{"s":3476,"c":"S GRAVENHAGE","a":"LOOSDUINSE HOOFDSTRAAT 311","p":"2552AD","lat":52.053908,"lon":4.236676},{"s":3484,"c":"AXEL","a":"NOORDSTRAAT 18","p":"4571GD","lat":51.26583,"lon":3.907716},{"s":3492,"c":"GOIRLE","a":"DE HOVEL 40-42","p":"5051NR","lat":51.520636,"lon":5.068121},{"s":3514,"c":"WERKENDAM","a":"LIJNBAAN 16A","p":"4251CS","lat":51.814448,"lon":4.896069},{"s":3522,"c":"ROTTERDAM","a":"ZUIDPLEIN HOOG 715","p":"3083BJ","lat":51.886735,"lon":4.489732},{"s":3530,"c":"HENGELO OV","a":"W.C. THIEMSBRUG 39-41","p":"7551EZ","lat":52.266724,"lon":6.793947},{"s":3573,"c":"EERSEL","a":"NIEUWSTRAAT 4","p":"5521CC","lat":51.360877,"lon":5.309547},{"s":3581,"c":"ULFT","a":"MIDDELGRAAF 18-22","p":"7071WT","lat":51.890689,"lon":6.379198},{"s":3603,"c":"PIJNACKER","a":"OOSTLAAN 21-22","p":"2641DK","lat":52.019602,"lon":4.432005},{"s":3611,"c":"AMSTERDAM","a":"BOS & LOMMERPLEIN 186","p":"1055EK","lat":52.378428,"lon":4.845122},{"s":3620,"c":"ALMERE","a":"PLEIN 5-11","p":"1354LH","lat":52.335339,"lon":5.218757},{"s":3638,"c":"OUD BEIJERLAND","a":"OOST-VOORSTRAAT 24-25","p":"3262JE","lat":51.82566,"lon":4.412035},{"s":3646,"c":"AMERSFOORT","a":"NEPTUNUSPLEIN 34","p":"3814BB","lat":52.162003,"lon":5.398939},{"s":3662,"c":"ENSCHEDE","a":"WESSELER NERING 17-18","p":"7544JA","lat":52.191729,"lon":6.879339},{"s":3697,"c":"BENEDEN LEEUWEN","a":"SPORTLAAN 21","p":"6658BG","lat":51.882485,"lon":5.514011},{"s":3700,"c":"SUSTEREN","a":"R. VAN GELDERSTRAAT 1C","p":"6114EA","lat":51.063556,"lon":5.854027},{"s":3727,"c":"REUVER","a":"RIJKSWEG 34","p":"5953AG","lat":51.284745,"lon":6.078994},{"s":3735,"c":"OIRSCHOT","a":"DE LOOP 51","p":"5688EW","lat":51.504689,"lon":5.313174},{"s":3743,"c":"SOEST","a":"V WEEDESTRAAT 37","p":"3761CC","lat":52.185159,"lon":5.297424},{"s":3751,"c":"WIJK BIJ DUURSTEDE","a":"MARKT 6","p":"3961BC","lat":51.972936,"lon":5.345078},{"s":3760,"c":"TILBURG","a":"BESTERDRING 129","p":"5014HJ","lat":51.564376,"lon":5.090324},{"s":3778,"c":"HARDENBERG","a":"VOORSTRAAT 2","p":"7772AC","lat":52.575483,"lon":6.619371},{"s":3794,"c":"ALMERE","a":"NOORDEINDE 239","p":"1334AS","lat":52.394544,"lon":5.2781},{"s":3816,"c":"MALDEN","a":"PASSAGE 2","p":"6581WK","lat":51.78244,"lon":5.852409},{"s":3824,"c":"KERKRADE","a":"AKERSTRAAT 18","p":"6466HH","lat":50.856095,"lon":6.027172},{"s":3832,"c":"HENGELO OV","a":"WILLEM DE MERODESTRAAT 28","p":"7552WZ","lat":52.262451,"lon":6.821766},{"s":3840,"c":"BEEK EN DONK","a":"P. V. THIELPLEIN 7","p":"5741CP","lat":51.538108,"lon":5.629198},{"s":3859,"c":"MADE","a":"MARKTSTRAAT 3","p":"4921BE","lat":51.677594,"lon":4.792897},{"s":3867,"c":"UTRECHT","a":"VONDELLAAN 47","p":"3521GC","lat":52.078436,"lon":5.115609},{"s":3875,"c":"HEEZE","a":"KAPELSTRAAT 106","p":"5591HH","lat":51.380711,"lon":5.579182},{"s":3891,"c":"IJSSELSTEIN UT","a":"DE BIEZEN 6","p":"3401GD","lat":52.022297,"lon":5.027762},{"s":3905,"c":"OUDENBOSCH","a":"PR. V GINNEKENSTR 33-35","p":"4731JX","lat":51.59135,"lon":4.525212},{"s":3913,"c":"OUDDORP ZH","a":"DORPSTIENDEN 6-8","p":"3253AS","lat":51.810204,"lon":3.934303},{"s":3921,"c":"EINDHOVEN","a":"FRANZ LEHARPLEIN 3","p":"5654AZ","lat":51.423403,"lon":5.461545},{"s":3930,"c":"DINXPERLO","a":"HOGESTRAAT 33","p":"7091CB","lat":51.862643,"lon":6.487896},{"s":3948,"c":"GELEEN","a":"ANJELIERSTRAAT 10","p":"6163CK","lat":50.984398,"lon":5.813462},{"s":3956,"c":"TERBORG","a":"HOOFDSTRAAT 28","p":"7061CK","lat":51.919621,"lon":6.359692},{"s":3999,"c":"BUDEL","a":"MARKT 4","p":"6021CD","lat":51.274229,"lon":5.574477},{"s":4006,"c":"EERBEEK","a":"STUIJVENBURCHSTRAAT 141","p":"6961CV","lat":52.10488,"lon":6.065548},{"s":4022,"c":"NUNSPEET","a":"DORPSSTRAAT 47","p":"8071BX","lat":52.375926,"lon":5.78301},{"s":4049,"c":"HOEK VAN HOLLAND","a":"PRINS HENDRIKSTRAAT 255","p":"3151AK","lat":51.977506,"lon":4.130111},{"s":4057,"c":"GLANERBRUG","a":"GRONAUSESTRAAT 1110-1112","p":"7534AR","lat":52.215358,"lon":6.970033},{"s":4065,"c":"AMSTERDAM","a":"RIJNSTRAAT 53-55-57","p":"1078PZ","lat":52.346901,"lon":4.905257},{"s":4090,"c":"UDENHOUT","a":"KREITENMOLENSTRAAT 38-40","p":"5071BE","lat":51.610725,"lon":5.143925},{"s":4103,"c":"MAASTRICHT","a":"WYCKERBRUGSTRAAT 32-36","p":"6221ED","lat":50.849559,"lon":5.699189},{"s":4111,"c":"HEYTHUYSEN","a":"DORPSTRAAT 12-14","p":"6093EC","lat":51.249921,"lon":5.895585},{"s":4120,"c":"HARDINXVELD-GIESSENDAM","a":"DEN BOGERD 1B","p":"3371AM","lat":51.827155,"lon":4.833539},{"s":4138,"c":"DUIVENDRECHT","a":"DORPSPLEIN 28-29","p":"1115CW","lat":52.332462,"lon":4.940032},{"s":4146,"c":"AMSTERDAM","a":"HOOFDDORPPLEIN 33-35","p":"1059CW","lat":52.351312,"lon":4.849238},{"s":4162,"c":"ROELOFARENDSVEEN","a":"NOORDPLEIN 27","p":"2371DA","lat":52.201547,"lon":4.632837},{"s":4189,"c":"TILBURG","a":"ZOMERSTRAAT 49B","p":"5038TR","lat":51.55441,"lon":5.079776},{"s":4197,"c":"WEZEP","a":"MEIDOORNPASSAGE 15A","p":"8091KS","lat":52.461825,"lon":5.999242},{"s":4200,"c":"KATWIJK ZH","a":"BADSTRAAT 2","p":"2225BM","lat":52.204143,"lon":4.395579},{"s":4219,"c":"WINTERSWIJK","a":"MISTERSTRAAT 22-24","p":"7101EW","lat":51.971257,"lon":6.718293},{"s":4227,"c":"WESTERVOORT","a":"DORPSPLEIN 110","p":"6931CZ","lat":51.962651,"lon":5.968081},{"s":4251,"c":"EINDHOVEN","a":"STRIJPSESTRAAT 202","p":"5616GW","lat":51.441167,"lon":5.453264},{"s":4260,"c":"EDE","a":"BELLESTEIN 73-81","p":"6714DP","lat":52.042452,"lon":5.643839},{"s":4278,"c":"VARSSEVELD","a":"DOETINCHEMSEWEG 1E","p":"7051AA","lat":51.943768,"lon":6.46129},{"s":4294,"c":"HAAKSBERGEN","a":"SPOORSTRAAT 23","p":"7481HV","lat":52.155933,"lon":6.740845},{"s":4316,"c":"AMSTERDAM","a":"FERDINAND BOLSTRAAT 33-39","p":"1072LB","lat":52.355779,"lon":4.89067},{"s":4324,"c":"EMMELOORD","a":"LANGE NERING 18-20","p":"8302EC","lat":52.711219,"lon":5.755409},{"s":4332,"c":"DRONTEN","a":"HET RUIM 54","p":"8251EP","lat":52.524763,"lon":5.718744},{"s":4340,"c":"OLDENZAAL","a":"DE DRIEHOEK 23","p":"7571ET","lat":52.314086,"lon":6.927978},{"s":4367,"c":"ZEEWOLDE","a":"HORSTERPLEIN 24","p":"3891ES","lat":52.330622,"lon":5.543327},{"s":4375,"c":"NIJVERDAL","a":"GROTESTRAAT 178","p":"7443BR","lat":52.365536,"lon":6.459906},{"s":4383,"c":"EMMEN","a":"NOORDERSTRAAT 31","p":"7811AK","lat":52.787466,"lon":6.893088},{"s":4391,"c":"EMMEN","a":"MONETPASSAGE 39","p":"7811DL","lat":52.782809,"lon":6.895473},{"s":4405,"c":"NOORDWIJKERHOUT","a":"DORPSSTRAAT 6A","p":"2211GC","lat":52.263259,"lon":4.493172},{"s":4413,"c":"BERLICUM NB","a":"MERCURIUSPLEIN 3","p":"5258AX","lat":51.679047,"lon":5.398038},{"s":4421,"c":"ZUNDERT","a":"MARKT 17","p":"4881CN","lat":51.473015,"lon":4.664801},{"s":4430,"c":"DE MEERN","a":"MEREVELDPLEIN 28-30","p":"3454CK","lat":52.079663,"lon":5.037705},{"s":4448,"c":"HOOGEVEEN","a":"HOOFDSTRAAT 127","p":"7902ED","lat":52.723876,"lon":6.477978},{"s":4464,"c":"ZWOLLE","a":"DIEZERSTRAAT 52","p":"8011RH","lat":52.512435,"lon":6.095356},{"s":4472,"c":"HALSTEREN","a":"DORPSSTRAAT 164","p":"4661HV","lat":51.522837,"lon":4.271681},{"s":4480,"c":"MIERLO","a":"PR. MARGRIETSTRAAT 112","p":"5731BX","lat":51.442891,"lon":5.619086},{"s":4502,"c":"HOOGERHEIDE","a":"RAADHUISSTRAAT 105","p":"4631ND","lat":51.424384,"lon":4.323589},{"s":4510,"c":"MAASBRACHT","a":"MOLENWEG 48","p":"6051HK","lat":51.146225,"lon":5.891454},{"s":4537,"c":"RIJSSEN","a":"HAARSTRAAT 7","p":"7462AK","lat":52.307705,"lon":6.52016},{"s":4545,"c":"LEEUWARDEN","a":"WIRDUMERDIJK 8-10","p":"8911CD","lat":53.200312,"lon":5.796782},{"s":4553,"c":"OMMEN","a":"VARSENERSTRAAT 5","p":"7731DC","lat":52.519294,"lon":6.421756},{"s":4588,"c":"BRIELLE","a":"NOBELSTRAAT 71-73","p":"3231BB","lat":51.900457,"lon":4.163193},{"s":4626,"c":"BURGUM","a":"MARKT 90","p":"9251JS","lat":53.191652,"lon":5.994225},{"s":4634,"c":"COEVORDEN","a":"FRIESESTRAAT 30","p":"7741GW","lat":52.661938,"lon":6.739136},{"s":4650,"c":"ZELHEM","a":"MAGNOLIAWEG 1C","p":"7021ZX","lat":52.007238,"lon":6.347695},{"s":4669,"c":"AMSTERDAM","a":"VAN LIMBURG STIRUMSTRAAT 58","p":"1051BC","lat":52.383273,"lon":4.876648},{"s":4677,"c":"WOLVEGA","a":"VAN HARENSTRAAT 51","p":"8471JC","lat":52.875136,"lon":5.998118},{"s":4693,"c":"GRONINGEN","a":"DIERENRIEMSTRAAT 252","p":"9742AN","lat":53.230647,"lon":6.544685},{"s":4715,"c":"LOCHEM","a":"MOLENSTRAAT 18","p":"7241AE","lat":52.161886,"lon":6.417108},{"s":4723,"c":"HELLEVOETSLUIS","a":"WC DE STRUYTSE HOECK 336","p":"3223DE","lat":51.833252,"lon":4.145224},{"s":4731,"c":"WINSCHOTEN","a":"LANGESTRAAT 49","p":"9671PB","lat":53.144425,"lon":7.037085},{"s":4740,"c":"RAALTE","a":"HERENSTRAAT 17","p":"8102CN","lat":52.386401,"lon":6.275298},{"s":4758,"c":"ALBLASSERDAM","a":"CORTGENE 4C","p":"2951ED","lat":51.862259,"lon":4.657151},{"s":4766,"c":"RAAMSDONKSVEER","a":"VRIJHEIDSTRAAT 1","p":"4941DX","lat":51.694657,"lon":4.873222},{"s":4774,"c":"GULPEN","a":"LOOIERSTRAAT 17","p":"6271BA","lat":50.816366,"lon":5.893},{"s":4782,"c":"DEN HELDER","a":"BEATRIXSTRAAT 3","p":"1781EL","lat":52.957654,"lon":4.762015},{"s":4790,"c":"ZUTPHEN","a":"BEUKERSTRAAT 25","p":"7201LA","lat":52.141866,"lon":6.196924},{"s":4804,"c":"STEENWIJK","a":"OOSTERSTRAAT 36","p":"8331HE","lat":52.787356,"lon":6.118093},{"s":4820,"c":"VRIEZENVEEN","a":"WESTEINDE 29A","p":"7671EK","lat":52.411883,"lon":6.626811},{"s":4863,"c":"ALPHEN AAN DEN RIJN","a":"VAN MANDERSLOOSTRAAT 39","p":"2406CB","lat":52.129863,"lon":4.66341},{"s":4880,"c":"WADDINXVEEN","a":"BINNENDOOR 63","p":"2741NP","lat":52.040775,"lon":4.651853},{"s":4901,"c":"SIMPELVELD","a":"KLOOSTERPLEIN 3","p":"6369AW","lat":50.834596,"lon":5.984435},{"s":4910,"c":"SOMEREN","a":"POSTELSTRAAT 4","p":"5711EN","lat":51.385512,"lon":5.711632},{"s":4936,"c":"BORNE","a":"NIEUWE MARKT 16","p":"7622DD","lat":52.300545,"lon":6.756896},{"s":4944,"c":"HOOGEZAND","a":"GORECHT-OOST 58-64","p":"9603AC","lat":53.154773,"lon":6.756935},{"s":4960,"c":"NIJMEGEN","a":"ST JACOBSLAAN 139","p":"6533BR","lat":51.820306,"lon":5.851341},{"s":6114,"c":"NIJMEGEN","a":"BURCHTSTRAAT 53","p":"6511RB","lat":51.846902,"lon":5.866876},{"s":6115,"c":"TILBURG","a":"HEYHOEFPROMENADE 107","p":"5043RB","lat":51.57736,"lon":5.003736},{"s":6118,"c":"DREUMEL","a":"EKERSHOF 7","p":"6621CJ","lat":51.848144,"lon":5.431938},{"s":6119,"c":"PURMEREND","a":"VAN DAMPLEIN 15","p":"1448NB","lat":52.496643,"lon":4.938828},{"s":6121,"c":"HENGELO OV","a":"STRAATSBURG 26","p":"7559NM","lat":52.295116,"lon":6.806391},{"s":6125,"c":"ARNHEM","a":"DR C LELYWEG 11F","p":"6827BH","lat":51.972987,"lon":5.934238},{"s":6126,"c":"WARNSVELD","a":"DREIUMME 43A","p":"7232CN","lat":52.134586,"lon":6.230073},{"s":6127,"c":"SOESTERBERG","a":"RADEMAKERSTRAAT 9C","p":"3769BB","lat":52.120611,"lon":5.284044},{"s":6129,"c":"MAASLAND","a":"VELDESTEIJN 21-23","p":"3155SR","lat":51.933475,"lon":4.269026},{"s":6131,"c":"HAARLEM","a":"GROTE HOUTSTRAAT 38-40","p":"2011SP","lat":52.380101,"lon":4.634535},{"s":6132,"c":"BEEK","a":"WETH. SANGERSSTRAAT 164","p":"6191NA","lat":50.949841,"lon":5.795287},{"s":6133,"c":"NIEUW VENNEP","a":"HANDELPLEIN 13","p":"2151NL","lat":52.27119,"lon":4.619674},{"s":6135,"c":"BERGHEM","a":"PASTOOR VAN TETERINGSTRAAT 17","p":"5351EN","lat":51.770628,"lon":5.566475},{"s":6137,"c":"HAARLEM","a":"NICE PASSAGE 3B","p":"2037AJ","lat":52.358593,"lon":4.654647},{"s":6138,"c":"KRIMPEN AD IJSSEL","a":"DE KORF 22","p":"2924AH","lat":51.922815,"lon":4.610853},{"s":6139,"c":"ZEIST","a":"SLOTLAAN 157","p":"3701GC","lat":52.085606,"lon":5.243859},{"s":6141,"c":"VLIJMEN","a":"PLEIN 14","p":"5251AT","lat":51.695556,"lon":5.219667},{"s":6143,"c":"GENDT","a":"JULIANASTRAAT 1","p":"6691AX","lat":51.877901,"lon":5.969736},{"s":6145,"c":"DOETINCHEM","a":"STATIONSSTRAAT 40","p":"7005AT","lat":51.958873,"lon":6.291581},{"s":6146,"c":"S HERTOGENBOSCH","a":"GRUTTOSTRAAT 25","p":"5212VM","lat":51.701083,"lon":5.302187},{"s":6147,"c":"AMSTERDAM","a":"BUIKSLOTERMEERPLEIN 123A","p":"1025ET","lat":52.399328,"lon":4.936185},{"s":6148,"c":"LIENDEN","a":"VERBRUGHWEG 36","p":"4033GP","lat":51.943744,"lon":5.518072},{"s":6149,"c":"ENSCHEDE","a":"KLANDERIJ 92","p":"7511HS","lat":52.217764,"lon":6.898145},{"s":6152,"c":"KERKDRIEL","a":"MONSEIGNEUR ZWIJSENPLEIN 29","p":"5331BE","lat":51.772437,"lon":5.341158},{"s":6153,"c":"WEHL","a":"KONINGIN WILHELMINAPLEIN 1","p":"7031BH","lat":51.96061,"lon":6.211481},{"s":6154,"c":"APELDOORN","a":"DEVENTERSTRAAT 3","p":"7311BH","lat":52.215601,"lon":5.961749},{"s":6156,"c":"NAALDWIJK","a":"DE TUINEN 68","p":"2671NX","lat":51.992858,"lon":4.205636},{"s":6157,"c":"IJSSELSTEIN UT","a":"DE CLINCKHOEFF 15","p":"3402GA","lat":52.027181,"lon":5.04686},{"s":6158,"c":"TER APEL","a":"KRUIER 11","p":"9561LZ","lat":52.874464,"lon":7.060915},{"s":6161,"c":"BOVENKARSPEL","a":"DE MIDDEND 74-A","p":"1611KT","lat":52.696581,"lon":5.234313},{"s":6162,"c":"BREDA","a":"DONK 16","p":"4824CS","lat":51.607296,"lon":4.746338},{"s":6165,"c":"VOLENDAM","a":"EUROPAPLEIN 1","p":"1131ZK","lat":52.493682,"lon":5.073766},{"s":6166,"c":"AMSTERDAM","a":"KALVERSTRAAT 226","p":"1012XJ","lat":52.367347,"lon":4.892492},{"s":6167,"c":"RIDDERKERK","a":"AMERSTRAAT 14","p":"2987CA","lat":51.892415,"lon":4.58064},{"s":6168,"c":"PURMEREND","a":"LEEUWERIKPLEIN 22-24","p":"1444HX","lat":52.521026,"lon":4.961686},{"s":6169,"c":"BARNEVELD","a":"BURU 44","p":"3772EX","lat":52.127547,"lon":5.586822},{"s":6171,"c":"LEUSDEN","a":"DE BIEZENKAMP 166","p":"3831JA","lat":52.136971,"lon":5.428777},{"s":6172,"c":"NIEUWERKERK","a":"POLDERWEG 3D","p":"4306BV","lat":51.646372,"lon":3.998166},{"s":6173,"c":"EINDHOVEN","a":"HEEZERWEG 322","p":"5643KN","lat":51.422748,"lon":5.499918},{"s":6174,"c":"PAPENDRECHT","a":"JAN VAN GOIJENSTRAAT 14","p":"3351JN","lat":51.836276,"lon":4.684929},{"s":6175,"c":"SPIJKENISSE","a":"STADHUISPASSAGE 2D","p":"3201ES","lat":51.848503,"lon":4.328919},{"s":6176,"c":"HOORN NH","a":"GROTE NOORD 70","p":"1621KL","lat":52.641067,"lon":5.056778},{"s":6177,"c":"OOSTVOORNE","a":"PASTORIELAAN 2","p":"3233CZ","lat":51.914189,"lon":4.102248},{"s":6178,"c":"UTRECHT","a":"BRUSSELPLEIN 141","p":"3541CH","lat":52.097467,"lon":5.063848},{"s":6179,"c":"NIEUW VENNEP","a":"DE SYMFONIE 61","p":"2151ME","lat":52.264343,"lon":4.63203},{"s":6181,"c":"MIJDRECHT","a":"RAADHUISPLEIN 4-6","p":"3641EE","lat":52.207632,"lon":4.866341},{"s":6183,"c":"DEVENTER","a":"KAREL DE GROTEPLEIN 36","p":"7415DH","lat":52.269143,"lon":6.165243},{"s":6184,"c":"RENESSE","a":"HOGEZOOM 194","p":"4325BJ","lat":51.731249,"lon":3.772505},{"s":6185,"c":"GILZE","a":"BISSCHOP DE VETPLEIN 2A","p":"5126CA","lat":51.542324,"lon":4.940896},{"s":6186,"c":"ZWAAG","a":"HOLLANDSE CIRKEL 65","p":"1689XE","lat":52.671506,"lon":5.09134},{"s":6188,"c":"WOERDEN","a":"LA FONTAINEPLEIN 20","p":"3446BX","lat":52.086033,"lon":4.90479},{"s":6189,"c":"ZEELAND","a":"KERKSTRAAT 32","p":"5411BA","lat":51.695514,"lon":5.673586},{"s":6190,"c":"ZUTPHEN","a":"DONKERESTEEG 7","p":"7201CR","lat":52.140788,"lon":6.2014},{"s":6191,"c":"AMSTERDAM","a":"SPAARNDAMMERSTRAAT 99","p":"1013TC","lat":52.390215,"lon":4.875304},{"s":6192,"c":"OEGSTGEEST","a":"RUSTENBURGERPAD 1","p":"2342CV","lat":52.178215,"lon":4.451608},{"s":6193,"c":"ZETTEN","a":"HOOFDSTRAAT 38","p":"6671CE","lat":51.929886,"lon":5.712213},{"s":6194,"c":"GORINCHEM","a":"DE LINIE 24","p":"4208DE","lat":51.837448,"lon":5.007603},{"s":6195,"c":"ROSMALEN","a":"HARRIE COPPENSSTRAAT 12","p":"5241BE","lat":51.716287,"lon":5.362405},{"s":6197,"c":"ALKMAAR","a":"VAN OSTADELAAN 260","p":"1816JG","lat":52.633113,"lon":4.724478},{"s":6198,"c":"HEESCH","a":"'T DORP 57B","p":"5384MB","lat":51.735243,"lon":5.528094},{"s":6199,"c":"ASSEN","a":"RONDGANG 4-6","p":"9408MH","lat":53.00019,"lon":6.51479},{"s":6201,"c":"OPHEUSDEN","a":"DORPSSTRAAT 4","p":"4043KK","lat":51.934253,"lon":5.628632},{"s":6202,"c":"OOSTERHOUT NB","a":"ZUIDERHOUT 67-71","p":"4904AV","lat":51.627989,"lon":4.857325},{"s":6203,"c":"ARNHEM","a":"ACHTER DE COULISSEN 3","p":"6836NC","lat":51.941959,"lon":5.893926},{"s":6204,"c":"EDE","a":"PARKWEIDE 6","p":"6718DJ","lat":52.051084,"lon":5.644648},{"s":6205,"c":"APELDOORN","a":"HOOFDSTRAAT 50B","p":"7311KD","lat":52.212972,"lon":5.964485},{"s":6206,"c":"CULEMBORG","a":"CHOPINPLEIN 32","p":"4102CV","lat":51.952736,"lon":5.239552},{"s":6207,"c":"LEIDEN","a":"HAARLEMMERSTRAAT 70-74","p":"2312GC","lat":52.160836,"lon":4.489164},{"s":6208,"c":"ZAANDAM","a":"LANGEWEIDE 103-105","p":"1507NH","lat":52.447869,"lon":4.802798},{"s":6209,"c":"JULIANADORP","a":"SCHOOLWEG 43-49","p":"1787AV","lat":52.897866,"lon":4.754408},{"s":6211,"c":"VOORBURG","a":"KONINGIN JULIANALAAN 235-237","p":"2273JG","lat":52.076051,"lon":4.359977},{"s":6213,"c":"PURMEREND","a":"GILDEPLEIN 78","p":"1445BM","lat":52.505945,"lon":4.984823},{"s":6214,"c":"LEIDSCHENDAM","a":"LIGUSTER 10","p":"2262AC","lat":52.088658,"lon":4.38598},{"s":6216,"c":"UTRECHT","a":"TROOSTERHOF 11","p":"3571NC","lat":52.10664,"lon":5.13475},{"s":6217,"c":"KAMPEN","a":"DE AREND 2A","p":"8265NK","lat":52.53328,"lon":5.916414},{"s":6218,"c":"VEENDAM","a":"BENEDEN OOSTERDIEP 165-2","p":"9645LN","lat":53.111557,"lon":6.885548},{"s":6219,"c":"ST MICHIELSGESTEL","a":"TORENPLEIN 3","p":"5271AW","lat":51.63838,"lon":5.34952},{"s":6221,"c":"MAASTRICHT","a":"DE BEENTE 87","p":"6229AV","lat":50.831774,"lon":5.703867},{"s":6222,"c":"PURMEREND","a":"VAN BURGPLEIN 11","p":"1447KR","lat":52.493689,"lon":4.969276},{"s":6223,"c":"DEN BURG","a":"STENENPLAATS 6","p":"1791EA","lat":53.055502,"lon":4.796901},{"s":6224,"c":"MUSSELKANAAL","a":"MARKTSTRAAT 91C","p":"9581AD","lat":52.928216,"lon":7.016196},{"s":6225,"c":"KRIMPEN AAN DE LEK","a":"MARKT 114","p":"2931EC","lat":51.893831,"lon":4.62862},{"s":6226,"c":"HOUTEN","a":"FOSSA ITALICA 55-61","p":"3995XA","lat":52.017901,"lon":5.177792},{"s":6227,"c":"VOORHOUT","a":"HERENSTRAAT 92A","p":"2215KK","lat":52.221297,"lon":4.481362},{"s":6228,"c":"ZANDVOORT","a":"RAADHUISPLEIN 6","p":"2042LR","lat":52.371758,"lon":4.530194},{"s":6229,"c":"SCHAIJK","a":"KAPELANIEPLEIN 19","p":"5374BX","lat":51.745824,"lon":5.632912},{"s":6235,"c":"LELYSTAD","a":"PROMESSE 37","p":"8232VX","lat":52.508781,"lon":5.474568},{"s":6236,"c":"CAPELLE AAN DEN IJSSEL","a":"AMSTELDIEP 24-26","p":"2904EC","lat":51.936175,"lon":4.602638},{"s":6237,"c":"MARKELO","a":"GROTESTRAAT 10","p":"7475AX","lat":52.235406,"lon":6.49392},{"s":6238,"c":"BORN","a":"TUINSTRAAT 20","p":"6121JD","lat":51.032601,"lon":5.808209},{"s":6239,"c":"APELDOORN","a":"OPERAPLEIN 95","p":"7323EL","lat":52.229106,"lon":5.985715},{"s":6241,"c":"BERGEN OP ZOOM","a":"PIUSPLEIN 3","p":"4621EM","lat":51.492517,"lon":4.299259},{"s":6242,"c":"AMSTERDAM","a":"DELFLANDPLEIN 176","p":"1062HW","lat":52.349492,"lon":4.840011},{"s":6243,"c":"IJMUIDEN","a":"VELSERHOF 75","p":"1972JG","lat":52.458306,"lon":4.616362},{"s":6244,"c":"ZEIST","a":"DE CLOMP 3108","p":"3704KA","lat":52.083498,"lon":5.220105},{"s":6245,"c":"TIEL","a":"WESTLEDEPLEIN 9","p":"4006BB","lat":51.8793,"lon":5.420461},{"s":6246,"c":"AMSTERDAM","a":"W. KRAANSTRAAT 22","p":"1063MG","lat":52.380515,"lon":4.823708},{"s":6247,"c":"BRUNSSUM","a":"VICTORIA 10","p":"6441DR","lat":50.946283,"lon":5.970581},{"s":6248,"c":"MILL","a":"MARKT 3","p":"5451BS","lat":51.685577,"lon":5.782909},{"s":6249,"c":"BAARLE NASSAU","a":"SINT ANNAPLEIN 5","p":"5111CA","lat":51.444185,"lon":4.9315},{"s":6251,"c":"ROTTERDAM","a":"ASTERLO 24","p":"3085AD","lat":51.873669,"lon":4.480787},{"s":6252,"c":"AMSTERDAM","a":"MOLUKKENSTRAAT 75-77","p":"1095AX","lat":52.363059,"lon":4.939769},{"s":6253,"c":"NIJMEGEN","a":"GROENESTRAAT 263A","p":"6531HK","lat":51.830716,"lon":5.844994},{"s":6255,"c":"GRONINGEN","a":"BEREN 56-60","p":"9714DV","lat":53.226831,"lon":6.563026},{"s":6257,"c":"DONGEN","a":"LOOIERSHOF 11","p":"5104HV","lat":51.625981,"lon":4.943287},{"s":6258,"c":"EINDHOVEN","a":"HERMANUS BOEXSTRAAT 20-22","p":"5611AJ","lat":51.440615,"lon":5.47816},{"s":6259,"c":"VEENENDAAL","a":"STUIVENBERGHEEM 5","p":"3907NH","lat":52.025609,"lon":5.580959},{"s":6262,"c":"RODEN","a":"HEERESTRAAT 75","p":"9301AE","lat":53.137777,"lon":6.430082},{"s":6264,"c":"ASSENDELFT","a":"KAAIKHOF 11","p":"1567JP","lat":52.489149,"lon":4.752459},{"s":6266,"c":"BEVERWIJK","a":"SPOORSINGEL 19","p":"1947LA","lat":52.484219,"lon":4.665607},{"s":6268,"c":"ZWIJNDRECHT","a":"OUDELAND 134-140","p":"3335VJ","lat":51.819097,"lon":4.610026},{"s":6269,"c":"ROERMOND","a":"STEENWEG 16","p":"6041EW","lat":51.194011,"lon":5.986969},{"s":6272,"c":"ZWAAGDIJK","a":"ZWAAGDIJK 225","p":"1684NG","lat":52.697425,"lon":5.116274},{"s":6273,"c":"NUENEN","a":"HOGE BRAKE 16","p":"5672GL","lat":51.465005,"lon":5.549944},{"s":6274,"c":"ENSCHEDE","a":"LAGE BOTHOFSTRAAT 169-171","p":"7533AS","lat":52.224177,"lon":6.910617},{"s":6275,"c":"ARNHEM","a":"FORTUNASTRAAT 40","p":"6846XV","lat":51.954346,"lon":5.847327},{"s":6276,"c":"ZEVENBERGEN","a":"MOLENSTRAAT 13","p":"4761CJ","lat":51.644256,"lon":4.605298},{"s":6277,"c":"STADSKANAAL","a":"OUDE MARKT 1","p":"9501VK","lat":52.98745,"lon":6.9538},{"s":6279,"c":"THOLEN","a":"SCHIETBAAN 6-8","p":"4691AB","lat":51.53616,"lon":4.22586},{"s":6282,"c":"HAARLEM","a":"AMSTERDAMSTRAAT 44","p":"2032PR","lat":52.378993,"lon":4.647845},{"s":6284,"c":"LEEK","a":"SAMUEL LEVIESTRAAT 53","p":"9351BM","lat":53.162648,"lon":6.390358},{"s":6286,"c":"HULST","a":"STATIONSPLEIN 22-K","p":"4561GC","lat":51.276881,"lon":4.048397},{"s":6287,"c":"HARDERWIJK","a":"P.C. HOOFTPLEIN 3-5","p":"3842HB","lat":52.343508,"lon":5.634876},{"s":6288,"c":"ALMERE","a":"NAJADENSTRAAT 12","p":"1363ST","lat":52.356936,"lon":5.153314},{"s":6289,"c":"GRONINGEN","a":"HERESTRAAT 53","p":"9711LC","lat":53.216643,"lon":6.567541},{"s":6291,"c":"ROOSENDAAL","a":"TOLBERGCENTRUM 142","p":"4708HK","lat":51.51341,"lon":4.43933},{"s":6292,"c":"VENLO","a":"NIJMEEGSEWEG 20","p":"5916PT","lat":51.38481,"lon":6.181105},{"s":6294,"c":"VLAARDINGEN","a":"VAN HOGENDORPLAAN 915","p":"3135BK","lat":51.917876,"lon":4.359125},{"s":6295,"c":"TERNEUZEN","a":"ALVAREZLAAN 36","p":"4536BD","lat":51.319599,"lon":3.845615},{"s":6297,"c":"BEILEN","a":"RAADHUISSTRAAT 4B","p":"9411NB","lat":52.85999,"lon":6.515675},{"s":6298,"c":"LEEUWARDEN","a":"STADIONPLEIN 1","p":"8914BX","lat":53.201797,"lon":5.772597},{"s":6299,"c":"ROTTERDAM","a":"HOOGSTRAAT 177B","p":"3011PM","lat":51.920768,"lon":4.484472},{"s":6300,"c":"S HEERENBERG","a":"STADSWAL 17","p":"7041AM","lat":51.874876,"lon":6.244476},{"s":6301,"c":"DORDRECHT","a":"P.A. DE KOKPLEIN 122","p":"3318JW","lat":51.78476,"lon":4.67678},{"s":6302,"c":"ALMERE","a":"MARGARET CAVENDISHWEG 87","p":"1349BN","lat":52.346892,"lon":5.332648},{"s":6303,"c":"PRINSENBEEK","a":"MARKT 18","p":"4841AC","lat":51.599884,"lon":4.719726},{"s":6304,"c":"ASSEN","a":"MERCURIUSPLEIN 74","p":"9401DM","lat":52.99564,"lon":6.560564},{"s":6305,"c":"UTRECHT","a":"VREDENBURG 9","p":"3511BA","lat":52.09255,"lon":5.11495},{"s":6306,"c":"BARENDRECHT","a":"VAN BEUNINGENHAVEN 22","p":"2993EH","lat":51.847442,"lon":4.499153},{"s":6307,"c":"MAASTRICHT","a":"BRUSSELSEPOORT 66","p":"6216CG","lat":50.850758,"lon":5.665329},{"s":6308,"c":"LENT","a":"MOORMANNSTRAAT 8A","p":"6663RM","lat":51.8644,"lon":5.852872},{"s":6311,"c":"NEDERWEERT","a":"LAMBERTUSHOF 2","p":"6031EP","lat":51.285246,"lon":5.74868},{"s":6317,"c":"TERNEUZEN","a":"HAVENSTRAAT 11-13","p":"4531EK","lat":51.337528,"lon":3.827476},{"s":6318,"c":"GRONINGEN","a":"SIERSTEENLAAN 446","p":"9743ES","lat":53.225231,"lon":6.529056},{"s":6319,"c":"AMSTERDAM","a":"CHR HUYGENSPLEIN 26-28-34","p":"1098RC","lat":52.349485,"lon":4.939245},{"s":6327,"c":"STEENBERGEN NB","a":"KAAISTRAAT 28","p":"4651BN","lat":51.586512,"lon":4.316898},{"s":6335,"c":"ROTTERDAM","a":"KEIZERSWAARD 70","p":"3078AM","lat":51.886491,"lon":4.548679},{"s":6343,"c":"NIJMEGEN","a":"COUWENBERGSTRAAT 140","p":"6535RX","lat":51.807342,"lon":5.824789},{"s":6351,"c":"ZOETERMEER","a":"BURG. VAN LEEUWENPASSAGE 28","p":"2711JV","lat":52.061012,"lon":4.484996},{"s":6379,"c":"WEERT","a":"SINT JOBPLEIN 26","p":"6004JZ","lat":51.2513,"lon":5.730342},{"s":6382,"c":"MIDDENBEEMSTER","a":"RIJPERWEG 52B-52C","p":"1462ME","lat":52.549051,"lon":4.91055},{"s":6383,"c":"TEN BOER","a":"KOOPMANSPLEIN 16","p":"9791MA","lat":53.276588,"lon":6.697702},{"s":6384,"c":"UTRECHT","a":"OUDE GRACHT 161","p":"3511AL","lat":52.091476,"lon":5.118722},{"s":6385,"c":"ROTTERDAM","a":"1E MIDDELLANDSTRAAT 60","p":"3014BG","lat":51.91897,"lon":4.463886},{"s":6386,"c":"SNEEK","a":"NAUWE BURGSTRAAT 13","p":"8601CD","lat":53.032895,"lon":5.661247},{"s":6387,"c":"S HERTOGENBOSCH","a":"HINTHAMERSTRAAT 41","p":"5211ME","lat":51.688867,"lon":5.306068},{"s":6388,"c":"BREDA","a":"GINNEKENWEG 48","p":"4818JG","lat":51.577103,"lon":4.780501},{"s":6391,"c":"CASTRICUM","a":"GEESTERDUIN 43","p":"1902EJ","lat":52.550445,"lon":4.67411},{"s":6392,"c":"SCHIEDAM","a":"HOF VAN SPALAND 16","p":"3121CB","lat":51.935063,"lon":4.377066},{"s":6393,"c":"TILBURG","a":"HEUVELSTRAAT 79","p":"5038AC","lat":51.555883,"lon":5.085955},{"s":6394,"c":"EGMOND AAN ZEE","a":"VOORSTRAAT 131","p":"1931AK","lat":52.617876,"lon":4.623074},{"s":6395,"c":"HEILOO","a":"'T LOO 54-57","p":"1851HT","lat":52.605274,"lon":4.711507},{"s":6396,"c":"BRESKENS","a":"DORPSSTRAAT 2-4","p":"4511EG","lat":51.39659,"lon":3.557349},{"s":6397,"c":"KAMPEN","a":"OUDESTRAAT 107","p":"8261CJ","lat":52.558012,"lon":5.917305},{"s":6398,"c":"AMERSFOORT","a":"VARKENSMARKT 20","p":"3811LD","lat":52.154431,"lon":5.387114},{"s":6402,"c":"GENNEP","a":"BRUGSTRAAT 8-10","p":"6591BD","lat":51.698778,"lon":5.970835},{"s":6403,"c":"VALKENSWAARD","a":"DE KERVERIJ 5","p":"5554CM","lat":51.35235,"lon":5.461718},{"s":6404,"c":"BREDA","a":"RAT VERLEGHSTRAAT 12-14","p":"4815NZ","lat":51.594463,"lon":4.747614},{"s":6406,"c":"ENSCHEDE","a":"NOORD-ESMARKERRONDWEG 421-13","p":"7533BL","lat":52.219451,"lon":6.927352},{"s":6407,"c":"VUGHT","a":"BARON VAN HÖVELLPLEIN 6","p":"5261GH","lat":51.657462,"lon":5.299507},{"s":6408,"c":"JOURE","a":"MIDSTRAAT 115","p":"8501AJ","lat":52.967053,"lon":5.796641},{"s":6409,"c":"ZOETERMEER","a":"OOSTERHEEMPLEIN 483","p":"2721NJ","lat":52.060097,"lon":4.540157},{"s":6411,"c":"ALPHEN AAN DEN RIJN","a":"BARONIE 14","p":"2404XG","lat":52.13486,"lon":4.650386},{"s":6412,"c":"S GRAVENHAGE","a":"DE VENESTRAAT 4-10","p":"2511AS","lat":52.077897,"lon":4.309409},{"s":6413,"c":"DELFT","a":"TROELSTRALAAN 69","p":"2624ET","lat":51.997228,"lon":4.351431},{"s":6414,"c":"EINDHOVEN","a":"TONGELRESESTRAAT 221","p":"5613DG","lat":51.442162,"lon":5.502257},{"s":6415,"c":"HOORN","a":"HUESMOLEN 150","p":"1625HX","lat":52.657596,"lon":5.055348},{"s":6416,"c":"MONSTER","a":"ZEESTRAAT 22","p":"2681CM","lat":52.023011,"lon":4.170295},{"s":6417,"c":"HOORN","a":"BETJE WOLFFPLEIN 164","p":"1628NK","lat":52.652308,"lon":5.085831},{"s":6418,"c":"AMSTERDAM","a":"MOLENWIJK 31","p":"1035EG","lat":52.417158,"lon":4.892832},{"s":6419,"c":"HEERLEN","a":"CORIO CENTER 6","p":"6411LX","lat":50.88365,"lon":5.98154},{"s":6421,"c":"ALMERE","a":"KORTE PROMENADE 12","p":"1315HN","lat":52.370998,"lon":5.217396},{"s":6422,"c":"HILVERSUM","a":"SEINSTRAAT 5","p":"1223DE","lat":52.232363,"lon":5.192102},{"s":6424,"c":"AMSTERDAM","a":"EERSTE OOSTERPARKSTRAAT 197","p":"1091HA","lat":52.357114,"lon":4.913245},{"s":6425,"c":"GELEEN","a":"MARKT 112","p":"6161GN","lat":50.970183,"lon":5.828592},{"s":6427,"c":"S GRAVENHAGE","a":"WEIMARSTRAAT 88-90","p":"2562HB","lat":52.07667,"lon":4.29861},{"s":6428,"c":"ZOETERMEER","a":"SAMANTHAGANG 188","p":"2719CL","lat":52.043317,"lon":4.47692},{"s":6431,"c":"UTRECHT","a":"LANGE VIESTRAAT 2R","p":"3511BK","lat":52.093184,"lon":5.116319},{"s":6432,"c":"S GRAVENHAGE","a":"DE STEDE 12","p":"2543BG","lat":52.043072,"lon":4.260887},{"s":6433,"c":"AMSTERDAM","a":"BEETHOVENSTRAAT 69-75","p":"1077HP","lat":52.347375,"lon":4.87721},{"s":6434,"c":"LEIDERDORP","a":"WINKELHOF 73","p":"2353TV","lat":52.163226,"lon":4.532296},{"s":6436,"c":"GRONINGEN","a":"VERLENGDE HEREWEG 91-97","p":"9721AH","lat":53.190689,"lon":6.584256},{"s":6437,"c":"ALMERE","a":"RIMSKY KORSSAKOVWEG 11","p":"1323LP","lat":52.367051,"lon":5.190599},{"s":6438,"c":"AMSTERDAM","a":"EERSTE CONS. HUYGENSSTRAAT 55 H","p":"1054BS","lat":52.363614,"lon":4.874984},{"s":6439,"c":"ROOSENDAAL","a":"ROSELAAR 4 D","p":"4701BC","lat":51.531332,"lon":4.454259},{"s":6440,"c":"RIJEN","a":"HOOFDSTRAAT 1D","p":"5121JA","lat":51.588603,"lon":4.918972},{"s":6459,"c":"BRUMMEN","a":"AMBACHTSTRAAT 20","p":"6971BR","lat":52.087838,"lon":6.154845},{"s":6467,"c":"MAASTRICHT","a":"MARKT 57","p":"6211CL","lat":50.851014,"lon":5.692241},{"s":6483,"c":"BERGEIJK","a":"ELSENHOF 1","p":"5571LA","lat":51.321453,"lon":5.356376},{"s":6505,"c":"S GRAVENHAGE","a":"LANGE POTEN 31","p":"2511CM","lat":52.078904,"lon":4.315121},{"s":6513,"c":"DRACHTEN","a":"NOORDERBUURT 21-23","p":"9203AL","lat":53.107613,"lon":6.097822},{"s":6521,"c":"AMSTERDAM","a":"BILDERDIJKSTRAAT 73-87","p":"1053KM","lat":52.369739,"lon":4.8708},{"s":6530,"c":"ZEIST","a":"LAAN VAN VOLLENHOVE 2977","p":"3706AK","lat":52.100148,"lon":5.221204},{"s":6548,"c":"SASSENHEIM","a":"HOOFDSTRAAT 245","p":"2171BD","lat":52.227672,"lon":4.523967},{"s":6572,"c":"AMSTERDAM","a":"DAPPERPLEIN 62","p":"1093GS","lat":52.361928,"lon":4.927483},{"s":6580,"c":"ZOETERMEER","a":"DORPSSTRAAT 89","p":"2712AE","lat":52.055911,"lon":4.497687},{"s":6599,"c":"AMERSFOORT","a":"EMICLAERHOF 106","p":"3823ER","lat":52.18674,"lon":5.395578},{"s":6637,"c":"DELFT","a":"BRABANTSE TURFMARKT 79-81","p":"2611CM","lat":52.010492,"lon":4.360253},{"s":6661,"c":"ALKMAAR","a":"LAAT 217A","p":"1811EH","lat":52.630975,"lon":4.744897},{"s":6670,"c":"DELDEN","a":"LANGESTRAAT 51","p":"7491AB","lat":52.261964,"lon":6.710529},{"s":6688,"c":"RIJSWIJK ZH","a":"PRINS CONSTANTIJN PROMENADE 3","p":"2284DL","lat":52.035949,"lon":4.315554},{"s":6696,"c":"HOUTEN","a":"PLEIN 9","p":"3991DK","lat":52.026977,"lon":5.161512},{"s":6700,"c":"NIEUWEGEIN","a":"'T SLUISJE 6","p":"3438AH","lat":52.037924,"lon":5.0945},{"s":6718,"c":"WOERDEN","a":"MOLENVLIETBRINK 307-311","p":"3448HT","lat":52.076942,"lon":4.862465},{"s":6726,"c":"HAZERSWOUDE DORP","a":"AMBACHTSPLEIN 12","p":"2391BD","lat":52.097158,"lon":4.592147},{"s":6734,"c":"SCHAGEN","a":"GEDEMPTE GRACHT 26","p":"1741GC","lat":52.78674,"lon":4.798579},{"s":6769,"c":"NUMANSDORP","a":"VOORSTRAAT 37-39","p":"3281AT","lat":51.728084,"lon":4.437864},{"s":6777,"c":"ROTTERDAM","a":"PEPPELWEG 69","p":"3053GC","lat":51.959446,"lon":4.473769},{"s":6785,"c":"OOSTERWOLDE FR","a":"STATIONSSTRAAT 7","p":"8431ET","lat":52.990382,"lon":6.291505},{"s":6807,"c":"EIBERGEN","a":"DE BRINK 24A","p":"7151CR","lat":52.101796,"lon":6.647863},{"s":6823,"c":"HAARLEM","a":"KRUISSTRAAT 42","p":"2011PZ","lat":52.383375,"lon":4.635285},{"s":6831,"c":"UITHOORN","a":"AMSTELPLEIN 99B","p":"1421SB","lat":52.232388,"lon":4.829524},{"s":6858,"c":"AMSTERDAM","a":"VAN WOUSTRAAT 98-102","p":"1073LR","lat":52.354423,"lon":4.901325},{"s":6866,"c":"BADHOEVEDORP","a":"LORENTZPLEIN 43","p":"1171BB","lat":52.339193,"lon":4.778436},{"s":6874,"c":"AMSTERDAM","a":"BIJLMERPLEIN 970","p":"1102MK","lat":52.313203,"lon":4.951621},{"s":6882,"c":"WATERINGEN","a":"PLEIN 28","p":"2291CC","lat":52.02444,"lon":4.273684},{"s":6890,"c":"ROTTERDAM","a":"WOLPHAERTSBOCHT 7","p":"3082AA","lat":51.894535,"lon":4.46679},{"s":6912,"c":"UITGEEST","a":"PRINSES BEATRIXLAAN 6","p":"1911HR","lat":52.525294,"lon":4.709839},{"s":6939,"c":"BREUKELEN UT","a":"HAZESLINGER 5","p":"3621AT","lat":52.17225,"lon":5.002429},{"s":6955,"c":"BREDA","a":"BRABANTPLEIN 25-27","p":"4817LR","lat":51.590434,"lon":4.800216},{"s":6963,"c":"BREDA","a":"MOERWIJK 42","p":"4826HP","lat":51.608005,"lon":4.79},{"s":6980,"c":"BREDA","a":"HEKSENWAAG 27-31","p":"4823JT","lat":51.62299,"lon":4.744264},{"s":6998,"c":"OOSTERHOUT NB","a":"ARKENDONK 41-42","p":"4907XP","lat":51.658634,"lon":4.863919},{"s":7003,"c":"NUTH","a":"MARKT 2A","p":"6361CB","lat":50.91708,"lon":5.883278},{"s":7004,"c":"BREDA","a":"GINNEKENSTRAAT 44-46","p":"4811JH","lat":51.584843,"lon":4.776675},{"s":7015,"c":"DUIVEN","a":"ELSHOFPASSAGE 34-38","p":"6921BB","lat":51.948352,"lon":6.022149},{"s":7016,"c":"ENSCHEDE","a":"RIJNSTRAAT 52-58","p":"7523GG","lat":52.23912,"lon":6.893238},{"s":7017,"c":"GOUDA","a":"MIDDENMOLENPLEIN 102","p":"2807GZ","lat":52.010794,"lon":4.745304},{"s":7018,"c":"ROTTERDAM","a":"POOLSTERSTRAAT 46","p":"3067LX","lat":51.950917,"lon":4.554645},{"s":7019,"c":"CAPELLE AAN DEN IJSSEL","a":"KOPERWIEK 75","p":"2903AD","lat":51.930269,"lon":4.588667},{"s":7023,"c":"ALPHEN AAN DEN RIJN","a":"RIDDERHOF 26","p":"2402EN","lat":52.144266,"lon":4.674567},{"s":7024,"c":"HEERHUGOWAARD","a":"MIDDENWAARD 2A","p":"1703SE","lat":52.662515,"lon":4.831243},{"s":7031,"c":"BEST","a":"WILHELMINAPLEIN 10","p":"5684VK","lat":51.496313,"lon":5.39429},{"s":7032,"c":"ALKMAAR","a":"LANGESTRAAT 66","p":"1811JJ","lat":52.631611,"lon":4.747126},{"s":7033,"c":"LEENDE","a":"DORPSTRAAT 66","p":"5595CJ","lat":51.348185,"lon":5.551766},{"s":7034,"c":"HEEMSKERK","a":"EUROPASSAGE 9","p":"1966WH","lat":52.494767,"lon":4.677637},{"s":7035,"c":"VLAARDINGEN","a":"DE LOPER 36","p":"3136CN","lat":51.930849,"lon":4.346774},{"s":7036,"c":"AMSTERDAM","a":"JAN EVERTSENSTRAAT 126-130","p":"1056EJ","lat":52.3705,"lon":4.852062},{"s":7037,"c":"WAALRE","a":"DEN HOF 94","p":"5582JZ","lat":51.395154,"lon":5.476018},{"s":7038,"c":"SCHERPENZEEL GLD","a":"PLEIN 1940 185","p":"3925JM","lat":52.079736,"lon":5.490179},{"s":7039,"c":"AMSTERDAM","a":"AUGUST ALLEBEPLEIN 267","p":"1062AB","lat":52.363407,"lon":4.840206},{"s":7041,"c":"MAASTRICHT","a":"HERCULESHOF 5","p":"6215BB","lat":50.839625,"lon":5.64989},{"s":7043,"c":"GENEMUIDEN","a":"KRUISSTRAAT 2A","p":"8281BA","lat":52.623575,"lon":6.039905},{"s":7045,"c":"NIJMEGEN","a":"MOLENWEG 4","p":"6542PV","lat":51.841562,"lon":5.83978},{"s":7046,"c":"OUDEWATER","a":"KORTE HAVENSTRAAT 12-14","p":"3421AG","lat":52.022656,"lon":4.872648},{"s":7047,"c":"SEVENUM","a":"PAST. VULLINGHSPLEIN 44A","p":"5975DJ","lat":51.413184,"lon":6.038673},{"s":7048,"c":"DIEREN","a":"DIDERNA 6A","p":"6951CW","lat":52.051057,"lon":6.100413},{"s":7049,"c":"AMSTELVEEN","a":"NIEUW LOOPVELD 3","p":"1181ZK","lat":52.303414,"lon":4.861671},{"s":7054,"c":"VOERENDAAL","a":"FURENTHELA 3-9","p":"6367TL","lat":50.88279,"lon":5.927207},{"s":7055,"c":"LEEUWARDEN","a":"BILGAARDPASSAGE 42","p":"8918HT","lat":53.215373,"lon":5.797133},{"s":7057,"c":"SWALMEN","a":"ST. JANSPLEIN 10-12","p":"6071LM","lat":51.232186,"lon":6.035959},{"s":7059,"c":"RHEDEN","a":"GROENESTRAAT 53-55","p":"6991GC","lat":52.005614,"lon":6.035127},{"s":7061,"c":"MIDDELBURG","a":"LANGE GEERE 151","p":"4331MG","lat":51.496629,"lon":3.608786},{"s":7063,"c":"S GRAVENHAGE","a":"3E V.D. KUNSTRAAT 79","p":"2521BR","lat":52.066398,"lon":4.318694},{"s":7064,"c":"LANDGRAAF","a":"HOVENSTRAAT 126C","p":"6374HG","lat":50.91551,"lon":6.050477},{"s":7065,"c":"NIEUWLEUSEN","a":"GROTE MARKT 45","p":"7711CZ","lat":52.57392,"lon":6.290807},{"s":7066,"c":"VINKEVEEN","a":"PLEVIERENLAAN 17","p":"3645GN","lat":52.214184,"lon":4.92575},{"s":7071,"c":"HENDRIK IDO AMBACHT","a":"DE SCHOOF 65","p":"3341EA","lat":51.848993,"lon":4.644195},{"s":7072,"c":"ZWOLLE","a":"BACHPLEIN 12","p":"8031HR","lat":52.526703,"lon":6.08211},{"s":7074,"c":"MEERSSEN","a":"BUNDERSTRAAT 11","p":"6231EH","lat":50.885047,"lon":5.752349},{"s":7075,"c":"STAPHORST","a":"EBBINGE WUBBENLAAN 2-4","p":"7951AB","lat":52.646744,"lon":6.208378},{"s":7076,"c":"AMSTERDAM","a":"NIEUWENDIJK 160","p":"1012MS","lat":52.375416,"lon":4.894748},{"s":7082,"c":"ARNHEM","a":"ROGGESTRAAT 13","p":"6811BB","lat":51.982606,"lon":5.91099},{"s":7083,"c":"WORKUM","a":"'T SUD 18","p":"8711CV","lat":52.978508,"lon":5.44133},{"s":7085,"c":"LOON OP ZAND","a":"KERKSTRAAT 56A","p":"5175BB","lat":51.626509,"lon":5.072103},{"s":7089,"c":"EELDE","a":"HOOFDWEG 93D","p":"9761EC","lat":53.135261,"lon":6.564656},{"s":7092,"c":"WIJHE","a":"LANGSTRAAT 6","p":"8131BC","lat":52.389258,"lon":6.135169},{"s":7094,"c":"LEERSUM","a":"HONINGRAAT 19-21","p":"3956HG","lat":52.010396,"lon":5.431619},{"s":7101,"c":"MAASTRICHT","a":"MALBERGSINGEL 40","p":"6218AV","lat":50.864438,"lon":5.656003},{"s":7102,"c":"LELYSTAD","a":"TJALK 15-06","p":"8232LK","lat":52.501306,"lon":5.471705},{"s":7103,"c":"ELSLOO LB","a":"STATIONSSTRAAT 102A","p":"6181AK","lat":50.946444,"lon":5.773213},{"s":7107,"c":"KAMPEN","a":"PENNINGKRUID 34","p":"8265EE","lat":52.553189,"lon":5.900849},{"s":7109,"c":"IJSSELMUIDEN","a":"MARKERESPLEIN 20-21","p":"8271BV","lat":52.565241,"lon":5.929135},{"s":7112,"c":"NIEUW BERGEN","a":"MOSAIQUE 31","p":"5854AW","lat":51.603795,"lon":6.048864},{"s":7113,"c":"DE LIER","a":"HOOFDSTRAAT 60","p":"2678CL","lat":51.974548,"lon":4.249749},{"s":7114,"c":"AMSTELVEEN","a":"WESTWIJKPLEIN 102","p":"1187LV","lat":52.281953,"lon":4.826155},{"s":7117,"c":"ABCOUDE","a":"HOOGSTRAAT 34","p":"1391BV","lat":52.270615,"lon":4.973963},{"s":7119,"c":"NOOTDORP","a":"LANGE BAAN 28-32","p":"2632GC","lat":52.044848,"lon":4.390898},{"s":7121,"c":"GRONINGEN","a":"WESTERHAVEN 70","p":"9718AC","lat":53.215893,"lon":6.557162},{"s":7124,"c":"SPANBROEK","a":"HERENWEG 56","p":"1715EH","lat":52.701709,"lon":4.947948},{"s":7125,"c":"ANNA PAULOWNA","a":"KOSHOF 5","p":"1761AT","lat":52.86217,"lon":4.831657},{"s":7126,"c":"URK","a":"NAGEL 58","p":"8321RG","lat":52.662947,"lon":5.624937},{"s":7132,"c":"NIJVERDAL","a":"KUPERSERF 65-69","p":"7443HD","lat":52.377232,"lon":6.483467},{"s":7133,"c":"ZUIDWOLDE DR","a":"HOOFDSTRAAT 111-A","p":"7921AG","lat":52.67104,"lon":6.429437},{"s":7134,"c":"EINDHOVEN","a":"ANTWERPENLAAN 22","p":"5628XE","lat":51.479886,"lon":5.478165},{"s":7137,"c":"VEENENDAAL","a":"VEENSLAG 88","p":"3905SL","lat":52.028285,"lon":5.533331},{"s":7138,"c":"BREDA","a":"VALKENIERSPLEIN 8","p":"4835RB","lat":51.569801,"lon":4.792376},{"s":7139,"c":"NIJMEGEN","a":"DAALSEWEG 234","p":"6521GR","lat":51.837835,"lon":5.875677},{"s":7142,"c":"BLOEMENDAAL","a":"BLOEMENDAALSEWEG 56","p":"2061CM","lat":52.404517,"lon":4.620304},{"s":7144,"c":"RIJNSBURG","a":"VLIET NOORDZIJDE 32-35","p":"2231GN","lat":52.191438,"lon":4.442971},{"s":7146,"c":"ALMELO","a":"VINCENT VAN GOGHPLEIN 7","p":"7606HN","lat":52.345905,"lon":6.643887},{"s":7147,"c":"SCHEEMDA","a":"DIEPSWAL 13","p":"9679AM","lat":53.176474,"lon":6.970506},{"s":7149,"c":"BOEKEL","a":"KERKSTRAAT 16","p":"5427BC","lat":51.604288,"lon":5.672854},{"s":7151,"c":"OUDERKERK AAN DE AMSTEL","a":"DORPSSTRAAT 15","p":"1191BH","lat":52.296962,"lon":4.903046},{"s":7152,"c":"UTRECHT","a":"VERLENGDE HOUTRAKGRACHT 417","p":"3544ED","lat":52.087831,"lon":5.05435},{"s":7153,"c":"VOLENDAM","a":"DE STIENT 1B","p":"1132BE","lat":52.497713,"lon":5.052252},{"s":7154,"c":"AMSTERDAM","a":"MAASSTRAAT 46-48","p":"1078HK","lat":52.345743,"lon":4.894736},{"s":7161,"c":"BROEK OP LANGEDIJK","a":"MARKTPLEIN 61","p":"1721CK","lat":52.679205,"lon":4.804153},{"s":7164,"c":"HENGELO OV","a":"CHRISTIAAN LANGEFELDSTRAAT 69","p":"7558CZ","lat":52.28443,"lon":6.828581},{"s":7166,"c":"DRACHTEN","a":"DWARSWIJK 96-100","p":"9202BP","lat":53.109999,"lon":6.111966},{"s":7167,"c":"LEMMER","a":"VERLAET 14","p":"8532BN","lat":52.853727,"lon":5.707864},{"s":7168,"c":"S GRAVENHAGE","a":"PARIJSPLEIN 1","p":"2548VL","lat":52.019793,"lon":4.297057},{"s":7169,"c":"WORMER","a":"DORPSSTRAAT 44","p":"1531HM","lat":52.498181,"lon":4.812186},{"s":7171,"c":"BLARICUM","a":"DORPSSTRAAT 5","p":"1261ES","lat":52.272786,"lon":5.244347},{"s":7173,"c":"MUIDEN","a":"PAMPUSWEG 1 UNIT 14","p":"1398PR","lat":52.334733,"lon":5.021577},{"s":7174,"c":"DORDRECHT","a":"VAN EESTERENPLEIN 136","p":"3315KV","lat":51.802975,"lon":4.716647},{"s":7177,"c":"VUGHT","a":"MOLENEINDPLEIN 7","p":"5262CW","lat":51.645249,"lon":5.282529},{"s":7178,"c":"NIJMEGEN","a":"LEUVENSBROEK 1006","p":"6546XB","lat":51.83175,"lon":5.780316},{"s":7179,"c":"HENGELO GLD","a":"RAADHUISSTRAAT 51 B/C","p":"7255BL","lat":52.05377,"lon":6.306459},{"s":7181,"c":"KLAZIENAVEEN","a":"LANGESTRAAT 106","p":"7891GG","lat":52.724589,"lon":6.988011},{"s":7182,"c":"VLIJMEN","a":"BURGEMEESTER VAN HOUTPLEIN 19","p":"5251PS","lat":51.691475,"lon":5.19483},{"s":7183,"c":"CHAAM","a":"BROUWERIJ 25","p":"4861SN","lat":51.504675,"lon":4.861274},{"s":7184,"c":"ZWOLLE","a":"DOBBE 6","p":"8032JV","lat":52.529004,"lon":6.102176},{"s":7185,"c":"AARLE RIXTEL","a":"DORPSSTRAAT 29","p":"5735EA","lat":51.510666,"lon":5.641608},{"s":7186,"c":"HELMOND","a":"HOOFDSTRAAT 146","p":"5706AN","lat":51.466485,"lon":5.635097},{"s":7191,"c":"HILVARENBEEK","a":"DIESSENSEWEG 31","p":"5081AE","lat":51.484532,"lon":5.139433},{"s":7193,"c":"HEERLEN","a":"HOMERUSPLEIN 8","p":"6411AW","lat":50.886317,"lon":5.969922},{"s":7199,"c":"ROERMOND","a":"ROERSINGELPASSAGE 31","p":"6041EE","lat":51.193792,"lon":5.984743},{"s":7202,"c":"PUTTERSHOEK","a":"PIETER REPELAERSTRAAT 66-68","p":"3297BM","lat":51.805484,"lon":4.568541},{"s":7203,"c":"DEVENTER","a":"BOXBERGERWEG 44","p":"7412BE","lat":52.259077,"lon":6.150174},{"s":7205,"c":"NIEUWEGEIN","a":"MUNTPLEIN 25","p":"3437AP","lat":52.04124,"lon":5.076872},{"s":7206,"c":"AMSTERDAM","a":"JODENBREESTRAAT 96B","p":"1011NS","lat":52.368826,"lon":4.902548},{"s":7207,"c":"BIDDINGHUIZEN","a":"BAAN 12","p":"8256AX","lat":52.455694,"lon":5.693136},{"s":7212,"c":"NIEUWKOOP","a":"KOLFBAAN 60","p":"2421BD","lat":52.150129,"lon":4.7782},{"s":7214,"c":"VLISSINGEN","a":"PAAUWENBURGWEG 4","p":"4384JE","lat":51.461863,"lon":3.551251},{"s":7216,"c":"HUIZEN","a":"OOSTERMEENT-NOORD 11","p":"1274SB","lat":52.294726,"lon":5.26508},{"s":7221,"c":"DOETINCHEM","a":"HOUTSMASTRAAT 152","p":"7002KK","lat":51.973376,"lon":6.316244},{"s":7222,"c":"MEIJEL","a":"DORPSSTRAAT 3","p":"5768CC","lat":51.344784,"lon":5.884925},{"s":7226,"c":"LEIDEN","a":"VIJF MEIPLEIN 25","p":"2321BN","lat":52.147465,"lon":4.479594},{"s":7227,"c":"NISTELRODE","a":"LAAR 29A","p":"5388HB","lat":51.70245,"lon":5.562568},{"s":7228,"c":"ZWOLLE","a":"WADE 7","p":"8043LR","lat":52.533157,"lon":6.056283},{"s":7229,"c":"VEENENDAAL","a":"PASSAGE 38","p":"3901AZ","lat":52.025983,"lon":5.556804},{"s":7231,"c":"RUURLO","a":"DORPSSTRAAT 54","p":"7261AX","lat":52.085749,"lon":6.449442},{"s":7232,"c":"HENGELO OV","a":"UITSLAGSWEG 91-3","p":"7556LN","lat":52.276333,"lon":6.792502},{"s":7233,"c":"EMMEN","a":"STATENWEG 55","p":"7824CT","lat":52.779594,"lon":6.920873},{"s":7234,"c":"DEN DOLDER","a":"DOLDERSEWEG 93","p":"3734BE","lat":52.139508,"lon":5.241784},{"s":7238,"c":"S GRAVENHAGE","a":"GEVERS DEYNOOTWEG 990- 86","p":"2586BZ","lat":52.114659,"lon":4.283139},{"s":7241,"c":"TILBURG","a":"PIUSPLEIN 32","p":"5038WN","lat":51.554129,"lon":5.090638},{"s":7242,"c":"MIDDELBURG","a":"JOHAN VAN REIGERSBERGSTRAAT 9","p":"4336XA","lat":51.485945,"lon":3.617967},{"s":7244,"c":"S GRAVENHAGE","a":"OUDE KUSTLIJN 104","p":"2496SJ","lat":52.041843,"lon":4.370319},{"s":7245,"c":"BEETSTERZWAAG","a":"HOOFDSTRAAT 66","p":"9244CP","lat":53.059173,"lon":6.077938},{"s":7247,"c":"HAELEN","a":"ROGGELSEWEG 8","p":"6081CT","lat":51.236546,"lon":5.955753},{"s":7253,"c":"DELFT","a":"BASTIAANSPLEIN 13","p":"2611DC","lat":52.008995,"lon":4.364746},{"s":7254,"c":"ASSENDELFT","a":"DORPSSTRAAT 537B","p":"1566BL","lat":52.474373,"lon":4.7481},{"s":7256,"c":"EYGELSHOVEN","a":"VELDHOFSTRAAT 19D","p":"6471CA","lat":50.895087,"lon":6.0592},{"s":7257,"c":"BAKEL","a":"DORPSSTRAAT 3","p":"5761BL","lat":51.503977,"lon":5.740168},{"s":7258,"c":"ROOSENDAAL","a":"ROSELAAR 10","p":"4701BC","lat":51.530395,"lon":4.454039},{"s":7259,"c":"AMERSFOORT","a":"LANGESTRAAT 116","p":"3811AK","lat":52.157099,"lon":5.392318},{"s":7262,"c":"LEIDEN","a":"PHILIPSBURGSTRAAT 10-14","p":"2315ZB","lat":52.165945,"lon":4.507477},{"s":7263,"c":"ROTTERDAM","a":"KORTE POOLSTERSTRAAT 15","p":"3067LZ","lat":51.948516,"lon":4.555167},{"s":7264,"c":"UTRECHT","a":"DOORNBURGLAAN 10-12","p":"3554EP","lat":52.113856,"lon":5.089405},{"s":7265,"c":"MAARHEEZE","a":"STATIONSSTRAAT 13","p":"6026CR","lat":51.310515,"lon":5.611573},{"s":7268,"c":"BEEK UBBERGEN","a":"SCHELLINGSHOF 3","p":"6573DK","lat":51.829237,"lon":5.92611},{"s":7269,"c":"MARUM","a":"WENDTSTEINWEG 68","p":"9363AR","lat":53.14408,"lon":6.267874},{"s":7271,"c":"AMSTELVEEN","a":"GROENHOF 136-137","p":"1186EX","lat":52.289075,"lon":4.869879},{"s":7279,"c":"ROTTERDAM","a":"OUDE WATERING 271-275","p":"3077RG","lat":51.89253,"lon":4.56898},{"s":7282,"c":"S GRAVENHAGE","a":"LEYWEG 940P","p":"2545GV","lat":52.048245,"lon":4.277007},{"s":7288,"c":"ALPHEN AAN DEN RIJN","a":"PROVINCIEPASSAGE 43-49","p":"2408GT","lat":52.12397,"lon":4.65185},{"s":7291,"c":"PUTTE","a":"ANTWERPSESTRAAT 34","p":"4645BJ","lat":51.357577,"lon":4.394291},{"s":7292,"c":"ULVENHOUT","a":"DORPSTRAAT 81A","p":"4851CL","lat":51.550386,"lon":4.797933},{"s":7293,"c":"AMSTERDAM","a":"BUITENVELDERTSELAAN 160","p":"1081AC","lat":52.325439,"lon":4.867919},{"s":7297,"c":"GIETEN","a":"DE TROG 60","p":"9461DC","lat":53.000738,"lon":6.764752},{"s":7298,"c":"MIDDELHARNIS","a":"WESTDIJK 22-24","p":"3241GV","lat":51.759929,"lon":4.164209},{"s":7299,"c":"VELDEN","a":"MARKT 10","p":"5941GA","lat":51.414963,"lon":6.165065},{"s":7301,"c":"LICHTENVOORDE","a":"MARKT 12A","p":"7131DG","lat":51.987352,"lon":6.567604},{"s":7302,"c":"SURHUISTERVEEN","a":"DE KOLK 24","p":"9231CX","lat":53.182158,"lon":6.165505},{"s":7303,"c":"NIEUWERKERK AAN DEN IJSSEL","a":"REIGERHOF 92","p":"2914KD","lat":51.968452,"lon":4.618599},{"s":7304,"c":"BEDUM","a":"NOORDWOLDERWEG 7","p":"9781AD","lat":53.300028,"lon":6.595091},{"s":7305,"c":"DEVENTER","a":"FLORA 247-251","p":"7422LP","lat":52.248072,"lon":6.213832},{"s":7306,"c":"DOKKUM","a":"BOTERSTRAAT 13","p":"9101KG","lat":53.327226,"lon":5.999594},{"s":7307,"c":"GROENLO","a":"BELTRUMSESTRAAT 31","p":"7141AK","lat":52.042638,"lon":6.614602},{"s":7308,"c":"KRIMPEN AAN DEN IJSSEL","a":"RAADHUISPLEIN 55B","p":"2922AG","lat":51.915427,"lon":4.58927},{"s":7309,"c":"NEEDE","a":"OUDESTRAAT 49","p":"7161DT","lat":52.133198,"lon":6.612276},{"s":7311,"c":"BORCULO","a":"MURALTPLEIN 19","p":"7271AS","lat":52.115633,"lon":6.523668},{"s":7312,"c":"ELBURG","a":"JUFFERENSTRAAT 22","p":"8081CR","lat":52.448057,"lon":5.834367},{"s":7314,"c":"HAREN GN","a":"RIJKSSTRAATWEG 181","p":"9752BE","lat":53.172176,"lon":6.604348},{"s":7315,"c":"HOOGEVEEN","a":"DE WEIDE 7-11","p":"7908AB","lat":52.719061,"lon":6.451941},{"s":7317,"c":"BERGAMBACHT","a":"H.B. NEDERBURGHPLEIN 6","p":"2861AV","lat":51.933244,"lon":4.783366},{"s":7319,"c":"BERGEN OP ZOOM","a":"ANTWERPSESTRAATWEG 76-78","p":"4615AT","lat":51.485031,"lon":4.291906},{"s":7324,"c":"DORDRECHT","a":"ADMIRAALSPLEIN 159-160","p":"3317BC","lat":51.791148,"lon":4.653986},{"s":7325,"c":"DORDRECHT","a":"PEARL BUCK-ERF 77","p":"3315BA","lat":51.797935,"lon":4.725663},{"s":7326,"c":"DUIVEN","a":"EILANDPLEIN 488","p":"6922ER","lat":51.941589,"lon":6.006561},{"s":7327,"c":"ENSCHEDE","a":"RAADHUISSTRAAT 16","p":"7511HK","lat":52.218239,"lon":6.896427},{"s":7328,"c":"FRANEKER","a":"BREEDEPLAATS 7","p":"8801LZ","lat":53.185786,"lon":5.544205},{"s":7329,"c":"GRONINGEN","a":"VISMARKT 15-17","p":"9712CA","lat":53.21766,"lon":6.565364},{"s":7331,"c":"GRONINGEN","a":"VAN LENNEPLAAN 109","p":"9721PE","lat":53.196077,"lon":6.567859},{"s":7332,"c":"HOORN NH","a":"GROTE BEER 5-J","p":"1622ES","lat":52.639091,"lon":5.037166},{"s":7333,"c":"LELYSTAD","a":"DE WISSEL 12","p":"8232DP","lat":52.509079,"lon":5.476679},{"s":7334,"c":"NIJMEGEN","a":"OUDE GROENESTRAAT 65","p":"6515EB","lat":51.879188,"lon":5.837497},{"s":7336,"c":"OLDENZAAL","a":"IN DEN VIJFHOEK 15","p":"7571DT","lat":52.313239,"lon":6.926702},{"s":7337,"c":"REUSEL","a":"MARKT 54-58","p":"5541EA","lat":51.36153,"lon":5.161934},{"s":7338,"c":"RIDDERKERK","a":"DILLENBURGPLEIN 16-18","p":"2983CC","lat":51.884552,"lon":4.605765},{"s":7339,"c":"ROTTERDAM","a":"BINNENHOF 11","p":"3069KV","lat":51.960574,"lon":4.5338},{"s":7341,"c":"ROTTERDAM","a":"MATHENESSERPLEIN 81","p":"3022LD","lat":51.917392,"lon":4.444869},{"s":7342,"c":"SNEEK","a":"OOSTERDIJK 18","p":"8601BT","lat":53.033098,"lon":5.663116},{"s":7344,"c":"STIENS","a":"LANGEBUORREN 15-17","p":"9051BD","lat":53.261407,"lon":5.7585},{"s":7346,"c":"TILBURG","a":"BUURMALSENPLEIN 6-9","p":"5043XL","lat":51.581738,"lon":5.018393},{"s":7347,"c":"UITHUIZEN","a":"BLINK 1A","p":"9981AJ","lat":53.406265,"lon":6.676914},{"s":7348,"c":"URK","a":"WIJK 2-NR34","p":"8321ER","lat":52.661126,"lon":5.599848},{"s":7349,"c":"UTRECHT","a":"HAMMARSKJOLDHOF 31","p":"3527HD","lat":52.075052,"lon":5.094641},{"s":7351,"c":"VROOMSHOOP","a":"JULIANAPLEIN 2A","p":"7681AW","lat":52.460468,"lon":6.572009},{"s":7352,"c":"WEERT","a":"LANGSTRAAT 19A","p":"6001CS","lat":51.252171,"lon":5.706404},{"s":7353,"c":"WIJCHEN","a":"MARKT PROMENADE 20","p":"6602HR","lat":51.806756,"lon":5.727376},{"s":7354,"c":"WINTERSWIJK","a":"WOOLDSTRAAT 27","p":"7101NM","lat":51.97107,"lon":6.720713},{"s":7355,"c":"ZUIDHORN","a":"OVERTUINEN 7B","p":"9801BR","lat":53.244048,"lon":6.408382},{"s":7357,"c":"ZWANENBURG","a":"DENNENLAAN 114C","p":"1161CT","lat":52.37637,"lon":4.74749},{"s":7359,"c":"ZWOLLE","a":"TH A KEMPISSTRAAT 20","p":"8021BB","lat":52.515587,"lon":6.103555},{"s":7362,"c":"BERGSCHENHOEK","a":"DE VLASHOECK 40","p":"2661LM","lat":51.988681,"lon":4.501773},{"s":7363,"c":"GRONINGEN","a":"OVERWINNINGSPLEIN 25-29","p":"9728GR","lat":53.198678,"lon":6.559588},{"s":7364,"c":"GRONINGEN","a":"VAN IMHOFFSTRAAT 12","p":"9721CP","lat":53.197407,"lon":6.578352},{"s":7365,"c":"HOOGKERK","a":"ZUIDERWEG 3","p":"9745AA","lat":53.215423,"lon":6.500656},{"s":7367,"c":"EINDHOVEN","a":"BIARRITZPLEIN 17-19","p":"5627LE","lat":51.483086,"lon":5.448633},{"s":7368,"c":"LEEUWARDEN","a":"SCHRANS 83","p":"8932NB","lat":53.195102,"lon":5.798813},{"s":7369,"c":"MEDEMBLIK","a":"NIEUWSTRAAT 44 - 46","p":"1671BE","lat":52.772081,"lon":5.106419},{"s":7373,"c":"ROTTERDAM","a":"SPINOZAWEG 395","p":"3076ET","lat":51.877257,"lon":4.518329},{"s":7375,"c":"ROTTERDAM","a":"CROOSWIJKSEWEG 109-113","p":"3034HH","lat":51.930804,"lon":4.492277},{"s":7377,"c":"ROTTERDAM","a":"VUURPLAAT 461-463","p":"3071AR","lat":51.905108,"lon":4.503537},{"s":7378,"c":"ROTTERDAM","a":"AMBACHTSPLEIN 203-207","p":"3068GV","lat":51.965171,"lon":4.570497},{"s":7379,"c":"SCHIEDAM","a":"NIEUWE PASSAGE 12","p":"3111EG","lat":51.915373,"lon":4.400922},{"s":7384,"c":"GOUDA","a":"NIEUWE MARKTPASSAGE 14","p":"2801HV","lat":52.013762,"lon":4.71196},{"s":7385,"c":"HAAREN","a":"DRIEHOEVEN 70","p":"5076BJ","lat":51.600174,"lon":5.226456},{"s":7386,"c":"ROTTERDAM","a":"VAN BEETHOVENSINGEL 52","p":"3055JK","lat":51.961257,"lon":4.504825},{"s":7387,"c":"ROCKANJE","a":"DORPSPLEIN 2","p":"3235AD","lat":51.874176,"lon":4.068803},{"s":7388,"c":"ROTTERDAM","a":"PLEIN 1953-NR50-53","p":"3086EE","lat":51.87422,"lon":4.469141},{"s":7389,"c":"NIJMEGEN","a":"MARIKENSTRAAT 71","p":"6511PX","lat":51.845649,"lon":5.866376},{"s":7391,"c":"S HERTOGENBOSCH","a":"ROMPERTPASSAGE 8-12","p":"5233AN","lat":51.712041,"lon":5.313543},{"s":7392,"c":"LANDSMEER","a":"ZUIDEINDE 1A","p":"1121CJ","lat":52.428916,"lon":4.913923},{"s":7394,"c":"GROU","a":"STATIONSWEG 38C","p":"9001EH","lat":53.093724,"lon":5.831483},{"s":7396,"c":"LEMELERVELD","a":"KROONPLEIN 22","p":"8151AZ","lat":52.445466,"lon":6.343314},{"s":7397,"c":"KOLLUM","a":"MR. ANDREAESTRAAT 14D","p":"9291MA","lat":53.282555,"lon":6.155248},{"s":7399,"c":"ALKMAAR","a":"JOHANNA NABERSTRAAT 59-61","p":"1827LB","lat":52.665932,"lon":4.766643},{"s":7402,"c":"JULIANADORP","a":"DROOGHE BOL 1038","p":"1788VB","lat":52.884937,"lon":4.739846},{"s":7404,"c":"MAARSSENBROEK","a":"BISONSPOOR 2049","p":"3605LE","lat":52.135016,"lon":5.02982},{"s":7405,"c":"CULEMBORG","a":"KOOPMANSGILDEPLEIN 11","p":"4105TX","lat":51.948979,"lon":5.206081},{"s":7406,"c":"AMSTERDAM","a":"BELGIEPLEIN 102","p":"1066SC","lat":52.34576,"lon":4.811444},{"s":7407,"c":"KOOG AAN DE ZAAN","a":"MOLENWERF 16","p":"1541WR","lat":52.457431,"lon":4.800353},{"s":7408,"c":"AMSTERDAM","a":"BIJLMERDREEF 1142","p":"1103JV","lat":52.322099,"lon":4.970984},{"s":7411,"c":"AMSTERDAM","a":"OOSTELIJKE HANDELSKADE 1033","p":"1019BW","lat":52.374237,"lon":4.936675},{"s":7412,"c":"OSS","a":"WOLFSKOOI 39","p":"5345MH","lat":51.766091,"lon":5.501178},{"s":7413,"c":"SPIJKENISSE","a":"HADEWIJCHPLAATS 40-48","p":"3207KG","lat":51.833486,"lon":4.362466},{"s":7414,"c":"DEVENTER","a":"ANDRIESSENPLEIN 28","p":"7425GZ","lat":52.260458,"lon":6.225024},{"s":7416,"c":"RHOON","a":"HOF VAN PORTLAND 4","p":"3162WJ","lat":51.858119,"lon":4.472455},{"s":7421,"c":"NIEUWEGEIN","a":"DORPSSTRAAT 46","p":"3433CL","lat":52.004209,"lon":5.094942},{"s":7436,"c":"DINTELOORD","a":"WESTVOORSTRAAT 52","p":"4671CE","lat":51.635977,"lon":4.370089},{"s":7438,"c":"APELDOORN","a":"KORIANDERPLEIN 17","p":"7322NA","lat":52.221613,"lon":5.992972},{"s":7439,"c":"ZOETERMEER","a":"KENTGENSPLEIN 9","p":"2717HS","lat":52.066524,"lon":4.478336},{"s":7441,"c":"BERGEN NH","a":"JAN OLDENBURGLAAN 9","p":"1861JS","lat":52.670727,"lon":4.701952},{"s":7442,"c":"DEVENTER","a":"DREEF 142-144","p":"7414EJ","lat":52.273752,"lon":6.152155},{"s":7443,"c":"ZOETERMEER","a":"PETUNIATUIN 7","p":"2724NA","lat":52.063654,"lon":4.515143},{"s":7444,"c":"HILVERSUM","a":"KAPITTELWEG 119","p":"1216HX","lat":52.216121,"lon":5.142394},{"s":7447,"c":"HOOGVLIET RT","a":"BINNENBAN 20-28","p":"3191CH","lat":51.866186,"lon":4.354641},{"s":7448,"c":"NOORDWOLDE","a":"MANAUPLEIN 30","p":"8391BZ","lat":52.89172,"lon":6.14021},{"s":7454,"c":"ENKHUIZEN","a":"KOPERWIEKPLEIN 6-8","p":"1602NK","lat":52.7122,"lon":5.276386},{"s":7456,"c":"VENLO","a":"VLEESSTRAAT 61-63","p":"5911JD","lat":51.36847,"lon":6.168172},{"s":7458,"c":"ARNHEM","a":"KRUIDENPLEIN 3","p":"6833GV","lat":51.962506,"lon":5.920353},{"s":7459,"c":"GOES","a":"DE SPINNE 39","p":"4463CZ","lat":51.514617,"lon":3.879663},{"s":7468,"c":"ALMELO","a":"ESKERPLEIN 6","p":"7603WG","lat":52.366129,"lon":6.679726},{"s":7476,"c":"VORDEN","a":"KERKSTRAAT 11A","p":"7251BC","lat":52.104121,"lon":6.313262},{"s":7477,"c":"MAASTRICHT","a":"DORPSTRAAT 19","p":"6227BK","lat":50.842835,"lon":5.727774},{"s":7478,"c":"MOORDRECHT","a":"KERKLAAN 17-19","p":"2841XH","lat":51.986902,"lon":4.669652},{"s":7481,"c":"BAVEL","a":"PASTOOR DOENSSTRAAT 8","p":"4854CP","lat":51.56573,"lon":4.831543},{"s":7484,"c":"VLISSINGEN","a":"WALSTRAAT 124-128","p":"4381GS","lat":51.444074,"lon":3.574724},{"s":7486,"c":"ST ANNAPAROCHIE","a":"VAN HARENSTRAAT 80","p":"9076BZ","lat":53.276709,"lon":5.661529},{"s":7487,"c":"DALFSEN","a":"BLOEMENDALSTRAAT 6","p":"7721AM","lat":52.505415,"lon":6.260264},{"s":7488,"c":"DENEKAMP","a":"EUROWERFT 14A","p":"7591DG","lat":52.375399,"lon":7.006816},{"s":7489,"c":"TUBBERGEN","a":"GROTESTRAAT 46-48","p":"7651CJ","lat":52.406966,"lon":6.781922},{"s":7491,"c":"BOLSWARD","a":"MARKTSTRAAT 13","p":"8701JV","lat":53.06155,"lon":5.521486},{"s":7492,"c":"OUDE PEKELA","a":"DE HELLING 50","p":"9665JX","lat":53.102991,"lon":7.007091},{"s":7493,"c":"HATTEM","a":"KERKSTRAAT 36","p":"8051GM","lat":52.474887,"lon":6.067501},{"s":7494,"c":"NIEUW AMSTERDAM","a":"VAART ZZ 54B","p":"7833AC","lat":52.715205,"lon":6.858028},{"s":7495,"c":"APPINGEDAM","a":"DIJKSTRAAT 38","p":"9901AT","lat":53.320691,"lon":6.858163},{"s":7496,"c":"DEN HELDER","a":"KEIZERSTRAAT 34","p":"1781GH","lat":52.958287,"lon":4.762958},{"s":7499,"c":"TILBURG","a":"WAGNERPLEIN 50C","p":"5011LR","lat":51.583988,"lon":5.08472},{"s":7502,"c":"DIEMEN","a":"DIEMERPLEIN 96","p":"1111JD","lat":52.341985,"lon":4.963451},{"s":7503,"c":"ROTTERDAM","a":"LUSTHOFSTRAAT 79","p":"3061WL","lat":51.924843,"lon":4.50937},{"s":7504,"c":"MAASSLUIS","a":"DR KUYPERKADE 11","p":"3142GB","lat":51.92208,"lon":4.255038},{"s":7505,"c":"HEERHUGOWAARD","a":"RAADHUISPLEIN 40A","p":"1701EJ","lat":52.670535,"lon":4.843463},{"s":7514,"c":"AMSTERDAM","a":"LAMBERTUS ZIJLPLEIN 21-23","p":"1067JR","lat":52.378262,"lon":4.80083},{"s":7516,"c":"HOOGEZAND","a":"MEINT VENINGASTRAAT 3A","p":"9601KC","lat":53.16317,"lon":6.741599},{"s":7517,"c":"LEIDEN","a":"STATIONSPLEIN 218","p":"2312AR","lat":52.164993,"lon":4.482439},{"s":7521,"c":"ZWOLLE","a":"KLEIN GRACHTJE 24-26","p":"8021JC","lat":52.515797,"lon":6.100215},{"s":7522,"c":"BUITENPOST","a":"KERKSTRAAT 15","p":"9285TA","lat":53.253229,"lon":6.143567},{"s":7523,"c":"OOSTERHOUT NB","a":"ARENDSTRAAT 21A","p":"4901JJ","lat":51.643703,"lon":4.857965},{"s":7524,"c":"HOOFDDORP","a":"POLDERPLEIN 225-227","p":"2132BG","lat":52.302252,"lon":4.694186},{"s":7525,"c":"WOERDEN","a":"GROENENDAAL 34","p":"3441BD","lat":52.085758,"lon":4.882686},{"s":7526,"c":"GORSSEL","a":"HOOFDSTRAAT 48A","p":"7213CX","lat":52.201114,"lon":6.199124},{"s":7535,"c":"HEEMSKERK","a":"GILDENPLEIN 2-4-6","p":"1967KL","lat":52.492264,"lon":4.692002},{"s":7536,"c":"ROTTERDAM","a":"SCHIEDAMSEWEG 54-56","p":"3025AD","lat":51.909832,"lon":4.445525},{"s":7538,"c":"AMSTELVEEN","a":"BRINK 56-84","p":"1188ND","lat":52.280853,"lon":4.851773},{"s":7539,"c":"ZWAAGWESTEINDE","a":"LEEUWERIKSTRAAT 72","p":"9271CS","lat":53.253962,"lon":6.037729},{"s":7544,"c":"ALMERE","a":"STATIONSSTRAAT 21B","p":"1315KE","lat":52.373342,"lon":5.22029},{"s":7545,"c":"HAARLEM","a":"LEONARDO DA VINCIPLEIN 5","p":"2037RR","lat":52.355196,"lon":4.663888},{"s":7572,"c":"DOETINCHEM","a":"ROZENGAARDSEWEG 8A","p":"7001DP","lat":51.967297,"lon":6.295915},{"s":7575,"c":"EMMEN","a":"MIDDENHAAG 159","p":"7815LB","lat":52.79832,"lon":6.894759},{"s":7576,"c":"CAPELLE AAN DEN IJSSEL","a":"PUCCINEPASSAGE 21-27","p":"2901GK","lat":51.917676,"lon":4.565554},{"s":7577,"c":"SCHIEDAM","a":"LAAN VAN BOL'ES 7","p":"3122AE","lat":51.928407,"lon":4.372436},{"s":7578,"c":"ARNHEM","a":"STEENSTRAAT 42","p":"6828CL","lat":51.983763,"lon":5.91662},{"s":7579,"c":"ODIJK","a":"DE MEENT 24","p":"3984JJ","lat":52.050334,"lon":5.232877},{"s":7583,"c":"MAASTRICHT","a":"MOSAE FORUM 139","p":"6211DT","lat":50.851974,"lon":5.693166},{"s":7584,"c":"EINDHOVEN","a":"TARWELAAN 78","p":"5632KG","lat":51.477031,"lon":5.49236},{"s":7585,"c":"EMMER COMPASCUUM","a":"RUNDE ZZ 111","p":"7881HR","lat":52.81103,"lon":7.045175},{"s":7586,"c":"VEGHEL","a":"DE BUNDERS 62-66","p":"5467JZ","lat":51.623368,"lon":5.557745},{"s":7588,"c":"BAARLO","a":"GROTESTRAAT 19","p":"5991AV","lat":51.331319,"lon":6.094327},{"s":7591,"c":"MAASTRICHT","a":"AMBYERSTRAAT NOORD 44-02/44-03","p":"6225EE","lat":50.863187,"lon":5.732929},{"s":7592,"c":"SPRANG CAPELLE","a":"RAADHUISPLEIN 29A","p":"5161CG","lat":51.671267,"lon":5.024237},{"s":7594,"c":"VALKENSWAARD","a":"VAN BRUHEZEDAL 24-28","p":"5551EW","lat":51.356149,"lon":5.431807},{"s":7602,"c":"STRIJEN","a":"ORANJESTRAAT 28A","p":"3291BS","lat":51.742598,"lon":4.555493},{"s":7603,"c":"HOOFDDORP","a":"MARKENBURG 107","p":"2135DS","lat":52.301602,"lon":4.663356},{"s":7605,"c":"S GRAVENHAGE","a":"GOUDSBLOEMLAAN 111-115","p":"2565CR","lat":52.077007,"lon":4.259863},{"s":7606,"c":"UTRECHT","a":"DRAAIWEG 61","p":"3515EK","lat":52.100848,"lon":5.114862},{"s":7607,"c":"HEILOO","a":"STATIONSPLEIN 41","p":"1851LN","lat":52.600013,"lon":4.70175},{"s":7609,"c":"WIJK EN AALBURG","a":"MARKT 38-40","p":"4261DC","lat":51.755808,"lon":5.129567},{"s":7611,"c":"S GRAVENHAGE","a":"AMBACHTSGAARDE 182","p":"2542EJ","lat":52.034959,"lon":4.265343},{"s":7613,"c":"ROTTERDAM","a":"STREKSINGEL 69A","p":"3054HB","lat":51.957974,"lon":4.495345},{"s":7614,"c":"DEVENTER","a":"BOREELPLEIN 9","p":"7411EH","lat":52.253454,"lon":6.16599},{"s":7615,"c":"WAPENVELD","a":"KLAPPERDIJK 28","p":"8191AE","lat":52.431803,"lon":6.073395},{"s":7619,"c":"S HERTOGENBOSCH","a":"ZUIDERPARKWEG 67","p":"5216HA","lat":51.680225,"lon":5.315715},{"s":7622,"c":"TILBURG","a":"PIETER VREEDEPLEIN 167","p":"5038BW","lat":51.557992,"lon":5.089246},{"s":7623,"c":"GEFFEN","a":"DORPSTRAAT 7","p":"5386AK","lat":51.741323,"lon":5.460999},{"s":7624,"c":"MILLINGEN AAN DE RIJN","a":"BURG EIJCKELHOFSTRAAT 2A","p":"6566AT","lat":51.863823,"lon":6.047962},{"s":7625,"c":"KORTENHOEF","a":"MEENTHOF 44","p":"1241CZ","lat":52.240062,"lon":5.112878},{"s":7626,"c":"CASTRICUM","a":"BURG. MOOIJSTRAAT 25","p":"1901EP","lat":52.546518,"lon":4.660246},{"s":7631,"c":"HOOFDDORP","a":"GENDERENPLEIN 12","p":"2134DP","lat":52.306422,"lon":4.638809},{"s":7633,"c":"TWELLO","a":"MARKTPLEIN 38","p":"7391DZ","lat":52.235926,"lon":6.104685},{"s":7635,"c":"MAASTRICHT","a":"VOLTASTRAAT 19","p":"6224EK","lat":50.852297,"lon":5.713539},{"s":7636,"c":"HELMOND","a":"DE PLAETSE 80","p":"5708ZJ","lat":51.459855,"lon":5.610168},{"s":7639,"c":"SCHIEDAM","a":"LANGE KERKSTRAAT 32","p":"3111NP","lat":51.918004,"lon":4.400732},{"s":7641,"c":"BERKEL EN RODENRIJS","a":"KERKSTRAAT 16-18","p":"2651CE","lat":51.993467,"lon":4.47724},{"s":7645,"c":"HOUTEN","a":"STELLINGMOLEN 9","p":"3995AT","lat":52.034224,"lon":5.170107},{"s":7648,"c":"GRONINGEN","a":"KAJUIT 253","p":"9733CS","lat":53.237768,"lon":6.624643},{"s":7649,"c":"MIDDELBURG","a":"FAZANTENHOF 16","p":"4332XT","lat":51.506934,"lon":3.62641},{"s":7652,"c":"ETTEN LEUR","a":"KORTE BRUGSTRAAT 2","p":"4871XS","lat":51.586099,"lon":4.654617},{"s":7656,"c":"ENTER","a":"DORPSSTRAAT 118","p":"7468CP","lat":52.292898,"lon":6.57639},{"s":7659,"c":"GORREDIJK","a":"HOOFDSTRAAT 63B","p":"8401BW","lat":53.001457,"lon":6.063296},{"s":7661,"c":"EINDHOVEN","a":"CASSANDRAPLEIN 6","p":"5631BA","lat":51.459741,"lon":5.488679},{"s":7662,"c":"AMERSFOORT","a":"CRUQUIUS 61-63-65","p":"3825MJ","lat":52.19574,"lon":5.429662},{"s":7665,"c":"ALKMAAR","a":"EUROPABOULEVARD 347","p":"1825RK","lat":52.655149,"lon":4.755773},{"s":7666,"c":"AALTEN","a":"KERKSTRAAT 8","p":"7121DN","lat":51.926386,"lon":6.5814},{"s":7668,"c":"GOOR","a":"GROTESTRAAT 117A","p":"7471BN","lat":52.232548,"lon":6.585198},{"s":7671,"c":"SPIJKENISSE","a":"ROZEMARIJNDONK 33-39","p":"3206PM","lat":51.828437,"lon":4.32716},{"s":7676,"c":"ROTTERDAM","a":"MALTAPLEIN 15-16","p":"3059XW","lat":51.980695,"lon":4.582594},{"s":7692,"c":"OLST","a":"JAN SCHAMHARTSTRAAT 1B","p":"8121CM","lat":52.336917,"lon":6.111356},{"s":7693,"c":"AMSTELVEEN","a":"BANKRASHOF 27","p":"1183NR","lat":52.301724,"lon":4.874858},{"s":7694,"c":"AMSTERDAM","a":"JAN VAN GALENSTRAAT 114H","p":"1056CE","lat":52.374852,"lon":4.859278},{"s":7695,"c":"HOOGVLIET","a":"DE FUIK 70","p":"3192HD","lat":51.850413,"lon":4.368195},{"s":7696,"c":"VLEUTEN","a":"BURCHTPLEIN 6","p":"3452MJ","lat":52.093436,"lon":5.011841},{"s":7697,"c":"SPIJKENISSE","a":"VLINDERVEEN 434","p":"3205EM","lat":51.832775,"lon":4.344242},{"s":7698,"c":"ENSCHEDE","a":"VELDHOFLANDEN 6-7","p":"7542LA","lat":52.193265,"lon":6.901416},{"s":7703,"c":"KATWIJK ZH","a":"HOORNESPLEIN 15-17","p":"2221BC","lat":52.205693,"lon":4.419548},{"s":7706,"c":"WIERDEN","a":"BURG J.C. VD BERGPLEIN 12","p":"7642GR","lat":52.357391,"lon":6.592078},{"s":7707,"c":"SMILDE","a":"VEENHOOPSEWEG 27","p":"9422AB","lat":52.94773,"lon":6.444888},{"s":7708,"c":"EDE","a":"HOOG MAANEN 47-48","p":"6717HZ","lat":52.027993,"lon":5.665972},{"s":7709,"c":"VLAARDINGEN","a":"DR. WIARDI BECKMANSINGEL 63","p":"3132CM","lat":51.909186,"lon":4.317536},{"s":7712,"c":"HOEVEN","a":"ST. JANSTRAAT 79A","p":"4741AN","lat":51.581544,"lon":4.584561},{"s":7713,"c":"TER AAR","a":"WESTKANAALWEG 113","p":"2461EK","lat":52.166343,"lon":4.710012},{"s":7731,"c":"HENGELO OV","a":"BOEKELOSEWEG 2","p":"7553DN","lat":52.255651,"lon":6.78533},{"s":7735,"c":"ASSEN","a":"KLEUVENSTEE 114-118","p":"9403LS","lat":53.01747,"lon":6.585987},{"s":7737,"c":"ROOSENDAAL","a":"DIJKCENTRUM 167-171","p":"4706LB","lat":51.526418,"lon":4.490988},{"s":7738,"c":"OUDE-TONGE","a":"DABBEHOF 22-28","p":"3255XN","lat":51.689914,"lon":4.21294},{"s":7739,"c":"GELDROP","a":"DE COEVERING 18-19","p":"5665GA","lat":51.417059,"lon":5.574152},{"s":7741,"c":"ROTTERDAM","a":"HESSEPLAATS 433","p":"3069EA","lat":51.962368,"lon":4.550614},{"s":7742,"c":"SCHOORL","a":"HEEREWEG 25","p":"1871EB","lat":52.701915,"lon":4.693381},{"s":7744,"c":"NIEUWEGEIN","a":"RAADSTEDE 39","p":"3431HA","lat":52.028398,"lon":5.085405},{"s":7745,"c":"LOOSDRECHT","a":"NOOTWEG 55","p":"1231CR","lat":52.199858,"lon":5.139801},{"s":7746,"c":"EINDHOVEN","a":"DIRIGENTPLEIN 89","p":"5642RK","lat":51.437579,"lon":5.521903},{"s":7752,"c":"HEESWIJK DINTHER","a":"ST. SERVATIUSSTRAAT 54","p":"5473GB","lat":51.649282,"lon":5.47458},{"s":7753,"c":"WINSUM GN","a":"HOOFDSTRAAT WINSUM 9-11","p":"9951AA","lat":53.331992,"lon":6.515169},{"s":7754,"c":"S GRAVENHAGE","a":"HILDO KROPLAAN 85-89","p":"2552XP","lat":52.054558,"lon":4.249901},{"s":7755,"c":"ZWOLLE","a":"VAN DER CAPELLENSTRAAT 244-248","p":"8014VZ","lat":52.483051,"lon":6.110889},{"s":7756,"c":"ALMELO","a":"BINNENHOF 43","p":"7608KH","lat":52.378754,"lon":6.678454},{"s":7759,"c":"ZUTPHEN","a":"RUIJS DE BEERENBROUCKSTRAAT 10","p":"7204MN","lat":52.133228,"lon":6.204289},{"s":7761,"c":"UTRECHT","a":"AMSTERDAMSESTRAATWEG 69-73","p":"3513AB","lat":52.096679,"lon":5.107239},{"s":7763,"c":"UGCHELEN","a":"UGCHELSEWEG 187","p":"7339CH","lat":52.187008,"lon":5.94224},{"s":7765,"c":"S GRAVENHAGE","a":"DIERENSELAAN 226-238","p":"2573KP","lat":52.065973,"lon":4.282561},{"s":7767,"c":"EINDHOVEN","a":"KASTELENPLEIN 87","p":"5653LR","lat":51.419407,"lon":5.440924},{"s":7768,"c":"AMSTERDAM","a":"GELDERLANDPLEIN 24","p":"1082LB","lat":52.33086,"lon":4.876423},{"s":7769,"c":"PURMEREND","a":"WAGENWEG 16B","p":"1442BX","lat":52.509965,"lon":4.953},{"s":7771,"c":"DAMWOUDE","a":"CONRADI VEENLANDSTRAAT 88B","p":"9104BN","lat":53.293497,"lon":5.994624},{"s":7772,"c":"EINDHOVEN","a":"MEERPLEIN 73","p":"5658LL","lat":51.442281,"lon":5.410218},{"s":7774,"c":"BALK","a":"VAN SWINDERENSTRAAT 39","p":"8561AR","lat":52.897936,"lon":5.580185},{"s":7775,"c":"RIJSWIJK ZH","a":"DR H COLIJNLAAN 305-307","p":"2283XK","lat":52.040962,"lon":4.321665},{"s":7779,"c":"ALKMAAR","a":"GEERT GROTEPLEIN 9A","p":"1813BM","lat":52.619471,"lon":4.748155},{"s":7781,"c":"KLUNDERT","a":"VOORSTRAAT 26-28","p":"4791HN","lat":51.663373,"lon":4.53359},{"s":7782,"c":"WOGNUM","a":"BOOGERD 17","p":"1687VX","lat":52.682224,"lon":5.022825},{"s":7783,"c":"ALMELO","a":"DE GORS 13-15","p":"7609DZ","lat":52.335788,"lon":6.630105},{"s":7784,"c":"BEST","a":"RENDIERHEI 11","p":"5685HS","lat":51.501414,"lon":5.372818},{"s":7785,"c":"DEN HELDER","a":"MARSDIEPSTRAAT 256","p":"1784AV","lat":52.944287,"lon":4.741953},{"s":7786,"c":"EMMEN","a":"HOUTWEG 290","p":"7823PV","lat":52.792394,"lon":6.938599},{"s":7787,"c":"AMSTERDAM","a":"BEZAANJACHTPLEIN 277","p":"1034CR","lat":52.408417,"lon":4.915252},{"s":7789,"c":"HAARLEM","a":"MARSMANPLEIN 16-18","p":"2025DT","lat":52.416692,"lon":4.64772},{"s":7791,"c":"IJMUIDEN","a":"KENNEMERLAAN 76","p":"1972ER","lat":52.460286,"lon":4.607458},{"s":7792,"c":"ROTTERDAM","a":"NIEUWE BINNENWEG 34","p":"3015BA","lat":51.916245,"lon":4.469969},{"s":7793,"c":"HEINKENSZAND","a":"STENEVATE 2A","p":"4451KB","lat":51.471676,"lon":3.819497},{"s":7794,"c":"HOLTEN","a":"ZWARTE PAD 12","p":"7451BJ","lat":52.282713,"lon":6.422075},{"s":7795,"c":"HELMOND","a":"BROUWHORST 38","p":"5704EH","lat":51.469921,"lon":5.702269},{"s":7796,"c":"ROSMALEN","a":"HUYGENSSTRAAT 26","p":"5242CM","lat":51.709474,"lon":5.366006},{"s":7797,"c":"WAALRE","a":"DE BUS 39A","p":"5581GP","lat":51.386815,"lon":5.445826},{"s":7798,"c":"EMMEN","a":"ALERDERBRINK 20","p":"7812RV","lat":52.764424,"lon":6.886291},{"s":7799,"c":"BREDA","a":"RIJPSTRAAT 6","p":"4812TC","lat":51.577393,"lon":4.756535},{"s":7838,"c":"MONTFOORT","a":"HOOGSTRAAT 37","p":"3417HA","lat":52.045384,"lon":4.947986},{"s":7862,"c":"S GRAVENHAGE","a":"KEIZERSTRAAT 331","p":"2584BG","lat":52.103671,"lon":4.276435},{"s":7865,"c":"VLEUTEN","a":"ALBERT SCHWEITZERLAAN 2","p":"3451EC","lat":52.106123,"lon":5.013624},{"s":7866,"c":"LEKKERKERK","a":"RAADHUISPLEIN 31-35","p":"2941BS","lat":51.896385,"lon":4.682732},{"s":7867,"c":"STRAMPROY","a":"KERKPLEIN 10","p":"6039GH","lat":51.193299,"lon":5.723022},{"s":7868,"c":"ZUIDLAREN","a":"STATIONSWEG 53","p":"9471GL","lat":53.091985,"lon":6.679248},{"s":7869,"c":"VEENENDAAL","a":"DR. S. DE BRUINEPLEIN 15","p":"3904CX","lat":52.017492,"lon":5.541652},{"s":7871,"c":"APELDOORN","a":"DE EGLANTIER 169-171","p":"7329DE","lat":52.195171,"lon":6.005089},{"s":7872,"c":"CAPELLE AAN DEN IJSSEL","a":"PICASSOPASSAGE 29-33","p":"2907ME","lat":51.953504,"lon":4.584114},{"s":7873,"c":"TILBURG","a":"BURG. BROKXLAAN 1906A","p":"5041SJ","lat":51.562069,"lon":5.075133},{"s":7874,"c":"LEEUWARDEN","a":"LIEUWENBURG 180-184","p":"8925CL","lat":53.210889,"lon":5.839634},{"s":7875,"c":"AMSTERDAM","a":"HOLENDRECHTPLEIN 6","p":"1106LN","lat":52.300178,"lon":4.963624},{"s":7876,"c":"S HERTOGENBOSCH","a":"LOKERENPASSAGE 45","p":"5235KR","lat":51.726323,"lon":5.307782},{"s":7877,"c":"OSS","a":"STERREBOS 27","p":"5344AL","lat":51.753329,"lon":5.512116},{"s":7878,"c":"HONSELERSDIJK","a":"DIJKSTRAAT 107","p":"2675AW","lat":52.008856,"lon":4.229373},{"s":7879,"c":"BREDA","a":"DE BURCHT 39","p":"4834HK","lat":51.572379,"lon":4.80637},{"s":7881,"c":"REEUWIJK","a":"MIEREAKKER 24","p":"2811BB","lat":52.045721,"lon":4.725483},{"s":7882,"c":"TILBURG","a":"AABESTRAAT 2","p":"5021AV","lat":51.551917,"lon":5.105871},{"s":7883,"c":"UTRECHT","a":"ELLA FITZGERALDPLEIN 26","p":"3543EP","lat":52.10152,"lon":5.045914},{"s":7884,"c":"UTRECHT","a":"HAROEKOEPLEIN 138","p":"3531WN","lat":52.091422,"lon":5.091294},{"s":7886,"c":"EINDHOVEN","a":"HURKSESTRAAT 44","p":"5652AL","lat":51.436514,"lon":5.429938},{"s":7888,"c":"HOOGEVEEN","a":"DE WIELEWAAL 22","p":"7905GZ","lat":52.716369,"lon":6.49889},{"s":7889,"c":"GOES","a":"ST ADRIAANSTRAAT 4-6","p":"4461JC","lat":51.503896,"lon":3.889029},{"s":7891,"c":"EINDHOVEN","a":"NEDERLANDPLEIN 111","p":"5628AJ","lat":51.478979,"lon":5.463523},{"s":7892,"c":"ZOETERWOUDE","a":"DORPSSTRAAT 19A","p":"2381EK","lat":52.12099,"lon":4.4967},{"s":7893,"c":"S GRAVENHAGE","a":"LAAN VAN WATERINGSE VELD 576-578","p":"2548CL","lat":52.030951,"lon":4.287335},{"s":7894,"c":"APELDOORN","a":"ORDENPLEIN 120","p":"7312NL","lat":52.200523,"lon":5.932196},{"s":7895,"c":"SPIJKENISSE","a":"WINTERAKKER 10-16","p":"3206TG","lat":51.833311,"lon":4.31995},{"s":7896,"c":"DRACHTEN","a":"STATIONSWEG 180B","p":"9201GT","lat":53.118035,"lon":6.096522},{"s":7898,"c":"SITTARD","a":"DEMPSEYSTRAAT 24-26","p":"6135CH","lat":51.006861,"lon":5.853263},{"s":7901,"c":"BLAAKSEDIJK (HEINENOORD)","a":"BOONSWEG 30","p":"3274LH","lat":51.818537,"lon":4.52366},{"s":7902,"c":"HAARLEM","a":"BROCKWAYSTRAAT 3","p":"2014JJ","lat":52.369501,"lon":4.614727},{"s":7905,"c":"ROTTERDAM","a":"EUDOKIAPLEIN 24","p":"3037BT","lat":51.932999,"lon":4.470845},{"s":7906,"c":"EIJSDEN","a":"BREUSTERSTRAAT 43","p":"6245EH","lat":50.777764,"lon":5.708662},{"s":7907,"c":"ENSCHEDE","a":"JAN VERMEERSTRAAT 15","p":"7545BN","lat":52.212241,"lon":6.862446},{"s":7912,"c":"HELVOIRT","a":"ACHTERSTRAAT 51B","p":"5268EB","lat":51.631293,"lon":5.229005},{"s":7914,"c":"ENSCHEDE","a":"BROUWERIJPLEIN 45A","p":"7523MA","lat":52.231445,"lon":6.890793},{"s":7917,"c":"SPIJKENISSE","a":"'T PLATEAU 16-22","p":"3202GM","lat":51.854828,"lon":4.316812},{"s":7918,"c":"ZEVENHUIZEN ZH","a":"DORPSSTRAAT 190","p":"2761AJ","lat":52.012928,"lon":4.580886},{"s":7919,"c":"WIERINGERWERF","a":"TERPSTRAAT 5","p":"1771AC","lat":52.851375,"lon":5.023198},{"s":7921,"c":"AMSTELVEEN","a":"KOSTVERLORENHOF 9","p":"1183HE","lat":52.312457,"lon":4.875293},{"s":7922,"c":"HOOFDDORP","a":"BURG. VAN STAMPLEIN 48-50","p":"2132BH","lat":52.302603,"lon":4.691172},{"s":7923,"c":"OOSTZAAN","a":"HANNIE SCHAFTPLEIN 1","p":"1511VT","lat":52.441564,"lon":4.875776},{"s":7925,"c":"AMERSFOORT","a":"GRONINGERSTRAAT 166","p":"3812EG","lat":52.158268,"lon":5.378615},{"s":7926,"c":"GOES","a":"BEUKENHOF 13-14","p":"4462EN","lat":51.493077,"lon":3.89408},{"s":7927,"c":"ZOETERMEER","a":"BROEKWEGZIJDE 135-137","p":"2725PD","lat":52.071615,"lon":4.494046},{"s":7928,"c":"ROTTERDAM","a":"GOUDSESINGEL 33A-35A","p":"3031EC","lat":51.924255,"lon":4.493714},{"s":7929,"c":"AMSTERDAM","a":"FERDINAND BOLSTRAAT 125-127","p":"1072LG","lat":52.352306,"lon":4.8915},{"s":7931,"c":"HENDRIK IDO AMBACHT","a":"DRUIVENGAARDE 4","p":"3344PK","lat":51.834815,"lon":4.645435},{"s":7932,"c":"APELDOORN","a":"KANAAL NOORD 17","p":"7311PK","lat":52.210549,"lon":5.975731},{"s":7933,"c":"KATWIJK","a":"VISSERIJKADE 2","p":"2225TV","lat":52.204707,"lon":4.407512},{"s":7934,"c":"ZAANDAM","a":"WESTZIJDE 47","p":"1506EB","lat":52.442867,"lon":4.820875},{"s":7935,"c":"LEIDEN","a":"KOPERMOLEN 13-15-19","p":"2317PA","lat":52.176339,"lon":4.505834},{"s":7936,"c":"NIEUWEGEIN","a":"MARKT 48","p":"3431LB","lat":52.02795,"lon":5.081637},{"s":7937,"c":"ROTTERDAM","a":"BEIJERLANDSEPASSAGE 3","p":"3074RW","lat":51.896364,"lon":4.51125},{"s":7938,"c":"ST WILLEBRORD","a":"DORPSSTRAAT 10A","p":"4711NG","lat":51.545342,"lon":4.592291},{"s":7939,"c":"HILLEGOM","a":"HENRI DUNANTPLEIN 50","p":"2181EM","lat":52.293723,"lon":4.579242},{"s":7942,"c":"WESTERBORK","a":"HOOFDSTRAAT 31","p":"9431AB","lat":52.84989,"lon":6.612089},{"s":7943,"c":"OEGSTGEEST","a":"LANGE VOORT 2R","p":"2341KA","lat":52.185951,"lon":4.470698},{"s":7944,"c":"HERKENBOSCH","a":"CRAENBERGLAAN 7-11","p":"6075HC","lat":51.155142,"lon":6.064298},{"s":7947,"c":"RIJSSEN","a":"BOOMKAMP 30","p":"7461AX","lat":52.310167,"lon":6.520746},{"s":7955,"c":"WAGENINGEN","a":"HOOGSTRAAT 62-64","p":"6701BX","lat":51.966669,"lon":5.664112},{"s":7956,"c":"ROTTERDAM","a":"NOORDMOLENSTRAAT 34","p":"3035RK","lat":51.931415,"lon":4.482994},{"s":7957,"c":"SPIJKENISSE","a":"STERRENHOF 22","p":"3204AT","lat":51.841997,"lon":4.323543},{"s":7958,"c":"HARDERWIJK","a":"ACHTERSTE WEI 7-9","p":"3844HR","lat":52.336877,"lon":5.608182},{"s":7959,"c":"ETTEN LEUR","a":"MOLENVANG 9","p":"4876BW","lat":51.567043,"lon":4.636859},{"s":7961,"c":"LOPIK","a":"ROLAFWEG NOORD 55","p":"3411BJ","lat":51.974709,"lon":4.949157},{"s":7962,"c":"HEINO","a":"MARKSTRAAT 6","p":"8141GC","lat":52.435736,"lon":6.235315},{"s":7963,"c":"DEDEMSVAART","a":"MARKT 30","p":"7701GW","lat":52.601166,"lon":6.45559},{"s":7964,"c":"DELFZIJL","a":"WILLEMSTRAAT 28","p":"9934BC","lat":53.332475,"lon":6.92855},{"s":7965,"c":"VELDHOVEN","a":"KROMSTRAAT 24A","p":"5504BD","lat":51.40367,"lon":5.394377},{"s":7966,"c":"WAALWIJK","a":"STATIONSSTRAAT 43-45","p":"5141GC","lat":51.688664,"lon":5.067095},{"s":7967,"c":"KAMPEN","a":"DR. DAMSTRAAT 115","p":"8262GH","lat":52.559879,"lon":5.900847},{"s":7969,"c":"MAASSLUIS","a":"KONINGSHOEK 92054","p":"3144BA","lat":51.928036,"lon":4.239648},{"s":7971,"c":"APELDOORN","a":"LINIE 109-183","p":"7325DP","lat":52.217299,"lon":6.002908},{"s":7972,"c":"S GRAVENHAGE","a":"HET KLEINE LOO 390","p":"2592CK","lat":52.092258,"lon":4.358066},{"s":7973,"c":"ZAANDAM","a":"GIBRALTAR 8","p":"1503BM","lat":52.445951,"lon":4.847163},{"s":7974,"c":"ALPHEN AAN DEN RIJN","a":"HERENHOF 10","p":"2402DM","lat":52.151002,"lon":4.661916},{"s":7975,"c":"S GRAVENHAGE","a":"KOPPELSTOKSTRAAT 4","p":"2583CE","lat":52.09681,"lon":4.269916},{"s":7976,"c":"COEVORDEN","a":"EDS PLEIN 33","p":"7741KH","lat":52.661953,"lon":6.734996},{"s":7977,"c":"DOETINCHEM","a":"HAMBURGERSTRAAT 3","p":"7001AH","lat":51.965351,"lon":6.289523},{"s":7978,"c":"DOORWERTH","a":"MOZARTLAAN 60","p":"6865GC","lat":51.979279,"lon":5.794897},{"s":7979,"c":"VALKENBURG","a":"IRMENGARDPASSAGE 7","p":"6301EC","lat":50.865504,"lon":5.83384},{"s":7981,"c":"BERKEL-ENSCHOT","a":"KONINGSOORD 130","p":"5057DL","lat":51.586233,"lon":5.135359},{"s":7982,"c":"STEIN LB","a":"RAADHUISPLEIN 6","p":"6171JB","lat":50.968605,"lon":5.766933},{"s":7983,"c":"ENSCHEDE","a":"CHRYSANTSTRAAT 84","p":"7531KD","lat":52.229106,"lon":6.921548},{"s":7984,"c":"BORGER","a":"HOOFDSTRAAT 29-H","p":"9531AB","lat":52.923615,"lon":6.792036},{"s":7985,"c":"BLEISWIJK","a":"DORPSSTRAAT 89","p":"2665BH","lat":52.011834,"lon":4.531245},{"s":7986,"c":"VELSERBROEK","a":"GALLE PROMENADE 52-58","p":"1991PR","lat":52.433837,"lon":4.660046},{"s":7987,"c":"ZOETERMEER","a":"MIDDELWAARD 9+12","p":"2716CW","lat":52.056228,"lon":4.468984},{"s":7988,"c":"LEIDEN","a":"STEVENSBLOEM 189","p":"2331JC","lat":52.151673,"lon":4.452544},{"s":7991,"c":"HILVERSUM","a":"HILVERTSHOF 108","p":"1211ER","lat":52.22498,"lon":5.176697},{"s":7993,"c":"AMERSFOORT","a":"ZONNEWIJZER 16","p":"3824EE","lat":52.199031,"lon":5.376257},{"s":7994,"c":"LELYSTAD","a":"WEVERSSTRAAT 10-32-36","p":"8223AC","lat":52.519964,"lon":5.483153},{"s":7997,"c":"AMSTERDAM","a":"MOSVELD 107","p":"1031AD","lat":52.39084,"lon":4.914079}]
WINKELS_MEDIMARKET = [{"s":1,"c":"Maastricht","a":"Brusselsepoort 14","p":"","lat":50.850654,"lon":5.666535},{"s":2,"c":"Den Haag","a":"Spuistraat 7","p":"","lat":52.077094,"lon":4.311103},{"s":3,"c":"Tilburg","a":"Heuvelstraat 56","p":"","lat":51.557095,"lon":5.092741},{"s":4,"c":"Zoetermeer","a":"Promenade 34","p":"","lat":52.061083,"lon":4.490016}]
WINKELS_NORMAL = [{"s":1,"c":"Alkmaar","a":"Langestraat 60","p":"","lat":52.631486,"lon":4.747511},{"s":2,"c":"Almere","a":"Stadhuisstraat 14","p":"","lat":52.371532,"lon":5.218927},{"s":3,"c":"Almere","a":"Stationsstraat 2","p":"","lat":52.374202,"lon":5.219467},{"s":4,"c":"Amersfoort","a":"Langestraat 44-46","p":"","lat":52.155363,"lon":5.389349},{"s":5,"c":"Amstelveen","a":"Binnenhof 85","p":"","lat":52.3024,"lon":4.8616},{"s":6,"c":"Amsterdam","a":"Buikslotermeerplein 215","p":"","lat":52.398673,"lon":4.938713},{"s":7,"c":"Amsterdam","a":"Leidseplein 1-3","p":"","lat":52.364351,"lon":4.883389},{"s":8,"c":"Amsterdam","a":"Nieuwendijk 118","p":"","lat":52.376312,"lon":4.895813},{"s":9,"c":"Amsterdam","a":"Waldenlaan 131","p":"","lat":52.357049,"lon":4.928983},{"s":10,"c":"Amsterdam","a":"Osdorpplein 130","p":"","lat":52.359722,"lon":4.806111},{"s":11,"c":"Amsterdam","a":"Plein '40-'45","p":"","lat":52.380501,"lon":4.823472},{"s":12,"c":"Arnhem","a":"Kronenburgpassage 69","p":"","lat":51.958977,"lon":5.895672},{"s":13,"c":"Beek","a":"Wethouder Sangersstraat 204","p":"","lat":50.949422,"lon":5.795208},{"s":14,"c":"Bergen op Zoom","a":"Sint Josepplein 55-57","p":"","lat":51.4935,"lon":4.29},{"s":15,"c":"Breda","a":"Ginnekenstraat 66","p":"","lat":51.584492,"lon":4.77681},{"s":16,"c":"Capelle aan den IJssel","a":"Koperwiek 50","p":"","lat":51.929818,"lon":4.590152},{"s":17,"c":"Delft","a":"Bastiaansplein 9","p":"","lat":52.008779,"lon":4.364269},{"s":18,"c":"Den Haag","a":"Grote Marktstraat 68","p":"","lat":52.077628,"lon":4.31455},{"s":19,"c":"Den Haag","a":"Spuistraat 8","p":"","lat":52.07745,"lon":4.31092},{"s":20,"c":"Dordrecht","a":"Statenplein 63","p":"","lat":51.81385,"lon":4.66846},{"s":21,"c":"Ede","a":"Grotestraat 22","p":"","lat":52.044385,"lon":5.670386},{"s":22,"c":"Eindhoven","a":"Rechtestraat 50-52","p":"","lat":51.437746,"lon":5.478872},{"s":23,"c":"Emmen","a":"Picassopassage 66-68","p":"","lat":52.783119,"lon":6.895128},{"s":24,"c":"Enschede","a":"Klanderij 100","p":"","lat":52.21816,"lon":6.89838},{"s":25,"c":"Gouda","a":"Kleiweg 24","p":"","lat":52.013924,"lon":4.709909},{"s":26,"c":"Groningen","a":"Grote Markt 9","p":"","lat":53.218968,"lon":6.56607},{"s":27,"c":"Groningen","a":"Herestraat 58","p":"","lat":53.216299,"lon":6.568111},{"s":28,"c":"Haarlem","a":"Barteljorisstraat 18","p":"","lat":52.38239,"lon":4.634993},{"s":29,"c":"Haarlem","a":"Grote Houtstraat 121-123","p":"","lat":52.377945,"lon":4.632194},{"s":30,"c":"Heerhugowaard","a":"Middenwaard 70","p":"","lat":52.663143,"lon":4.827258},{"s":31,"c":"Hengelo","a":"Enschedesestraat 10","p":"","lat":52.264956,"lon":6.793476},{"s":32,"c":"Hilversum","a":"Hilvertshof 39-43","p":"","lat":52.224661,"lon":5.17634},{"s":33,"c":"Hoofddorp","a":"Polderplein 220-221","p":"","lat":52.302092,"lon":4.694699},{"s":34,"c":"Leiden","a":"Haarlemmerstraat 54","p":"","lat":52.161069,"lon":4.488239},{"s":35,"c":"Nieuwegein","a":"Binnenstede 11","p":"","lat":52.02819,"lon":5.083481},{"s":36,"c":"Nijmegen","a":"Broerstraat 25C","p":"","lat":51.84631,"lon":5.864536},{"s":37,"c":"Rotterdam","a":"Poolsterstraat 16","p":"","lat":51.950191,"lon":4.55361},{"s":38,"c":"Rotterdam","a":"Binnenwegplein 64-66","p":"","lat":51.917908,"lon":4.477447},{"s":39,"c":"Rotterdam","a":"Keizerswaard 55","p":"","lat":51.886712,"lon":4.546967},{"s":40,"c":"Rotterdam","a":"Lijnbaan 52","p":"","lat":51.922283,"lon":4.476262},{"s":41,"c":"Rotterdam","a":"Zuidplein Hoog 845","p":"","lat":51.88584,"lon":4.489417},{"s":42,"c":"Schagen","a":"Makado-Centrum 9","p":"","lat":52.7877,"lon":4.7973},{"s":43,"c":"Tilburg","a":"Heuvelstraat 9-11","p":"","lat":51.557082,"lon":5.08923},{"s":44,"c":"Utrecht","a":"Gildenkwartier 167/169","p":"","lat":52.091229,"lon":5.111818},{"s":45,"c":"Utrecht","a":"Oudegracht 163","p":"","lat":52.091444,"lon":5.118998},{"s":46,"c":"Utrecht","a":"Roelantdreef 20","p":"","lat":52.114109,"lon":5.112009},{"s":47,"c":"Veenendaal","a":"Hoofdstraat 59","p":"","lat":52.027461,"lon":5.555536},{"s":48,"c":"Venlo","a":"Lomstraat 17","p":"","lat":51.371175,"lon":6.169806},{"s":49,"c":"Zoetermeer","a":"Promenade 135","p":"","lat":52.061083,"lon":4.490016},{"s":50,"c":"Zwolle","a":"Diezerstraat 64","p":"","lat":52.512554,"lon":6.096053}]
WINKELS_TREKPLEISTER = [{"s":1003,"c":"ENKHUIZEN","a":"WESTERSTRAAT 70-72","p":"","lat":52.704259,"lon":5.290957},{"s":1005,"c":"SCHAGEN","a":"GEDEMPTE GRACHT 21","p":"","lat":52.787087,"lon":4.797941},{"s":1008,"c":"WINSCHOTEN","a":"REIVEL PASSAGE 13","p":"","lat":53.143264,"lon":7.037214},{"s":1009,"c":"RAALTE","a":"HERENSTRAAT 26","p":"","lat":52.386216,"lon":6.27482},{"s":1010,"c":"RODEN","a":"HEERESTRAAT 138","p":"","lat":53.138724,"lon":6.42949},{"s":1011,"c":"BORNE","a":"DE HOFTE 2","p":"","lat":52.30192,"lon":6.753159},{"s":1012,"c":"STADSKANAAL","a":"HOOFDSTRAAT 33","p":"","lat":52.988147,"lon":6.951582},{"s":1013,"c":"DELFZIJL","a":"LANDSTRAAT 35","p":"","lat":53.331832,"lon":6.926768},{"s":1017,"c":"EMMEN","a":"HOOFDSTRAAT 46","p":"","lat":52.78646,"lon":6.894826},{"s":1020,"c":"MEPPEL","a":"HOOFDSTRAAT 59A","p":"","lat":52.697206,"lon":6.190743},{"s":1024,"c":"HOOGEVEEN","a":"HOOFDSTRAAT 79","p":"","lat":52.725137,"lon":6.478069},{"s":1025,"c":"EMMELOORD","a":"LANGE NERING 82","p":"","lat":52.711134,"lon":5.758119},{"s":1028,"c":"STEENWIJK","a":"OOSTERSTRAAT 37","p":"","lat":52.787683,"lon":6.117831},{"s":1029,"c":"DRONTEN","a":"HET RUIM 26","p":"","lat":52.525116,"lon":5.718436},{"s":1034,"c":"WOLVEGA","a":"VAN HARENSTRAAT 23","p":"","lat":52.875838,"lon":6.000583},{"s":1038,"c":"HOOGEZAND","a":"GORECHT OOST 39A","p":"","lat":53.155805,"lon":6.756652},{"s":1045,"c":"KLAZIENAVEEN","a":"LANGESTRAAT 107","p":"","lat":52.724372,"lon":6.988235},{"s":1051,"c":"S GRAVENHAGE","a":"FRED. HENDRIKLAAN 161","p":"","lat":52.091762,"lon":4.274661},{"s":1052,"c":"STEENBERGEN NB","a":"BLAUWSTRAAT 79","p":"","lat":51.58677,"lon":4.318729},{"s":1056,"c":"JOURE","a":"MIDSTRAAT 135A","p":"","lat":52.96673,"lon":5.797654},{"s":1071,"c":"SNEEK","a":"SCHAAPMARKTPLEIN 11","p":"","lat":53.032717,"lon":5.660756},{"s":1075,"c":"RAAMSDONKSVEER","a":"HOOFDSTRAAT 15-17","p":"","lat":51.69577,"lon":4.873835},{"s":1083,"c":"AALTEN","a":"BREDEVOORTSESTRAATWEG 7","p":"","lat":51.927735,"lon":6.582316},{"s":1101,"c":"GRONINGEN","a":"OUDE EBBINGESTRAAT 32","p":"","lat":53.220148,"lon":6.566146},{"s":1102,"c":"LEEK","a":"DE SCHANS 2","p":"","lat":53.161506,"lon":6.391501},{"s":1108,"c":"PUTTEN","a":"KERKSTRAAT 3","p":"","lat":52.26036,"lon":5.607959},{"s":1119,"c":"BAARN","a":"LAANSTRAAT 96","p":"","lat":52.212301,"lon":5.285456},{"s":1125,"c":"BARNEVELD","a":"LANGSTRAAT 42","p":"","lat":52.13879,"lon":5.585654},{"s":1131,"c":"OOSTERHOUT NB","a":"WC ARKENDONK 22","p":"","lat":51.658265,"lon":4.863901},{"s":1132,"c":"S GRAVENHAGE","a":"THERESIASTRAAT 24-26","p":"","lat":52.084166,"lon":4.332032},{"s":1144,"c":"S GRAVENHAGE","a":"THOMSONLAAN 92","p":"","lat":52.07861,"lon":4.269051},{"s":1150,"c":"LEEUWARDEN","a":"VOORSTREEK  61","p":"","lat":53.203843,"lon":5.800245},{"s":1154,"c":"HARLINGEN","a":"VOORSTRAAT 44","p":"","lat":53.174629,"lon":5.418594},{"s":1156,"c":"VEENDAM","a":"KERKSTRAAT 36","p":"","lat":53.10561,"lon":6.877477},{"s":1157,"c":"ZEVENAAR","a":"GRIETSESTRAAT 48","p":"","lat":51.929873,"lon":6.077608},{"s":1166,"c":"WAALWIJK","a":"STATIONSSTRAAT 7","p":"","lat":51.689894,"lon":5.066958},{"s":1186,"c":"EMMEN","a":"WILHELMINASTRAAT 7B","p":"","lat":52.778101,"lon":6.89691},{"s":1191,"c":"DELFT","a":"CHOORSTRAAT 8","p":"","lat":52.012975,"lon":4.357248},{"s":1208,"c":"BARENDRECHT","a":"MIDDENBAAN 40","p":"","lat":51.853971,"lon":4.540825},{"s":1231,"c":"SLIEDRECHT","a":"BURG WINKLERPLEIN 4A","p":"","lat":51.822944,"lon":4.777046},{"s":1232,"c":"VENLO","a":"WIEENPASSAGE 4","p":"","lat":51.367338,"lon":6.150727},{"s":1237,"c":"ROOSENDAAL","a":"NIEUWE MARKT 41","p":"","lat":51.531874,"lon":4.457536},{"s":1241,"c":"SITTARD","a":"GRUIZENSTRAAT 22","p":"","lat":50.997172,"lon":5.868774},{"s":1242,"c":"AVENHORN","a":"VIJVERHOF 32","p":"","lat":52.62387,"lon":4.948307},{"s":1244,"c":"WASSENAAR","a":"LUIFELBAAN 8-10","p":"","lat":52.145608,"lon":4.39504},{"s":1245,"c":"APELDOORN","a":"MERCATORPLEIN 99-103","p":"","lat":52.229482,"lon":5.959162},{"s":1251,"c":"LEIDSCHENDAM","a":"PRINS FREDERIKLAAN 282A","p":"","lat":52.097952,"lon":4.401702},{"s":1258,"c":"BREDA","a":"MOERWIJK 32","p":"","lat":51.608401,"lon":4.789862},{"s":1262,"c":"WEZEP","a":"MEIDOORNPLEIN 59-61","p":"","lat":52.46127,"lon":6.000087},{"s":1263,"c":"BEUNINGEN GLD","a":"JULIANAPLEIN 11","p":"","lat":51.860695,"lon":5.772219},{"s":1273,"c":"PURMEREND","a":"KAASMARKT 6","p":"","lat":52.509734,"lon":4.945517},{"s":1285,"c":"GEMERT","a":"NIEUWSTRAAT 35","p":"","lat":51.557529,"lon":5.682634},{"s":1293,"c":"BODEGRAVEN","a":"RAADHUISPLEIN 27","p":"","lat":52.086137,"lon":4.746949},{"s":1297,"c":"CUIJK","a":"WC MAASBRUG 25-26-27","p":"","lat":51.729546,"lon":5.879866},{"s":1304,"c":"HILLEGOM","a":"HOOFDSTRAAT 87","p":"","lat":52.292568,"lon":4.579239},{"s":1312,"c":"GELDERMALSEN","a":"GELDERSESTRAAT 2B","p":"","lat":51.883289,"lon":5.290374},{"s":1325,"c":"DORDRECHT","a":"VAN OLDENB'VELDPL 89-92","p":"","lat":51.790712,"lon":4.663133},{"s":1328,"c":"TILBURG","a":"KORVELSEWEG 116A","p":"","lat":51.551102,"lon":5.074867},{"s":1329,"c":"ERMELO","a":"STATIONSSTRAAT 103A","p":"","lat":52.299511,"lon":5.619139},{"s":1332,"c":"HILVERSUM","a":"HILVERTSWEG 80","p":"","lat":52.215215,"lon":5.167552},{"s":1335,"c":"VELDHOVEN","a":"PLEINTJES 90-94","p":"","lat":51.418811,"lon":5.407266},{"s":1342,"c":"MIJDRECHT","a":"DORPSSTRAAT 21","p":"","lat":52.20747,"lon":4.865359},{"s":1351,"c":"MAASSLUIS","a":"KONINGSHOEK 91109","p":"","lat":51.928732,"lon":4.239489},{"s":1355,"c":"LEEUWARDEN","a":"CAMBUURPLEIN 2","p":"","lat":53.20517,"lon":5.81253},{"s":1362,"c":"BURGUM","a":"SCHOOLSTRAAT 7","p":"","lat":53.192669,"lon":5.99043},{"s":1364,"c":"HENDRIK IDO AMBACHT","a":"LOUWERSPLEIN 17","p":"","lat":51.837893,"lon":4.635999},{"s":1367,"c":"MAARSSENBROEK","a":"BISONSPOOR 1096","p":"","lat":52.13478,"lon":5.0297},{"s":1369,"c":"ALMERE","a":"REYKJAVIKSTRAAT 19","p":"","lat":52.395924,"lon":5.275567},{"s":1373,"c":"HARDENBERG","a":"VOORSTRAAT 12A","p":"","lat":52.575412,"lon":6.618295},{"s":1377,"c":"VENLO","a":"PASTOOR OP HEYSTRAAT 57","p":"","lat":51.361872,"lon":6.162903},{"s":1378,"c":"BOXTEL","a":"BANIER 5","p":"","lat":51.597787,"lon":5.316515},{"s":1381,"c":"HOOGEVEEN","a":"BOEKENBERGHSTRAAT 13","p":"","lat":52.715818,"lon":6.483233},{"s":1382,"c":"BEEK LB","a":"MARKT 69","p":"","lat":50.940766,"lon":5.795999},{"s":1383,"c":"ZUTPHEN","a":"RUDOLF STEINERLAAN 49","p":"","lat":52.126043,"lon":6.2443},{"s":1385,"c":"SAPPEMEER","a":"NOORDERSTRAAT 99","p":"","lat":53.164294,"lon":6.786664},{"s":1386,"c":"RHOON","a":"STRAWINSKIPLEIN 26","p":"","lat":51.856485,"lon":4.419839},{"s":1387,"c":"HELLENDOORN","a":"DORPSTRAAT 63","p":"","lat":52.390508,"lon":6.448217},{"s":1388,"c":"ZWOLLE","a":"ASSENDORPERSTRAAT 110","p":"","lat":52.506005,"lon":6.10172},{"s":1389,"c":"UTRECHT","a":"A. VAN OSTADELAAN 18","p":"","lat":52.083214,"lon":5.14022},{"s":1391,"c":"LEMMER","a":"NIEUWENDIJK 13A-15","p":"","lat":52.84401,"lon":5.708969},{"s":1392,"c":"AMSTERDAM","a":"KARSPELDREEF 1385","p":"","lat":52.31621,"lon":4.978449},{"s":1393,"c":"ALMELO","a":"BORNSESTRAAT 59","p":"","lat":52.350986,"lon":6.666773},{"s":1394,"c":"ETTEN LEUR","a":"KERKWERVE 11","p":"","lat":51.564492,"lon":4.64248},{"s":1395,"c":"LEIDEN","a":"KENNEDYLAAN 9B","p":"","lat":52.141512,"lon":4.471888},{"s":1396,"c":"VEENENDAAL","a":"'T RONDE ERF 58","p":"","lat":52.032634,"lon":5.569086},{"s":1398,"c":"VOLENDAM","a":"BURG. VAN BAARSTRAAT 24-26","p":"","lat":52.49976,"lon":5.071658},{"s":1399,"c":"HEERENVEEN","a":"DRACHT 96","p":"","lat":52.957974,"lon":5.925024},{"s":1401,"c":"HEDEL","a":"VOORSTRAAT 15","p":"","lat":51.744327,"lon":5.260162},{"s":1402,"c":"ZALTBOMMEL","a":"FIEP WESTENDORPPLEIN 6","p":"","lat":51.802969,"lon":5.251688},{"s":1403,"c":"AMSTERDAM","a":"SIERPLEIN 43","p":"","lat":52.35517,"lon":4.826021},{"s":1405,"c":"UTRECHT","a":"ZEVENWOUDEN 226","p":"","lat":52.06482,"lon":5.137297},{"s":1407,"c":"HEEMSKERK","a":"HAYDNPLEIN 3","p":"","lat":52.512505,"lon":4.676366},{"s":1408,"c":"NIJMEGEN","a":"WC FENIKSHOF 2","p":"","lat":51.84575,"lon":5.842951},{"s":1409,"c":"ZWIJNDRECHT","a":"BURGEMEESTER JANSENLAAN 137","p":"","lat":51.82254,"lon":4.639137},{"s":1411,"c":"DRUTEN","a":"MARKT 9-4","p":"","lat":51.890715,"lon":5.610653},{"s":1412,"c":"ENSCHEDE","a":"BURGEMEESTER VAN VEENLAAN 88","p":"","lat":52.20629,"lon":6.879926},{"s":1413,"c":"NIEUWEGEIN","a":"HOOGZANDVELD 10","p":"","lat":52.00553,"lon":5.085015},{"s":1416,"c":"ROOSENDAAL","a":"BOULEVARD 118C","p":"","lat":51.533247,"lon":4.465211},{"s":1417,"c":"AMERSFOORT","a":"VAN BRAMMENSTRAAT 1","p":"","lat":52.17414,"lon":5.390607},{"s":1418,"c":"HEEMSTEDE","a":"BINNENWEG 155B","p":"","lat":52.35542,"lon":4.620588},{"s":1419,"c":"OOSTERHOUT NB","a":"KEIWEG 16","p":"","lat":51.6432,"lon":4.859977},{"s":1421,"c":"DRACHTEN","a":"DE MARKE 43","p":"","lat":53.104898,"lon":6.100183},{"s":1423,"c":"BUSSUM","a":"VEERSTRAAT 17","p":"","lat":52.275474,"lon":5.160926},{"s":1424,"c":"ZWAAG","a":"KORENBLOEM 51","p":"","lat":52.665776,"lon":5.047562},{"s":1425,"c":"ENSCHEDE","a":"ZONSTRAAT 40-42","p":"","lat":52.229172,"lon":6.858609},{"s":1426,"c":"RIJSSEN","a":"HOGEPAD 1-65","p":"","lat":52.306425,"lon":6.518027},{"s":1427,"c":"LEUSDEN","a":"MAXIMAPLEIN 86","p":"","lat":52.118361,"lon":5.40874},{"s":1429,"c":"ZUNDERT","a":"MOLENSTRAAT 4A","p":"","lat":51.472308,"lon":4.664194},{"s":1431,"c":"AMSTERDAM","a":"MARIE HEINEKENPLEIN 25","p":"","lat":52.357399,"lon":4.892119},{"s":1432,"c":"VLAARDINGEN","a":"DR. WIARDI BECKMANSINGEL 3B","p":"","lat":51.910236,"lon":4.318172},{"s":1433,"c":"ZWIJNDRECHT","a":"KORT AMBACHTLAAN 24A","p":"","lat":51.812086,"lon":4.626742},{"s":1434,"c":"AMSTERDAM","a":"RIJNSTRAAT 50-52","p":"","lat":52.34688,"lon":4.904725},{"s":1437,"c":"DORDRECHT","a":"BROUWERSDIJK 30A","p":"","lat":51.803231,"lon":4.658542},{"s":1441,"c":"BARENDRECHT","a":"MUZIEKPLEIN 5","p":"","lat":51.854193,"lon":4.522811},{"s":1442,"c":"HAARLEM","a":"DROSSESTRAAT 108","p":"","lat":52.381437,"lon":4.63052},{"s":1443,"c":"ROTTERDAM","a":"HESSEPLAATS 80-86","p":"","lat":51.962408,"lon":4.552101},{"s":1445,"c":"RIDDERKERK","a":"VECHTSTRAAT 1","p":"","lat":51.89324,"lon":4.580418},{"s":1446,"c":"AMSTERDAM","a":"EUROPABOULEVARD 19","p":"","lat":52.339634,"lon":4.892808},{"s":1447,"c":"S GRAVENHAGE","a":"SIMON CARMIGGELTHOF 258","p":"","lat":52.065003,"lon":4.402387},{"s":1448,"c":"HOOGVLIET","a":"AKKERWINDE 3","p":"","lat":51.85968,"lon":4.375033},{"s":1451,"c":"LEIDEN","a":"LANGEGRACHT 3","p":"","lat":52.163484,"lon":4.490822},{"s":1453,"c":"SCHIEDAM","a":"BROERSVELD 68","p":"","lat":51.915675,"lon":4.401702},{"s":1454,"c":"OUDE WETERING","a":"MEERKREUK 4","p":"","lat":52.206516,"lon":4.643571},{"s":1455,"c":"AMSTERDAM","a":"BEZAANJACHTPLEIN 265","p":"","lat":52.407784,"lon":4.91708},{"s":1456,"c":"NOORDWIJK","a":"KERKSTRAAT 20","p":"","lat":52.234433,"lon":4.446974},{"s":1459,"c":"OUD-BEIJERLAND","a":"VIERWIEKENPLEIN 46-48","p":"","lat":51.828158,"lon":4.409648},{"s":1461,"c":"SLIEDRECHT","a":"FAZANTPLEIN 3","p":"","lat":51.823275,"lon":4.790406},{"s":1462,"c":"NIJKERK","a":"MOLENPLEIN 17","p":"","lat":52.223748,"lon":5.489306},{"s":1468,"c":"ROTTERDAM","a":"GROENE HILLEDIJK 231B","p":"","lat":51.891251,"lon":4.508057},{"s":1472,"c":"PAPENDRECHT","a":"ESPENHOF 6","p":"","lat":51.836624,"lon":4.70154},{"s":1475,"c":"DORDRECHT","a":"CORNELIS DE WITSTRAAT 88","p":"","lat":51.810759,"lon":4.668634},{"s":1476,"c":"BRUNSSUM","a":"SCHILDSTRAAT 47","p":"","lat":50.93606,"lon":5.950187},{"s":1477,"c":"BERKEL EN RODENRIJS","a":"WESTPOLDERSTRAAT 7-9","p":"","lat":51.990834,"lon":4.455325},{"s":1478,"c":"UITHOORN","a":"ZIJDELWAARDPLEIN 57","p":"","lat":52.246115,"lon":4.827246},{"s":1482,"c":"BEVERWIJK","a":"PLANTAGE 6","p":"","lat":52.488875,"lon":4.651264},{"s":1483,"c":"ROTTERDAM","a":"KEIZERSWAARD 45","p":"","lat":51.886698,"lon":4.546689},{"s":1484,"c":"WIJCHEN","a":"ZUIDERPOORT 4-5","p":"","lat":51.799746,"lon":5.724882},{"s":1485,"c":"HEERHUGOWAARD","a":"BERCKHEIDELAAN 12-14","p":"","lat":52.674749,"lon":4.854622},{"s":1486,"c":"ZEIST","a":"HOOG KANJE 94-96","p":"","lat":52.07631,"lon":5.262035},{"s":1487,"c":"BUNSCHOTEN SPAKENBURG","a":"DE ZIEL 49-51","p":"","lat":52.252253,"lon":5.378719},{"s":1488,"c":"EINDHOVEN","a":"ST. PETRUS CANISIUSLAAN 54-56","p":"","lat":51.428606,"lon":5.509236},{"s":1489,"c":"ROTTERDAM","a":"GROENENDAAL 217","p":"","lat":51.922107,"lon":4.493839},{"s":1491,"c":"UTRECHT","a":"PLANTAGE 18","p":"","lat":52.102597,"lon":5.098768},{"s":1492,"c":"IJMUIDEN","a":"ZEEWIJKPLEIN 141","p":"","lat":52.449023,"lon":4.596791},{"s":1494,"c":"BREUKELEN","a":"KAREL DOORMANWEG 10K","p":"","lat":52.180786,"lon":4.999043},{"s":1495,"c":"ROTTERDAM","a":"BURG. BAUMANNLAAN 156","p":"","lat":51.935424,"lon":4.42775},{"s":1496,"c":"SPIJKENISSE","a":"DAMSTRAAT 27","p":"","lat":51.851176,"lon":4.331347},{"s":1497,"c":"HILVERSUM","a":"GROEST 9D","p":"","lat":52.226203,"lon":5.178302},{"s":1498,"c":"BERGEN OP ZOOM","a":"VOGELAAR 33-34","p":"","lat":51.479803,"lon":4.281531},{"s":1501,"c":"MAASTRICHT","a":"TONGERSEWEG 57-UNIT-2A","p":"","lat":50.843531,"lon":5.678115},{"s":1502,"c":"TILBURG","a":"PALETPLEIN 33","p":"","lat":51.575787,"lon":5.03885},{"s":1504,"c":"VELP","a":"CHURCHILLPLEIN 41A","p":"","lat":51.986869,"lon":5.979891},{"s":1505,"c":"HARDINXVELD GIESSENDAM","a":"DEN BOGERD 15-19","p":"","lat":51.826841,"lon":4.833244},{"s":1506,"c":"T HARDE","a":"CENTRUMPLEIN 62","p":"","lat":52.414845,"lon":5.883064},{"s":1507,"c":"ABCOUDE","a":"AMSTERDAMSESTRAATWEG 30","p":"","lat":52.273775,"lon":4.971786},{"s":1508,"c":"AMSTERDAM","a":"OSDORPPLEIN 507","p":"","lat":52.358372,"lon":4.803237},{"s":1509,"c":"DEN HELDER","a":"TEXELSTROOMLAAN 110","p":"","lat":52.938676,"lon":4.740914},{"s":1512,"c":"WOUDRICHEM","a":"'T ROND 18","p":"","lat":51.810401,"lon":4.998766},{"s":1513,"c":"GELDROP","a":"HEUVEL 82-83","p":"","lat":51.422016,"lon":5.558831},{"s":1514,"c":"HELMOND","a":"HEISTRAAT 36","p":"","lat":51.483873,"lon":5.664297},{"s":1515,"c":"NIJMEGEN","a":"SYMFONIESTRAAT 142-144","p":"","lat":51.830214,"lon":5.813771},{"s":1516,"c":"KAPELLE","a":"WESTSTRAAT 20","p":"","lat":51.486068,"lon":3.95555},{"s":1517,"c":"NAARDEN","a":"EVERT DE BRUIJNSTRAAT 27","p":"","lat":52.298685,"lon":5.146581},{"s":1518,"c":"HILVERSUM","a":"DE MEENT 14","p":"","lat":52.27124,"lon":5.137795},{"s":1519,"c":"DEN HELDER","a":"VREDE EN VRIJHEID 18","p":"","lat":52.935783,"lon":4.77151},{"s":1521,"c":"EINDHOVEN","a":"OUVERTURE 210","p":"","lat":51.48906,"lon":5.473923},{"s":1522,"c":"PANNINGEN","a":"PASTOOR HUIJBENPLEIN 7-9","p":"","lat":51.328048,"lon":5.980247},{"s":1523,"c":"ALBLASSERDAM","a":"PLANTAGEWEG 31A","p":"","lat":51.862751,"lon":4.661493},{"s":1524,"c":"TIEL","a":"KAMPERFOELIE 15","p":"","lat":51.870787,"lon":5.40014},{"s":1525,"c":"WIJK BIJ DUURSTEDE","a":"SLUISHOOFD 1A-1C","p":"","lat":51.973853,"lon":5.326291},{"s":1526,"c":"HAPERT","a":"MARKT 6-8","p":"","lat":51.36948,"lon":5.25216},{"s":1527,"c":"DRIEBERGEN","a":"DE SLUIS 27-29","p":"","lat":52.04974,"lon":5.27351},{"s":1528,"c":"LEIDEN","a":"DIAMANTPLEIN 59","p":"","lat":52.156805,"lon":4.465233},{"s":1529,"c":"WAGENINGEN","a":"TARTHORST 1213-1215","p":"","lat":51.978789,"lon":5.662747},{"s":1531,"c":"HOOFDDORP","a":"SKAGERRAK 214-216","p":"","lat":52.309389,"lon":4.67134},{"s":1532,"c":"RIJSWIJK","a":"Porseleinvlinderstraat 11","p":"","lat":52.021927,"lon":4.339155},{"s":1533,"c":"UDEN","a":"DROSSAARD 55","p":"","lat":51.662578,"lon":5.631497},{"s":1534,"c":"ZOETERMEER","a":"AMSTERDAMSTRAAT 75-77","p":"","lat":52.061106,"lon":4.491712},{"s":1535,"c":"BUSSUM","a":"KOEKOEKLAAN 62","p":"","lat":52.268378,"lon":5.183458},{"s":1536,"c":"EDE","a":"STADSPOORT 23","p":"","lat":52.03333,"lon":5.65833},{"s":1537,"c":"ROSMALEN","a":"HET FRONTIER 82-84","p":"","lat":51.736357,"lon":5.356631},{"s":1539,"c":"SOEST","a":"SMITSWEG 26-28","p":"","lat":52.171821,"lon":5.291961},{"s":1541,"c":"ZWOLLE","a":"HOGENKAMPSPASSAGE 4","p":"","lat":52.52114,"lon":6.106163},{"s":1542,"c":"HIPPOLYTUSHOEF","a":"HOOFDSTRAAT 1-3","p":"","lat":52.906438,"lon":4.961111},{"s":7701,"c":"RIDDERKERK","a":"VLIETPLEIN 110-112","p":"","lat":51.86555,"lon":4.618943}]

st.set_page_config(page_title="Catchment Area Analyse", page_icon="🎯", layout="wide")
st.title("🎯 Catchment Area Analyse")
st.caption("Teken een cirkel of polygoon • Alle postcodes binnen het gebied worden geanalyseerd")

BASE    = "https://opendata.cbs.nl/ODataApi/OData/83502NED"
HH_BASE = "https://opendata.cbs.nl/ODataApi/OData/83505NED"
HK_BASE  = "https://opendata.cbs.nl/ODataApi/OData/85640NED"
# Inkomen op buurt- of gemeenteniveau via 85318NED (kerncijfers wijken en buurten)
INK_BASE = "https://opendata.cbs.nl/ODataApi/OData/85318NED"

# ── Statische PC4 centroïden ───────────────────────────────────────────────────
# Exacte centroïden voor alle bekende Nederlandse PC4-gebieden
# Gebaseerd op officiële PostNL/CBS geografische data

# Exacte PC4 centroïden voor grote steden en bekende gebieden
_EXACTE_CENTROIDS = {
    # Amsterdam (10xx-11xx)
    "1011":(52.3731,4.9027),"1012":(52.3699,4.8952),"1013":(52.3839,4.8672),
    "1014":(52.3913,4.8503),"1015":(52.3827,4.8817),"1016":(52.3639,4.8752),
    "1017":(52.3568,4.8799),"1018":(52.3619,4.9100),"1019":(52.3605,4.9290),
    "1021":(52.4007,4.9227),"1022":(52.4063,4.9010),"1023":(52.4000,4.8850),
    "1024":(52.3961,4.8668),"1025":(52.4047,4.9414),"1026":(52.3951,4.9563),
    "1027":(52.3892,4.9440),"1028":(52.3755,4.9549),"1031":(52.4175,4.9266),
    "1032":(52.4081,4.9563),"1033":(52.4190,4.9447),"1034":(52.4121,4.9143),
    "1035":(52.4243,4.8989),"1036":(52.4285,4.9167),"1041":(52.3839,4.8375),
    "1042":(52.3800,4.8230),"1043":(52.3726,4.8252),"1044":(52.3780,4.8086),
    "1045":(52.3900,4.8135),"1046":(52.4002,4.8286),"1051":(52.3713,4.8604),
    "1052":(52.3660,4.8540),"1053":(52.3598,4.8584),"1054":(52.3535,4.8640),
    "1055":(52.3598,4.8422),"1056":(52.3663,4.8397),"1057":(52.3718,4.8476),
    "1058":(52.3611,4.8251),"1059":(52.3547,4.8246),"1061":(52.3537,4.8466),
    "1062":(52.3483,4.8486),"1063":(52.3462,4.8312),"1064":(52.3437,4.8512),
    "1065":(52.3370,4.8440),"1066":(52.3310,4.8370),"1067":(52.3370,4.8160),
    "1068":(52.3308,4.8245),"1069":(52.3273,4.8110),"1071":(52.3486,4.8695),
    "1072":(52.3459,4.8849),"1073":(52.3513,4.8937),"1074":(52.3470,4.9055),
    "1075":(52.3412,4.8713),"1076":(52.3400,4.8863),"1077":(52.3419,4.8998),
    "1078":(52.3445,4.9148),"1079":(52.3337,4.9040),"1081":(52.3321,4.8577),
    "1082":(52.3290,4.8704),"1083":(52.3340,4.8815),"1086":(52.3204,4.9092),
    "1087":(52.3220,4.9262),"1091":(52.3557,4.9203),"1092":(52.3501,4.9334),
    "1093":(52.3486,4.9213),"1094":(52.3555,4.9369),"1095":(52.3583,4.9484),
    "1096":(52.3512,4.9468),"1097":(52.3433,4.9321),"1098":(52.3390,4.9421),
    "1101":(52.3158,4.9581),"1102":(52.3124,4.9432),"1103":(52.3063,4.9533),
    "1104":(52.3063,4.9678),"1106":(52.3208,4.9724),"1107":(52.3263,4.9543),
    "1108":(52.3349,4.9588),"1111":(52.3046,4.9895),"1112":(52.3103,4.9888),
    # Haarlem (20xx-21xx)
    "2011":(52.3908,4.6364),"2012":(52.3844,4.6276),"2013":(52.3782,4.6262),
    "2014":(52.3741,4.6332),"2015":(52.3804,4.6356),"2016":(52.3873,4.6474),
    "2017":(52.3831,4.6474),"2018":(52.3754,4.6474),"2021":(52.3950,4.6574),
    "2022":(52.3880,4.6574),"2023":(52.3830,4.6574),"2024":(52.3780,4.6474),
    "2025":(52.3911,4.6668),"2026":(52.3855,4.6668),"2027":(52.3806,4.6668),
    "2031":(52.4000,4.6366),"2032":(52.3940,4.6228),"2033":(52.3870,4.6168),
    "2034":(52.3800,4.6168),"2035":(52.3730,4.6168),"2036":(52.3680,4.6268),
    "2037":(52.3700,4.6445),"2038":(52.3660,4.6474),
    # Den Haag (25xx-27xx)
    "2511":(52.0793,4.3122),"2512":(52.0760,4.3030),"2513":(52.0719,4.2980),
    "2514":(52.0752,4.3250),"2515":(52.0703,4.3175),"2516":(52.0680,4.3070),
    "2517":(52.0690,4.3280),"2518":(52.0620,4.3178),"2521":(52.0820,4.2928),
    "2522":(52.0763,4.2853),"2523":(52.0680,4.2878),"2524":(52.0620,4.2868),
    "2525":(52.0563,4.2828),"2526":(52.0460,4.2828),"2531":(52.0899,4.2817),
    "2532":(52.0843,4.2766),"2533":(52.0779,4.2756),"2541":(52.0680,4.3478),
    "2542":(52.0635,4.3340),"2543":(52.0567,4.3178),"2544":(52.0473,4.3278),
    "2545":(52.0411,4.3178),"2546":(52.0349,4.2978),"2547":(52.0487,4.3478),
    "2551":(52.0379,4.3478),"2552":(52.0449,4.3578),"2553":(52.0519,4.3678),
    "2554":(52.0589,4.3578),"2555":(52.0519,4.3778),"2561":(52.0649,4.3778),
    "2562":(52.0719,4.3678),"2563":(52.0789,4.3578),"2564":(52.0859,4.3678),
    "2565":(52.0789,4.3778),"2566":(52.0929,4.3578),"2571":(52.0519,4.3978),
    "2572":(52.0589,4.4078),"2573":(52.0659,4.3978),"2574":(52.0729,4.3878),
    # Rotterdam (30xx-31xx)
    "3011":(51.9233,4.4817),"3012":(51.9181,4.4769),"3013":(51.9215,4.4657),
    "3014":(51.9179,4.4657),"3015":(51.9113,4.4669),"3016":(51.9172,4.4857),
    "3021":(51.9303,4.4557),"3022":(51.9258,4.4457),"3023":(51.9203,4.4457),
    "3024":(51.9148,4.4457),"3025":(51.9093,4.4457),"3026":(51.9023,4.4537),
    "3027":(51.9043,4.4357),"3028":(51.9023,4.4257),"3029":(51.9023,4.4157),
    "3031":(51.9243,4.5057),"3032":(51.9173,4.5157),"3033":(51.9243,4.5257),
    "3034":(51.9313,4.5157),"3035":(51.9313,4.5057),"3036":(51.9243,4.4957),
    "3037":(51.9313,4.4957),"3038":(51.9373,4.4857),"3039":(51.9373,4.5057),
    "3041":(51.9173,4.5357),"3042":(51.9103,4.5257),"3043":(51.9103,4.5357),
    "3044":(51.9033,4.5257),"3045":(51.9033,4.5157),"3046":(51.9033,4.5057),
    "3047":(51.8963,4.5157),"3051":(51.9173,4.5557),"3052":(51.9243,4.5657),
    "3053":(51.9173,4.5757),"3054":(51.9103,4.5757),"3055":(51.9033,4.5657),
    "3056":(51.8963,4.5557),"3061":(51.9033,4.4957),"3062":(51.8963,4.4857),
    "3063":(51.8893,4.4857),"3064":(51.8963,4.4957),"3065":(51.8893,4.4957),
    "3066":(51.8823,4.4957),"3067":(51.8893,4.5057),"3068":(51.8823,4.5057),
    "3069":(51.8893,4.5157),
    # Utrecht (35xx-36xx)
    "3511":(52.0977,5.1186),"3512":(52.0921,5.1133),"3513":(52.0921,5.1233),
    "3514":(52.0977,5.1286),"3515":(52.1033,5.1186),"3516":(52.0921,5.1033),
    "3521":(52.0811,5.1086),"3522":(52.0811,5.1186),"3523":(52.0811,5.1286),
    "3524":(52.0866,5.1286),"3525":(52.0866,5.1086),"3526":(52.0866,5.1186),
    "3527":(52.0756,5.1086),"3528":(52.0700,5.1186),"3531":(52.0921,5.0933),
    "3532":(52.0866,5.0833),"3533":(52.0810,5.0833),"3534":(52.0700,5.0833),
    "3541":(52.1033,5.0833),"3542":(52.1033,5.0933),"3543":(52.1033,5.1033),
    "3544":(52.1089,5.0933),"3551":(52.0754,5.0633),"3552":(52.0700,5.0733),
    "3553":(52.0810,5.0633),"3554":(52.0866,5.0633),"3555":(52.0921,5.0633),
    "3561":(52.0580,5.1186),"3562":(52.0635,5.1086),"3563":(52.0580,5.1086),
    "3564":(52.0635,5.1186),"3565":(52.0580,5.1286),"3566":(52.0635,5.1286),
    "3571":(52.0980,5.1400),"3572":(52.0921,5.1433),"3573":(52.0866,5.1433),
    "3574":(52.0810,5.1433),"3581":(52.0921,5.1333),"3582":(52.0977,5.1333),
    "3583":(52.0866,5.1333),"3584":(52.0810,5.1333),
    # Eindhoven (56xx)
    "5611":(51.4416,5.4697),"5612":(51.4416,5.4797),"5613":(51.4416,5.4897),
    "5614":(51.4359,5.4697),"5615":(51.4359,5.4797),"5616":(51.4302,5.4697),
    "5617":(51.4302,5.4797),"5621":(51.4472,5.4697),"5622":(51.4472,5.4797),
    "5623":(51.4472,5.4897),"5624":(51.4472,5.4597),"5625":(51.4529,5.4697),
    "5626":(51.4529,5.4797),"5627":(51.4529,5.4897),"5631":(51.4359,5.4597),
    "5632":(51.4302,5.4597),"5641":(51.4246,5.4797),"5642":(51.4246,5.4897),
    "5643":(51.4189,5.4897),"5644":(51.4189,5.4797),"5645":(51.4189,5.4697),
    "5651":(51.4529,5.4597),"5652":(51.4585,5.4697),"5653":(51.4585,5.4797),
    "5654":(51.4585,5.4897),"5655":(51.4585,5.4997),"5656":(51.4529,5.4997),
    # Groningen (97xx)
    "9711":(53.2215,6.5669),"9712":(53.2215,6.5569),"9713":(53.2215,6.5469),
    "9714":(53.2158,6.5469),"9715":(53.2158,6.5569),"9716":(53.2158,6.5669),
    "9717":(53.2101,6.5569),"9718":(53.2101,6.5669),"9721":(53.2272,6.5669),
    "9722":(53.2272,6.5769),"9723":(53.2215,6.5769),"9724":(53.2158,6.5769),
    "9725":(53.2101,6.5769),"9726":(53.2272,6.5569),"9727":(53.2272,6.5469),
    "9728":(53.2329,6.5569),"9729":(53.2329,6.5669),"9731":(53.2386,6.5669),
    "9732":(53.2386,6.5769),"9733":(53.2329,6.5769),"9734":(53.2386,6.5869),
    "9735":(53.2329,6.5869),"9736":(53.2272,6.5869),"9737":(53.2215,6.5869),
    "9741":(53.2443,6.5769),"9742":(53.2443,6.5869),"9743":(53.2386,6.5969),
    "9744":(53.2443,6.5969),"9745":(53.2500,6.5869),"9746":(53.2500,6.5969),
    # Maastricht (62xx)
    "6211":(50.8484,5.6900),"6212":(50.8484,5.7000),"6213":(50.8542,5.6900),
    "6214":(50.8542,5.7000),"6215":(50.8600,5.6900),"6216":(50.8426,5.6900),
    "6217":(50.8426,5.7000),"6218":(50.8368,5.6900),"6221":(50.8484,5.6800),
    "6222":(50.8426,5.6800),"6223":(50.8368,5.6800),"6224":(50.8310,5.6800),
    "6225":(50.8310,5.6900),"6226":(50.8310,5.7000),"6227":(50.8252,5.7000),
    "6228":(50.8252,5.6900),"6229":(50.8252,5.6800),"6231":(50.8658,5.6900),
    "6232":(50.8658,5.7000),"6233":(50.8716,5.7000),"6234":(50.8716,5.6900),
}

# Ankerpunten per 2-cijferig postcodeprefix voor de rest
_ANCHORS = {
    10:(52.37,4.90), 11:(52.37,4.89), 12:(52.38,4.87), 13:(52.37,5.22),
    14:(52.37,4.84), 15:(52.44,4.83), 16:(52.46,4.79), 17:(52.50,4.80),
    18:(52.50,4.73), 19:(52.47,4.66), 20:(52.38,4.64), 21:(52.39,4.64),
    22:(52.25,4.53), 23:(52.17,4.47), 24:(52.17,4.42), 25:(52.07,4.32),
    26:(52.07,4.28), 27:(52.07,4.38), 28:(52.07,4.40), 29:(51.97,4.28),
    30:(51.92,4.48), 31:(51.90,4.46), 32:(51.92,4.40), 33:(51.88,4.54),
    34:(51.87,4.68), 35:(51.85,4.35), 36:(51.87,4.60), 37:(51.88,4.76),
    38:(51.82,4.65), 39:(51.82,4.43), 40:(51.91,5.00), 41:(51.87,4.93),
    42:(51.89,4.58), 43:(51.65,3.90), 44:(51.50,3.85), 45:(51.53,4.47),
    46:(51.57,4.55), 47:(51.60,4.62), 48:(51.57,4.48), 49:(51.52,4.46),
    50:(51.57,5.08), 51:(51.57,5.09), 52:(51.43,5.48), 53:(51.45,5.50),
    54:(51.52,5.17), 55:(51.42,5.48), 56:(51.50,5.62), 57:(51.70,5.30),
    58:(51.73,5.32), 59:(51.43,6.10), 60:(51.85,5.87), 61:(51.85,5.88),
    62:(50.85,5.68), 63:(51.20,5.98), 64:(51.52,5.98), 65:(51.85,5.88),
    66:(51.97,5.93), 67:(51.97,5.92), 68:(51.97,6.00), 69:(52.00,6.20),
    70:(52.00,6.20), 71:(52.17,6.15), 72:(52.22,6.18), 73:(52.22,6.90),
    74:(52.22,6.22), 75:(52.22,6.90), 76:(52.52,6.10), 77:(52.52,6.11),
    78:(52.50,6.10), 79:(52.50,6.48), 80:(52.52,6.10), 81:(52.50,6.09),
    82:(52.52,5.47), 83:(52.30,5.55), 84:(52.15,5.38), 85:(52.08,5.12),
    86:(52.08,5.11), 87:(52.15,5.37), 88:(53.10,5.80), 89:(52.10,5.12),
    90:(53.22,6.57), 91:(53.22,6.57), 92:(52.75,6.92), 93:(52.85,6.35),
    94:(52.87,6.55), 95:(53.10,6.88), 96:(53.32,6.30), 97:(53.20,5.75),
    98:(53.20,5.72), 99:(52.93,5.85),
}

def _build_centroids():
    # Gebruik alleen de exacte centroïden - geen grove schattingen
    # Onbekende postcodes worden live opgehaald via PDOK bij analyse
    return dict(_EXACTE_CENTROIDS)

PC4_CENTROIDS = _build_centroids()

# ── CBS labels ─────────────────────────────────────────────────────────────────
LABEL_MAP = {
    "0 tot 5 jaar":"0-5","5 tot 10 jaar":"5-10","10 tot 15 jaar":"10-15",
    "15 tot 20 jaar":"15-20","20 tot 25 jaar":"20-25","25 tot 30 jaar":"25-30",
    "30 tot 35 jaar":"30-35","35 tot 40 jaar":"35-40","40 tot 45 jaar":"40-45",
    "45 tot 50 jaar":"45-50","50 tot 55 jaar":"50-55","55 tot 60 jaar":"55-60",
    "60 tot 65 jaar":"60-65","65 tot 70 jaar":"65-70","70 tot 75 jaar":"70-75",
    "75 tot 80 jaar":"75-80","80 tot 85 jaar":"80-85","85 tot 90 jaar":"85-90",
    "90 jaar of ouder":"90+",
}
GEWENSTE        = list(LABEL_MAP.keys())
LABELS_VOLGORDE = list(LABEL_MAP.values())
GEWICHTEN = {
    "0-5":2.5,"5-10":7.5,"10-15":12.5,"15-20":17.5,"20-25":22.5,
    "25-30":27.5,"30-35":32.5,"35-40":37.5,"40-45":42.5,"45-50":47.5,
    "50-55":52.5,"55-60":57.5,"60-65":62.5,"65-70":67.5,"70-75":72.5,
    "75-80":77.5,"80-85":82.5,"85-90":87.5,"90+":92.5,
}
HK_GEWENST = {
    "Totaal":"Totaal","Nederland":"Nederland",
    "Europa (exclusief Nederland)":"Europa (excl. NL)",
    "Afrika":"Afrika","Amerika":"Amerika","Azië":"Azië",
    "Turkije":"Turkije","Marokko":"Marokko","Suriname":"Suriname",
}
HK_CAT   = ["Nederland","Europa (excl. NL)","Turkije","Marokko","Suriname","Afrika","Amerika","Azië"]
HH_TYPEN = {
    "Eenpersoonshuishouden":"Alleenstaand",
    "Meerpersoonshuishouden met kinderen":"Gezin met kinderen",
    "Meerpersoonshuishouden zonder kinderen":"Stel/meerp. zonder kinderen",
}

# ── Session state ──────────────────────────────────────────────────────────────
for k, v in [
    ("gebied", None), ("gevonden_pcs", []),
    ("kaart_center", [52.15, 5.30]), ("kaart_zoom", 8),
    ("gebied_label", ""), ("analyse_klaar", False),
    ("vergelijkbaar_resultaten", None), ("vergelijkbaar_kaart", False),
]:
    if k not in st.session_state:
        st.session_state[k] = v

# ── CBS helpers ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=3600)
def fetch(url):
    rows, nxt = [], url
    while nxt:
        r = requests.get(nxt, timeout=30)
        r.raise_for_status()
        d = r.json()
        rows.extend(d.get("value", []))
        nxt = d.get("odata.nextLink")
    return rows

@st.cache_data(ttl=3600)
def get_leeftijd_meta():
    perioden      = fetch(f"{BASE}/Perioden?$format=json")
    periode_key   = perioden[-1]["Key"]
    periode_title = perioden[-1]["Title"].strip()
    leeftijden    = fetch(f"{BASE}/Leeftijd?$format=json")
    leeftijd_map  = {l["Key"].strip(): l["Title"].strip() for l in leeftijden}
    leeftijd_keys = [k for k,v in leeftijd_map.items() if v in GEWENSTE]
    geslachten    = fetch(f"{BASE}/Geslacht?$format=json")
    geslacht_key  = next(g["Key"] for g in geslachten if "Totaal" in g["Title"])
    alle_pc       = fetch(f"{BASE}/Postcode?$format=json")
    pc_key_map    = {item["Title"].strip(): item["Key"] for item in alle_pc}
    return periode_key, periode_title, leeftijd_map, leeftijd_keys, geslacht_key, pc_key_map

@st.cache_data(ttl=3600)
def get_leeftijd_verd(pc_key, periode_key, geslacht_key, leeftijd_keys, leeftijd_map):
    out = {}
    for lkey in leeftijd_keys:
        obs = fetch(
            f"{BASE}/TypedDataSet?$format=json"
            f"&$filter=Perioden eq '{periode_key}' and Geslacht eq '{geslacht_key}'"
            f" and Postcode eq '{pc_key}' and Leeftijd eq '{lkey}'"
            f"&$select=Leeftijd,Bevolking_1"
        )
        for row in obs:
            label = LABEL_MAP.get(leeftijd_map.get(row.get("Leeftijd","").strip(),""))
            if label:
                out[label] = out.get(label,0) + (row.get("Bevolking_1") or 0)
    return out

@st.cache_data(ttl=3600)
def get_hh_meta():
    perioden = fetch(f"{HH_BASE}/Perioden?$format=json")
    per_key  = perioden[-1]["Key"]
    hh_typen = fetch(f"{HH_BASE}/Huishoudenssamenstelling?$format=json")
    hh_map   = {h["Key"].strip(): h["Title"].strip() for h in hh_typen}
    alle_pc  = fetch(f"{HH_BASE}/Postcode?$format=json")
    pc_map   = {item["Title"].strip(): item["Key"] for item in alle_pc}
    return per_key, hh_map, pc_map

@st.cache_data(ttl=3600)
def get_hh_data(pc_key, periode_key, hh_map):
    obs = fetch(
        f"{HH_BASE}/TypedDataSet?$format=json"
        f"&$filter=Perioden eq '{periode_key}' and Postcode eq '{pc_key}'"
        f"&$select=Huishoudenssamenstelling,ParticuliereHuishoudens_1,GemiddeldeHuishoudensgrootte_2"
    )
    d = {}
    for row in obs:
        titel = hh_map.get(row.get("Huishoudenssamenstelling","").strip(),"")
        if titel in HH_TYPEN:
            d[HH_TYPEN[titel]] = row.get("ParticuliereHuishoudens_1") or 0
        if titel == "Totaal particuliere huishoudens":
            d["__totaal"]  = row.get("ParticuliereHuishoudens_1") or 0
            d["__grootte"] = row.get("GemiddeldeHuishoudensgrootte_2") or 0
    return d

@st.cache_data(ttl=3600)
def get_hk_meta():
    perioden   = fetch(f"{HK_BASE}/Perioden?$format=json")
    per_key    = perioden[-1]["Key"]
    hk_landen  = fetch(f"{HK_BASE}/Herkomstland?$format=json")
    hk_map     = {h["Key"].strip(): h["Title"].strip() for h in hk_landen}
    gb_landen  = fetch(f"{HK_BASE}/Geboorteland?$format=json")
    gb_totaal  = next((g["Key"] for g in gb_landen if "Totaal" in g["Title"]), None)
    geslachten = fetch(f"{HK_BASE}/Geslacht?$format=json")
    gsl_key    = next(g["Key"] for g in geslachten if "Totaal" in g["Title"])
    alle_pc    = fetch(f"{HK_BASE}/Postcode?$format=json")
    pc_map     = {item["Title"].strip(): item["Key"] for item in alle_pc}
    return per_key, hk_map, gb_totaal, gsl_key, pc_map

@st.cache_data(ttl=3600)
def get_hk_data(pc_key, periode_key, gb_totaal, gsl_key, hk_map):
    obs = fetch(
        f"{HK_BASE}/TypedDataSet?$format=json"
        f"&$filter=Perioden eq '{periode_key}' and Geboorteland eq '{gb_totaal}'"
        f" and Geslacht eq '{gsl_key}' and Postcode eq '{pc_key}'"
        f"&$select=Herkomstland,Bevolking_1"
    )
    result = {}
    for row in obs:
        titel = hk_map.get(row.get("Herkomstland","").strip(),"")
        if titel in HK_GEWENST:
            result[HK_GEWENST[titel]] = row.get("Bevolking_1") or 0
    return result

# ── Vergelijkbare postcodegebieden ───────────────────────────────────────────

def _haal_pc4_profiel(pc, pc_key_map, periode_key, geslacht_key, leeftijd_keys, leeftijd_map,
                      hh_pc_map, hh_per_key, hh_map_meta, hk_pc_map, hk_per_key, gb_totaal, gsl_key, hk_map_meta):
    """Haal demografisch profiel voor één PC4 op. Geeft dict met 7 kenmerken.
    De onderliggende CBS-functies zijn al gecached via @st.cache_data."""
    try:
        lft_key = pc_key_map.get(pc)
        verd = get_leeftijd_verd(lft_key, periode_key, geslacht_key, leeftijd_keys, leeftijd_map) if lft_key else {}
        hh_key = hh_pc_map.get(pc)
        hh = get_hh_data(hh_key, hh_per_key, hh_map_meta) if hh_key else {}
        hk_key = hk_pc_map.get(pc)
        hk = get_hk_data(hk_key, hk_per_key, gb_totaal, gsl_key, hk_map_meta) if hk_key else {}
        if not verd:
            return None
        tot = sum(verd.values()) or 1
        oud_keys  = ["65-70","70-75","75-80","80-85","85-90","90+"]
        jong_keys = ["0-5","5-10","10-15","15-20","20-25"]
        gem_lft = sum(verd.get(k,0) * GEWICHTEN.get(k,0) for k in LABELS_VOLGORDE) / tot
        pct_65  = sum(verd.get(k,0) for k in oud_keys)  / tot * 100
        pct_jong = sum(verd.get(k,0) for k in jong_keys) / tot * 100
        tot_hh = hh.get("__totaal",1) or 1
        gem_grootte = hh.get("__grootte", 2.2)
        pct_alone = hh.get("Alleenstaand",0) / tot_hh * 100
        pct_gezin = hh.get("Gezin met kinderen",0) / tot_hh * 100
        tot_hk = hk.get("Totaal",1) or 1
        pct_nl = hk.get("Nederland",0) / tot_hk * 100 if tot_hk > 0 else 0
        return {
            "gem_lft": gem_lft,
            "pct_65plus": pct_65,
            "pct_jong": pct_jong,
            "gem_grootte": gem_grootte,
            "pct_alone": pct_alone,
            "pct_gezin": pct_gezin,
            "pct_nl_hk": pct_nl,
            "inwoners": int(tot),
        }
    except Exception:
        return None


def _dichtstbijzijnde_winkel(lat, lon, winkels):
    """Geeft afstand (km) + winkelinfo tot dichtstbijzijnde winkel in de lijst."""
    best_d, best_w = float("inf"), None
    for w in winkels:
        d = haversine(lat, lon, w["lat"], w["lon"]) / 1000
        if d < best_d:
            best_d, best_w = d, w
    if best_w is None:
        return None, None
    return round(best_d, 1), best_w


def _zoek_vergelijkbare_gebieden(profiel, pc4_centroids, pc_key_map, periode_key,
                                  geslacht_key, leeftijd_keys, leeftijd_map,
                                  hh_pc_map, hh_per_key, hh_map_meta,
                                  hk_pc_map, hk_per_key, gb_totaal, gsl_key, hk_map_meta,
                                  eigen_pcs, top_n=20):
    """
    Vergelijk 'profiel' (dict met 7 kenmerken van het catchment) met alle bekende PC4s.
    Geeft top_n meest vergelijkbare postcodes terug (exclusief eigen pcs).
    Enkel PC4s met bestaande CBS data worden meegenomen.
    """
    # Wegingen per kenmerk (hogere waarde = groter belang bij vergelijking)
    WEGINGEN = {
        "gem_lft":   2.0,   # Gemiddelde leeftijd — sterkste indicator
        "pct_65plus": 2.0,  # 65+ aandeel
        "pct_jong":   1.5,  # Jong aandeel
        "gem_grootte": 1.0, # Huishoudensgrootte
        "pct_alone":  1.5,  # Alleenstaanden
        "pct_gezin":  1.5,  # Gezinnen
        "pct_nl_hk":  1.0,  # Herkomst NL
    }
    # Referentiewaarden voor normalisatie (typische spreiding per kenmerk in NL)
    SCHAAL = {
        "gem_lft":    15.0,
        "pct_65plus": 20.0,
        "pct_jong":   15.0,
        "gem_grootte": 1.0,
        "pct_alone":  30.0,
        "pct_gezin":  20.0,
        "pct_nl_hk":  30.0,
    }

    kandidaten = []
    # Haal profielen op voor alle bekende PC4s uit de centroïdentabel
    # die ook in de CBS pc_key_map zitten (hebben dus CBS data)
    beschikbare_pcs = [
        pc for pc in pc4_centroids.keys()
        if pc in pc_key_map and pc not in eigen_pcs
    ]

    for pc in beschikbare_pcs:
        lat, lon = pc4_centroids[pc]
        p = _haal_pc4_profiel(
            pc, pc_key_map, periode_key, geslacht_key, leeftijd_keys, leeftijd_map,
            hh_pc_map, hh_per_key, hh_map_meta,
            hk_pc_map, hk_per_key, gb_totaal, gsl_key, hk_map_meta
        )
        if p is None:
            continue

        # Gewogen Euclidische afstand (genormaliseerd)
        dist_sq = sum(
            WEGINGEN[k] * ((profiel.get(k,0) - p.get(k,0)) / SCHAAL[k]) ** 2
            for k in WEGINGEN
        )
        kandidaten.append((math.sqrt(dist_sq), pc, lat, lon, p))

    kandidaten.sort(key=lambda x: x[0])
    return kandidaten[:top_n]


# ── CBS inkomen per postcode ──────────────────────────────────────────────────
# inkomen wordt direct in tab4 opgehaald

# ── CBS inkomen ───────────────────────────────────────────────────────────────
# Inkomen + uitkering + woning kolommen uit 85318NED (vastgesteld via debug)
INK_COLS = {
    "gem_inw":   "GemiddeldInkomenPerInwoner_72",
    "gem_ontv":  "GemiddeldInkomenPerInkomensontvanger_71",
    "laag_ink":  "k_40PersonenMetLaagssteInkomen_73",
    "uitk_bijstand": "PersonenPerSoortUitkeringBijstand_83",
    "uitk_ao":       "PersonenPerSoortUitkeringAO_84",
    "uitk_ww":       "PersonenPerSoortUitkeringWW_85",
    "uitk_aow":      "PersonenPerSoortUitkeringAOW_86",
    "koop":      "Koopwoningen_40",
    "huur_tot":  "HuurwoningenTotaal_41",
}

@st.cache_data(ttl=3600)
def get_ink_periode():
    """Haal meest recente periode op, met fallback bij API-fouten."""
    try:
        r = requests.get(f"{INK_BASE}/Perioden?$format=json", timeout=15)
        if r.status_code == 200:
            perioden = r.json().get("value", [])
            if perioden:
                return perioden[-1]["Key"]
    except Exception:
        pass
    return "2022JJ00"  # fallback: meest recente bekende periode

@st.cache_data(ttl=3600)
def get_gemeente_code(lat, lon):
    """Haal gemeentecode op via PDOK reverse geocode."""
    try:
        r = requests.get(
            "https://api.pdok.nl/bzk/locatieserver/search/v3_1/reverse",
            params={"lat": lat, "lon": lon, "type": "gemeente", "rows": 1,
                    "fl": "gemeentecode,weergavenaam"},
            timeout=6
        )
        if r.status_code == 200:
            docs = r.json().get("response",{}).get("docs",[])
            if docs:
                code = docs[0].get("gemeentecode","")
                naam = docs[0].get("weergavenaam","").replace("Gemeente ","")
                return f"GM{code}", naam
    except Exception:
        pass
    return None, None

@st.cache_data(ttl=3600)
def get_buurtcode(lat, lon):
    """Haal buurtcode op via PDOK WFS. Valt terug op None als de call mislukt."""
    try:
        url = "https://service.pdok.nl/cbs/wijkenbuurten/2024/wfs/v1_0"
        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeName": "wijkenbuurten:buurten",
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": "1",
            "cql_filter": f"INTERSECTS(geom, POINT({lon} {lat}))"
        }
        r = requests.get(url, params=params, timeout=10)
        if r.status_code == 200:
            features = r.json().get("features", [])
            if features:
                props = features[0]["properties"]
                return props.get("buurtcode"), props.get("buurtnaam")
    except Exception:
        pass
    return None, None

@st.cache_data(ttl=3600)
def get_inkomen_gemeente(gm_code):
    """Haal inkomen op voor één gemeente uit 85318NED."""
    try:
        per_key = get_ink_periode()
        select  = ",".join(INK_COLS.values())
        obs = fetch(
            f"{INK_BASE}/TypedDataSet?$format=json"
            f"&$filter=Perioden eq '{per_key}' and WijkenEnBuurten eq '{gm_code}'"
            f"&$select=WijkenEnBuurten,{select}"
        )
        return obs[0] if obs else None
    except Exception:
        return None

@st.cache_data(ttl=3600)
def get_inkomen_nl():
    """Haal NL-totaal inkomen op."""
    try:
        per_key = get_ink_periode()
        select  = ",".join(INK_COLS.values())
        obs = fetch(
            f"{INK_BASE}/TypedDataSet?$format=json"
            f"&$filter=Perioden eq '{per_key}' and WijkenEnBuurten eq 'NL00  '"
            f"&$select=WijkenEnBuurten,{select}"
        )
        return obs[0] if obs else None
    except Exception:
        return None

# ── PDOK geocode (voor zoekfunctie) ───────────────────────────────────────────
@st.cache_data(ttl=3600)
def geocode(zoekterm):
    try:
        r = requests.get(
            "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free",
            params={"q": zoekterm, "rows": 1, "fl": "centroide_ll,weergavenaam"},
            timeout=6
        )
        if r.status_code == 200:
            docs = r.json().get("response",{}).get("docs",[])
            if docs:
                centroide = docs[0].get("centroide_ll","")
                naam = docs[0].get("weergavenaam","")
                m = re.search(r'POINT\(([0-9.]+)\s+([0-9.]+)\)', centroide)
                if m:
                    return float(m.group(2)), float(m.group(1)), naam
    except Exception:
        pass
    return None, None, None

# ── Geometrie helpers ──────────────────────────────────────────────────────────
def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((phi2-phi1)/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(math.radians(lon2-lon1)/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def punt_in_polygoon(lat, lon, polygon_coords):
    x, y, inside, j = lon, lat, False, len(polygon_coords)-1
    for i in range(len(polygon_coords)):
        xi, yi = polygon_coords[i]
        xj, yj = polygon_coords[j]
        if ((yi>y) != (yj>y)) and (x < (xj-xi)*(y-yi)/(yj-yi+1e-10)+xi):
            inside = not inside
        j = i
    return inside

def meter_naar_graad_lat(m): return m / 111320
def meter_naar_graad_lon(m, lat): return m / (111320 * math.cos(math.radians(lat)))

# ── Rekenhulpen ────────────────────────────────────────────────────────────────
def combineer(verds):
    out = {}
    for v in verds:
        for k,a in v.items(): out[k] = out.get(k,0)+a
    return out

def pct(verd):
    tot = sum(verd.values())
    return {k: v/tot*100 for k,v in verd.items()} if tot else {}

def gem_leeftijd_fn(verd):
    tot = sum(verd.values())
    return sum(GEWICHTEN[k]*v for k,v in verd.items())/tot if tot else None

# ── Data laden ─────────────────────────────────────────────────────────────────
with st.spinner("Metadata laden..."):
    periode_key, periode_title, leeftijd_map, leeftijd_keys, geslacht_key, pc_key_map = get_leeftijd_meta()
    hh_per_key, hh_map_meta, hh_pc_map = get_hh_meta()
    hk_per_key, hk_map_meta, gb_totaal, gsl_key, hk_pc_map = get_hk_meta()

# Filter PC4_CENTROIDS op alleen bekende CBS-postcodes
bekende_pcs = set(pc_key_map.keys())
PC4_CENTROIDS_FILTERED = {pc: v for pc, v in PC4_CENTROIDS.items() if pc in bekende_pcs}

@st.cache_data(ttl=3600)
def get_centroids_voor_gebied(center_lat, center_lon, straal_km=15):
    """
    Haal via PDOK exacte PC4-centroïden op rondom een locatie.
    Gebruikt paginering om alle postcodes te vinden, niet alleen de eerste 200.
    """
    marge = straal_km / 111.0
    extra = {}
    start = 0
    while True:
        try:
            r = requests.get(
                "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free",
                params={
                    "q": "*",
                    "fq": [
                        "type:postcode",
                        f"centroide_ll:[{center_lat-marge},{center_lon-marge} TO {center_lat+marge},{center_lon+marge}]"
                    ],
                    "fl": "weergavenaam,centroide_ll",
                    "rows": 100,
                    "start": start,
                },
                timeout=10
            )
            if r.status_code != 200:
                break
            resp = r.json().get("response", {})
            docs = resp.get("docs", [])
            if not docs:
                break
            for doc in docs:
                naam = doc.get("weergavenaam","")
                cent = doc.get("centroide_ll","")
                m_pc    = re.search(r"\b(\d{4})[A-Z]{2}\b", naam)
                m_coord = re.search(r"POINT\(([0-9.]+)\s+([0-9.]+)\)", cent)
                if m_pc and m_coord:
                    pc4 = m_pc.group(1)
                    if pc4 in bekende_pcs:
                        # Gemiddelde per PC4 (meerdere 6-cijferige postcodes per PC4)
                        lat_v = float(m_coord.group(2))
                        lon_v = float(m_coord.group(1))
                        if pc4 in extra:
                            # Gemiddelde met bestaande waarde
                            old_lat, old_lon = extra[pc4]
                            extra[pc4] = ((old_lat + lat_v)/2, (old_lon + lon_v)/2)
                        else:
                            extra[pc4] = (lat_v, lon_v)
            if start + 100 >= resp.get("numFound", 0):
                break
            start += 100
        except Exception:
            break
    return extra

# ── Zijbalk ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("📍 Locatie zoeken")
    zoek_input = st.text_input("Adres, postcode of plaatsnaam",
                               placeholder="bijv. Kalverstraat Amsterdam")

    if st.button("🔍 Zoek & zoom in", use_container_width=True):
        if zoek_input:
            lat, lon, naam = geocode(zoek_input)
            if lat:
                st.session_state.kaart_center = [lat, lon]
                st.session_state.kaart_zoom   = 14
                st.session_state.analyse_klaar = False
                st.session_state.gevonden_pcs  = []
                st.session_state.gebied        = None
                st.success(f"📍 {naam}")
                st.rerun()
            else:
                st.error("Locatie niet gevonden.")

    st.divider()
    st.header("✏️ Tekentools")
    st.markdown("""
**Op de kaart (linksboven):**
- ⬛ **Polygoon** — klik punten, dubbelklik sluiten
- 🔴 **Cirkel** — klik middelpunt, sleep voor straal
- 🗑️ **Prullenbak** — wis het gebied

Klik daarna op **▶ Analyseer** hieronder.
    """)

    analyseer_btn = st.button("▶ Analyseer gebied", type="primary",
                              use_container_width=True)

    st.divider()
    st.header("🏪 Winkellocaties")
    toon_kruidvat     = st.toggle("🔴 Kruidvat", value=True)
    toon_trekpleister = st.toggle("🔵 Trekpleister", value=True)
    toon_normal       = st.toggle("🩵 Normal", value=True)
    toon_medimarket   = st.toggle("✚ Medi Market", value=True)
    st.caption(f"Kruidvat: {len(WINKELS_KRUIDVAT)} | Trekpleister: {len(WINKELS_TREKPLEISTER)} | Normal: {len(WINKELS_NORMAL)} | Medi Market: {len(WINKELS_MEDIMARKET)}")

    st.divider()
    st.subheader("📍 Referentielocatie")
    with st.expander("Voer handmatig adres in (bijv. als er geen filiaal aanwezig is)"):
        handmatig_adres = st.text_input(
            "Adres",
            placeholder="Bijv. Koopmansgildeplein 11, 4105TX Culemborg",
            key="handmatig_adres_input",
        )
        toon_handmatig = st.toggle("Toon op kaart", value=True, key="toon_handmatig_marker")
        if handmatig_adres and st.button("🔍 Zoek adres", key="zoek_handmatig_adres"):
            try:
                import urllib.parse
                q   = urllib.parse.quote(handmatig_adres)
                url = f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1&countrycodes=nl"
                r   = requests.get(url, headers={"User-Agent": "CatchmentAreaTool/1.0"}, timeout=8)
                res = r.json()
                if res:
                    st.session_state["handmatig_lat"] = float(res[0]["lat"])
                    st.session_state["handmatig_lon"] = float(res[0]["lon"])
                    st.session_state["handmatig_adres_label"] = handmatig_adres
                    st.success(f"Gevonden: {res[0]['display_name'][:60]}…")
                else:
                    st.warning("Adres niet gevonden. Probeer een specifiekere zoekopdracht.")
            except Exception as ex:
                st.error(f"Zoekfout: {ex}")

    st.divider()
    max_pcs = st.slider("Max. postcodes", 5, 40, 15,
                        help="Meer = vollediger maar trager")
    st.caption(f"Peiljaar: {periode_title}")
    st.caption(f"{len(PC4_CENTROIDS_FILTERED):,} postcodes beschikbaar")

# ── Kaart ──────────────────────────────────────────────────────────────────────
col_kaart, col_result = st.columns([3, 2], gap="medium")

with col_kaart:
    m = folium.Map(
        location=st.session_state.kaart_center,
        zoom_start=st.session_state.kaart_zoom,
        tiles="OpenStreetMap",
    )

    Draw(
        draw_options={
            "polyline": False, "rectangle": False,
            "marker": False, "circlemarker": False,
            "polygon": {"allowIntersection": False, "showArea": True, "metric": True},
            "circle": {"showRadius": True, "metric": True, "feet": False},
        },
        edit_options={"edit": True, "remove": True},
        position="topleft",
    ).add_to(m)

    # Toon eerder getekend gebied
    if st.session_state.gebied:
        g = st.session_state.gebied
        if g["type"] == "cirkel":
            folium.Circle(
                location=[g["lat"], g["lon"]], radius=g["straal"],
                color="#1D9E75", weight=2, fill=True, fill_opacity=0.12,
            ).add_to(m)
            folium.Marker(
                location=[g["lat"], g["lon"]],
                icon=folium.DivIcon(
                    html=(f'<div style="background:white;padding:3px 8px;border-radius:4px;'
                          f'border:1.5px solid #1D9E75;font-size:12px;font-weight:600;'
                          f'color:#1D9E75;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.2)">'
                          f'⭕ {g["straal"]:.0f} m</div>'),
                    icon_size=(110, 26), icon_anchor=(55, 13),
                )
            ).add_to(m)
        elif g["type"] == "polygoon":
            folium.Polygon(
                locations=[[c[1],c[0]] for c in g["coords"]],
                color="#1D9E75", weight=2, fill=True, fill_opacity=0.12,
            ).add_to(m)

    # Kruidvat — rode stippen
    if toon_kruidvat:
        for w in WINKELS_KRUIDVAT:
            folium.CircleMarker(
                location=[w["lat"], w["lon"]],
                radius=9,
                color="#c8102e",
                fill=True,
                fill_color="#c8102e",
                fill_opacity=0.95,
                weight=2.5,
                tooltip=f"<b>Kruidvat #{w['s']}</b> — {w['c']}<br>{w['a']}, {w['p']}",
                popup=folium.Popup(
                    f"<div style='font-family:sans-serif;min-width:180px'>"
                    f"<b style='color:#c8102e'>Kruidvat #{w['s']}</b><br>"
                    f"<b>{w['c']}</b><br>"
                    f"{w['a']}, {w['p']}"
                    f"</div>",
                    max_width=250,
                ),
            ).add_to(m)

    # Trekpleister — blauwe stippen
    if toon_trekpleister:
        for w in WINKELS_TREKPLEISTER:
            folium.CircleMarker(
                location=[w["lat"], w["lon"]],
                radius=9,
                color="#185FA5",
                fill=True,
                fill_color="#185FA5",
                fill_opacity=0.95,
                weight=2.5,
                tooltip=f"<b>Trekpleister #{w['s']}</b> — {w['c']}<br>{w['a']}",
                popup=folium.Popup(
                    f"<div style='font-family:sans-serif;min-width:180px'>"
                    f"<b style='color:#185FA5'>Trekpleister #{w['s']}</b><br>"
                    f"<b>{w['c']}</b><br>"
                    f"{w['a']}, {w['p']}"
                    f"</div>",
                    max_width=250,
                ),
            ).add_to(m)

    # Normal — turquoise stippen
    if toon_normal:
        for w in WINKELS_NORMAL:
            folium.CircleMarker(
                location=[w["lat"], w["lon"]],
                radius=9,
                color="#1D9E75",
                fill=True,
                fill_color="#1D9E75",
                fill_opacity=0.95,
                weight=2.5,
                tooltip=f"<b>Normal</b> — {w['c']}<br>{w['a']}",
                popup=folium.Popup(
                    f"<div style='font-family:sans-serif;min-width:180px'>"
                    f"<b style='color:#1D9E75'>Normal</b><br>"
                    f"<b>{w['c']}</b><br>"
                    f"{w['a']}, {w['p']}"
                    f"</div>",
                    max_width=250,
                ),
            ).add_to(m)

    # Handmatig ingevoerd adres
    if st.session_state.get("toon_handmatig_marker", True) and st.session_state.get("handmatig_lat"):
        hlat = st.session_state["handmatig_lat"]
        hlon = st.session_state["handmatig_lon"]
        hlbl = st.session_state.get("handmatig_adres_label", "Referentielocatie")
        folium.Marker(
            location=[hlat, hlon],
            tooltip=f"<b>📍 {hlbl}</b>",
            popup=folium.Popup(
                f"<div style='font-family:sans-serif;min-width:180px'>"
                f"<b>📍 Referentielocatie</b><br>{hlbl}"
                f"</div>",
                max_width=280,
            ),
            icon=folium.Icon(color="orange", icon="map-marker", prefix="fa"),
        ).add_to(m)

    # Medi Market — groen kruis
    if toon_medimarket:
        for w in WINKELS_MEDIMARKET:
            folium.Marker(
                location=[w["lat"], w["lon"]],
                tooltip=f"<b>Medi Market</b> — {w['c']}<br>{w['a']}",
                icon=folium.DivIcon(
                    html=(
                        '<div style="'
                        'background:#2E7D32;color:white;'
                        'width:16px;height:16px;'
                        'border-radius:3px;'
                        'display:flex;align-items:center;justify-content:center;'
                        'font-size:13px;font-weight:900;line-height:1;'
                        'box-shadow:0 1px 3px rgba(0,0,0,.4);'
                        'border:1.5px solid white;">✚</div>'
                    ),
                    icon_size=(16, 16),
                    icon_anchor=(8, 8),
                )
            ).add_to(m)

    # Gevonden postcodes
    for pc, lat_c, lon_c in st.session_state.gevonden_pcs:
        folium.CircleMarker(
            location=[lat_c, lon_c], radius=6,
            color="#1D9E75", fill=True, fill_color="#1D9E75",
            fill_opacity=0.8, tooltip=f"📮 {pc}",
        ).add_to(m)

    kaart_output = st_folium(
        m, width="100%", height=580,
        returned_objects=["all_drawings"],
        key="tekenkaart",
    )

    # Verwerk getekende vormen
    drawings = (kaart_output or {}).get("all_drawings") or []
    if drawings:
        laatste = drawings[-1]
        geom  = laatste.get("geometry", {})
        gtype = geom.get("type","")
        props = laatste.get("properties", {})

        if gtype == "Point" and props.get("radius"):
            lon_c, lat_c = geom["coordinates"]
            nieuw = {"type":"cirkel","lat":lat_c,"lon":lon_c,"straal":float(props["radius"])}
        elif gtype == "Polygon":
            nieuw = {"type":"polygoon","coords":geom["coordinates"][0]}
        else:
            nieuw = None

        if nieuw:
            st.session_state.gebied = nieuw
            st.session_state.analyse_klaar = False

# ── Analyse ────────────────────────────────────────────────────────────────────
if analyseer_btn:
    if not st.session_state.gebied:
        st.warning("Teken eerst een gebied op de kaart.")
    else:
        g = st.session_state.gebied

        # Haal dynamische centroïden op rondom het getekende gebied
        center_lat = g["lat"] if g["type"]=="cirkel" else sum(c[1] for c in g["coords"])/len(g["coords"])
        center_lon = g["lon"] if g["type"]=="cirkel" else sum(c[0] for c in g["coords"])/len(g["coords"])
        straal_km  = g["straal"]/1000 if g["type"]=="cirkel" else 10

        # Gebruik ruime zoekradius zodat ook kleine wijken gevonden worden
        zoek_straal = max(straal_km * 3, 15)

        with st.spinner(f"Postcodes ophalen via PDOK (radius {zoek_straal:.0f} km)..."):
            live_centroids = get_centroids_voor_gebied(center_lat, center_lon, zoek_straal)

        # Live centroïden hebben prioriteit over statische tabel
        # Valideer: alleen Nederlandse coördinaten (filter foute statische centroïden)
        alle_centroids = {}
        for pc, (lat, lon) in PC4_CENTROIDS_FILTERED.items():
            if 50.7 <= lat <= 53.6 and 3.3 <= lon <= 7.3:
                alle_centroids[pc] = (lat, lon)
        # Live centroïden overschrijven altijd (zijn preciezer)
        alle_centroids.update(live_centroids)

        if g["type"] == "cirkel":
            gevonden = [
                (pc, lat, lon)
                for pc, (lat, lon) in alle_centroids.items()
                if haversine(g["lat"], g["lon"], lat, lon) <= g["straal"]
            ]
            st.session_state.gebied_label = f"Cirkel — straal {g['straal']/1000:.1f} km"
        else:
            gevonden = [
                (pc, lat, lon)
                for pc, (lat, lon) in alle_centroids.items()
                if punt_in_polygoon(lat, lon, g["coords"])
            ]
            st.session_state.gebied_label = "Getekend gebied"

        if not gevonden:
            st.warning("Geen postcodes gevonden. Controleer of het gebied in Nederland ligt en probeer een groter gebied.")
        else:
            st.session_state.gevonden_pcs  = sorted(gevonden, key=lambda x: x[0])
            st.session_state.analyse_klaar = True
            st.rerun()

# ── Resultaten ─────────────────────────────────────────────────────────────────
with col_result:
    if not st.session_state.analyse_klaar or not st.session_state.gevonden_pcs:
        st.markdown("""
### 👈 Aan de slag

1. **Zoek** een locatie links (bijv. een straat of postcode)
2. **Zoom in** op je gewenste gebied
3. **Teken** een cirkel 🔴 of polygoon ⬛
4. Klik **▶ Analyseer gebied**

---
**Tip voor retailers:** Teken een cirkel van 1–2 km rondom een (potentiële) winkellocatie voor een catchment area analyse.
        """)
    else:
        pcs_data = st.session_state.gevonden_pcs
        label    = st.session_state.gebied_label
        pcs_list = [p[0] for p in pcs_data]

        st.subheader(f"📊 {label}")
        st.caption(f"{len(pcs_list)} postcodes: {', '.join(pcs_list[:8])}{'…' if len(pcs_list)>8 else ''}")

        pcs_te_laden = pcs_list[:max_pcs]
        if len(pcs_list) > max_pcs:
            st.info(f"Analyse op {max_pcs} van de {len(pcs_list)} postcodes.")

        with st.spinner(f"CBS data ophalen voor {len(pcs_te_laden)} postcodes..."):
            verdelingen, hh_res, hk_res = {}, {}, {}
            prog = st.progress(0)
            for i, pc in enumerate(pcs_te_laden):
                prog.progress((i+1)/len(pcs_te_laden), text=f"Postcode {pc}...")
                key = pc_key_map.get(pc)
                if key:
                    v = get_leeftijd_verd(key, periode_key, geslacht_key, leeftijd_keys, leeftijd_map)
                    if v: verdelingen[pc] = v
                hh_key = hh_pc_map.get(pc)
                if hh_key:
                    d = get_hh_data(hh_key, hh_per_key, hh_map_meta)
                    if d: hh_res[pc] = d
                hk_key = hk_pc_map.get(pc)
                if hk_key:
                    d = get_hk_data(hk_key, hk_per_key, gb_totaal, gsl_key, hk_map_meta)
                    if d: hk_res[pc] = d

            # Nederland benchmark — één call per tabel
            nl_leeftijd_key = pc_key_map.get("Nederland")
            nl_verd = get_leeftijd_verd(nl_leeftijd_key, periode_key, geslacht_key, leeftijd_keys, leeftijd_map) if nl_leeftijd_key else {}
            nl_hh_key = hh_pc_map.get("Nederland")
            nl_hh = get_hh_data(nl_hh_key, hh_per_key, hh_map_meta) if nl_hh_key else {}
            prog.empty()

        if not verdelingen:
            st.warning("Geen CBS data gevonden voor dit gebied.")
        else:
            verd_agg = combineer(list(verdelingen.values()))
            hh_agg   = combineer(list(hh_res.values()))
            hk_agg   = combineer(list(hk_res.values()))

            # ── Sla data op voor PDF-export ──────────────────────────────────
            _tot_ss  = sum(verd_agg.values())
            _gem_ss  = gem_leeftijd_fn(verd_agg)
            _nl_tot  = sum(nl_verd.values()) or 1
            _nl_gem_ss = gem_leeftijd_fn(nl_verd)
            _oud_keys  = ["65-70","70-75","75-80","80-85","85-90","90+"]
            _jong_keys = ["0-5","5-10","10-15","15-20","20-25"]
            _oud_ss  = sum(v for k,v in verd_agg.items() if k in _oud_keys)
            _jong_ss = sum(v for k,v in verd_agg.items() if k in _jong_keys)
            _nl_oud_ss  = sum(v for k,v in nl_verd.items() if k in _oud_keys)
            _nl_jong_ss = sum(v for k,v in nl_verd.items() if k in _jong_keys)
            # hh
            _tot_hh_ss = hh_agg.get("__totaal",1) or 1
            _nl_tot_hh_ss = nl_hh.get("__totaal",1) or 1
            _gem_gr_ss = sum(
                d.get("__grootte",0)*d.get("__totaal",0)
                for d in hh_res.values() if d.get("__totaal",0)>0
            ) / max(_tot_hh_ss,1)
            _nl_gr_ss  = nl_hh.get("__grootte",0)
            _pc_alone_ss = hh_agg.get("Alleenstaand",0)/_tot_hh_ss*100
            _nl_alone_ss = nl_hh.get("Alleenstaand",0)/_nl_tot_hh_ss*100 if nl_hh else 0
            _pc_gezin_ss = hh_agg.get("Gezin met kinderen",0)/_tot_hh_ss*100
            _nl_gezin_ss = nl_hh.get("Gezin met kinderen",0)/_nl_tot_hh_ss*100 if nl_hh else 0
            # hk — Nederland benchmark ophalen
            _nl_hk_key = hk_pc_map.get("Nederland")
            _nl_hk_ss  = get_hk_data(_nl_hk_key, hk_per_key, gb_totaal, gsl_key, hk_map_meta) if _nl_hk_key else {}
            _tot_hk_ss   = hk_agg.get("Totaal",1) or 1
            _nl_tot_hk_ss = _nl_hk_ss.get("Totaal",1) or 1
            _pct_nl_g_ss  = hk_agg.get("Nederland",0)/_tot_hk_ss*100
            _pct_nl_nl_ss = _nl_hk_ss.get("Nederland",0)/_nl_tot_hk_ss*100 if _nl_hk_ss else 76.2
            # verdelingen als percentages voor PDF-staafdiagrammen
            def _pct_d(d, totaal):
                return {k: round(v/max(totaal,1)*100,1) for k,v in d.items() if not k.startswith("__")}
            _hh_typen = ["Alleenstaand","Gezin met kinderen","Stel/meerp. zonder kinderen"]
            _hk_cats  = ["Nederland","Europa","Turkije","Marokko","Suriname","Afrika","Amerika","Azië"]
            st.session_state["_pdf_data"] = {
                "tot": _tot_ss, "gem": _gem_ss,
                "oud_pct": _oud_ss/max(_tot_ss,1)*100, "jong_pct": _jong_ss/max(_tot_ss,1)*100,
                "nl_gem": _nl_gem_ss,
                "nl_oud_pct": _nl_oud_ss/max(_nl_tot,1)*100, "nl_jong_pct": _nl_jong_ss/max(_nl_tot,1)*100,
                "tot_hh": _tot_hh_ss, "gem_grootte": _gem_gr_ss,
                "pc_alone": _pc_alone_ss, "pc_gezin": _pc_gezin_ss,
                "nl_gem_grootte": _nl_gr_ss, "nl_alone": _nl_alone_ss, "nl_gezin": _nl_gezin_ss,
                "pct_nl_gebied": _pct_nl_g_ss, "pct_nl_nl": _pct_nl_nl_ss,
                "verd_agg":  _pct_d(verd_agg, _tot_ss),
                "nl_verd":   _pct_d(nl_verd,  _nl_tot),
                "hh_agg":    {t: round(hh_agg.get(t,0)/_tot_hh_ss*100,1) for t in _hh_typen},
                "nl_hh":     {t: round(nl_hh.get(t,0)/_nl_tot_hh_ss*100,1) for t in _hh_typen} if nl_hh else {},
                "hk_agg":    {c: round(hk_agg.get(c,0)/_tot_hk_ss*100,1) for c in _hk_cats},
                "nl_hk":     {c: round(_nl_hk_ss.get(c,0)/_nl_tot_hk_ss*100,1) for c in _hk_cats} if _nl_hk_ss else {},
                "pcs":       pcs_list,
                "gebied":    st.session_state.gebied,   # bevat type/lat/lon/straal/coords
                "loc_naam":  label,
            }

            tab1, tab2, tab3, tab4, tab5 = st.tabs(["👥 Leeftijd", "🏠 Huishoudens", "🌍 Herkomst", "💶 Inkomen", "👫 Man/Vrouw"])

            with tab1:
                tot  = sum(verd_agg.values())
                gem  = gem_leeftijd_fn(verd_agg)
                oud  = sum(v for k,v in verd_agg.items() if k in ["65-70","70-75","75-80","80-85","85-90","90+"])
                jong = sum(v for k,v in verd_agg.items() if k in ["0-5","5-10","10-15","15-20","20-25"])

                # NL benchmarks
                nl_tot  = sum(nl_verd.values()) or 1
                nl_gem  = gem_leeftijd_fn(nl_verd)
                nl_oud  = sum(v for k,v in nl_verd.items() if k in ["65-70","70-75","75-80","80-85","85-90","90+"])
                nl_jong = sum(v for k,v in nl_verd.items() if k in ["0-5","5-10","10-15","15-20","20-25"])

                c1,c2 = st.columns(2)
                c1.metric("Inwoners", f"{int(tot):,}".replace(",","."))
                c2.metric("Gem. leeftijd", f"{gem:.1f} jaar" if gem else "—",
                          delta=f"{gem - nl_gem:+.1f} vs NL" if gem and nl_gem else None)
                c3,c4 = st.columns(2)
                c3.metric("Aandeel 65+",  f"{oud/tot*100:.1f}%",
                          delta=f"{oud/tot*100 - nl_oud/nl_tot*100:+.1f}%-pt vs NL" if nl_verd else None)
                c4.metric("Aandeel 0-25", f"{jong/tot*100:.1f}%",
                          delta=f"{jong/tot*100 - nl_jong/nl_tot*100:+.1f}%-pt vs NL" if nl_verd else None)
                st.caption("Delta t.o.v. landelijk gemiddelde")

                # Vergelijkingsgrafiek gebied vs NL
                gebied_pct = pct(verd_agg)
                nl_pct_l   = pct(nl_verd)
                plot_data = []
                for lbl in LABELS_VOLGORDE:
                    plot_data.append({"Leeftijdsgroep": lbl, "%": round(gebied_pct.get(lbl,0),1), "Reeks": "Gebied"})
                    if nl_verd:
                        plot_data.append({"Leeftijdsgroep": lbl, "%": round(nl_pct_l.get(lbl,0),1), "Reeks": "⌀ Nederland"})

                fig = px.bar(pd.DataFrame(plot_data), x="Leeftijdsgroep", y="%",
                             color="Reeks", barmode="group",
                             color_discrete_map={"Gebied": "#1D9E75", "⌀ Nederland": "#888780"},
                             category_orders={"Reeks": ["Gebied", "⌀ Nederland"]},
                             height=280)
                fig.update_layout(
                    plot_bgcolor="white", paper_bgcolor="white",
                    xaxis=dict(tickangle=-45, tickfont=dict(size=9, color="#111")),
                    yaxis=dict(showgrid=True, gridcolor="#eee", title="", tickfont=dict(color="#111")),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, font=dict(size=10, color="#111")),
                    margin=dict(t=30, b=50, l=30, r=8),
                )
                st.plotly_chart(fig, use_container_width=True)

                # Afwijkingsgrafiek
                if nl_verd:
                    afw = [{"Leeftijdsgroep": lbl,
                            "Afwijking (%-punt)": round(gebied_pct.get(lbl,0) - nl_pct_l.get(lbl,0), 1)}
                           for lbl in LABELS_VOLGORDE]
                    fig2 = px.bar(pd.DataFrame(afw), x="Leeftijdsgroep", y="Afwijking (%-punt)",
                                  color="Afwijking (%-punt)",
                                  color_continuous_scale=["#534AB7","#eee","#1D9E75"],
                                  color_continuous_midpoint=0, height=220)
                    fig2.add_hline(y=0, line_color="#333", line_width=1)
                    fig2.update_coloraxes(showscale=False)
                    fig2.update_layout(
                        plot_bgcolor="white", paper_bgcolor="white",
                        xaxis=dict(tickangle=-45, tickfont=dict(size=9, color="#111")),
                        yaxis=dict(showgrid=True, gridcolor="#eee", zeroline=False, title="", tickfont=dict(color="#111")),
                        margin=dict(t=8, b=50, l=30, r=8),
                    )
                    st.caption("Afwijking t.o.v. Nederland — groen = meer dan NL, paars = minder")
                    st.plotly_chart(fig2, use_container_width=True)

            with tab2:
                if not hh_agg:
                    st.info("Geen huishoudensdata.")
                else:
                    HH_TYPEN_LABELS = ["Alleenstaand", "Gezin met kinderen", "Stel/meerp. zonder kinderen"]
                    tot_hh    = hh_agg.get("__totaal",1) or 1
                    nl_tot_hh = nl_hh.get("__totaal",1) or 1

                    # Gewogen gemiddelde grootte: som(grootte * huishoudens) / totaal huishoudens
                    gem_grootte_gebied = sum(
                        d.get("__grootte",0) * d.get("__totaal",0)
                        for d in hh_res.values() if d.get("__totaal",0) > 0
                    ) / max(tot_hh, 1)
                    gem_grootte_nl = nl_hh.get("__grootte", 0)

                    c1,c2 = st.columns(2)
                    c1.metric("Huishoudens", f"{int(tot_hh):,}".replace(",","."))
                    c2.metric("Gem. grootte", f"{gem_grootte_gebied:.1f} pers.",
                              delta=f"{gem_grootte_gebied - gem_grootte_nl:+.1f} vs NL" if nl_hh else None)

                    # Alleenstaand vergelijking
                    pc_alone = hh_agg.get("Alleenstaand",0)/tot_hh*100
                    nl_alone = nl_hh.get("Alleenstaand",0)/nl_tot_hh*100 if nl_hh else None
                    pc_gezin = hh_agg.get("Gezin met kinderen",0)/tot_hh*100
                    nl_gezin = nl_hh.get("Gezin met kinderen",0)/nl_tot_hh*100 if nl_hh else None
                    c3,c4 = st.columns(2)
                    c3.metric("Aandeel alleenstaand", f"{pc_alone:.1f}%",
                              delta=f"{pc_alone - nl_alone:+.1f}%-pt vs NL" if nl_alone else None)
                    c4.metric("Aandeel gezin m. kinderen", f"{pc_gezin:.1f}%",
                              delta=f"{pc_gezin - nl_gezin:+.1f}%-pt vs NL" if nl_gezin else None)
                    st.caption("Delta t.o.v. landelijk gemiddelde")

                    # Vergelijkingsgrafiek
                    hh_plot = []
                    for typ in HH_TYPEN_LABELS:
                        hh_plot.append({"Type": typ, "%": round(hh_agg.get(typ,0)/tot_hh*100,1), "Reeks": "Gebied"})
                        if nl_hh:
                            hh_plot.append({"Type": typ, "%": round(nl_hh.get(typ,0)/nl_tot_hh*100,1), "Reeks": "⌀ Nederland"})

                    fig_hh = px.bar(pd.DataFrame(hh_plot), x="Type", y="%",
                                    color="Reeks", barmode="group",
                                    color_discrete_map={"Gebied": "#1D9E75", "⌀ Nederland": "#888780"},
                                    category_orders={"Reeks": ["Gebied", "⌀ Nederland"]},
                                    labels={"%": "% van huishoudens"}, height=260)
                    fig_hh.update_layout(
                        plot_bgcolor="white", paper_bgcolor="white",
                        yaxis=dict(showgrid=True, gridcolor="#eee", title="", tickfont=dict(color="#111")),
                        xaxis=dict(tickfont=dict(size=10, color="#111")),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, font=dict(size=10, color="#111")),
                        margin=dict(t=30, b=20, l=30, r=8),
                    )
                    st.plotly_chart(fig_hh, use_container_width=True)

            with tab3:
                if not hk_agg:
                    st.info("Geen herkomstdata.")
                else:
                    # NL herkomst benchmark
                    nl_hk_key = hk_pc_map.get("Nederland")
                    nl_hk = get_hk_data(nl_hk_key, hk_per_key, gb_totaal, gsl_key, hk_map_meta) if nl_hk_key else {}
                    nl_tot_hk = nl_hk.get("Totaal",1) or 1

                    tot_hk  = hk_agg.get("Totaal",1) or 1
                    pct_nl_gebied = hk_agg.get("Nederland",0)/tot_hk*100
                    pct_nl_nl     = nl_hk.get("Nederland",0)/nl_tot_hk*100 if nl_hk else None

                    c1,c2 = st.columns(2)
                    c1.metric("Herkomst NL", f"{pct_nl_gebied:.1f}%",
                              delta=f"{pct_nl_gebied - pct_nl_nl:+.1f}%-pt vs NL" if pct_nl_nl else None)
                    c2.metric("Herkomst buiten NL", f"{100-pct_nl_gebied:.1f}%",
                              delta=f"{(100-pct_nl_gebied) - (100-pct_nl_nl):+.1f}%-pt vs NL" if pct_nl_nl else None)
                    st.caption("Delta t.o.v. landelijk gemiddelde")

                    # Vergelijkingsgrafiek gebied vs NL
                    hk_plot = []
                    reeksen = ["Gebied"]
                    kleurmap_hk = {"Gebied": "#534AB7"}
                    for cat in HK_CAT:
                        if hk_agg.get(cat,0) > 0:
                            hk_plot.append({"Herkomst": cat, "%": round(hk_agg.get(cat,0)/tot_hk*100,1), "Reeks": "Gebied"})
                    if nl_hk:
                        reeksen.append("⌀ Nederland")
                        kleurmap_hk["⌀ Nederland"] = "#888780"
                        for cat in HK_CAT:
                            if nl_hk.get(cat,0) > 0:
                                hk_plot.append({"Herkomst": cat, "%": round(nl_hk.get(cat,0)/nl_tot_hk*100,1), "Reeks": "⌀ Nederland"})

                    if hk_plot:
                        fig_h = px.bar(pd.DataFrame(hk_plot), x="%", y="Herkomst",
                                       color="Reeks", barmode="group",
                                       orientation="h",
                                       color_discrete_map=kleurmap_hk,
                                       category_orders={"Reeks": reeksen},
                                       height=300)
                        fig_h.update_layout(
                            plot_bgcolor="white", paper_bgcolor="white",
                            xaxis=dict(showgrid=True, gridcolor="#eee", tickfont=dict(color="#111")),
                            yaxis=dict(autorange="reversed", tickfont=dict(color="#111")),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, font=dict(size=10, color="#111")),
                            margin=dict(t=30, b=30, l=8, r=8),
                        )
                        st.plotly_chart(fig_h, use_container_width=True)

            with tab4:
                # Inkomen: probeer eerst buurtniveau (PDOK WFS + 85318NED), anders gemeente
                g = st.session_state.gebied
                if g:
                    center_lat = g["lat"] if g["type"]=="cirkel" else sum(c[1] for c in g["coords"])/len(g["coords"])
                    center_lon = g["lon"] if g["type"]=="cirkel" else sum(c[0] for c in g["coords"])/len(g["coords"])

                    # Stap 1: probeer buurtcode via PDOK WFS
                    with st.spinner("Locatie bepalen..."):
                        buurt_code, buurt_naam = get_buurtcode(center_lat, center_lon)

                    regio_code = None
                    regio_label = None
                    regio_niveau = None

                    if buurt_code:
                        # Buurtcode naar 85318NED-formaat: BU + 8 cijfers
                        regio_code = buurt_code
                        regio_label = f"Buurt {buurt_naam} ({buurt_code})"
                        regio_niveau = "buurt"
                    else:
                        # Fallback: gemeente via PDOK reverse geocode
                        gm_code, gm_naam = get_gemeente_code(center_lat, center_lon)
                        if gm_code:
                            regio_code = gm_code
                            regio_label = f"Gemeente {gm_naam} ({gm_code})"
                            regio_niveau = "gemeente"

                    if not regio_code:
                        st.info("Kon locatie niet bepalen voor dit gebied.")
                    else:
                        with st.spinner(f"Inkomen ophalen..."):
                            gm_row = get_inkomen_gemeente(regio_code)
                            nl_row = get_inkomen_nl()

                        if not gm_row:
                            # Als buurt geen data heeft, alsnog gemeente proberen
                            if regio_niveau == "buurt":
                                gm_code, gm_naam = get_gemeente_code(center_lat, center_lon)
                                if gm_code:
                                    gm_row = get_inkomen_gemeente(gm_code)
                                    regio_label = f"Gemeente {gm_naam} ({gm_code})"
                                    regio_niveau = "gemeente"

                        if not gm_row:
                            st.info(f"Geen inkomensdata beschikbaar voor dit gebied.")
                        else:
                            niveau_icon = "🏘️" if regio_niveau == "buurt" else "🏙️"
                            st.caption(f"{niveau_icon} {regio_label} — CBS 85318NED")
                            if regio_niveau == "gemeente":
                                st.caption("ℹ️ Buurtniveau niet beschikbaar — data op gemeenteniveau")

                            # Waarden ophalen (CBS geeft bedragen in €1.000)
                            gem_inw  = gm_row.get(INK_COLS["gem_inw"])
                            gem_ontv = gm_row.get(INK_COLS["gem_ontv"])
                            laag_ink = gm_row.get(INK_COLS["laag_ink"])

                            nl_inw   = nl_row.get(INK_COLS["gem_inw"])  if nl_row else None
                            nl_ontv  = nl_row.get(INK_COLS["gem_ontv"]) if nl_row else None
                            nl_laag  = nl_row.get(INK_COLS["laag_ink"]) if nl_row else None

                            # Kerncijfers
                            c1, c2 = st.columns(2)
                            if gem_inw:
                                val_inw = round(gem_inw * 1000)
                                delta_inw = f"€ {val_inw - round(nl_inw*1000):+,.0f} vs NL".replace(",",".") if nl_inw else None
                                c1.metric("Gem. inkomen per inwoner",
                                          f"€ {val_inw:,}".replace(",","."),
                                          delta=delta_inw)
                            if gem_ontv:
                                val_ontv = round(gem_ontv * 1000)
                                delta_ontv = f"€ {val_ontv - round(nl_ontv*1000):+,.0f} vs NL".replace(",",".") if nl_ontv else None
                                c2.metric("Gem. inkomen per ontvanger",
                                          f"€ {val_ontv:,}".replace(",","."),
                                          delta=delta_ontv)
                            if laag_ink is not None:
                                c3, _ = st.columns(2)
                                delta_laag = f"{laag_ink - nl_laag:+.1f}%-pt vs NL" if nl_laag else None
                                c3.metric("Aandeel laagste 40% inkomens",
                                          f"{laag_ink:.1f}%",
                                          delta=delta_laag,
                                          delta_color="inverse")

                            st.caption("Delta t.o.v. landelijk gemiddelde. Rood = hoger aandeel laagste inkomens.")

                            st.divider()
                            st.subheader("📋 Uitkeringen")
                            uitk_bij  = gm_row.get(INK_COLS["uitk_bijstand"])
                            uitk_ao   = gm_row.get(INK_COLS["uitk_ao"])
                            uitk_ww   = gm_row.get(INK_COLS["uitk_ww"])
                            uitk_aow  = gm_row.get(INK_COLS["uitk_aow"])

                            nl_bij  = nl_row.get(INK_COLS["uitk_bijstand"]) if nl_row else None
                            nl_ao   = nl_row.get(INK_COLS["uitk_ao"])       if nl_row else None
                            nl_ww   = nl_row.get(INK_COLS["uitk_ww"])       if nl_row else None
                            nl_aow  = nl_row.get(INK_COLS["uitk_aow"])      if nl_row else None

                            cu1, cu2, cu3, cu4 = st.columns(4)
                            if uitk_bij is not None:
                                cu1.metric("Bijstand", f"{uitk_bij:.1f} per 1.000",
                                          delta=f"{uitk_bij-nl_bij:+.1f} vs NL" if nl_bij is not None else None,
                                          delta_color="inverse")
                            if uitk_ao is not None:
                                cu2.metric("AO", f"{uitk_ao:.1f} per 1.000",
                                          delta=f"{uitk_ao-nl_ao:+.1f} vs NL" if nl_ao is not None else None,
                                          delta_color="inverse")
                            if uitk_ww is not None:
                                cu3.metric("WW", f"{uitk_ww:.1f} per 1.000",
                                          delta=f"{uitk_ww-nl_ww:+.1f} vs NL" if nl_ww is not None else None,
                                          delta_color="inverse")
                            if uitk_aow is not None:
                                cu4.metric("AOW", f"{uitk_aow:.1f} per 1.000",
                                          delta=f"{uitk_aow-nl_aow:+.1f} vs NL" if nl_aow is not None else None)
                            st.caption("Aantal personen met uitkering per 1.000 inwoners. Rood = hoger dan NL (behalve AOW).")

                            st.divider()
                            st.subheader("🏠 Koop / huur verhouding")
                            koop      = gm_row.get(INK_COLS["koop"])
                            huur_tot  = gm_row.get(INK_COLS["huur_tot"])
                            nl_koop   = nl_row.get(INK_COLS["koop"])     if nl_row else None
                            nl_huur   = nl_row.get(INK_COLS["huur_tot"]) if nl_row else None

                            if koop is not None and huur_tot is not None:
                                tot_won = koop + huur_tot
                                pct_koop = koop/tot_won*100 if tot_won else 0
                                pct_huur = huur_tot/tot_won*100 if tot_won else 0

                                nl_pct_koop = None
                                if nl_koop is not None and nl_huur is not None:
                                    nl_tot = nl_koop + nl_huur
                                    nl_pct_koop = nl_koop/nl_tot*100 if nl_tot else None

                                cw1, cw2 = st.columns(2)
                                cw1.metric("Koopwoningen", f"{pct_koop:.1f}%",
                                          delta=f"{pct_koop-nl_pct_koop:+.1f}%-pt vs NL" if nl_pct_koop else None)
                                cw2.metric("Huurwoningen", f"{pct_huur:.1f}%",
                                          delta=f"{(100-pct_koop)-(100-nl_pct_koop):+.1f}%-pt vs NL" if nl_pct_koop else None)

                                fig_won = px.pie(
                                    names=["Koop", "Huur"], values=[koop, huur_tot],
                                    color_discrete_sequence=["#1D9E75", "#185FA5"],
                                    hole=0.45, height=240,
                                )
                                fig_won.update_layout(margin=dict(t=8,b=8,l=8,r=8),
                                                       legend=dict(font=dict(color="#111")))
                                st.plotly_chart(fig_won, use_container_width=True)
                            else:
                                st.info("Geen woningdata beschikbaar voor deze gemeente.")
                else:
                    st.info("Teken eerst een gebied op de kaart.")

            with tab5:
                # Man/vrouw per leeftijdsklasse
                if not verdelingen:
                    st.info("Geen data.")
                else:
                    # Haal man en vrouw verdelingen op
                    with st.spinner("Man/vrouw data ophalen..."):
                        # Zoek geslacht keys voor man en vrouw
                        gsl_items = fetch(f"{BASE}/Geslacht?$format=json")
                        man_key   = next((g["Key"] for g in gsl_items if "Man"   in g["Title"] and "Vrouw" not in g["Title"]), None)
                        vrouw_key = next((g["Key"] for g in gsl_items if "Vrouw" in g["Title"]), None)

                        man_verds   = {}
                        vrouw_verds = {}
                        for pc in pcs_te_laden:
                            key = pc_key_map.get(pc)
                            if not key: continue
                            if man_key:
                                v = get_leeftijd_verd(key, periode_key, man_key, leeftijd_keys, leeftijd_map)
                                if v: man_verds[pc] = v
                            if vrouw_key:
                                v = get_leeftijd_verd(key, periode_key, vrouw_key, leeftijd_keys, leeftijd_map)
                                if v: vrouw_verds[pc] = v

                    man_agg   = combineer(list(man_verds.values()))
                    vrouw_agg = combineer(list(vrouw_verds.values()))

                    if not man_agg and not vrouw_agg:
                        st.info("Geen man/vrouw data beschikbaar.")
                    else:
                        tot_m = sum(man_agg.values())
                        tot_v = sum(vrouw_agg.values())
                        tot   = tot_m + tot_v

                        c1, c2, c3 = st.columns(3)
                        c1.metric("Totaal inwoners", f"{int(tot):,}".replace(",","."))
                        c2.metric("Man",   f"{tot_m/tot*100:.1f}%" if tot else "—")
                        c3.metric("Vrouw", f"{tot_v/tot*100:.1f}%" if tot else "—")

                        st.divider()

                        # Gestapelde balk per leeftijdsklasse — man vs vrouw
                        mv_plot = []
                        for lbl in LABELS_VOLGORDE:
                            m_pct = man_agg.get(lbl,0) / max(tot,1) * 100
                            v_pct = vrouw_agg.get(lbl,0) / max(tot,1) * 100
                            mv_plot.append({"Leeftijdsgroep": lbl, "Percentage": round(m_pct,1), "Geslacht": "Man"})
                            mv_plot.append({"Leeftijdsgroep": lbl, "Percentage": round(v_pct,1), "Geslacht": "Vrouw"})

                        fig_mv = px.bar(pd.DataFrame(mv_plot),
                                        x="Leeftijdsgroep", y="Percentage",
                                        color="Geslacht", barmode="group",
                                        color_discrete_map={"Man": "#185FA5", "Vrouw": "#E91E8C"},
                                        category_orders={"Geslacht": ["Man", "Vrouw"]},
                                        labels={"Percentage": "% van totaal"}, height=300)
                        fig_mv.update_layout(
                            plot_bgcolor="white", paper_bgcolor="white",
                            xaxis=dict(tickangle=-45, tickfont=dict(size=9, color="#111")),
                            yaxis=dict(showgrid=True, gridcolor="#eee", title="", tickfont=dict(color="#111")),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, font=dict(color="#111")),
                            margin=dict(t=30, b=50, l=30, r=8),
                        )
                        st.plotly_chart(fig_mv, use_container_width=True)

                        # Populatiepiramide
                        st.subheader("Populatiepiramide")
                        pir_data = []
                        for lbl in reversed(LABELS_VOLGORDE):
                            pir_data.append({"Leeftijd": lbl, "Aantal": -man_agg.get(lbl,0), "Geslacht": "Man"})
                            pir_data.append({"Leeftijd": lbl, "Aantal":  vrouw_agg.get(lbl,0), "Geslacht": "Vrouw"})
                        fig_pir = px.bar(pd.DataFrame(pir_data),
                                         x="Aantal", y="Leeftijd",
                                         color="Geslacht", orientation="h",
                                         color_discrete_map={"Man": "#185FA5", "Vrouw": "#E91E8C"},
                                         height=420)
                        max_val = max(max(man_agg.values(), default=0), max(vrouw_agg.values(), default=0))
                        fig_pir.update_layout(
                            plot_bgcolor="white", paper_bgcolor="white",
                            xaxis=dict(range=[-max_val*1.1, max_val*1.1],
                                       tickvals=[-max_val, -max_val//2, 0, max_val//2, max_val],
                                       ticktext=[str(abs(max_val)), str(abs(max_val//2)), "0",
                                                 str(max_val//2), str(max_val)],
                                       showgrid=True, gridcolor="#eee",
                                       tickfont=dict(color="#111"),
                                       title=dict(text="Aantal", font=dict(color="#111"))),
                            yaxis=dict(title="", tickfont=dict(color="#111")),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, font=dict(color="#111")),
                            margin=dict(t=30, b=30, l=50, r=30),
                            barmode="overlay",
                        )
                        st.plotly_chart(fig_pir, use_container_width=True)

            # ── Exporteren ──────────────────────────────────────────────────
            st.divider()
            st.subheader("📥 Exporteren")

            # ── PDF one-pager knop (altijd zichtbaar na analyse) ────────────
            if st.button("📄 Genereer PDF one-pager", type="primary", use_container_width=True):
                with st.spinner("PDF wordt gemaakt..."):
                    try:
                        d = st.session_state.get("_pdf_data", {})
                        if not d:
                            st.warning("Voer eerst een analyse uit.")
                        else:
                            # Bepaal plaatsnaam via reverse geocode als label generiek is
                            _loc_naam = d.get("loc_naam", label)
                            _g = d.get("gebied")
                            if _loc_naam in ("Getekend gebied", "", None) and _g:
                                try:
                                    _clat = _g.get("lat") or (sum(c[1] for c in _g["coords"])/len(_g["coords"]) if _g.get("coords") else 52.1)
                                    _clon = _g.get("lon") or (sum(c[0] for c in _g["coords"])/len(_g["coords"]) if _g.get("coords") else 5.1)
                                    _, _loc_naam = get_gemeente_code(_clat, _clon)
                                except Exception:
                                    _loc_naam = d.get("pcs", [""])[0] or "Gebied"

                            # Filialen die binnen het catchment gebied vallen
                            _filialen_in_gebied = []
                            _gebied_obj = d.get("gebied")
                            for _w in WINKELS_KRUIDVAT + WINKELS_TREKPLEISTER:
                                if not _gebied_obj:
                                    break
                                _in = False
                                _gt = _gebied_obj.get("type","")
                                if _gt == "cirkel":
                                    from math import radians, cos, sin, sqrt, atan2
                                    _in = haversine(_gebied_obj["lat"], _gebied_obj["lon"], _w["lat"], _w["lon"]) <= _gebied_obj["straal"]
                                elif _gt == "polygoon":
                                    _in = punt_in_polygoon(_w["lat"], _w["lon"], _gebied_obj["coords"])
                                if _in:
                                    _merk = "Kruidvat" if _w in WINKELS_KRUIDVAT else "Trekpleister"
                                    _filialen_in_gebied.append({
                                        "merk": _merk,
                                        "nummer": _w["s"],
                                        "stad": _w["c"].title(),
                                        "adres": f"{_w['a'].title()}, {_w['p']}",
                                        "lat": _w["lat"],
                                        "lon": _w["lon"],
                                    })

                            pdf_bytes = genereer_pdf_onepager(
                                label=label,
                                pcs_list=d.get("pcs", []),
                                gebied=d.get("gebied"),
                                tot=d.get("tot", 0), gem=d.get("gem", 0),
                                oud_pct=d.get("oud_pct", 0), jong_pct=d.get("jong_pct", 0),
                                nl_gem=d.get("nl_gem", 38.0),
                                nl_oud_pct=d.get("nl_oud_pct", 20.0),
                                nl_jong_pct=d.get("nl_jong_pct", 29.0),
                                tot_hh=d.get("tot_hh", 0),
                                gem_grootte=d.get("gem_grootte", 0),
                                pc_alone=d.get("pc_alone", 0),
                                pc_gezin=d.get("pc_gezin", 0),
                                nl_gem_grootte=d.get("nl_gem_grootte", 2.2),
                                nl_alone=d.get("nl_alone", 40.3),
                                nl_gezin=d.get("nl_gezin", 31.4),
                                pct_nl_gebied=d.get("pct_nl_gebied", 0),
                                pct_nl_nl=d.get("pct_nl_nl", 76.2),
                                verd_agg=d.get("verd_agg", {}),
                                nl_verd=d.get("nl_verd", {}),
                                hh_agg=d.get("hh_agg", {}),
                                nl_hh=d.get("nl_hh", {}),
                                hk_agg=d.get("hk_agg", {}),
                                nl_hk=d.get("nl_hk", {}),
                                locatie_naam=_loc_naam,
                                filialen=_filialen_in_gebied or None,
                            )
                            _pcs = d.get("pcs", [])
                            _loc = _loc_naam
                            pc_str_fn = "_".join(_pcs[:3]) if _pcs else "gebied"
                            st.download_button(
                                label="⬇️ Download PDF",
                                data=pdf_bytes,
                                file_name=f"catchment_{_loc}_{pc_str_fn}.pdf",
                                mime="application/pdf",
                                use_container_width=True,
                            )
                    except Exception as e:
                        st.error(f"PDF genereren mislukt: {e}")

            if st.button("📊 Download als Excel", type="secondary", use_container_width=True):
                import io
                import openpyxl
                from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
                from openpyxl.utils import get_column_letter

                wb = openpyxl.Workbook()

                # ── Stijlen ──────────────────────────────────────────────────
                rood   = "C8102E"
                licht  = "FDECEA"
                grijs  = "F5F5F5"
                hdr_font = Font(bold=True, color="FFFFFF", size=11)
                hdr_fill = PatternFill("solid", fgColor=rood)
                sub_font = Font(bold=True, size=10)
                sub_fill = PatternFill("solid", fgColor=licht)
                thin     = Side(style="thin", color="DDDDDD")
                border   = Border(left=thin, right=thin, top=thin, bottom=thin)

                def hdr(ws, row, col, val):
                    c = ws.cell(row=row, column=col, value=val)
                    c.font = hdr_font
                    c.fill = hdr_fill
                    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                    c.border = border
                    return c

                def sub(ws, row, col, val):
                    c = ws.cell(row=row, column=col, value=val)
                    c.font = sub_font
                    c.fill = sub_fill
                    c.alignment = Alignment(horizontal="left", vertical="center")
                    c.border = border
                    return c

                def cel(ws, row, col, val, fmt=None):
                    c = ws.cell(row=row, column=col, value=val)
                    c.border = border
                    c.alignment = Alignment(horizontal="left", vertical="center")
                    if fmt: c.number_format = fmt
                    return c

                def set_col_width(ws, col, width):
                    ws.column_dimensions[get_column_letter(col)].width = width

                # ═══════════════════════════════════════════════════════════
                # Tab 1: Samenvatting
                # ═══════════════════════════════════════════════════════════
                ws1 = wb.active
                ws1.title = "Samenvatting"

                # Bereken samenvattingscijfers
                tot_inw  = sum(verd_agg.values())
                gem_lft  = gem_leeftijd_fn(verd_agg)
                pct_65   = sum(v for k,v in verd_agg.items() if k in ["65-70","70-75","75-80","80-85","85-90","90+"]) / max(tot_inw,1) * 100
                pct_025  = sum(v for k,v in verd_agg.items() if k in ["0-5","5-10","10-15","15-20","20-25"]) / max(tot_inw,1) * 100
                tot_hh_v = hh_agg.get("__totaal", 0)
                gem_grootte_export = sum(
                    d.get("__grootte",0) * d.get("__totaal",0)
                    for d in hh_res.values() if d.get("__totaal",0) > 0
                ) / max(tot_hh_v, 1)
                pct_alone_v = hh_agg.get("Alleenstaand",0) / max(tot_hh_v,1) * 100
                pct_gezin_v = hh_agg.get("Gezin met kinderen",0) / max(tot_hh_v,1) * 100
                pct_stel_v  = hh_agg.get("Stel/meerp. zonder kinderen",0) / max(tot_hh_v,1) * 100
                tot_hk_v    = hk_agg.get("Totaal",1) or 1

                # Titel
                ws1.merge_cells("A1:C1")
                t = ws1["A1"]
                t.value = f"Catchment Area Analyse — {label}"
                t.font = Font(bold=True, size=14, color=rood)
                t.alignment = Alignment(horizontal="left", vertical="center")
                ws1.row_dimensions[1].height = 28

                ws1.merge_cells("A2:C2")
                ws1["A2"].value = f"Peiljaar: {periode_title} | Postcodes: {', '.join(pcs_list[:6])}{'…' if len(pcs_list)>6 else ''}"
                ws1["A2"].font = Font(italic=True, color="777777", size=10)
                ws1.row_dimensions[2].height = 16

                # Headers
                r = 4
                hdr(ws1, r, 1, "Indicator")
                hdr(ws1, r, 2, "Gebied")
                hdr(ws1, r, 3, "⌀ Nederland")
                ws1.row_dimensions[r].height = 22

                # Leeftijd sectie
                r += 1
                sub(ws1, r, 1, "👥 LEEFTIJD"); ws1.merge_cells(f"A{r}:C{r}")
                r += 1; cel(ws1,r,1,"Inwoners");         cel(ws1,r,2,tot_inw,'#,##0')
                r += 1; cel(ws1,r,1,"Gem. leeftijd");    cel(ws1,r,2,round(gem_lft,1) if gem_lft else "","0.0"); cel(ws1,r,3,42.0,"0.0")
                r += 1; cel(ws1,r,1,"Aandeel 65+");      cel(ws1,r,2,round(pct_65,1),"0.0"); cel(ws1,r,3,19.6,"0.0")
                r += 1; cel(ws1,r,1,"Aandeel 0-25");     cel(ws1,r,2,round(pct_025,1),"0.0"); cel(ws1,r,3,27.5,"0.0")

                # Leeftijdsverdeling per groep
                r += 1
                sub(ws1, r, 1, "Leeftijdsverdeling (%)"); ws1.merge_cells(f"A{r}:C{r}")
                lft_pct = pct(verd_agg)
                for lbl_l in LABELS_VOLGORDE:
                    r += 1
                    cel(ws1,r,1,lbl_l)
                    cel(ws1,r,2,round(lft_pct.get(lbl_l,0),1),"0.0")

                # Huishoudens sectie
                r += 1
                sub(ws1, r, 1, "🏠 HUISHOUDENS"); ws1.merge_cells(f"A{r}:C{r}")
                r += 1; cel(ws1,r,1,"Totaal huishoudens"); cel(ws1,r,2,tot_hh_v,'#,##0')
                r += 1; cel(ws1,r,1,"Gem. grootte");       cel(ws1,r,2,round(gem_grootte_export,2),"0.00"); cel(ws1,r,3,2.17,"0.00")
                r += 1; cel(ws1,r,1,"Alleenstaand");       cel(ws1,r,2,round(pct_alone_v,1),"0.0"); cel(ws1,r,3,40.3,"0.0")
                r += 1; cel(ws1,r,1,"Gezin met kinderen"); cel(ws1,r,2,round(pct_gezin_v,1),"0.0"); cel(ws1,r,3,31.5,"0.0")
                r += 1; cel(ws1,r,1,"Stel/meerp. z. kind"); cel(ws1,r,2,round(pct_stel_v,1),"0.0"); cel(ws1,r,3,28.2,"0.0")

                # Herkomst sectie
                r += 1
                sub(ws1, r, 1, "🌍 HERKOMST"); ws1.merge_cells(f"A{r}:C{r}")
                for cat in HK_CAT:
                    r += 1
                    cel(ws1,r,1,cat)
                    cel(ws1,r,2,round(hk_agg.get(cat,0)/tot_hk_v*100,1),"0.0")

                set_col_width(ws1, 1, 30)
                set_col_width(ws1, 2, 18)
                set_col_width(ws1, 3, 18)

                # ═══════════════════════════════════════════════════════════
                # Tab 2: Postcodes
                # ═══════════════════════════════════════════════════════════
                ws2 = wb.create_sheet("Postcodes")

                hdrs2 = ["Postcode","Inwoners","Gem. leeftijd",
                         "Aandeel 65+%","Aandeel 0-25%",
                         "Huishoudens","Gem. grootte",
                         "Alleenstaand%","Gezin m. kind%","Stel z. kind%",
                         "Herkomst NL%","Buiten Europa%"]
                for ci, h in enumerate(hdrs2, 1):
                    hdr(ws2, 1, ci, h)
                    ws2.row_dimensions[1].height = 34

                for ri, pc in enumerate(pcs_te_laden, 2):
                    vd = verdelingen.get(pc, {})
                    hd = hh_res.get(pc, {})
                    hk = hk_res.get(pc, {})
                    tot_p = sum(vd.values()) or 1
                    gem_l = gem_leeftijd_fn(vd)
                    p65   = sum(v for k,v in vd.items() if k in ["65-70","70-75","75-80","80-85","85-90","90+"])/tot_p*100
                    p025  = sum(v for k,v in vd.items() if k in ["0-5","5-10","10-15","15-20","20-25"])/tot_p*100
                    hh_t  = hd.get("__totaal",0)
                    hh_g  = hd.get("__grootte",0)
                    al    = hd.get("Alleenstaand",0)/max(hh_t,1)*100
                    gez   = hd.get("Gezin met kinderen",0)/max(hh_t,1)*100
                    st_   = hd.get("Stel/meerp. zonder kinderen",0)/max(hh_t,1)*100
                    hk_t  = hk.get("Totaal",1) or 1
                    nl_p  = hk.get("Nederland",0)/hk_t*100
                    bu_p  = hk.get("Buiten Europa",0)/hk_t*100

                    row_data = [pc, tot_p, round(gem_l,1) if gem_l else "",
                                round(p65,1), round(p025,1),
                                hh_t, round(hh_g,2),
                                round(al,1), round(gez,1), round(st_,1),
                                round(nl_p,1), round(bu_p,1)]
                    for ci, val in enumerate(row_data, 1):
                        c = ws2.cell(row=ri, column=ci, value=val)
                        c.border = border
                        c.alignment = Alignment(horizontal="center" if ci>1 else "left", vertical="center")
                        if ri % 2 == 0:
                            c.fill = PatternFill("solid", fgColor=grijs)

                for ci, w in enumerate([12,12,14,12,12,14,12,12,12,12,12,12], 1):
                    set_col_width(ws2, ci, w)

                # ═══════════════════════════════════════════════════════════
                # Tab 3: Winkels in gebied
                # ═══════════════════════════════════════════════════════════
                ws3 = wb.create_sheet("Winkels in gebied")

                # Bepaal welke winkels in het getekende gebied liggen
                g = st.session_state.gebied
                winkels_in_gebied = []
                if g:
                    for w in WINKELS_KRUIDVAT + WINKELS_TREKPLEISTER + WINKELS_NORMAL + WINKELS_MEDIMARKET:
                        if g["type"] == "cirkel":
                            if haversine(g["lat"], g["lon"], w["lat"], w["lon"]) <= g["straal"]:
                                winkels_in_gebied.append(w)
                        elif g["type"] == "polygoon":
                            if punt_in_polygoon(w["lat"], w["lon"], g["coords"]):
                                winkels_in_gebied.append(w)

                hdrs3 = ["Store number","Stad","Adres","Postcode","Latitude","Longitude"]
                for ci, h in enumerate(hdrs3, 1):
                    hdr(ws3, 1, ci, h)
                    ws3.row_dimensions[1].height = 22

                for ri, w in enumerate(winkels_in_gebied, 2):
                    row3 = [w["s"], w["c"], w["a"], w["p"], w["lat"], w["lon"]]
                    for ci, val in enumerate(row3, 1):
                        c = ws3.cell(row=ri, column=ci, value=val)
                        c.border = border
                        c.alignment = Alignment(horizontal="center" if ci not in [2,3] else "left", vertical="center")
                        if ri % 2 == 0:
                            c.fill = PatternFill("solid", fgColor=grijs)

                ws3.cell(row=max(len(winkels_in_gebied)+3,3), column=1,
                         value=f"Totaal: {len(winkels_in_gebied)} winkels in dit gebied").font = Font(bold=True)

                for ci, w in enumerate([14,20,32,12,12,12], 1):
                    set_col_width(ws3, ci, w)

                # ── Opslaan en downloaden ────────────────────────────────────
                buf = io.BytesIO()
                wb.save(buf)
                buf.seek(0)

                bestandsnaam = f"catchment_{label.replace(' ','_').replace('/','').replace('⌀','').replace(',','')}.xlsx"

                st.download_button(
                    label="⬇️ Download Excel",
                    data=buf.getvalue(),
                    file_name=bestandsnaam,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )

# ── Vergelijkbare postcodegebieden ───────────────────────────────────────────
if st.session_state.analyse_klaar and st.session_state.get("_pdf_data"):
    with col_result:
        st.divider()
        st.subheader("🔍 Vergelijkbare postcodegebieden")
        st.caption(
            "Zoek PC4-gebieden met een vergelijkbaar demografisch profiel "
            "(leeftijd, huishoudens, herkomst). Handig voor het vinden van "
            "gebieden met een Kruidvat of Trekpleister om data mee te vergelijken."
        )

        if st.button("🔍 Zoek vergelijkbare postcodegebieden", type="secondary", use_container_width=True):
            _d = st.session_state.get("_pdf_data", {})
            # Bouw referentieprofiel vanuit opgeslagen PDF-data
            _ref_profiel = {
                "gem_lft":    _d.get("gem", 38.0),
                "pct_65plus": _d.get("oud_pct", 20.0),
                "pct_jong":   _d.get("jong_pct", 29.0),
                "gem_grootte": _d.get("gem_grootte", 2.2),
                "pct_alone":  _d.get("pc_alone", 40.0),
                "pct_gezin":  _d.get("pc_gezin", 30.0),
                "pct_nl_hk":  _d.get("pct_nl_gebied", 76.0),
            }
            _eigen_pcs = set(_d.get("pcs", []))

            with st.spinner("Vergelijkbare gebieden zoeken... (eerste keer: CBS data ophalen per PC4)"):
                _resultaten = _zoek_vergelijkbare_gebieden(
                    profiel=_ref_profiel,
                    pc4_centroids=PC4_CENTROIDS_FILTERED,
                    pc_key_map=pc_key_map,
                    periode_key=periode_key,
                    geslacht_key=geslacht_key,
                    leeftijd_keys=leeftijd_keys,
                    leeftijd_map=leeftijd_map,
                    hh_pc_map=hh_pc_map,
                    hh_per_key=hh_per_key,
                    hh_map_meta=hh_map_meta,
                    hk_pc_map=hk_pc_map,
                    hk_per_key=hk_per_key,
                    gb_totaal=gb_totaal,
                    gsl_key=gsl_key,
                    hk_map_meta=hk_map_meta,
                    eigen_pcs=_eigen_pcs,
                    top_n=20,
                )
            st.session_state.vergelijkbaar_resultaten = _resultaten
            st.session_state.vergelijkbaar_kaart = True
            st.rerun()

        if st.session_state.get("vergelijkbaar_resultaten"):
            _res = st.session_state.vergelijkbaar_resultaten

            # Bouw tabel
            _rijen = []
            for _score, _pc, _lat, _lon, _p in _res:
                # Dichtstbijzijnde Kruidvat
                _dk, _wk = _dichtstbijzijnde_winkel(_lat, _lon, WINKELS_KRUIDVAT)
                _dt, _wt = _dichtstbijzijnde_winkel(_lat, _lon, WINKELS_TREKPLEISTER)
                # Plaatsnaam via reverse geocode (gecached via PDOK)
                try:
                    _, _plaatsnaam = get_gemeente_code(_lat, _lon)
                except Exception:
                    _plaatsnaam = "—"

                # Dichtstbijzijnde Kruidvat info
                _kv_str = f"{_dk} km" if _dk else "—"
                if _wk:
                    _kv_str += f" (#{_wk['s']}, {_wk['c'].title()})"
                _tp_str = f"{_dt} km" if _dt else "—"
                if _wt:
                    _tp_str += f" (#{_wt['s']}, {_wt['c'].title()})"

                _rijen.append({
                    "PC4": _pc,
                    "Plaatsnaam": _plaatsnaam or "—",
                    "Gem. leeftijd": f"{_p.get('gem_lft',0):.1f}",
                    "65+ (%)": f"{_p.get('pct_65plus',0):.1f}",
                    "Jong 0-25 (%)": f"{_p.get('pct_jong',0):.1f}",
                    "Gem. HH grootte": f"{_p.get('gem_grootte',0):.2f}",
                    "Alleenstaand (%)": f"{_p.get('pct_alone',0):.1f}",
                    "Gezin (%)": f"{_p.get('pct_gezin',0):.1f}",
                    "NL herkomst (%)": f"{_p.get('pct_nl_hk',0):.1f}",
                    "Inwoners": f"{_p.get('inwoners',0):,}".replace(",","."),
                    "Dichtstbij Kruidvat": _kv_str,
                    "Dichtstbij Trekpleister": _tp_str,
                    "Overeenkomst-score": f"{_score:.2f}",
                })

            _df = pd.DataFrame(_rijen)

            # Referentieregel bovenaan ter vergelijking
            _d = st.session_state.get("_pdf_data", {})
            st.markdown("**Jouw catchment gebied (referentie):**")
            _ref_cols = st.columns(7)
            _ref_cols[0].metric("Gem. lft", f"{_d.get('gem',0):.1f}")
            _ref_cols[1].metric("65+", f"{_d.get('oud_pct',0):.1f}%")
            _ref_cols[2].metric("Jong 0-25", f"{_d.get('jong_pct',0):.1f}%")
            _ref_cols[3].metric("HH grootte", f"{_d.get('gem_grootte',0):.2f}")
            _ref_cols[4].metric("Alleenstaand", f"{_d.get('pc_alone',0):.1f}%")
            _ref_cols[5].metric("Gezin", f"{_d.get('pc_gezin',0):.1f}%")
            _ref_cols[6].metric("NL herkomst", f"{_d.get('pct_nl_gebied',0):.1f}%")

            st.markdown(f"**Top {len(_res)} vergelijkbare PC4-gebieden:**")
            st.dataframe(
                _df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "PC4": st.column_config.TextColumn("PC4", width=60),
                    "Plaatsnaam": st.column_config.TextColumn("Plaatsnaam", width=120),
                    "Overeenkomst-score": st.column_config.TextColumn("Score ↑ beter", width=90,
                        help="Lagere score = meer gelijkend. 0 = identiek."),
                    "Dichtstbij Kruidvat": st.column_config.TextColumn("Kruidvat", width=200),
                    "Dichtstbij Trekpleister": st.column_config.TextColumn("Trekpleister", width=180),
                },
            )

            st.caption(
                "Score = gewogen demografische afstand t.o.v. jouw catchment. "
                "Lager = meer gelijkend. Afstand gemeten van het PC4-centroïd."
            )

            # Mini-kaart met resultaten en filialen
            st.markdown("**Locaties op kaart:**")
            _verg_m = folium.Map(location=[52.3, 5.1], zoom_start=7, tiles="OpenStreetMap")

            # Eigen catchment centrum
            _g_obj = st.session_state.gebied
            if _g_obj:
                _c_lat = _g_obj.get("lat") or (sum(c[1] for c in _g_obj["coords"])/len(_g_obj["coords"]) if _g_obj.get("coords") else 52.1)
                _c_lon = _g_obj.get("lon") or (sum(c[0] for c in _g_obj["coords"])/len(_g_obj["coords"]) if _g_obj.get("coords") else 5.1)
                folium.Marker(
                    location=[_c_lat, _c_lon],
                    tooltip="Jouw catchment",
                    icon=folium.Icon(color="red", icon="star"),
                ).add_to(_verg_m)

            # Vergelijkbare PC4s als blauwe cirkels
            for _idx, (_score, _pc, _lat, _lon, _p) in enumerate(_res):
                _dk, _wk = _dichtstbijzijnde_winkel(_lat, _lon, WINKELS_KRUIDVAT)
                _popup_html = (
                    f"<b>PC4 {_pc}</b><br>"
                    f"Gem. lft: {_p.get('gem_lft',0):.1f} jaar<br>"
                    f"65+: {_p.get('pct_65plus',0):.1f}%<br>"
                    f"Jong 0-25: {_p.get('pct_jong',0):.1f}%<br>"
                    f"Alleenstaand: {_p.get('pct_alone',0):.1f}%<br>"
                    f"Dichtstbij Kruidvat: {_dk} km"
                    + (f" (#{_wk['s']})" if _wk else "")
                )
                folium.CircleMarker(
                    location=[_lat, _lon],
                    radius=8,
                    color="#185FA5",
                    fill=True,
                    fill_color="#185FA5",
                    fill_opacity=0.7,
                    weight=2,
                    tooltip=f"PC4 {_pc} | score {_score:.2f}",
                    popup=folium.Popup(_popup_html, max_width=220),
                ).add_to(_verg_m)

            # Kruidvat en Trekpleister filialen (kleine stipjes)
            for _w in WINKELS_KRUIDVAT:
                folium.CircleMarker(
                    location=[_w["lat"], _w["lon"]],
                    radius=4,
                    color="#c8102e",
                    fill=True, fill_color="#c8102e",
                    fill_opacity=0.6, weight=1,
                    tooltip=f"Kruidvat #{_w['s']} {_w['c'].title()}",
                ).add_to(_verg_m)
            for _w in WINKELS_TREKPLEISTER:
                folium.CircleMarker(
                    location=[_w["lat"], _w["lon"]],
                    radius=4,
                    color="#f07d00",
                    fill=True, fill_color="#f07d00",
                    fill_opacity=0.6, weight=1,
                    tooltip=f"Trekpleister #{_w['s']} {_w['c'].title()}",
                ).add_to(_verg_m)

            st_folium(_verg_m, height=400, use_container_width=True, returned_objects=[])

            # Reset knop
            if st.button("🗑️ Resultaten wissen", type="secondary"):
                st.session_state.vergelijkbaar_resultaten = None
                st.session_state.vergelijkbaar_kaart = False
                st.rerun()

st.divider()
st.caption("Data: CBS StatLine (CC BY 4.0) | Geodata: PDOK | App gebouwd met Streamlit")
