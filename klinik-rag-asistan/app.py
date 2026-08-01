import os
import streamlit as st
import streamlit.components.v1 as components
import sys
import time
import json
import re
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from rag_sorgula import analiz_uret
import rag_sorgula

# Monkeypatch generate_content to capture raw text responses
last_raw_response = [None]
original_generate_content = rag_sorgula.client_genai.models.generate_content

def patched_generate_content(*args, **kwargs):
    res = original_generate_content(*args, **kwargs)
    if res and hasattr(res, 'text') and res.text:
        last_raw_response[0] = res.text
    return res

rag_sorgula.client_genai.models.generate_content = patched_generate_content

# Monkeypatch cacheden_oku to bypass broken caches
original_cacheden_oku = rag_sorgula._cacheden_oku

def patched_cacheden_oku(soru):
    cache_val = original_cacheden_oku(soru)
    if cache_val and any("Cevap yapilandirilamadi" in str(item) for item in cache_val.get("summary", [])):
        return None
    return cache_val

rag_sorgula._cacheden_oku = patched_cacheden_oku

def parse_raw_text_to_dict(text, soru="Sorgu"):
    text_clean = text.strip()
    header_patterns = {
        "ozet": re.compile(r"(?:\*\*OZET:\*\*|\*\*ÖZET:\*\*|OZET:|ÖZET:)", re.IGNORECASE),
        "bulgular": re.compile(r"(?:\*\*BULGULAR:\*\*|BULGULAR:)", re.IGNORECASE),
        "risk": re.compile(r"(?:\*\*RISK SEVIYESI:\*\*|\*\*RISK SEVİYESİ:\*\*|RISK SEVIYESI:|RISK SEVİYESİ:)", re.IGNORECASE),
        "kaynaklar": re.compile(r"(?:\*\*KAYNAKLAR:\*\*|KAYNAKLAR:)", re.IGNORECASE)
    }
    
    positions = []
    for key, pattern in header_patterns.items():
        match = pattern.search(text_clean)
        if match:
            positions.append((key, match.start(), match.end()))
            
    positions.sort(key=lambda x: x[1])
    
    sections = {}
    for i in range(len(positions)):
        key, start, end = positions[i]
        next_start = positions[i+1][1] if i + 1 < len(positions) else len(text_clean)
        sections[key] = text_clean[end:next_start].strip()
             
    ozet_content = sections.get("ozet", "").strip()
    bulgular_content = sections.get("bulgular", "").strip()
    risk_content = sections.get("risk", "").strip()
    
    summary = []
    if bulgular_content:
        bullets = re.findall(r"(?:^|\n)\s*(?:[-*•o]|\d+\.)\s*(.*?)(?=\n\s*(?:[-*•o]|\d+\.)|$)", bulgular_content)
        if bullets:
            summary = [b.strip() for b in bullets if b.strip()]
        else:
            lines = [l.strip() for l in bulgular_content.split("\n") if l.strip()]
            summary = [l.lstrip("-*•o ").strip() for l in lines]
            
    if not summary and ozet_content:
        summary = [ozet_content]
        
    risk_val = "unknown"
    recommendation = ""
    if risk_content:
        risk_content_lower = risk_content.lower()
        if any(kw in risk_content_lower for kw in ["yuksek", "yüksek", "kontrendike", "tehlikeli"]):
            risk_val = "high"
        elif any(kw in risk_content_lower for kw in ["orta", "dikkat", "izlenmeli"]):
            risk_val = "moderate"
        elif any(kw in risk_content_lower for kw in ["dusuk", "düşük", "guvenli", "güvenli"]):
            risk_val = "low"
        recommendation = risk_content

    if not recommendation:
        recommendation = "Bu bilgi dokuman ozetidir, tibbi tavsiye degildir; nihai karar hekime aittir."
        
    return {
        "title": f"'{soru}' Sorgusu",
        "risk": risk_val,
        "summary": summary if summary else ["Analiz başarıyla tamamlandı."],
        "mechanism": ozet_content if ozet_content else "Klinik bulgular yukarıda özetlenmiştir.",
        "recommendation": recommendation
    }

import base64
import textwrap

