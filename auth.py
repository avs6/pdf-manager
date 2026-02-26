"""Authentication module for GhostPDF.

Supports Firebase Auth (Google, Facebook, Apple, Email/Password) via FirebaseUI
and an admin bypass via .env credentials.
"""

from __future__ import annotations

import os

import requests
import streamlit as st


# ---------------------------------------------------------------------------
# Session state helpers
# ---------------------------------------------------------------------------

def init_auth_state() -> None:
    """Ensure all auth-related session keys exist."""
    defaults = {
        "authenticated": False,
        "user_email": None,
        "user_display_name": None,
        "id_token": None,
        "auth_mode": None,  # "firebase" | "admin"
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ---------------------------------------------------------------------------
# Firebase token verification
# ---------------------------------------------------------------------------

def verify_firebase_token(id_token: str) -> dict | None:
    """Verify a Firebase ID token via the REST API.

    Returns a user-info dict on success, or None on failure.
    """
    api_key = os.getenv("FIREBASE_API_KEY", "")
    if not api_key:
        return None

    url = (
        "https://identitytoolkit.googleapis.com/v1/"
        f"accounts:lookup?key={api_key}"
    )
    try:
        resp = requests.post(url, json={"idToken": id_token}, timeout=10)
        resp.raise_for_status()
        users = resp.json().get("users", [])
        if users:
            return users[0]
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Auth callback (reads token from query params after popup redirect)
# ---------------------------------------------------------------------------

def check_auth_callback() -> None:
    """If the URL contains an id_token query param, verify it and log in."""
    if st.session_state.get("authenticated"):
        return

    id_token = st.query_params.get("id_token")
    if not id_token:
        return

    user = verify_firebase_token(id_token)
    if user:
        st.session_state["authenticated"] = True
        st.session_state["user_email"] = user.get("email", "")
        st.session_state["user_display_name"] = user.get("displayName", user.get("email", "User"))
        st.session_state["id_token"] = id_token
        st.session_state["auth_mode"] = "firebase"

    # Clear the token from the URL regardless of success
    st.query_params.clear()
    st.rerun()


# ---------------------------------------------------------------------------
# Admin bypass
# ---------------------------------------------------------------------------

def try_admin_login(username: str, password: str) -> bool:
    """Check credentials against .env values. Returns True on success."""
    admin_user = os.getenv("ADMIN_USERNAME", "")
    admin_pass = os.getenv("ADMIN_PASSWORD", "")
    if not admin_user or not admin_pass:
        return False
    if username == admin_user and password == admin_pass:
        st.session_state["authenticated"] = True
        st.session_state["user_email"] = "admin"
        st.session_state["user_display_name"] = "Administrator (admin)"
        st.session_state["auth_mode"] = "admin"
        return True
    return False


# ---------------------------------------------------------------------------
# Firebase UI HTML builder
# ---------------------------------------------------------------------------

def _build_firebase_ui_html(app_url: str) -> str:
    """Return an HTML string that loads Firebase JS SDK + FirebaseUI."""
    api_key = os.getenv("FIREBASE_API_KEY", "")
    auth_domain = os.getenv("FIREBASE_AUTH_DOMAIN", "")
    project_id = os.getenv("FIREBASE_PROJECT_ID", "")

    return f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <script src="https://www.gstatic.com/firebasejs/9.23.0/firebase-app-compat.js"></script>
  <script src="https://www.gstatic.com/firebasejs/9.23.0/firebase-auth-compat.js"></script>
  <script src="https://www.gstatic.com/firebasejs/ui/6.1.0/firebase-ui-auth.js"></script>
  <link type="text/css" rel="stylesheet" href="https://www.gstatic.com/firebasejs/ui/6.1.0/firebase-ui-auth.css" />
  <style>
    body {{
      background: transparent;
      margin: 0;
      font-family: 'Source Sans Pro', sans-serif;
    }}
    /* Dark-themed overrides for FirebaseUI */
    .firebaseui-container {{
      background: transparent !important;
      max-width: 100% !important;
    }}
    .firebaseui-card-content,
    .firebaseui-card-header,
    .firebaseui-card-actions {{
      padding-left: 0 !important;
      padding-right: 0 !important;
    }}
    .firebaseui-idp-button {{
      border-radius: 8px !important;
      max-width: 100% !important;
      background: rgba(255, 255, 255, 0.08) !important;
      border: 1px solid rgba(255, 255, 255, 0.15) !important;
      transition: background 0.2s !important;
    }}
    .firebaseui-idp-button:hover {{
      background: rgba(255, 255, 255, 0.15) !important;
    }}
    .firebaseui-idp-text {{
      color: #e2e8f0 !important;
      font-size: 14px !important;
    }}
    .mdl-button--raised {{
      box-shadow: none !important;
    }}
    .firebaseui-title,
    .firebaseui-subtitle {{
      color: #e2e8f0 !important;
    }}
    .firebaseui-label {{
      color: #cbd5e1 !important;
    }}
    .firebaseui-input, .firebaseui-input-invalid {{
      color: #e2e8f0 !important;
      border-bottom-color: rgba(255,255,255,0.3) !important;
    }}
    .firebaseui-textfield.mdl-textfield .firebaseui-label::after {{
      background-color: #7DD3FC !important;
    }}
    .firebaseui-form-actions .mdl-button--primary {{
      background-color: #7DD3FC !important;
      color: #0f172a !important;
      border-radius: 6px !important;
    }}
    .firebaseui-id-secondary-link {{
      color: #7DD3FC !important;
    }}
    #firebaseui-auth-container {{
      min-height: 200px;
    }}
    .firebaseui-info-bar {{
      background: rgba(239, 68, 68, 0.2) !important;
      border: 1px solid rgba(239, 68, 68, 0.3) !important;
      border-radius: 6px !important;
      color: #fca5a5 !important;
    }}
  </style>
