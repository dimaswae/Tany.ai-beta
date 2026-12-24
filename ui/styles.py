"""Custom CSS for the Sahabat Layanan Streamlit interface."""

CUSTOM_CSS = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root {
        --primary: #4f46e5;
        --primary-dark: #312e81;
        --text: #1e293b;
        --muted: #64748b;
        --border: #e2e8f0;
        --background: #f8fafc;
    }

    .stApp {
        background: var(--background);
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    .block-container {
        max-width: 850px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    /* Hero Section */
    .hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(120deg, #1e1b4b 0%, #312e81 48%, #4f46e5 100%);
        color: #f8fafc;
        padding: 2.2rem 2.3rem;
        border-radius: 22px;
        margin-bottom: 2rem;
        box-shadow: 0 12px 30px rgba(49, 46, 129, 0.16);
    }

    .hero::after {
        content: "";
        position: absolute;
        width: 210px;
        height: 210px;
        border: 35px solid rgba(255,255,255,0.07);
        border-radius: 50%;
        right: -65px;
        top: -100px;
    }

    .hero-label {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 2px;
        color: #c7d2fe;
        margin-bottom: 0.8rem;
    }

    .hero h1 {
        margin: 0 0 0.6rem 0;
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -1px;
        color: #ffffff;
    }

    .hero p {
        margin: 0;
        max-width: 600px;
        font-size: 0.91rem;
        color: #cbd5e1;
        line-height: 1.8;
    }

    .pill {
        display: inline-flex;
        align-items: center;
        margin-top: 1.25rem;
        padding: 0.45rem 0.9rem;
        border: 1px solid rgba(255,255,255,0.18);
        border-radius: 999px;
        background: rgba(255,255,255,0.1);
        color: #e0e7ff;
        font-size: 0.75rem;
        font-weight: 600;
    }

    /* Suggestion Section */
    .section-title {
        font-size: 1rem;
        font-weight: 700;
        color: var(--text);
        margin-bottom: 0.3rem;
    }

    .section-subtitle {
        font-size: 0.8rem;
        color: var(--muted);
        margin-bottom: 1rem;
    }

    /* Suggestion Buttons */
    div.stButton > button {
        min-height: 105px;
        width: 100%;
        padding: 1rem;
        border: 1px solid var(--border);
        border-radius: 15px;
        background: #ffffff;
        color: #334155;
        font-size: 0.82rem;
        font-weight: 600;
        line-height: 1.6;
        white-space: normal;
        transition: all 0.2s ease;
    }

    div.stButton > button:hover {
        border-color: #818cf8;
        background: #eef2ff;
        color: var(--primary);
        transform: translateY(-2px);
        box-shadow: 0 5px 15px rgba(79,70,229,0.08);
    }

    div.stButton > button:focus {
        border-color: var(--primary);
        color: var(--primary);
        box-shadow: 0 0 0 2px rgba(79,70,229,0.15);
    }

    /* Chat Messages */
    .stChatMessage [data-testid="stMarkdownContainer"] {
        color: #334155 !important;
    }

    .stChatMessage [data-testid="stMarkdownContainer"] p,
    .stChatMessage [data-testid="stMarkdownContainer"] li,
    .stChatMessage [data-testid="stMarkdownContainer"] ul,
    .stChatMessage [data-testid="stMarkdownContainer"] ol {
        color: #334155 !important;
    }

    /* Numbering and Bullet Colors */
    .stChatMessage [data-testid="stMarkdownContainer"] li::marker {
        color: #64748b !important;
    }

    /* Nested Lists */
    .stChatMessage [data-testid="stMarkdownContainer"] ul ul,
    .stChatMessage [data-testid="stMarkdownContainer"] ol ol,
    .stChatMessage [data-testid="stMarkdownContainer"] ul ol,
    .stChatMessage [data-testid="stMarkdownContainer"] ol ul {
        color: #475569 !important;
    }

    /* Headings and Emphasis */
    .stChatMessage [data-testid="stMarkdownContainer"] h1,
    .stChatMessage [data-testid="stMarkdownContainer"] h2,
    .stChatMessage [data-testid="stMarkdownContainer"] h3,
    .stChatMessage [data-testid="stMarkdownContainer"] strong,
    .stChatMessage [data-testid="stMarkdownContainer"] b {
        color: #1e293b !important;
    }


    .stChatMessage {
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
        border: 1px solid var(--border);
        border-radius: 16px;
        background: #ffffff;
    }

    .stChatMessage p {
        font-size: 0.88rem;
        line-height: 1.8;
        color: #334155;
    }

    /* Chat Input */
    .stChatInput {
        border-radius: 15px;
    }

    .stChatInput textarea {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 0.87rem;
    }

    /* Footer */
    .footer-note {
        border-top: 1px solid var(--border);
        margin-top: 2.5rem;
        padding-top: 1.2rem;
        text-align: center;
        color: #94a3b8;
        font-size: 0.73rem;
        line-height: 1.8;
    }

    /* Mobile */
    @media (max-width: 640px) {
        .block-container {
            padding: 1rem 0.8rem 2rem;
        }

        .hero {
            padding: 1.6rem 1.4rem;
            border-radius: 17px;
        }

        .hero h1 {
            font-size: 1.65rem;
        }

        .hero p {
            font-size: 0.83rem;
        }

        div.stButton > button {
            min-height: 85px;
            font-size: 0.76rem;
        }
    }
    </style>
    """