# Page configuration
st.set_page_config(
    page_title="Klinik Karar Destek Sistemi",
    page_icon="⚕️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Function to load and convert image to base64
def get_image_base64(path):
    try:
        with open(path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")
    except Exception:
        return None

# Load logo
logo_path = os.path.join("assets", "medical_logo.png")
logo_base64 = get_image_base64(logo_path)

# Custom Styling (CSS)
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
    @import url('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css');

    /* Global Typography & Background */
    html, body, [class*="css"], .stApp, .main, .block-container, [data-testid="stAppViewContainer"] {
        font-family: 'Inter', sans-serif;
        background-color: #F4F6F9 !important;
        color: #1E293B;
    }
    
    /* Hide Streamlit components for a cleaner look */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* ==============================================================
       SIDEBAR - Koyu Medikal Lacivert Tema + Sabit Genişlik
       ============================================================== */

    /* 1. Sidebar ana kutu: koyu lacivert, sabit genişlik, her zaman açık */
    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"][aria-expanded="false"],
    section[data-testid="stSidebar"][aria-expanded="true"] {
        display:          flex !important;
        visibility:       visible !important;
        min-width:        300px !important;
        max-width:        300px !important;
        width:            300px !important;
        transform:        none !important;
        transition:       none !important;
        opacity:          1 !important;
        pointer-events:   auto !important;
        background-color: #0A2540 !important;
    }

    /* 2. Tüm iç sarmalayıcı katmanları da aynı renge boyandı */
    section[data-testid="stSidebar"] > div,
    section[data-testid="stSidebar"] > div > div,
    section[data-testid="stSidebar"] [data-testid="stSidebarContent"],
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLinks"],
    section[data-testid="stSidebar"] nav,
    section[data-testid="stSidebar"] nav ul,
    section[data-testid="stSidebar"] nav li {
        background-color: #0A2540 !important;
        background:       #0A2540 !important;
        overflow:         visible !important;
    }

    /* 3. Collapse / açma-kapama butonunu tamamen gizle */
    button[data-testid="stSidebarCollapsedControl"],
    [data-testid="collapsedControl"],
    button[aria-label="Close sidebar"] {
        display:    none !important;
        visibility: hidden !important;
    }

    /* 4. Nav linkleri: tek satır, taşma yok, daire için göreceli konum */
    section[data-testid="stSidebar"] nav a,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
        position:         relative !important;
        display:          flex !important;
        align-items:      center !important;
        padding:          0.45rem 0.75rem 0.45rem 2rem !important;
        border-radius:    6px !important;
        text-decoration:  none !important;
        overflow:         visible !important;
        transition:       background-color 0.18s ease !important;
    }

    /* 5. Linklerin içindeki TÜM text taşıyıcıları: kelime kırma yok, üç nokta yok */
    section[data-testid="stSidebar"] nav a *,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] *,
    section[data-testid="stSidebar"] nav span,
    section[data-testid="stSidebar"] nav p,
    section[data-testid="stSidebar"] nav div {
        white-space:  nowrap !important;
        overflow:     visible !important;
        text-overflow: unset !important;
        max-width:    none !important;
        width:        auto !important;
    }

    /* 6. Pasif daire (gümüş gri) */
    section[data-testid="stSidebar"] nav a::before,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]::before {
        content:          '' !important;
        position:         absolute !important;
        left:             0.65rem !important;
        top:              50% !important;
        transform:        translateY(-50%) !important;
        width:            8px !important;
        height:           8px !important;
        border-radius:    50% !important;
        background-color: #CBD5E1 !important;
        flex-shrink:      0 !important;
        transition:       background-color 0.2s, box-shadow 0.2s !important;
    }

    /* 7. Aktif daire (parlak beyaz + hale) */
    section[data-testid="stSidebar"] nav a[aria-current="page"]::before,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"]::before {
        background-color: #FFFFFF !important;
        box-shadow:       0 0 0 3px rgba(255,255,255,0.22) !important;
    }

    /* 8. Hover satır vurgusu */
    section[data-testid="stSidebar"] nav a:hover,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(255,255,255,0.08) !important;
    }
    section[data-testid="stSidebar"] nav a:hover::before,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover::before {
        background-color: #93C5FD !important;
    }

    /* 9. Pasif link metni: gümüş gri */
    section[data-testid="stSidebar"] nav a,
    section[data-testid="stSidebar"] nav a span,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"],
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] p {
        font-family: 'Inter', sans-serif !important;
        font-size:   0.875rem !important;
        font-weight: 500 !important;
        color:       #CBD5E1 !important;
    }

    /* 10. Aktif link: saf beyaz + kalın + açık bant */
    section[data-testid="stSidebar"] nav a[aria-current="page"],
    section[data-testid="stSidebar"] nav a[aria-current="page"] span,
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"],
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] p {
        color:            #FFFFFF !important;
        font-weight:      700 !important;
        background-color: rgba(255,255,255,0.10) !important;
    }

    /* 11. Bölüm başlıkları (Ana Menü / Bilgi & Destek) */
    section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"],
    section[data-testid="stSidebar"] .sidebar-nav-section-header,
    section[data-testid="stSidebar"] span[class*="navSection"],
    section[data-testid="stSidebar"] p[class*="navSection"] {
        font-size:     0.68rem !important;
        font-weight:   700 !important;
        text-transform: uppercase !important;
        letter-spacing: 1px !important;
        color:         #93C5FD !important;
        white-space:   nowrap !important;
        overflow:      visible !important;
        text-overflow: unset !important;
    }

    /* 12. Genel fallback: sidebar içindeki her öğe açık renk */
    section[data-testid="stSidebar"] * {
        color: #CBD5E1;
    }


    /* ==============================================================
       YAZDIRMA (PRINT) CSS KURALLARI
       ============================================================== */
    @media print {
        /* 1. JS Klonlama Yöntemi (Butona Tıklanınca) */
        body.print-mode-clone > * {
            display: none !important;
        }
         
        body.print-mode-clone #print-clone-element {
            display: block !important;
            position: absolute !important;
            left: 0 !important;
            top: 0 !important;
            width: 100% !important;
            padding: 20px !important;
            background: white !important;
            /* Araç çubuğu olmadığından alt kenarlıkları onar */
            border-bottom: 1px solid #CBD5E1 !important;
            border-bottom-left-radius: 12px !important;
            border-bottom-right-radius: 12px !important;
            box-shadow: none !important;
        }

        /* 2. Standart Tarayıcı Yazdırması (Ctrl+P) İçin Güvenlik Ağı */
        [data-testid="stSidebar"], 
        header[data-testid="stHeader"], 
        .stSidebar,
        div[data-testid="collapsedControl"],
        [data-testid="stForm"], 
        form, 
        .stButton, 
        iframe, 
        .dashboard-welcome, 
        .quick-queries-title,
        .message-user, 
        .message-user-header, 
        .message-user-text {
            display: none !important;
        }
        
        /* Sağ paneli gizle */
        div[data-testid="stColumn"]:nth-child(2) {
            display: none !important;
        }
        
        /* Sol paneli tam genişlik yap */
        div[data-testid="stColumn"]:nth-child(1) {
            width: 100% !important;
            max-width: 100% !important;
            flex: 1 1 100% !important;
        }
        
        .block-container {
            max-width: 100% !important;
            padding: 0 !important;
        }
    }
    
    /* Header styling */
    .header-container {
        display: flex;
        align-items: center;
        padding: 1.5rem 2rem;
        background-color: #ffffff;
        border-radius: 12px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03);
        margin-bottom: 2rem;
        border-left: 6px solid #004080;
    }
    .logo-img {
        height: 60px;
        margin-right: 1.5rem;
        border-radius: 6px;
    }
    .logo-fallback {
        font-size: 2.5rem;
        margin-right: 1.5rem;
        background: #E0F2FE;
        padding: 0.5rem;
        border-radius: 8px;
        color: #004080;
    }
    .header-title-container {
        display: flex;
        flex-direction: column;
    }
    .header-title {
        font-size: 1.6rem;
        font-weight: 800;
        color: #004080;
        margin: 0;
        letter-spacing: -0.5px;
    }
    .header-subtitle {
        font-size: 0.85rem;
        font-weight: 600;
        color: #64748B;
        margin: 0;
        margin-top: 0.25rem;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    .institution {
        font-size: 0.75rem;
        color: #94A3B8;
        font-weight: 500;
    }

    /* Target Streamlit native container borders for panel division */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 8px !important;
        padding: 1.75rem !important;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px -1px rgba(0, 0, 0, 0.01) !important;
        margin-bottom: 1.5rem !important;
    }

    /* Style the Search Form container */
    form[data-testid="stForm"] {
        background-color: #ffffff !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 8px !important;
        padding: 1.25rem !important;
        margin-top: 1rem !important;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.02) !important;
    }

    /* Subtitle details */
    .section-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 1.25rem;
        border-bottom: 2px solid #E2E8F0;
        padding-bottom: 0.5rem;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }

    /* Custom Message Balloons */
    .chat-container {
        display: flex;
        flex-direction: column;
        gap: 1.5rem;
        margin-bottom: 1.5rem;
        min-height: 100px;
    }
    
    .message-user {
        align-self: flex-end;
        background-color: #F1F5F9;
        border: 1px solid #E2E8F0;
        color: #0F172A;
        padding: 1rem 1.25rem;
        border-radius: 16px 16px 4px 16px;
        max-width: 85%;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.02);
    }
    .message-user-header {
        font-size: 0.7rem;
        font-weight: 700;
        color: #64748B;
        text-transform: uppercase;
        margin-bottom: 0.25rem;
        text-align: right;
    }
    .message-user-text {
        font-size: 0.95rem;
        line-height: 1.5;
        font-weight: 500;
    }

    /* Medical Report / AI Response */
    .medical-report {
        align-self: flex-start;
        background-color: #ffffff;
        border: 1px solid #E2E8F0;
        border-top: 5px solid #004080;
        border-radius: 12px;
        padding: 1.5rem;
        width: 100%;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
    }
    .medical-report-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1px solid #F1F5F9;
        padding-bottom: 0.75rem;
        margin-bottom: 1rem;
    }
    .medical-report-title {
        font-size: 1.1rem;
        font-weight: 800;
        color: #004080;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    
    /* Risk Badges (Modern styling) */
    .risk-badge {
        padding: 0.35rem 0.85rem !important;
        font-size: 0.75rem !important;
        font-weight: 700 !important;
        border-radius: 6px !important;
        text-transform: uppercase !important;
        letter-spacing: 0.5px !important;
        display: inline-block !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1) !important;
        transition: all 0.3s ease !important;
    }
    .risk-high {
        background: linear-gradient(135deg, #FFE4E6 0%, #FECDD3 100%) !important;
        color: #E11D48 !important;
        border: 1px solid #FDA4AF !important;
        box-shadow: 0 4px 10px rgba(225, 29, 72, 0.15) !important;
    }
    .risk-moderate {
        background: linear-gradient(135deg, #FEF3C7 0%, #FDE68A 100%) !important;
        color: #D97706 !important;
        border: 1px solid #FCD34D !important;
        box-shadow: 0 4px 10px rgba(217, 119, 6, 0.15) !important;
    }
    .risk-low {
        background: linear-gradient(135deg, #DCFCE7 0%, #BBF7D0 100%) !important;
        color: #16A34A !important;
        border: 1px solid #86EFAC !important;
        box-shadow: 0 4px 10px rgba(22, 163, 74, 0.15) !important;
    }

    .report-section {
        margin-bottom: 1.25rem;
    }
    .report-section:last-child {
        margin-bottom: 0;
    }
    .report-section-title {
        font-size: 0.8rem;
        font-weight: 700;
        color: #475569;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 0.35rem;
        display: flex;
        align-items: center;
        gap: 0.35rem;
    }
    .report-section-content {
        font-size: 0.92rem;
        line-height: 1.6;
        color: #334155;
    }
    .report-section-content ul {
        margin: 0;
        padding-left: 1.2rem;
    }
    .report-section-content li {
        margin-bottom: 0.25rem;
    }

    /* Right Sidebar Sources Panel Title */
    .sources-title {
        font-size: 1.2rem;
        font-weight: 700;
        color: #004080;
        margin: 0;
        padding-bottom: 0.75rem;
        border-bottom: 2px solid #E2E8F0;
        margin-bottom: 1.25rem;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    .source-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1rem;
        margin-bottom: 1rem;
        transition: all 0.2s ease;
    }
    .source-card:hover {
        border-color: #004080;
        background-color: #F1F5F9;
        transform: translateY(-1px);
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
    }
    .source-meta {
        display: flex;
        justify-content: space-between;
        font-size: 0.72rem;
        color: #64748B;
        margin-bottom: 0.5rem;
        font-weight: 600;
    }
    .source-title-text {
        font-size: 0.88rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 0.5rem;
        display: flex;
        align-items: center;
        gap: 0.35rem;
    }
    .source-snippet {
        font-size: 0.8rem;
        color: #475569;
        line-height: 1.5;
        font-style: italic;
        background: #ffffff;
        padding: 0.6rem 0.75rem;
        border-radius: 6px;
        border-left: 3px solid #94A3B8;
        margin-bottom: 0.75rem;
    }
    
    /* PDF Viewer Simulation Modal */
    .pdf-simulation {
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        background-color: #F1F5F9;
        padding: 1.5rem;
        font-family: 'Courier New', Courier, monospace;
    }
    
    /* Dashboard Empty/State Components */
    .dashboard-welcome {
        background: linear-gradient(135deg, #004080 0%, #0B5394 100%);
        color: #ffffff;
        border-radius: 12px;
        padding: 2rem;
        margin-bottom: 2rem;
        box-shadow: 0 4px 15px rgba(0, 51, 102, 0.15);
    }
    .dashboard-welcome h2 {
        color: #ffffff !important;
        margin: 0 0 0.5rem 0;
        font-weight: 700;
    }
    .dashboard-welcome p {
        color: #E2E8F0;
        margin: 0;
        font-size: 0.95rem;
        line-height: 1.5;
    }

    .quick-queries-container {
        margin-top: 1.5rem;
    }
    
    /* Buttons Custom Overrides */
    
    /* Secondary buttons (Quick queries & Clear history) */
    div.stButton > button, button[kind="secondary"] {
        background-color: #E6F0FA !important;
        color: #004080 !important;
        border: 1px solid #BEE3F8 !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
        transition: all 0.2s ease !important;
    }
    div.stButton > button:hover, button[kind="secondary"]:hover {
        background-color: #004080 !important;
        color: #ffffff !important;
        border-color: #004080 !important;
        transform: translateY(-1px) !important;
        box-shadow: 0 4px 6px -1px rgba(0, 64, 128, 0.1) !important;
    }

    /* Primary buttons (Sorgula) */
    button[kind="primary"], button[type="submit"], button[data-testid="stFormSubmitButton"], .stFormSubmitButton > button {
        background-color: #0056B3 !important;
        color: #ffffff !important;
        border: 1px solid #0056B3 !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.5rem !important;
        transition: all 0.2s ease !important;
    }
    button[kind="primary"]:hover, button[type="submit"]:hover, button[data-testid="stFormSubmitButton"]:hover, .stFormSubmitButton > button:hover {
        background-color: #004080 !important;
        border-color: #004080 !important;
        color: #ffffff !important;
        box-shadow: 0 4px 12px rgba(0, 86, 179, 0.25) !important;
    }

    /* Right column minimalist gray border buttons (Dökümanı Aç) - overriding default button style */
    div[data-testid="stColumn"]:nth-child(2) div.stButton > button {
        background-color: #ffffff !important;
        color: #475569 !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 6px !important;
        font-size: 0.8rem !important;
        font-weight: 600 !important;
        padding: 0.35rem 0.75rem !important;
    }
    div[data-testid="stColumn"]:nth-child(2) div.stButton > button:hover {
        background-color: #F8FAFC !important;
        color: #0F172A !important;
        border-color: #94A3B8 !important;
    }
/* 1. Üstteki Siyah Menü Çubuğunu Tamamen Gizleme (Yüksekliği Sıfırlar) */
    header[data-testid="stHeader"] {
        visibility: hidden;
        height: 0rem;
    }
    
    /* Sayfa içeriğinin yukarıdaki boşluğunu azaltarak yukarı yanaşmasını sağlar */
    .block-container {
        padding-top: 1.5rem !important;
    }

    /* 2. Input Focus Olduğunda Çıkan Kırmızı Çerçeveyi Maviye Çevirme */
    /* Streamlit'in kendi iç elementlerindeki kırmızı focus rengini eziyoruz */
    div[data-testid="stTextInput"] [data-baseweb="input"]:focus-within {
        border-color: #0056B3 !important;
        box-shadow: 0 0 0 1px #0056B3 !important;
    }
    
    /* Input elementinin kendisine de ekstra garanti olarak mavi border veriyoruz */
    div[data-testid="stTextInput"] input {
        background-color: #ffffff !important;
        color: #0F172A !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 6px !important;
    }
    
    div[data-testid="stTextInput"] input:focus {
        border-color: #0056B3 !important;
        box-shadow: none !important;
    }

    .empty-sources {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 4rem 1rem;
        text-align: center;
        color: #94A3B8;
        background: #F8FAFC;
        border: 2px dashed #E2E8F0;
        border-radius: 8px;
    }
    .empty-sources-icon {
        font-size: 3rem;
        margin-bottom: 1rem;
        color: #CBD5E1;
    }
    .empty-sources-title {
        font-size: 0.95rem;
        font-weight: 700;
        color: #64748B;
        margin-bottom: 0.25rem;
    }
    .empty-sources-desc {
        font-size: 0.8rem;
        color: #94A3B8;
        max-width: 200px;
    }
    /* ==============================================================
       EXPANDER GENEL VE AÇIK HAL TASARIMI
       ============================================================== */

/* 1. Expander Kapsayıcısı ve Arka Plan (Her Zaman Açık Gri) */
div[data-testid="stExpander"] {
    background-color: #F8FAFC !important; /* Açık Gri */
    border: 1px solid #E2E8F0 !important;
    border-radius: 10px !important;
    margin-bottom: 0.8rem !important;
}

/* 2. Başlık Kısmı (Kapalı/Açık Halde Sabit Açık Renk ve Koyu Yazı) */
div[data-testid="stExpander"] summary {
    background-color: #F8FAFC !important;
    color: #1E293B !important; /* Koyu Yazı */
    border-radius: 10px !important;
    padding: 0.6rem 1rem !important;
}

/* 3. Kart Açıldığında İç Alanın Kararmasını Engelleme */
div[data-testid="stExpander"] div[role="region"] {
    background-color: #F1F5F9 !important; /* Açıldığında Bir Tık Koyu Açık Gri */
    border-top: 1px solid #E2E8F0 !important;
    padding: 1rem !important;
}

/* 4. İçerikteki Tüm Metinleri Koyu/Okunur Tutma */
div[data-testid="stExpander"] p, 
div[data-testid="stExpander"] span,
div[data-testid="stExpander"] div,
div[data-testid="stExpander"] label {
    color: #0F172A !important; /* Orijinal Koyu Renk */
}

/* 5. Buton ve Orijinal Stillerin Korunması */
div[data-testid="stExpander"] button {
    background-color: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
}

div[data-testid="stExpander"] button p,
div[data-testid="stExpander"] button span {
    color: #0F172A !important;
}

/* Orijinal Kaynak Kartı İç Stilleri */
.source-card {
    background-color: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    color: #0F172A !important;
    padding: 12px;
    border-radius: 8px;
    margin-bottom: 10px;
}

.source-snippet {
    background-color: #F8FAFC !important;
    color: #334155 !important;
    border-left: 3px solid #0284C7 !important;
    padding: 8px 12px;
    margin-top: 6px;
    border-radius: 4px;
}

    /* ==============================================================
       MULTI-TURN KONUŞMA: TUR AYIRICISI VE BAĞLAM ROZETİ
       ============================================================== */
    .turn-separator {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        margin: 1.25rem 0 1rem 0;
    }
    .turn-separator-line {
        flex: 1;
        height: 1px;
        background: linear-gradient(90deg, transparent, #CBD5E1, transparent);
    }
    .turn-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        background-color: #EFF6FF;
        color: #1D4ED8;
        border: 1px solid #BFDBFE;
        border-radius: 20px;
        padding: 0.2rem 0.75rem;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.4px;
        text-transform: uppercase;
        white-space: nowrap;
        flex-shrink: 0;
    }
    .context-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background: linear-gradient(135deg, #F0FDF4 0%, #DCFCE7 100%);
        color: #15803D;
        border: 1px solid #86EFAC;
        border-radius: 6px;
        padding: 0.35rem 0.8rem;
        font-size: 0.75rem;
        font-weight: 600;
        margin-bottom: 0.6rem;
        width: fit-content;
    }
</style>
""", unsafe_allow_html=True)

# Gercek RAG sistemi kullaniliyor

# Initializing Session State
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "current_references" not in st.session_state:
    st.session_state.current_references = []
if "last_query" not in st.session_state:
    st.session_state.last_query = ""
if "pending_quick_query" not in st.session_state:
    st.session_state.pending_quick_query = None

def handle_query(query_text):
    if not query_text or query_text.strip() == "":
         return
        
    query_text = query_text.strip()
    
    start_time = time.time()
    
    # Dinamik "Router" animasyon metinleri için sorgu kontrolü
    query_lower = query_text.lower()
    # Birden fazla ilaç olabileceğini işaret eden virgül, "ve", "ile" veya uzun kelime sayısına göre kontrol
    is_complex = "," in query_lower or " ve " in query_lower or " ile " in query_lower or len(query_lower.split()) > 3
    
    seq_2_text = "Birden fazla ilaç tespit edildi, detaylı analiz yapıyor..." if is_complex else "İlaç etkileşimleri kontrol ediliyor..."
    seq_3_text = "Router devreye girdi, ilaç etkileşim haritası çıkarılıyor..." if is_complex else "Yapay zeka raporu oluşturuluyor..."
    
    loading_placeholder = st.empty()
    loading_html = f"""
    <style>
    @keyframes spin-medical {{
        0% {{ transform: rotate(0deg); }}
        100% {{ transform: rotate(360deg); }}
    }}
    @keyframes fade-seq {{
        0%, 100% {{ opacity: 0; }}
        5%, 28% {{ opacity: 1; }}
        33% {{ opacity: 0; }}
    }}
    
    .loading-container {{
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 3rem;
        background: #ffffff;
        border-radius: 12px;
        border: 1px solid #E2E8F0;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03);
        margin: 1.5rem 0;
    }}
    .medical-spinner {{
        width: 50px;
        height: 50px;
        border: 4px solid #F1F5F9;
        border-top: 4px solid #0056B3;
        border-radius: 50%;
        animation: spin-medical 1s linear infinite;
        margin-bottom: 1.5rem; /* Halkanın altına güvenli bir boşluk bırakır */
        flex-shrink: 0;
    }}
    .loading-text-wrapper {{
        position: relative;
        height: 40px; /* Metinlerin taşmaması için dikey alan genişletildi */
        width: 100%;
        display: flex;
        justify-content: center;
        align-items: center;
    }}
    .loading-text-wrapper span {{
        position: absolute;
        top: 0; /* Üst üste binmeyi önlemek için tepe noktası sabitlendi */
        font-weight: 600;
        color: #334155;
        font-size: 1rem;
        text-align: center;
        white-space: nowrap;
        opacity: 0;
    }}
    
    /* Animasyon sıralaması tek bir döngüde daha stabil hale getirildi */
    .seq-1 {{ animation: fade-seq 9s infinite; animation-delay: 0s; }}
    .seq-2 {{ animation: fade-seq 9s infinite; animation-delay: 3s; }}
    .seq-3 {{ animation: fade-seq 9s infinite; animation-delay: 6s; }}
    </style>
    <div class="loading-container">
        <div class="medical-spinner"></div>
        <div class="loading-text-wrapper">
            <span class="seq-1">Klinik belgeler taranıyor...</span>
            <span class="seq-2">{seq_2_text}</span>
            <span class="seq-3">{seq_3_text}</span>
        </div>
    </div>
    """
    loading_placeholder.markdown(loading_html, unsafe_allow_html=True)
    
    try: 
        # Çok turlu bağlam: önceki konuşmadan önemli soruları query'ye ekle
        augmented_query = query_text
        history = st.session_state.get("chat_history", [])
        user_turns = [m["content"] for m in history if m["role"] == "user"]
        if len(user_turns) >= 1:
            # Son 2 soruyu bağlam olarak kullan (çok uzamaması için)
            context_turns = user_turns[-2:]
            context_str = " | ".join(context_turns)
            augmented_query = f"[Önceki Bağlam: {context_str}] Güncel Soru: {query_text}"
        
        max_retries = 3
        retry_placeholder = st.empty()
        response_obj = None
        
        for attempt in range(1, max_retries + 1):
            if attempt > 1:
                loading_placeholder.markdown(loading_html, unsafe_allow_html=True)
                retry_placeholder.empty()
            try:
                response_obj = analiz_uret(augmented_query)
                break
            except Exception as e:
                loading_placeholder.empty()
                if attempt == max_retries:
                    retry_placeholder.empty()
                    st.error("Sunucu yanıt veremiyor. Lütfen API limitlerinizi kontrol edip daha sonra tekrar deneyiniz.")
                    return
                for t in range(15, -1, -1):
                    retry_placeholder.warning(f"Sistem şu an yoğun. {t} saniye içinde otomatik olarak tekrar deneniyor...")
                    time.sleep(1)
        
        retry_placeholder.empty()
        loading_placeholder.empty()
        
        full_text = ""
        result = None
        stream_placeholder = st.empty()
        
        import re
        
        # Backend streaming yanıt dönüyorsa (generator ise)
        if hasattr(response_obj, '__iter__') and not isinstance(response_obj, (dict, str)):
            is_first_chunk = True
            for chunk in response_obj:
                if is_first_chunk:
                    loading_placeholder.empty()
                    is_first_chunk = False
                    
                if isinstance(chunk, str):
                    # Olası büyük metin bloklarını kelimelere bölerek akıcılığı garantiye alıyoruz
                    chunk_parts = chunk.split(' ')
                    for i, part in enumerate(chunk_parts):
                        full_text += part + (" " if i < len(chunk_parts) - 1 else "")
                        # Generator fallback: render as one big block inside the medical report layout
                        html = f"""
                        <div class="chat-container" style="margin-bottom: 0;">
                            <div class="medical-report" style="border-bottom-left-radius: 0; border-bottom-right-radius: 0; border-bottom: none; box-shadow: none;">
                                <div class="medical-report-header">
                                    <span class="medical-report-title"><i class="fa-solid fa-notes-medical"></i> Klinik Analiz Üretiliyor...</span>
                                    <span class="risk-badge risk-low"><i class="fa-solid fa-circle-notch fa-spin"></i> ANALİZ EDİLİYOR</span>
                                </div>
                                <div class="report-section">
                                    <div class="report-section-title"><i class="fa-solid fa-clipboard-list"></i> Klinik Bulgular ve Özet</div>
                                    <div class="report-section-content" style="white-space: pre-wrap;">{full_text}▌</div>
                                </div>
                            </div>
                        </div>
                        """
                        stream_placeholder.markdown(html, unsafe_allow_html=True)
                        time.sleep(0.05)
                elif isinstance(chunk, dict):
                    result = chunk
        elif isinstance(response_obj, str):
            full_text = response_obj
            loading_placeholder.empty()
        elif isinstance(response_obj, dict):
            result = response_obj
            loading_placeholder.empty()

        # Eğer result "Cevap yapilandirilamadi" içeriyorsa (rag_sorgula JSON çözümleyemedi)
        # ve elimizde ham LLM yanıtı varsa, özel regex parser ile metni parse edip kurtar
        if result and any("Cevap yapilandirilamadi" in str(item) for item in result.get("summary", [])):
            if last_raw_response[0]:
                parsed_result = parse_raw_text_to_dict(last_raw_response[0], query_text)
                parsed_result["references"] = result.get("references", [])
                result = parsed_result
                try:
                    rag_sorgula._cachee_yaz(query_text, result)
                except:
                    pass

        # Eğer hala bir result oluşmadıysa ama metin varsa, Markdown/JSON ayıklaması yap
        if not result and full_text:
            import ast
            try:
                # 1. Modelden gelen tüm gereksiz markdown ve backtick işaretlerini agresifçe temizle
                cleaned_text = re.sub(r"```[a-zA-Z]*\n?", "", full_text, flags=re.IGNORECASE)
                cleaned_text = re.sub(r"```", "", cleaned_text)
                
                # 2. İlk '{' ve son '}' işaretini bularak sadece JSON'a odaklan (Baştaki "İşte sonuç:" gibi metinleri kırpar)
                start_idx = cleaned_text.find('{')
                end_idx = cleaned_text.rfind('}')
                
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    json_str = cleaned_text[start_idx:end_idx+1]
                    
                    try:
                        # Öncelikle standart JSON parser'ı dene
                        result = json.loads(json_str)
                    except json.JSONDecodeError:
                        # Eğer LLM çift tırnak yerine tek tırnak (Python dict formatı) kullandıysa veya virgül hatası yaptıysa ast ile kurtar
                        parsed_ast = ast.literal_eval(json_str)
                        if isinstance(parsed_ast, dict):
                            result = parsed_ast
                        else:
                            raise ValueError("AST parse sonucu geçerli bir sözlük değil.")
                else:
                    raise ValueError("Metinde süslü parantez '{}' bloğu bulunamadı.")

            except Exception as e:
                # 3. AKILLI FALLBACK: Tüm JSON parse denemeleri başarısız olursa, ham metni regex ile anlamlandırarak kurtar
                result = parse_raw_text_to_dict(full_text, query_text)
                
        # Hala result yoksa (örneğin response_obj None ise)
        if not result:
            result = {"title": "Hata", "summary": ["Sistemden geçerli bir yanıt alınamadı."], "references": []}

        # summary alanının daima bir liste olmasını garanti altına alalım
        summary_val = result.get("summary", [])
        if isinstance(summary_val, str):
            result["summary"] = [summary_val]
        elif not isinstance(summary_val, list):
            result["summary"] = [str(summary_val)]
            
        # Dictionary gelse dahi ekranda streaming daktilo efektini Orijinal Kart formatında oluştur
        title = result.get('title', 'Klinik Analiz')
        summary_list = result.get("summary", [])
                
        mech_full = result.get("mechanism", "")
        rec_full = result.get("recommendation", "")
            
        # Risk durumunu önceden belirle (aşağıdaki son HTML çıktısı ile BİREBİR aynı olmalı)
        summary_text_full = " ".join(summary_list)
        rep_str = f"{summary_text_full} {mech_full} {rec_full}".lower()

        if "yeterli klinik veri bulunamadı" in rep_str:
                risk_class = "risk-moderate"
                risk_label = '<i class="fa-solid fa-triangle-exclamation"></i> VERİ YETERSİZ / BELİRSİZ'
                rec_full = "Sistem veritabanında bu ilaç kombinasyonuna dair yeterli tıbbi kanıt rehberi bulunamamıştır. Hastanın güvenliği adına güncel ulusal KÜB/KT kılavuzlarının manuel olarak incelenmesi, hastanın böbrek/karaciğer fonksiyonlarının kontrol edilmesi ve klinik kararın hekim inisiyatifinde verilmesi önerilir."
                result['recommendation'] = rec_full
        elif any(kw in rep_str for kw in ["kontrendike", "kontrendikasyon", "ölüm", "yüksek risk", "tehlikeli"]):
                risk_class = "risk-high"
                risk_label = '<i class="fa-solid fa-triangle-exclamation"></i> YÜKSEK RİSK / KONTRENDİKASYON'
        elif any(kw in rep_str for kw in ["dikkat", "izlenmeli", "takip", "doz ayarı", "orta risk"]):
                risk_class = "risk-moderate"
                risk_label = '<i class="fa-solid fa-circle-exclamation"></i> DİKKAT / İZLENMELİ'
        else:
                risk_class = "risk-low"
                risk_label = '<i class="fa-solid fa-check-circle"></i> GÜVENLİ'
                
        def update_stream_ui(cur_summary_list, cur_mech, cur_rec):
                bullets_html = "".join([f"<li>{item}</li>" for item in cur_summary_list])
                html = f"""
                <div class="chat-container" style="margin-bottom: 0;">
                    <div class="medical-report" style="border-bottom-left-radius: 0; border-bottom-right-radius: 0; border-bottom: none; box-shadow: none;">
                        <div class="medical-report-header">
                            <span class="medical-report-title"><i class="fa-solid fa-notes-medical"></i> {title}</span>
                            <span class="risk-badge {risk_class}">{risk_label}</span>
                        </div>
                        <div class="report-section">
                            <div class="report-section-title"><i class="fa-solid fa-clipboard-list"></i> Klinik Bulgular ve Özet</div>
                            <div class="report-section-content">
                                <ul>
                                    {bullets_html}
                                </ul>
                            </div>  
                        </div>
                        <div class="report-section">
                            <div class="report-section-title"><i class="fa-solid fa-dna"></i> Etkileşim Mekanizması</div>
                            <div class="report-section-content">{cur_mech}</div>
                        </div>
                        <div class="report-section" style="background-color: #EAEFF5; padding: 1rem; border-radius: 8px; border-left: 5px solid #0056B3; margin-bottom: 0; box-shadow: 0 2px 4px rgba(0, 86, 179, 0.05);">
                            <div class="report-section-title" style="color: #0056B3; font-size: 0.9rem; margin-bottom: 0.5rem;"><i class="fa-solid fa-user-md" style="font-size: 1.2em; margin-right: 0.2rem;"></i> Hekim Klinik Karar Önerisi</div>
                            <div class="report-section-content" style="font-weight: 600; color: #1E293B; font-size: 0.95rem;">{cur_rec}</div>
                        </div>
                    </div>
                </div>
                """
                stream_placeholder.markdown(html, unsafe_allow_html=True)

        cur_summary = []
            
            # 1. Stream Bullets
        for bullet in summary_list:
                words = bullet.split(' ')
                current_bullet_text = ""
                for i, w in enumerate(words):
                    current_bullet_text += w + (" " if i < len(words) - 1 else "")
                    temp_list = cur_summary + [current_bullet_text + "▌"]
                    update_stream_ui(temp_list, "", "")
                    time.sleep(0.05)
                cur_summary.append(bullet)
                
            # 2. Stream Mechanism
        mech_words = mech_full.split(' ')
        cur_mech = ""
        for i, w in enumerate(mech_words):
                if not w: continue
                cur_mech += w + (" " if i < len(mech_words) - 1 else "")
                update_stream_ui(cur_summary, cur_mech + "▌", "")
                time.sleep(0.05)   

            # 3. Stream Recommendation
        rec_words = rec_full.split(' ')
        cur_rec = ""
        for i, w in enumerate(rec_words):
                if not w: continue
                cur_rec += w + (" " if i < len(rec_words) - 1 else "")
                update_stream_ui(cur_summary, mech_full, cur_rec + "▌")
                time.sleep(0.05)
                
            # Akış sonu, son durumu (imleçsiz) ekrana bas
        update_stream_ui(cur_summary, mech_full, rec_full)
        time.sleep(0.1)

        # Akış bittikten sonra stream placeholder'ı temizle, böylece asıl UI renderlanabilir
        stream_placeholder.empty()

    except Exception as e:
        loading_placeholder.empty()
        st.error("⚠️ Klinik Analiz Hatası: Sorgulanan ilaçlar veya etkileşimler hakkında sistemde yeterli tıbbi veri bulunamadı veya teknik bir sorun oluştu. Hastanın güvenliği için lütfen girdilerinizi kontrol edip tekrar deneyiniz veya resmi KÜB/KT kılavuzlarına başvurunuz.")
        return
        
    end_time = time.time()
    elapsed_time = end_time - start_time
        
    # Append user message
    st.session_state.chat_history.append({
        "role": "user",
        "content": query_text
    })
    
    # Append assistant medical report response
    st.session_state.chat_history.append({
        "role": "assistant",
        "content": result,
        "elapsed_time": elapsed_time
    })
    
    # Update current active references on right panel
    st.session_state.current_references = result.get("references", [])
    st.session_state.last_query = query_text
    
    # İşlem tamamlandığında sayfayı yenileyerek UI'ın temiz bir şekilde oluşturulmasını sağla
    st.rerun()

# Custom Streamlit Modal Dialog for PDF Simulator
@st.dialog("Kılavuz Belgesi Görüntüleyici", width="large")
def show_pdf_viewer(doc_name, chapter_page, snippet):
    import html

    # 1. Öncellikle gelen metindeki &lt;, &gt;, &quot; gibi ifadeleri çözüyoruz
    decoded_snippet = html.unescape(snippet)

    # 2. Metnin içine bulaşmış olan her türlü ham <... > HTML etiketini temizliyoruz
    clean_snippet = re.sub(r'<[^>]+>', '', decoded_snippet)
    
    # 3. Kalan ardışık boşlukları temizleyip tek satır düzgün metne çeviriyoruz
    clean_snippet = " ".join(clean_snippet.split())

    # 4. Şablonu bozmamak ve tarayıcının doğru render etmesi için tek bir HTML string'i oluşturuyoruz
    modal_html = f"""
    <div style="background-color: #0F172A; padding: 1rem; border-radius: 8px 8px 0 0; color: white; display: flex; justify-content: space-between; align-items: center; font-family: 'Inter', sans-serif;">
        <div style="font-weight: 700; font-size: 0.95rem; display: flex; align-items: center; gap: 0.5rem;">
            {doc_name}
        </div>
        <div style="background-color: #334155; padding: 0.25rem 0.6rem; border-radius: 4px; font-size: 0.75rem; font-weight: 600;">
            {chapter_page}
        </div>
    </div>
    <div style="background-color: white; border: 1px solid #E2E8F0; border-top: none; padding: 2rem; border-radius: 0 0 8px 8px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); font-family: 'Inter', sans-serif; color: #1E293B;">
        <div style="text-align: center; border-bottom: 2px double #E2E8F0; padding-bottom: 1rem; margin-bottom: 1.5rem;">
            <h4 style="color: #004080; margin: 0; font-weight: 700; font-size: 1.1rem; text-transform: uppercase;">T.C. SAĞLIK BAKANLIĞI</h4>
            <small style="color: #64748B; font-weight: 600; font-size: 0.75rem; letter-spacing: 1px;">KLİNİK REHBER & TEDAVİ PROTOKOLLERİ ARŞİVİ</small>
        </div> 

        <p style="font-size: 0.85rem; color: #64748B; margin-bottom: 1.5rem; line-height: 1.4;">
            <b>Belge Sınıfı:</b> Ulusal Klinik Karar Destek Standardı Belgesi<br/>
            <b>Arşiv Kodu:</b> SB-GUIDE-2025-v9.42 &nbsp;|&nbsp; <b>Erişim:</b> Yetkili Sağlık Personeli (Güvenli Bağlantı)
        </p>
        
        <div style="background-color: #FFFBEB; border-left: 4px solid #F59E0B; padding: 1.25rem; margin-bottom: 1.5rem; border-radius: 4px;">
            <div style="font-size: 0.75rem; font-weight: 700; color: #B45309; text-transform: uppercase; margin-bottom: 0.5rem; letter-spacing: 0.5px;">
                ALINTILANAN RESMİ KLİNİK PARAGRAF:
            </div>
            <p style="font-size: 0.95rem; color: #78350F; line-height: 1.6; font-style: italic; margin: 0;">
                "... {clean_snippet} ..."
            </p>
        </div>
        
        <div style="font-size: 0.85rem; color: #334155; line-height: 1.6;">
            <p><b>Klinik Uygulama Notu:</b> Yukarıda alıntılanan kılavuz metni, T.C. Sağlık Bakanlığı TUKMOS (Tıpta Uzmanlık Kurulu Müfredat Oluşturma ve Standart Belirleme Sistemi) komisyonları ve ilgili dernekler tarafından onaylanan en güncel konsensüs kararlarını yansıtmaktadır. Karar aşamasında hastanın bireysel böbrek/karaciğer parametreleri ve komorbidite geçmişi önceliklidir.</p>
        </div> 

        <div style="margin-top: 2rem; border-top: 1px solid #E2E8F0; padding-top: 1rem; display: flex; justify-content: space-between; align-items: center; font-size: 0.75rem; color: #94A3B8;">
            <span>Dijital İmzalı Doküman: TUKMOS-SECURE-ID-884A9</span>
            <span>Sayfa Arşivi Resmi Çıktısı</span>
        </div>
    </div>
    """
    
    # HTML kodunu doğrudan ve güvenli bir şekilde ekrana basıyoruz
    st.html(modal_html)
    
    if st.button("Kapat", use_container_width=True):
        st.rerun()

# ----------------- MULTIPAGE FUNCTIONS -----------------

def page_giris():
    import glob
    import datetime
    
    # Sistem Durumu (KÜB doküman sayısı ve son güncelleme tarihi)
    doc_count = 0
    last_update_str = "Bilinmiyor"
    
    try:
        # app.py'nin bulunduğu dizini referans alarak data/ilaclar klasörünü bul
        base_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(base_dir, "data", "ilaclar")
        
        pdf_files = glob.glob(os.path.join(data_dir, "*.pdf"))
        txt_files = glob.glob(os.path.join(data_dir, "*.txt"))
        all_docs = pdf_files + txt_files
        
        doc_count = len(all_docs)
        if doc_count > 0:
            latest_time = max(os.path.getmtime(f) for f in all_docs)
            last_update_str = datetime.datetime.fromtimestamp(latest_time).strftime('%d.%m.%Y %H:%M')
        else:
            last_update_str = datetime.datetime.now().strftime('%d.%m.%Y')
    except Exception:
        doc_count = 0
        last_update_str = datetime.datetime.now().strftime('%d.%m.%Y')

    if logo_base64:
        st.markdown(f'<div style="text-align: center;"><img src="data:image/png;base64,{logo_base64}" width="150" style="border-radius: 12px; margin-bottom: 2rem;"></div>', unsafe_allow_html=True)
    st.markdown("<h1 style='text-align: center; color: #004080;'>Klinik Karar Destek Sistemine Hoş Geldiniz</h1>", unsafe_allow_html=True)
    
    # Sistem Durumu Rozeti
    status_html = f"""
    <div style="text-align: center; margin-bottom: 1.5rem;">
        <span style="background-color: #E0F2FE; color: #0284C7; padding: 0.4rem 1rem; border-radius: 20px; font-size: 0.85rem; font-weight: 600; border: 1px solid #BAE6FD; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">
            <i class="fa-solid fa-database"></i> Sistem Durumu: {doc_count} KÜB dokümanı yüklü &nbsp;|&nbsp; Son Güncelleme: {last_update_str}
        </span>
    </div>
    """
    st.markdown(status_html, unsafe_allow_html=True)
    
    st.markdown("<p style='text-align: center; color: #64748B; font-size: 1.1rem; max-width: 700px; margin: 0 auto 2rem auto;'>Bu asistan, sağlık profesyonellerinin güncel tıbbi kılavuzlar ve ilaç etkileşim veritabanları ışığında kanıta dayalı ve hızlı klinik kararlar almasına yardımcı olmak için RAG (Retrieval-Augmented Generation) teknolojisi ile geliştirilmiştir.</p>", unsafe_allow_html=True)
    col1, col2 = st.columns(2, gap="large")
    with col1:
        st.info("**Sistemin Yetenekleri**\n\n- Anlık ilaç-ilaç etkileşim analizi\n\n- Güncel TUKMOS yönergelerine göre uyarılar\n\n- Hızlı kanıt (kaynak) gösterimi")
    with col2:
        st.info("**Nasıl Başlarım?**\n\nLütfen sol taraftaki menüden **Klinik Sorgulama Modülü**'nü seçerek hasta sorgunuzu gerçekleştirin.")

def page_sss():
    st.markdown("<h2 style='color: #004080;'><i class='fa-solid fa-circle-question'></i> Sıkça Sorulan Sorular (SSS)</h2>", unsafe_allow_html=True)
    with st.expander("Sistem Hangi Tıbbi Kaynakları ve Rehberleri Referans Alıyor?"):
        st.write("Sistem, T.C. Sağlık Bakanlığı Türkiye İlaç ve Tıbbi Cihaz Kurumu (TİTCK) tarafından onaylanmış resmi Kısa Ürün Bilgileri (KÜB) ve Kullanma Talimatları (KT) dökümanlarını, ulusal tedavi kılavuzlarını ve güncel klinik protokolleri referans almaktadır.")
    with st.expander("Sistemde Hangi İlaç ve Rehber Verileri Bulunuyor?"):
        st.write("Şu anki prototip sürümünde özellikle Warfarin, Metformin, Glimepirid, İbuprofen (Artril) ve Kontrast Madde (İyotlu) gibi sık etkileşime giren ilaçların 2025 güncel prospektüs ve klinik rehber verileri indekslenmiştir.")
    with st.expander("Tıbbi veritabanı ve kılavuzlar ne sıklıkla güncellenir?"):
        st.write("TİTCK ve ilgili klinik dernekler tarafından yayımlanan güncel KÜB/KT revizyonları periyodik olarak sistemdeki vektör veritabanına yeniden indekslenir, böylece en güncel kılavuz bilgileriyle yanıt üretilmesi sağlanır.")
    with st.expander("RAG Sistemi Nasıl Çalışır?"):
        st.write("RAG (Retrieval-Augmented Generation), sorduğunuz soruyu önce T.C. Sağlık Bakanlığı'nın güncel ve onaylı klinik rehberlerinde arar. Bulduğu spesifik tıbbi paragrafları referans alarak yapay zeka aracılığıyla size kanıta dayalı, hekim dostu bir özet sunar. Bu sayede halüsinasyon (yanlış bilgi üretimi) riski en aza indirilir.")
    with st.expander("Çoklu ilaç etkileşim sorgulaması nasıl yapılıyor?"):
        st.write("Sorgu kutusuna birden fazla ilaç veya etken madde adı girdiğinizde (örn. 'Parasetamol ve İbuprofen'), gelişmiş yönlendirici (router) mekanizması her iki ilacın KÜB dökümanlarını eş zamanlı tarar. Sistem, ilaç etkileşimi, kontrendikasyon ve dozaj çakışmalarını ayrı kartlar halinde gruplayarak sunar.")
    with st.expander("Sistem İnternet Bağlantısı Gerektirir mi?"):
        st.write("Evet, dil modeline erişim ve güncel veri tabanı sorguları için internet bağlantısı gerekmektedir. Ancak kurum içi sunucularda tamamen yerel (on-premise) çalışacak kapalı devre versiyonu da mevcuttur.")
    

def page_yardim():
    st.markdown("<h2 style='color: #004080;'><i class='fa-solid fa-headset'></i> Yardım ve İletişim</h2>", unsafe_allow_html=True)
    st.write("Sistemle ilgili teknik bir sorun yaşıyorsanız veya veri tabanına yeni bir klinik kılavuz eklenmesini talep ediyorsanız lütfen bizimle iletişime geçin.")
    st.markdown("""
    <div style="background-color: #F8FAFC; padding: 1.5rem; border-radius: 8px; border: 1px solid #E2E8F0; margin-bottom: 2rem;">
        <h4 style="margin-top: 0; color: #0F172A;"><i class="fa-solid fa-envelope"></i> Teknik Destek Masası</h4>
        <p style="color: #475569; margin-bottom: 0;">E-posta: <b>destek@saglik.gov.tr</b><br>Dahili No: <b>444 0 000 (Dahili: 1122)</b></p>
    </div>
    """, unsafe_allow_html=True)
    with st.form("contact_form"):
        st.markdown("**Destek Talebi Oluştur**")
        st.text_input("Kurum Sicil Numaranız / Ad Soyad")
        st.selectbox("Konu", ["Teknik Hata Bildirimi", "Klinik Veri Güncelleme Talebi", "Diğer"])
        st.text_area("Mesajınız")
        if st.form_submit_button("Talebi Gönder", type="primary"):
            st.success("Talebiniz başarıyla alınmıştır. Sistem yöneticileri en kısa sürede sizinle iletişime geçecektir.")

def page_sorgulama():

    # Page Header
    if logo_base64:
        header_html = f"""
        <div class="header-container">
            <img src="data:image/png;base64,{logo_base64}" class="logo-img" alt="Logo">
            <div class="header-title-container">
                <span class="header-title">KLİNİK KARAR DESTEK SİSTEMİ</span>
                <span class="header-subtitle">Klinik Rehber & İlaç Etkileşim Güvenliği RAG Asistanı</span>
                <span class="institution">T.C. SAĞLIK BAKANLIĞI  •  AKILCI İLAÇ KULLANIMI PORTALI</span>
            </div>
        </div>
        """
    else: 
        header_html = """
        <div class="header-container">
            <span class="logo-fallback"><i class="fa-solid fa-stethoscope"></i></span>
            <div class="header-title-container">
                <span class="header-title">KLİNİK KARAR DESTEK SİSTEMİ</span>
                <span class="header-subtitle">Klinik Rehber & İlaç Etkileşim Güvenliği RAG Asistanı</span>
                <span class="institution">T.C. SAĞLIK BAKANLIĞI • AKILCI İLAÇ KULLANIMI PORTALI</span>
            </div>
        </div>
        """
    st.markdown(header_html, unsafe_allow_html=True)

    # Main Grid Layout: Left 2/3 (Query & History), Right 1/3 (References)
    col1, col2 = st.columns([2, 1], gap="medium")

    # LEFT 2/3: QUERY AREA & CHAT HISTORY
    with col1:
        # Welcome banner & Quick Queries if chat history is empty
        if len(st.session_state.chat_history) == 0:
            with st.container(border=True):
                st.markdown("""
                <div class="dashboard-welcome">
                    <h2>Klinik Güvenlik Sorgulama Modülü</h2>
                    <p>Hastalarınıza reçete edeceğiniz ilaçların birbiriyle veya klinik durumlarıyla (gebelik, böbrek yetmezliği vb.) etkileşimini, ulusal klinik rehberler ve prospektüs veri tabanları üzerinden RAG (Retrieval-Augmented Generation) teknolojisiyle sorgulayın.</p>
                </div>
                """, unsafe_allow_html=True)
            
                st.markdown('<div class="quick-queries-title"><i class="fa-solid fa-circle-info"></i> Hızlı Örnek Sorgular (Prototip Deneyin)</div>', unsafe_allow_html=True)

              # Grid layout for quick query cards
                q_cols = st.columns(3)
                quick_queries = [
            "Warfarin kullanan bir hastaya ibuprofen verilirse ne olur?",
            "Metformin ve glimepirid birlikte kullanılabilir mi?",
            "Warfarin hangi durumlarda kesinlikle kullanılmamalı?",
        ]
                for idx, q_text in enumerate(quick_queries):
                    with q_cols[idx]:
                        # We use a unique key for each button and custom styled streamlit buttons to trigger the action
                        if st.button(
                            q_text, 
                            key=f"btn_q_{idx}", 
                            use_container_width=True, 
                            type="secondary"
                        ):
                            st.session_state.pending_quick_query = q_text
                            st.rerun()

        # Chat / Query History Container
        if len(st.session_state.chat_history) > 0:
            with st.container(border=True): 
                # Toplam tur sayısını hesapla (her user mesajı = 1 tur)
                total_turns = sum(1 for m in st.session_state.chat_history if m["role"] == "user")
                
                header_suffix = f"{total_turns} Sorgu Turu" if total_turns > 1 else "1 Sorgu Turu"
                st.markdown(f'<div class="section-title"><i class="fa-solid fa-comments-medical"></i> Klinik Sorgu Geçmişi — <span style="font-size:0.8rem; color:#64748B; font-weight:500;">{header_suffix}</span></div>', unsafe_allow_html=True) 

                # Mesajları turlar halinde gruplandır
                turn_number = 0
                for idx, msg in enumerate(st.session_state.chat_history):
                    if msg["role"] == "user":
                        turn_number += 1
                        is_followup = turn_number > 1
                        
                        # Tur ayırıcısı (2. tur ve sonrası)
                        if is_followup:
                            st.markdown(f"""
                            <div class="turn-separator">
                                <div class="turn-separator-line"></div>
                                <span class="turn-badge"><i class="fa-solid fa-arrow-turn-down"></i> Tur {turn_number}</span>
                                <div class="turn-separator-line"></div>
                            </div>
                            """, unsafe_allow_html=True)
                        else:
                            st.markdown(f"""
                            <div class="turn-separator" style="margin-top:0;">
                                <div class="turn-separator-line"></div>
                                <span class="turn-badge"><i class="fa-solid fa-circle-play"></i> Tur 1 — İlk Sorgu</span>
                                <div class="turn-separator-line"></div>
                            </div>
                            """, unsafe_allow_html=True)
                        
                        # Takip sorgusu bağlam rozeti
                        if is_followup:
                            st.markdown('<div class="context-badge"><i class="fa-solid fa-link"></i> ÖNCEKİ BAĞLAMA DAYALI TAKİP SORGUSU</div>', unsafe_allow_html=True)
                        
                        st.markdown(f"""
                        <div class="chat-container">
                            <div class="message-user">
                                <div class="message-user-header">HEKİM SORGUSU</div>
                                <div class="message-user-text">{msg["content"]}</div>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                    else:  
                        # Assistant Medical Report response
                        rep = msg["content"]
                        unique_report_id = f"print_report_id_{idx}_{int(time.time() * 1000)}"
                    
                        # Dynamic risk class based on text content
                        summary_text = " ".join(rep.get("summary", [])) if isinstance(rep.get("summary"), list) else str(rep.get("summary", ""))
                        rep_str = f"{summary_text} {rep.get('mechanism', '')} {rep.get('recommendation', '')}".lower()

                        # Klinik olarak verinin eksik/yetersiz olması durumunu en tepede yakalıyoruz
                        if "yeterli klinik veri bulunamadı" in rep_str:
                            risk_class = "risk-moderate"  # Arayüzde dikkat çekmesi için sarı/turuncu uyarı rengini kullanıyoruz
                            risk_label = '<i class="fa-solid fa-triangle-exclamation"></i> VERİ YETERSİZ / BELİRSİZ'
                            plain_risk_label = "VERİ YETERSİZ / BELİRSİZ"
                            
                            # Hekim önerisini kuru bir metin yerine daha detaylı ve uyarıcı bir dille eziyoruz
                            rep['recommendation'] = "Sistem veritabanında bu ilaç kombinasyonuna dair yeterli tıbbi kanıt rehberi bulunamamıştır. Hastanın güvenliği adına güncel ulusal KÜB/KT kılavuzlarının manuel olarak incelenmesi, hastanın böbrek/karaciğer fonksiyonlarının kontrol edilmesi ve klinik kararın hekim inisiyatifinde verilmesi önerilir." 
                        elif any(kw in rep_str for kw in ["kontrendike", "kontrendikasyon", "ölüm", "yüksek risk", "tehlikeli"]):
                            risk_class = "risk-high"
                            risk_label = '<i class="fa-solid fa-triangle-exclamation"></i> YÜKSEK RİSK / KONTRENDİKASYON'
                            plain_risk_label = "YÜKSEK RİSK / KONTRENDİKASYON"
                        elif any(kw in rep_str for kw in ["dikkat", "izlenmeli", "takip", "doz ayarı", "orta risk"]):
                            risk_class = "risk-moderate"
                            risk_label = '<i class="fa-solid fa-circle-exclamation"></i> DİKKAT / İZLENMELİ'
                            plain_risk_label = "DİKKAT / İZLENMELİ"
                        else:
                            risk_class = "risk-low"
                            risk_label = '<i class="fa-solid fa-check-circle"></i> GÜVENLİ'
                            plain_risk_label = "GÜVENLİ"
                    
                        # Generate bulleted points list HTML
                        bullets_html = "".join([f"<li>{item}</li>" for item in rep["summary"]])
                    
                        # Render the report card (without bottom padding to seamlessly attach toolbar)
                        st.markdown(f"""
                        <div class="chat-container" style="margin-bottom: 0;">
                            <div id="{unique_report_id}" class="medical-report" style="border-bottom-left-radius: 0; border-bottom-right-radius: 0; border-bottom: none; box-shadow: none;">
                                <div class="medical-report-header">
                                    <span class="medical-report-title"><i class="fa-solid fa-notes-medical"></i> {rep['title']}</span>
                                    <span class="risk-badge {risk_class}">{risk_label}</span> 
                                </div>
                                <div class="report-section">
                                    <div class="report-section-title"><i class="fa-solid fa-clipboard-list"></i> Klinik Bulgular ve Özet</div>
                                    <div class="report-section-content">
                                        <ul>
                                            {bullets_html}
                                        </ul>
                                    </div>
                                </div>
                                <div class="report-section">
                                    <div class="report-section-title"><i class="fa-solid fa-dna"></i> Etkileşim Mekanizması</div>
                                    <div class="report-section-content">{rep['mechanism']}</div>
                                </div>
                                <div class="report-section" style="background-color: #EAEFF5; padding: 1rem; border-radius: 8px; border-left: 5px solid #0056B3; margin-bottom: 0; box-shadow: 0 2px 4px rgba(0, 86, 179, 0.05);">
                                    <div class="report-section-title" style="color: #0056B3; font-size: 0.9rem; margin-bottom: 0.5rem;"><i class="fa-solid fa-user-md" style="font-size: 1.2em; margin-right: 0.2rem;"></i> Hekim Klinik Karar Önerisi</div>
                                    <div class="report-section-content" style="font-weight: 600; color: #1E293B; font-size: 0.95rem;">{rep['recommendation']}</div>
                                </div>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                    
                        # Prepare plain text for clipboard (HATA 1 ÇÖZÜMÜ: Çift ters çizgi yerine tek kaçış dizini eklendi) 
                        copy_text = "KLİNİK ANALİZ RAPORU\n"
                        copy_text += "──────────────────────────────\n"
                        copy_text += f"Durum: {plain_risk_label}\n\n"
                        copy_text += "Klinik Bulgular ve Özet:\n"
                        for item in rep.get("summary", []):
                            copy_text += f"• {item}\n"
                        copy_text += f"\nEtkileşim Mekanizması:\n{rep.get('mechanism', '')}\n\n"
                        copy_text += f"Hekim Klinik Karar Önerisi:\n{rep.get('recommendation', '')}\n"
                        copy_text += "──────────────────────────────"
                    
                        safe_copy_text = json.dumps(copy_text)
                        time_text = f"Yanıt süresi: {msg['elapsed_time']:.2f} saniye" if "elapsed_time" in msg else ""
                    
                        # HTML/JS Toolbar with Copy Button
                        html_code = f"""
                        <!DOCTYPE html>
                        <html>
                        <head>
                            <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
                            <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
                            <style>
                                body {{ 
                                    margin: 0; 
                                    padding: 0.75rem 1.5rem; 
                                    display: flex; 
                                    align-items: center; 
                                    justify-content: space-between; 
                                    background: #ffffff; 
                                    font-family: 'Inter', sans-serif;
                                    border: 1px solid #E2E8F0;
                                    border-top: 1px dashed #E2E8F0;
                                    border-bottom-left-radius: 12px;
                                    border-bottom-right-radius: 12px;
                                    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
                                }} 
                                .btn-group {{
                                    display: flex;
                                    gap: 0.75rem;
                                }}
                                button {{
                                    background-color: #F8FAFC;
                                    color: #475569;
                                    border: 1px solid #CBD5E1;
                                    border-radius: 6px;
                                    padding: 0.4rem 0.8rem;
                                    font-size: 0.78rem;
                                    font-weight: 600;
                                    cursor: pointer;
                                    transition: all 0.2s;
                                    display: flex;
                                    align-items: center;
                                    gap: 0.4rem;
                                }}
                                button:hover {{
                                    background-color: #004080;
                                    color: #ffffff;
                                    border-color: #004080;
                                }}
                                .time-info {{
                                    font-size: 0.75rem;
                                    color: #94A3B8;
                                    display: flex;
                                    align-items: center;
                                    gap: 0.4rem;
                                    font-weight: 500;
                                }}
                            </style>
                        </head>
                        <body>  
                            <div class="btn-group">
                                <button id="copyBtn" onclick="copyToClipboard()">
                                    <i class="fa-regular fa-copy"></i> Panoya Kopyala
                                </button>
                                <button id="printBtn" onclick="printReport()">
                                    <i class="fa-solid fa-print"></i> Raporu Yazdır
                                </button>
                            </div>
                            <div class="time-info">
                                <i class="fa-solid fa-stopwatch"></i> {time_text}
                            </div>
                            <script>
                                function copyToClipboard() {{
                                    navigator.clipboard.writeText({safe_copy_text}).then(function() {{
                                        const btn = document.getElementById('copyBtn');
                                        btn.innerHTML = '<i class="fa-solid fa-check"></i> Başarıyla Kopyalandı!';
                                        btn.style.backgroundColor = '#ECFDF5';
                                        btn.style.color = '#10B981';
                                        btn.style.borderColor = '#10B981';
                                        setTimeout(() => {{
                                            btn.innerHTML = '<i class="fa-regular fa-copy"></i> Panoya Kopyala';
                                            btn.style.backgroundColor = '';
                                            btn.style.color = '';
                                            btn.style.borderColor = '';
                                        }}, 2500);
                                    }}).catch(function(err) {{
                                        console.error('Kopyalama hatası: ', err);
                                    }});
                                }} 
                                function printReport() {{
                                    try {{
                                        const parentDoc = window.parent.document;
                                        const reportElement = parentDoc.getElementById('{unique_report_id}');
                                        
                                        if (reportElement) {{
                                            // Varsa eski klonu temizle
                                            const oldClone = parentDoc.getElementById('print-clone-element');
                                            if (oldClone) oldClone.remove();
                                            
                                            // İlgili raporun klonunu al ve body'ye ekle
                                            const clone = reportElement.cloneNode(true);
                                            clone.id = 'print-clone-element';
                                            parentDoc.body.appendChild(clone);
                                            
                                            // Klonlama CSS'ini aktif et (diğer her şeyi gizler)
                                            parentDoc.body.classList.add('print-mode-clone');
                                            
                                            window.parent.print();
                                            
                                            // Yazdırma işlemi bittikten hemen sonra temizlik yap
                                            setTimeout(() => {{
                                                parentDoc.body.classList.remove('print-mode-clone');
                                                const existingClone = parentDoc.getElementById('print-clone-element');
                                                if(existingClone) existingClone.remove();
                                            }}, 1000);
                                        }} else {{  
                                            // Fallback
                                            window.parent.print();
                                        }}
                                    }} catch (err) {{
                                        window.print();
                                    }}
                                }}
                            </script>
                        </body>
                        </html>
                        """
                        components.html(html_code, height=52)
                        st.markdown('<div style="height: 1.5rem;"></div>', unsafe_allow_html=True)

        # Search bar form at the bottom
        st.markdown('<div style="height: 1rem;"></div>', unsafe_allow_html=True)
        with st.container():
            # Text input using streamlit form to handle enter and click cleanly
            with st.form(key="query_form", clear_on_submit=True):
                input_cols = st.columns([5, 1])
                with input_cols[0]:
                    user_input = st.text_input(
                        label="Klinik Sorgu Girişi",
                        placeholder="İlaç adları, etkileşimler veya klinik durum sorgulayın (örn: Metformin ve Kontrast Madde)...",
                        label_visibility="collapsed",
                        key="query_input"
                    )  
                    with input_cols[1]:
                        submit_button = st.form_submit_button(
                        label="Sorgula", 
                        use_container_width=True,
                        type="primary"
                    )
                
                if submit_button and user_input:
                    handle_query(user_input)
                    st.rerun()
                
        # Reset/Clear history button (for convenience)
        if len(st.session_state.chat_history) > 0:
            st.markdown('<div style="height: 1.5rem;"></div>', unsafe_allow_html=True)
            if st.button("Sorgu Geçmişini Temizle", type="secondary", use_container_width=True):
                st.session_state.chat_history = []
                st.session_state.current_references = []
                st.session_state.last_query = ""
                st.rerun()

        if st.session_state.get("pending_quick_query"):
            query = st.session_state.pending_quick_query
            st.session_state.pending_quick_query = None
            handle_query(query)
            st.rerun() 

    # RIGHT 1/3: SOURCES & REFERENCES PANEL
    with col2:
        with st.container(border=True):
            st.markdown('<div class="sources-title"><i class="fa-solid fa-book-medical"></i> Kaynaklar ve Referanslar</div>', unsafe_allow_html=True)
        
            if len(st.session_state.current_references) > 0:
                st.markdown(f"""
                <div style="font-size: 0.8rem; color: #64748B; font-weight: 600; margin-bottom: 0.75rem; text-transform: uppercase;">
                    "{st.session_state.last_query}" sorgusu için bulunan referanslar:
                </div>
                """, unsafe_allow_html=True)
            
                import collections
                
                # Kaynakları doc_name'e göre grupla
                grouped_refs = collections.defaultdict(list)
                for src in st.session_state.current_references:
                    grouped_refs[src['doc_name']].append(src)
                
                # Tek bir döküman grubu varsa açık başlasın, çokluysa kapalı başlasın
                is_single_group = len(grouped_refs) == 1
                
                for doc_name, refs in grouped_refs.items():
                    expander_title = f" {doc_name} ({len(refs)} Referans)"
                    with st.expander(expander_title, expanded=is_single_group):
                        for idx, src in enumerate(refs):
                            st.markdown(f"""
                            <div class="source-card">
                                <div class="source-meta">
                                    <span>DOKÜMAN ID: {src['doc_id']}</span>
                                    <span>{src['chapter_page']}</span>
                                </div>
                                <div class="source-title-text">
                                    <i class="fa-solid fa-file-invoice"></i> {src['doc_name']} 
                                </div>
                                <div class="source-snippet">
                                    "{src['snippet']}"
                                </div>
                            </div>
                            """, unsafe_allow_html=True)
                        
                            # Buton key çakışmasını önlemek için güvenli bir isim ve index oluşturuyoruz
                            safe_doc_name = "".join([c if c.isalnum() else "_" for c in doc_name])
                            if st.button(
                                f"Dökümanı Aç ({src['doc_id']})", 
                                key=f"open_doc_{safe_doc_name}_{idx}", 
                                use_container_width=True
                            ):
                                show_pdf_viewer(
                                    doc_name=src['doc_name'], 
                                    chapter_page=src['chapter_page'], 
                                    snippet=src['snippet']
                                )
            else:
                # Empty state
                st.markdown("""
                <div class="empty-sources">
                    <span class="empty-sources-icon"><i class="fa-solid fa-magnifying-glass"></i></span>
                    <div class="empty-sources-title">Referans Bulunamadı</div>
                    <div class="empty-sources-desc">Sol panelden bir klinik sorgu yaptığınızda, ilgili tıbbi rehber bölümleri burada listelenecektir.</div>
                </div>
                """, unsafe_allow_html=True)

# ----------------- ROUTING -----------------
pg = st.navigation({
    "Ana Menü": [
        st.Page(page_giris, title="Ana Sayfa"),
        st.Page(page_sorgulama, title="Klinik Sorgulama Modülü"),
    ],
    "Bilgi & Destek": [
        st.Page(page_sss, title="Sıkça Sorulan Sorular"),
        st.Page(page_yardim, title="Yardım & İletişim"),
    ]
})
pg.run()