</head>
<body>
  <div id="firebaseui-auth-container"></div>
  <script>
    var firebaseConfig = {{
      apiKey: "{api_key}",
      authDomain: "{auth_domain}",
      projectId: "{project_id}"
    }};
    firebase.initializeApp(firebaseConfig);

    var uiConfig = {{
      signInFlow: 'popup',
      signInOptions: [
        firebase.auth.GoogleAuthProvider.PROVIDER_ID,
        firebase.auth.FacebookAuthProvider.PROVIDER_ID,
        firebase.auth.EmailAuthProvider.PROVIDER_ID,
        'apple.com'
      ],
      callbacks: {{
        signInSuccessWithAuthResult: function(authResult, redirectUrl) {{
          authResult.user.getIdToken().then(function(idToken) {{
            window.top.location.href = "{app_url}/?id_token=" + encodeURIComponent(idToken);
          }});
          return false;
        }}
      }}
    }};

    var ui = new firebaseui.auth.AuthUI(firebase.auth());
    ui.start('#firebaseui-auth-container', uiConfig);
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Login page UI
# ---------------------------------------------------------------------------

def render_login_page() -> None:
    """Render a centered login card with FirebaseUI and admin bypass."""
    app_url = os.getenv("APP_URL", "http://localhost:8443")

    st.markdown(
        """
        <style>
        /* Hide sidebar on login page */
        [data-testid="stSidebar"] { display: none !important; }
        [data-testid="stSidebarCollapsedControl"] { display: none !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # Centered column
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown(
            """
            <div style="text-align:center; margin-top: 2rem; margin-bottom: 1rem;">
                <h1 style="margin-bottom:0.25rem;">GhostPDF</h1>
                <p style="opacity:0.7; font-size:1.1rem;">Sign in to continue</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Firebase UI widget
        api_key = os.getenv("FIREBASE_API_KEY", "")
        if api_key:
            html = _build_firebase_ui_html(app_url)
            st.components.v1.html(html, height=450, scrolling=False)
        else:
            st.info(
                "Social login is not configured. "
                "Set FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN, and "
                "FIREBASE_PROJECT_ID in your .env file to enable it."
            )

        # Admin bypass
        with st.expander("Admin Login"):
            with st.form("admin_login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Log in", use_container_width=True)
                if submitted:
                    if try_admin_login(username, password):
                        st.session_state["active_tool"] = "home"
                        st.rerun()
                    else:
                        st.error("Invalid credentials.")


# ---------------------------------------------------------------------------
# Logout button (rendered in sidebar)
# ---------------------------------------------------------------------------

def render_logout_button() -> None:
    """Show current user info and a logout button in the sidebar."""
    if not st.session_state.get("authenticated"):
        return

    display = st.session_state.get("user_display_name", "User")
    st.markdown(f"Signed in as **{display}**")
    if st.button("Logout", key="btn_logout", use_container_width=True):
        for key in ("authenticated", "user_email", "user_display_name", "id_token", "auth_mode"):
            st.session_state[key] = None
        st.session_state["authenticated"] = False
        st.rerun()


# ---------------------------------------------------------------------------
# Inline login prompt (shown when a premium tool is accessed without auth)
# ---------------------------------------------------------------------------

def render_inline_login_prompt(tool_key: str = "", tool_label: str = "") -> None:
    """Render a compact sign-in card inline when a premium tool is accessed."""
    app_url = os.getenv("APP_URL", "http://localhost:8443")

    display_name = tool_label or tool_key
    st.markdown(
        f"""
        <div style="text-align:center; margin: 3rem auto; max-width: 480px;
                    padding: 2rem; border-radius: 12px;
                    background: rgba(255,255,255,0.05);
                    border: 1px solid rgba(255,255,255,0.12);">
            <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">🔒</div>
            <h2 style="margin:0 0 0.5rem;">Premium Tool</h2>
            <p style="opacity:0.7; margin-bottom: 1.5rem;">
                <strong>{display_name}</strong> requires a free account.
                Sign in to unlock all premium tools.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        # Firebase UI widget
        api_key = os.getenv("FIREBASE_API_KEY", "")
        if api_key:
            html = _build_firebase_ui_html(app_url)
            st.components.v1.html(html, height=400, scrolling=False)
        else:
            st.info(
                "Social login is not configured. "
                "Set FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN, and "
                "FIREBASE_PROJECT_ID in your .env file to enable it."
            )

        # Admin bypass
        with st.expander("Admin Login"):
            with st.form("admin_login_inline_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Log in", use_container_width=True)
                if submitted:
                    if try_admin_login(username, password):
                        st.session_state["active_tool"] = "home"
                        st.rerun()
                    else:
                        st.error("Invalid credentials.")
